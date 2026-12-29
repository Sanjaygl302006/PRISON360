"""Multilingual Semantic Intelligence Search & Embedding Pipeline.

Design principles:
- Preserves original transcript text and native scripts (KN, HI, TA, TE, ML, EN).
- Stores embeddings in `transcript_embeddings` separately from original evidence.
- Never auto-downloads large models at startup (`local_files_only=True` for HF models).
- Similarity scores measure semantic/lexical relevance ONLY — never threat certainty.
"""

from __future__ import annotations

import hashlib
import math
import re
import unicodedata
from abc import ABC, abstractmethod
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.entities import (
    Detection,
    EmbeddingJob,
    LiveSession,
    Recording,
    TranscriptEmbedding,
    TranscriptSegment,
)


class SemanticSearchDisabledError(RuntimeError):
    """Raised when SEMANTIC_SEARCH_ENABLED is false."""


class EmbeddingModelUnavailableError(RuntimeError):
    """Raised when the configured embedding model cannot be loaded locally."""


# Cross-lingual semantic concept anchors across EN, KN, HI, TA, TE, ML
_CROSS_LINGUAL_CONCEPTS: List[Tuple[str, Tuple[str, ...]]] = [
    ("escape", (
        "escape", "break out", "run away", "flee", "gate", "wall", "tunnel", "ladder", "jump",
        "ತಪ್ಪಿಸಿಕೊಳ್ಳ", "ಹಾರಿ", "ಗೋಡೆ", "ಗೇಟ್", "ಓಡಿ",
        "भागने", "भाग जा", "फरार", "दीवार", "गेट",
        "தப்பி", "தப்பிக்க", "சுவர்", "கேட்",
        "తప్పించు", "గోడ", "గేటు",
        "രക്ഷപ്പെട", "ചാടി", "മതിൽ",
    )),
    ("violence_weapon", (
        "kill", "attack", "stab", "shoot", "weapon", "knife", "blade", "gun", "bomb", "hurt", "beat",
        "ಕೊಲ್ಲ", "ಹೊಡೆ", "ಚಾಕು", "ಕತ್ತಿ", "ಬಂದೂಕು", "ದಾಳಿ", "ಹಲ್ಲೆ",
        "मार", "चाकू", "हथियार", "बंदूक", "हमला",
        "கொல்", "கத்தி", "துப்பாக்கி", "தாக்கு",
        "చంపు", "కత్తి", "తుపాకీ", "దాడి",
        "കൊല്ല", "കത്തി", "തോക്ക്", "ആക്രമ",
    )),
    ("contraband", (
        "smuggle", "contraband", "phone", "mobile", "sim", "charger", "drugs", "ganja", "package", "hide",
        "ಕಳ್ಳಸಾಗಣೆ", "ಫೋನ್", "ಮೊಬೈಲ್", "ಸಿಮ್", "ಗಾಂಜಾ", "ಪ್ಯಾಕೆಟ್", "ಬಚ್ಚಿ",
        "तस्करी", "फोन", "मोबाइल", "सिम", "गांजा", "पैकेट", "छुपा",
        "கடத்த", "போன்", "மொபைல்", "சிம்", "கஞ்சா", "பாக்கெட்",
        "అక్రమ", "ఫోన్", "మొబైల్", "సిమ్", "గంజాయి",
        "കള്ളക്കട", "ഫോൺ", "മൊബൈൽ", "സിം", "കഞ്ചാവ്",
    )),
    ("bribery", (
        "bribe", "pay", "money", "cash", "guard", "officer", "settle",
        "ಲಂಚ", "ಹಣ", "ದುಡ್ಡು", "ಗಾರ್ಡ್", "ಅಧಿಕಾರಿ",
        "रिश्वत", "घूस", "पैसा", "गार्ड", "अधिकारी",
        "லஞ்சம்", "பணம்", "காவலர்", "ஆபீசர்",
        "లంచం", "డబ్బు", "గార్డ్",
        "കൈക്കൂലി", "പണം", "ഗാർഡ്",
    )),
    ("secrecy", (
        "secret", "coded", "code word", "quiet", "nobody", "don't tell", "shift change",
        "ರಹಸ್ಯ", "ಕೋಡ್", "ಯಾರಿಗೂ ಹೇಳಬೇಡ", "ಶಿಫ್ಟ್",
        "गुप्त", "कोड", "किसी को मत बताना", "शिफ्ट",
        "ரகசியம்", "யாருக்கும் சொல்லாதே", "கோடு",
        "రహస్యం", "ఎవరికీ చెప్పకు",
        "രഹസ്യം", "ആരോടും പറയരുത്",
    )),
    ("distress", (
        "help", "emergency", "medical", "pain", "bleeding", "doctor", "sick", "self harm",
        "ಸಹಾಯ", "ತುರ್ತು", "ವೈದ್ಯ", "ನೋವು", "ರಕ್ತ",
        "मदद", "आपात", "डॉक्टर", "दर्द", "खून",
        "உதவி", "அவசர", "மருத்துவர்", "வலி",
        "సహాయం", "అత్యవసర", "డాక్టర్",
        "സഹായം", "അത്യാഹിത", "ഡോക്ടർ",
    )),
    ("family_routine", (
        "family", "mother", "father", "food", "clothes", "bail", "lawyer", "court", "fine", "good",
        "ಕುಟುಂಬ", "ಅಮ್ಮ", "ಅಪ್ಪ", "ಊಟ", "ಬಟ್ಟೆ", "ಜಾಮೀನು", "ವಕೀಲ", "ಚೆನ್ನಾಗಿ",
        "परिवार", "माँ", "पापा", "खाना", "कपड़े", "जमानत", "वकील", "ठीक",
        "குடும்பம்", "அம்மா", "அப்பா", "உணவு", "வக்கீல்", "நல்லா",
        "కుటుంబం", "అమ్మ", "నాన్న", "భోజనం", "బెయిల్",
        "കുടുംബം", "അമ്മ", "അച്ഛൻ", "ഭക്ഷണം", "ജാമ്യം",
    )),
]


def normalize_for_embedding(text: str) -> str:
    """Normalize whitespace and Unicode compatibility forms while preserving native scripts."""
    cleaned = unicodedata.normalize("NFKC", text or "")
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


def compute_content_hash(text: str, model_name: str) -> str:
    """Deterministic SHA-256 hash of normalized text + model identifier."""
    norm = normalize_for_embedding(text)
    payload = f"{model_name}::{norm}".encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


class BaseEmbeddingProvider(ABC):
    model_name: str
    model_version: str
    dimensions: int

    @abstractmethod
    def embed_texts(self, texts: Sequence[str], max_length: int = 256) -> List[List[float]]:
        raise NotImplementedError


class LocalMultilingualDenseProvider(BaseEmbeddingProvider):
    """100% offline CPU multilingual dense embedder (Unicode n-grams + cross-lingual concept anchors)."""

    model_name = "local-multilingual-dense-v1"
    model_version = "1.0.0"
    dimensions = 256

    def embed_texts(self, texts: Sequence[str], max_length: int = 256) -> List[List[float]]:
        vectors: List[List[float]] = []
        concept_dims = len(_CROSS_LINGUAL_CONCEPTS)
        hash_dims = self.dimensions - concept_dims

        for raw in texts:
            norm = normalize_for_embedding(raw)[: max_length * 4].lower()
            vec = np.zeros(self.dimensions, dtype=np.float32)
            if not norm:
                vectors.append(vec.tolist())
                continue

            # 1. Cross-lingual semantic concept channels (high weight for cross-script retrieval)
            for idx, (_cname, terms) in enumerate(_CROSS_LINGUAL_CONCEPTS):
                hits = sum(1 for t in terms if t in norm)
                if hits:
                    vec[idx] = float(min(3.0, 1.4 + 0.4 * hits))

            # 2. Word & Unicode character 3-5-gram hashed projection for lexical/subword similarity
            tokens = re.findall(r"[^\s.,!?;:\"'()\[\]]+", norm)
            for tok in tokens:
                h = int.from_bytes(hashlib.blake2b(tok.encode("utf-8"), digest_size=4).digest(), "little")
                vec[concept_dims + (h % hash_dims)] += 1.0
                if len(tok) >= 3:
                    for n in (3, 4):
                        for i in range(0, max(0, len(tok) - n + 1)):
                            gram = tok[i : i + n]
                            gh = int.from_bytes(hashlib.blake2b(gram.encode("utf-8"), digest_size=4).digest(), "little")
                            vec[concept_dims + (gh % hash_dims)] += 0.35

            norm_val = float(np.linalg.norm(vec))
            if norm_val > 0.0:
                vec = vec / norm_val
            vectors.append([round(float(x), 6) for x in vec])
        return vectors


class TransformersLocalEmbeddingProvider(BaseEmbeddingProvider):
    """Local HuggingFace transformers embedder (strictly local_files_only=True)."""

    def __init__(self, model_name: str, device: str = "cpu") -> None:
        self.model_name = model_name
        self.model_version = "hf-local-1.0"
        self.device = device
        try:
            import torch
            from transformers import AutoModel, AutoTokenizer

            self._torch = torch
            self._tokenizer = AutoTokenizer.from_pretrained(model_name, local_files_only=True)
            self._model = AutoModel.from_pretrained(model_name, local_files_only=True)
            self._model.to(device)
            self._model.eval()
            self.dimensions = int(getattr(self._model.config, "hidden_size", 384))
        except Exception as exc:
            raise EmbeddingModelUnavailableError(
                f"Local embedding model '{model_name}' is not cached or unavailable on device '{device}': {exc}"
            ) from exc

    def embed_texts(self, texts: Sequence[str], max_length: int = 256) -> List[List[float]]:
        cleaned = [normalize_for_embedding(t) for t in texts]
        with self._torch.no_grad():
            encoded = self._tokenizer(
                cleaned,
                padding=True,
                truncation=True,
                max_length=max_length,
                return_tensors="pt",
            ).to(self.device)
            out = self._model(**encoded)
            mask = encoded["attention_mask"].unsqueeze(-1).expand(out.last_hidden_state.size()).float()
            pooled = (out.last_hidden_state * mask).sum(dim=1) / mask.sum(dim=1).clamp(min=1e-9)
            normalized = self._torch.nn.functional.normalize(pooled, p=2, dim=1)
            return [[round(float(v), 6) for v in row] for row in normalized.cpu().tolist()]


_provider_cache: Dict[Tuple[str, str], BaseEmbeddingProvider] = {}


def reset_embedding_provider_cache() -> None:
    _provider_cache.clear()


def get_embedding_provider() -> BaseEmbeddingProvider:
    settings = get_settings()
    if not settings.semantic_search_enabled:
        raise SemanticSearchDisabledError("Semantic search is disabled by configuration (SEMANTIC_SEARCH_ENABLED=false).")

    model_name = (settings.embedding_model or "local-multilingual-dense-v1").strip()
    device = (settings.embedding_device or "cpu").strip()
    key = (model_name, device)
    if key in _provider_cache:
        return _provider_cache[key]

    if model_name == "local-multilingual-dense-v1":
        provider: BaseEmbeddingProvider = LocalMultilingualDenseProvider()
    else:
        provider = TransformersLocalEmbeddingProvider(model_name=model_name, device=device)
    _provider_cache[key] = provider
    return provider


def _cosine_similarity(a: Sequence[float], b: Sequence[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    va = np.asarray(a, dtype=np.float32)
    vb = np.asarray(b, dtype=np.float32)
    denom = float(np.linalg.norm(va) * np.linalg.norm(vb))
    if denom <= 1e-12:
        return 0.0
    sim = float(np.dot(va, vb) / denom)
    return max(0.0, min(1.0, sim))


def _keyword_score(query: str, text: str) -> float:
    q_tokens = [t for t in re.findall(r"[^\s.,!?;:\"'()\[\]]+", normalize_for_embedding(query).lower()) if len(t) >= 2]
    if not q_tokens:
        return 0.0
    t_lower = normalize_for_embedding(text).lower()
    matched = sum(1 for tok in q_tokens if tok in t_lower)
    phrase_bonus = 0.2 if normalize_for_embedding(query).lower() in t_lower else 0.0
    return min(1.0, (matched / len(q_tokens)) * 0.8 + phrase_bonus)


def index_segments_batch(
    db: Session,
    segments: Optional[Sequence[TranscriptSegment]] = None,
    reindex: bool = False,
    requested_by_id: Optional[str] = None,
) -> EmbeddingJob:
    """Generate and persist embeddings in batches with deduplication and job tracking."""
    settings = get_settings()
    model_name = (settings.embedding_model or "local-multilingual-dense-v1").strip()
    batch_size = max(1, int(settings.embedding_batch_size or 16))
    max_len = max(32, int(settings.embedding_max_length or 256))

    if segments is None:
        segments = db.query(TranscriptSegment).order_by(TranscriptSegment.created_at.asc()).all()

    job = EmbeddingJob(
        job_type="REINDEX_ALL" if reindex else "INDEX_MISSING",
        model_name=model_name,
        status="PROCESSING",
        total_segments=len(segments),
        requested_by_id=requested_by_id,
    )
    db.add(job)
    db.flush()

    try:
        provider = get_embedding_provider()
    except Exception as exc:
        job.status = "FAILED"
        job.error_message = str(exc)
        job.completed_at = datetime.now(timezone.utc)
        db.commit()
        raise

    if reindex:
        db.query(TranscriptEmbedding).filter(
            TranscriptEmbedding.model_name != provider.model_name,
            TranscriptEmbedding.status == "COMPLETED",
        ).update({"status": "OUTDATED"})

    seg_ids = [s.id for s in segments]
    existing_map: Dict[str, TranscriptEmbedding] = {}
    if seg_ids:
        for row in (
            db.query(TranscriptEmbedding)
            .filter(
                TranscriptEmbedding.segment_id.in_(seg_ids),
                TranscriptEmbedding.model_name == provider.model_name,
            )
            .all()
        ):
            existing_map[row.segment_id] = row

    rec_ids = {s.recording_id for s in segments if s.recording_id}
    sess_ids = {s.live_session_id for s in segments if s.live_session_id}
    rec_prison = {
        r.id: r.prison_id for r in db.query(Recording).filter(Recording.id.in_(rec_ids)).all()
    } if rec_ids else {}
    sess_prison = {
        ls.id: ls.prison_id for ls in db.query(LiveSession).filter(LiveSession.id.in_(sess_ids)).all()
    } if sess_ids else {}

    to_process: List[Tuple[TranscriptSegment, str]] = []
    for seg in segments:
        norm = normalize_for_embedding(seg.text)
        if not norm:
            continue
        chash = compute_content_hash(norm, provider.model_name)
        ex = existing_map.get(seg.id)
        if not reindex and ex and ex.status == "COMPLETED" and ex.content_hash == chash:
            continue
        to_process.append((seg, chash))

    processed = 0
    failed = 0
    for start in range(0, len(to_process), batch_size):
        chunk = to_process[start : start + batch_size]
        texts = [normalize_for_embedding(seg.text) for seg, _ in chunk]
        try:
            vectors = provider.embed_texts(texts, max_length=max_len)
            for (seg, chash), vec in zip(chunk, vectors):
                prison_id = rec_prison.get(seg.recording_id) if seg.recording_id else sess_prison.get(seg.live_session_id)
                ex = existing_map.get(seg.id)
                if ex:
                    ex.content_hash = chash
                    ex.model_version = provider.model_version
                    ex.dimensions = len(vec)
                    ex.status = "COMPLETED"
                    ex.error_message = ""
                    ex.embedding_vector = vec
                    ex.prison_id = prison_id
                else:
                    row = TranscriptEmbedding(
                        segment_id=seg.id,
                        recording_id=seg.recording_id,
                        live_session_id=seg.live_session_id,
                        prison_id=prison_id,
                        content_hash=chash,
                        model_name=provider.model_name,
                        model_version=provider.model_version,
                        dimensions=len(vec),
                        status="COMPLETED",
                        embedding_vector=vec,
                    )
                    db.add(row)
                    existing_map[seg.id] = row
                processed += 1
        except Exception as exc:
            for seg, chash in chunk:
                prison_id = rec_prison.get(seg.recording_id) if seg.recording_id else sess_prison.get(seg.live_session_id)
                ex = existing_map.get(seg.id)
                if ex:
                    ex.status = "FAILED"
                    ex.error_message = str(exc)
                else:
                    db.add(
                        TranscriptEmbedding(
                            segment_id=seg.id,
                            recording_id=seg.recording_id,
                            live_session_id=seg.live_session_id,
                            prison_id=prison_id,
                            content_hash=chash,
                            model_name=provider.model_name,
                            model_version=provider.model_version,
                            dimensions=provider.dimensions,
                            status="FAILED",
                            error_message=str(exc),
                        )
                    )
                failed += 1

    job.processed_segments = processed
    job.failed_segments = failed
    job.status = "COMPLETED" if failed == 0 else "FAILED"
    job.completed_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(job)
    return job


def run_semantic_search(
    db: Session,
    query: str,
    mode: str = "hybrid",
    prison_scope_id: Optional[str] = None,
    language_filter: Optional[str] = None,
    date_from: Optional[datetime] = None,
    date_to: Optional[datetime] = None,
    recording_id: Optional[str] = None,
    detection_category: Optional[str] = None,
    similarity_threshold: float = 0.15,
    limit: int = 20,
    offset: int = 0,
) -> Dict[str, Any]:
    """Execute semantic, keyword, or hybrid search over authorized transcript segments."""
    settings = get_settings()
    clean_query = normalize_for_embedding(query)
    if not clean_query:
        raise ValueError("Search query cannot be empty.")

    search_mode = mode.strip().lower()
    if search_mode not in ("hybrid", "semantic", "keyword"):
        raise ValueError("Search mode must be 'hybrid', 'semantic', or 'keyword'.")

    provider: Optional[BaseEmbeddingProvider] = None
    query_vec: Optional[List[float]] = None
    if search_mode in ("hybrid", "semantic"):
        provider = get_embedding_provider()
        query_vec = provider.embed_texts([clean_query], max_length=settings.embedding_max_length)[0]

    seg_q = db.query(TranscriptSegment)
    if prison_scope_id:
        allowed_recs = db.query(Recording.id).filter(
            or_(Recording.prison_id == prison_scope_id, Recording.prison_id.is_(None))
        ).subquery()
        allowed_sess = db.query(LiveSession.id).filter(
            or_(LiveSession.prison_id == prison_scope_id, LiveSession.prison_id.is_(None))
        ).subquery()
        seg_q = seg_q.filter(
            or_(
                TranscriptSegment.recording_id.in_(allowed_recs),
                TranscriptSegment.live_session_id.in_(allowed_sess),
            )
        )
    if language_filter:
        seg_q = seg_q.filter(TranscriptSegment.language_code == language_filter)
    if recording_id:
        seg_q = seg_q.filter(TranscriptSegment.recording_id == recording_id)
    if date_from:
        seg_q = seg_q.filter(TranscriptSegment.created_at >= date_from)
    if date_to:
        seg_q = seg_q.filter(TranscriptSegment.created_at <= date_to)

    segments = seg_q.order_by(TranscriptSegment.created_at.desc()).limit(1000).all()
    if not segments:
        return {
            "mode": search_mode,
            "model_name": provider.model_name if provider else "keyword-only",
            "model_version": provider.model_version if provider else "1.0",
            "total": 0,
            "indexed_count": 0,
            "results": [],
        }

    seg_ids = [s.id for s in segments]
    rec_ids = {s.recording_id for s in segments if s.recording_id}
    rec_map = {r.id: r for r in db.query(Recording).filter(Recording.id.in_(rec_ids)).all()} if rec_ids else {}

    det_map: Dict[str, Detection] = {}
    for d in db.query(Detection).filter(Detection.segment_id.in_(seg_ids)).all():
        if d.segment_id:
            det_map[d.segment_id] = d

    emb_map: Dict[str, TranscriptEmbedding] = {}
    if provider is not None:
        for e in (
            db.query(TranscriptEmbedding)
            .filter(
                TranscriptEmbedding.segment_id.in_(seg_ids),
                TranscriptEmbedding.model_name == provider.model_name,
                TranscriptEmbedding.status == "COMPLETED",
            )
            .all()
        ):
            emb_map[e.segment_id] = e

    scored: List[Dict[str, Any]] = []
    for seg in segments:
        det = det_map.get(seg.id)
        if detection_category and (not det or det.category_code != detection_category):
            continue

        kw_score = _keyword_score(clean_query, seg.text)
        emb_row = emb_map.get(seg.id)
        sem_score = _cosine_similarity(query_vec, emb_row.embedding_vector) if (query_vec and emb_row and emb_row.embedding_vector) else 0.0

        if search_mode == "semantic":
            if not emb_row or sem_score < similarity_threshold:
                continue
            final_score = sem_score
        elif search_mode == "keyword":
            if kw_score <= 0.0:
                continue
            final_score = kw_score
        else:
            if sem_score < similarity_threshold and kw_score <= 0.0:
                continue
            final_score = (0.65 * sem_score) + (0.35 * kw_score)

        rec = rec_map.get(seg.recording_id) if seg.recording_id else None
        scored.append({
            "result_id": f"{seg.id}",
            "recording_id": seg.recording_id,
            "recording_reference": rec.reference_code if rec else None,
            "recording_title": rec.title if rec else None,
            "live_session_id": seg.live_session_id,
            "segment_id": seg.id,
            "excerpt": seg.text,
            "language_code": seg.language_code,
            "language_label": seg.language_label,
            "speaker_label": seg.speaker_label,
            "start_time_sec": seg.start_time_sec,
            "end_time_sec": seg.end_time_sec,
            "similarity_score": round(sem_score, 4),
            "keyword_score": round(kw_score, 4),
            "combined_score": round(final_score, 4),
            "detection_id": det.id if det else None,
            "detection_category": det.category_code if det else None,
            "detection_category_name": det.category_name if det else None,
            "search_model_version": (
                f"{provider.model_name}@{provider.model_version}" if provider else "keyword-only@1.0"
            ),
            "created_at": seg.created_at,
        })

    scored.sort(key=lambda item: item["combined_score"], reverse=True)
    total = len(scored)
    page = scored[offset : offset + limit]
    return {
        "mode": search_mode,
        "model_name": provider.model_name if provider else "keyword-only",
        "model_version": provider.model_version if provider else "1.0",
        "total": total,
        "indexed_count": len(emb_map),
        "results": page,
    }
