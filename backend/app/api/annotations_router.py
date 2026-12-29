"""Secure REST API for the PRISON360 Human Annotation Workspace.

Security guarantees:
- All endpoints require authentication + explicit RBAC permission checks.
- Blind Pass 2 enforced SERVER-SIDE: annotators never receive another annotator's
  labels, context_type, confidence, or evidence_span until BOTH passes are SUBMITTED
  (or the caller holds adjudication/admin permissions).
- Privileged legal communications are strictly blocked (never served or imported).
- PII patterns (emails, 10-digit phones, 12-digit IDs) are blocked in anonymous IDs.
- Raw dataset files are NEVER exposed via public URLs.
- Every annotation save, submit, import, and adjudication event is audited.
"""

from __future__ import annotations

import collections
import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session

from app.core.config import PROJECT_ROOT
from app.core.database import get_db
from app.core.security import get_current_user, require_permissions
from app.models.annotations import AnnotationEntry, AnnotationSample
from app.models.entities import User
from app.services.audit import record_audit_event

annotations_router = APIRouter(prefix="/annotations", tags=["Annotation Workspace"])

PRIMARY_LABELS = [
    {"code": "ROUTINE_CONVERSATION", "label": "Routine conversation", "priority": "INFO"},
    {"code": "POTENTIAL_THREAT", "label": "Potential threat", "priority": "CRITICAL"},
    {"code": "ESCAPE_DISCUSSION", "label": "Escape-related discussion", "priority": "CRITICAL"},
    {"code": "EXTORTION_BLACKMAIL", "label": "Extortion/blackmail", "priority": "HIGH"},
    {"code": "BRIBERY_CORRUPTION", "label": "Bribery/corruption", "priority": "HIGH"},
    {"code": "COORDINATED_ACTIVITY", "label": "Coordinated activity", "priority": "HIGH"},
    {"code": "CONTRABAND_DISCUSSION", "label": "Contraband-related discussion", "priority": "HIGH"},
    {"code": "HYPOTHETICAL_DISCUSSION", "label": "Hypothetical discussion", "priority": "LOW"},
    {"code": "FICTION_NEWS_MEDIA_QUOTATION", "label": "Fiction/news/media quotation", "priority": "LOW"},
    {"code": "UNCERTAIN_INSUFFICIENT_CONTEXT", "label": "Uncertain/insufficient context", "priority": "MEDIUM"},
]
VALID_LABEL_CODES = {x["code"] for x in PRIMARY_LABELS}

CONTEXT_TYPES = [
    "DIRECT",
    "REPORTED",
    "HYPOTHETICAL",
    "FICTIONAL",
    "NEWS_MEDIA_QUOTE",
    "JOKE_SARCASTIC",
    "AMBIGUOUS",
    "ORDINARY",
]
VALID_CONTEXT_TYPES = set(CONTEXT_TYPES)
VALID_LANGUAGES = {"kn", "hi", "en", "kn-en", "hi-en", "unknown"}
VALID_SOURCE_TYPES = {
    "PUBLIC_DATASET",
    "MANUALLY_ANNOTATED_AUTHORISED",
    "SYNTHETIC_DEVELOPMENT_ONLY",
    "REAL_WORLD_AUTHORISED_EVAL",
}
ALLOWED_CONSENTS = {"AUTHORISED_CONSENTED", "PUBLIC_LICENSE_VERIFIED", "NOT_APPLICABLE_SYNTHETIC"}

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
PHONE_RE = re.compile(r"(?<!\d)(?:\+91[\s-]?)?[6-9]\d{9}(?!\d)")
AADHAAR_RE = re.compile(r"(?<!\d)\d{4}[\s-]?\d{4}[\s-]?\d{4}(?!\d)")


def _anon_id_for_user(user: User) -> str:
    digest = hashlib.sha256(user.id.encode("utf-8")).hexdigest()[:8]
    return f"annotator_{digest}"


def _has_perm(user: User, perm: str) -> bool:
    perms = user.role.permissions or []
    return "*" in perms or perm in perms


def _reject_pii(val: str, name: str) -> str:
    if EMAIL_RE.search(val) or PHONE_RE.search(val) or AADHAAR_RE.search(val):
        raise ValueError(f"{name} must be anonymous — no emails, phone numbers, or 12-digit IDs allowed.")
    return val


def _cohens_kappa(a: List[str], b: List[str]) -> Optional[float]:
    if not a or len(a) != len(b):
        return None
    n = len(a)
    po = sum(1 for x, y in zip(a, b) if x == y) / n
    ca, cb = collections.Counter(a), collections.Counter(b)
    pe = sum((ca[k] / n) * (cb[k] / n) for k in set(ca) | set(cb))
    if pe >= 1.0:
        return 1.0 if po == 1.0 else 0.0
    return round((po - pe) / (1.0 - pe), 4)


class SampleCreateRequest(BaseModel):
    sample_id: str = Field(min_length=2, max_length=80)
    conversation_id: str = Field(min_length=2, max_length=80)
    segment_id: str = Field(min_length=1, max_length=80)
    language: str
    original_text: str = Field(min_length=1, max_length=5000)
    translated_text: Optional[str] = Field(default=None, max_length=5000)
    context_before: str = Field(default="", max_length=2000)
    context_after: str = Field(default="", max_length=2000)
    source_type: str = "MANUALLY_ANNOTATED_AUTHORISED"
    consent_status: str = "AUTHORISED_CONSENTED"
    license: Optional[str] = None
    provenance_ref: Optional[str] = None
    dataset_version: str = "2.0.0"
    is_legal_privileged: bool = False

    @field_validator("sample_id", "conversation_id", "segment_id")
    @classmethod
    def check_anon(cls, v: str, info):
        return _reject_pii(v.strip(), info.field_name)


class AnnotationSaveRequest(BaseModel):
    primary_label: str
    secondary_labels: List[str] = Field(default_factory=list)
    context_type: str
    confidence: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    evidence_span: Optional[str] = Field(default=None, max_length=1000)
    pass_number: int = Field(default=1, ge=1, le=2)
    submit: bool = False


class AdjudicateRequest(BaseModel):
    final_primary_label: str
    final_context_type: str
    adjudication_note: str = Field(min_length=3, max_length=1000)


def _serialize_sample(sample: AnnotationSample, current_user: User) -> Dict[str, Any]:
    can_adjudicate = _has_perm(current_user, "annotations:adjudicate")
    my_entry = next((e for e in sample.entries if e.annotator_user_id == current_user.id), None)
    submitted_entries = [e for e in sample.entries if e.status == "SUBMITTED"]

    # BLIND REVIEW RULE (server-side enforcement):
    # Annotators NEVER see peer labels until:
    #   (a) caller has annotations:adjudicate (or *), OR
    #   (b) caller has SUBMITTED their own pass AND at least 2 submitted entries exist.
    reveal_peer_labels = can_adjudicate or (
        my_entry is not None and my_entry.status == "SUBMITTED" and len(submitted_entries) >= 2
    )

    my_payload = None
    if my_entry is not None:
        my_payload = {
            "id": my_entry.id,
            "annotator_anon_id": my_entry.annotator_anon_id,
            "pass_number": my_entry.pass_number,
            "primary_label": my_entry.primary_label,
            "secondary_labels": my_entry.secondary_labels or [],
            "context_type": my_entry.context_type,
            "confidence": my_entry.confidence,
            "evidence_span": my_entry.evidence_span,
            "status": my_entry.status,
            "updated_at": my_entry.updated_at.isoformat() if my_entry.updated_at else None,
            "submitted_at": my_entry.submitted_at.isoformat() if my_entry.submitted_at else None,
        }

    peer_entries = []
    if reveal_peer_labels:
        for e in submitted_entries:
            peer_entries.append({
                "id": e.id,
                "annotator_anon_id": e.annotator_anon_id,
                "pass_number": e.pass_number,
                "primary_label": e.primary_label,
                "secondary_labels": e.secondary_labels or [],
                "context_type": e.context_type,
                "confidence": e.confidence,
                "evidence_span": e.evidence_span,
                "status": e.status,
                "submitted_at": e.submitted_at.isoformat() if e.submitted_at else None,
            })

    return {
        "id": sample.id,
        "sample_id": sample.sample_id,
        "conversation_id": sample.conversation_id,
        "segment_id": sample.segment_id,
        "language": sample.language,
        "original_text": sample.original_text,
        "translated_text": sample.translated_text,
        "context_before": sample.context_before,
        "context_after": sample.context_after,
        "source_type": sample.source_type,
        "consent_status": sample.consent_status,
        "license": sample.license,
        "provenance_ref": sample.provenance_ref,
        "dataset_version": sample.dataset_version,
        "is_synthetic": sample.source_type == "SYNTHETIC_DEVELOPMENT_ONLY",
        "adjudication_status": sample.adjudication_status if reveal_peer_labels else ("SUBMITTED" if my_entry and my_entry.status == "SUBMITTED" else "BLIND_REVIEW"),
        "final_primary_label": sample.final_primary_label if reveal_peer_labels else None,
        "final_context_type": sample.final_context_type if reveal_peer_labels else None,
        "adjudicator_anon_id": sample.adjudicator_anon_id if reveal_peer_labels else None,
        "adjudication_note": sample.adjudication_note if reveal_peer_labels else "",
        "adjudicated_at": sample.adjudicated_at.isoformat() if (sample.adjudicated_at and reveal_peer_labels) else None,
        "submitted_pass_count": len(submitted_entries),
        "peer_labels_revealed": reveal_peer_labels,
        "my_annotation": my_payload,
        "peer_annotations": peer_entries,
        "created_at": sample.created_at.isoformat() if sample.created_at else None,
    }


@annotations_router.get("/taxonomy")
def get_taxonomy(current_user: User = Depends(require_permissions("annotations:view"))):
    return {
        "version": "2.0.0",
        "primary_labels": PRIMARY_LABELS,
        "context_types": CONTEXT_TYPES,
        "languages": ["kn", "hi", "en", "kn-en", "hi-en", "unknown"],
        "source_types": sorted(VALID_SOURCE_TYPES),
        "consent_statuses": sorted(ALLOWED_CONSENTS),
    }


@annotations_router.get("/samples")
def list_samples(
    language: Optional[str] = Query(default=None),
    source_type: Optional[str] = Query(default=None),
    status: Optional[str] = Query(default=None),
    current_user: User = Depends(require_permissions("annotations:view")),
    db: Session = Depends(get_db),
):
    q = db.query(AnnotationSample).filter(AnnotationSample.is_legal_privileged == False)  # noqa: E712
    if language:
        q = q.filter(AnnotationSample.language == language)
    if source_type:
        q = q.filter(AnnotationSample.source_type == source_type)
    if status:
        q = q.filter(AnnotationSample.adjudication_status == status)
    samples = q.order_by(AnnotationSample.conversation_id.asc(), AnnotationSample.segment_id.asc()).all()
    return [_serialize_sample(s, current_user) for s in samples]


@annotations_router.post("/samples", status_code=201)
def create_sample(
    payload: SampleCreateRequest,
    request: Request,
    current_user: User = Depends(require_permissions("annotations:import")),
    db: Session = Depends(get_db),
):
    if payload.is_legal_privileged:
        raise HTTPException(
            status_code=403,
            detail="Privileged legal communications are prohibited from entering the annotation workspace.",
        )
    if payload.language not in VALID_LANGUAGES:
        raise HTTPException(status_code=422, detail=f"Unsupported language '{payload.language}'.")
    if payload.source_type not in VALID_SOURCE_TYPES:
        raise HTTPException(status_code=422, detail=f"Invalid source_type '{payload.source_type}'.")
    if payload.consent_status not in ALLOWED_CONSENTS:
        raise HTTPException(
            status_code=422,
            detail=f"Consent status '{payload.consent_status}' is not permitted for annotation import.",
        )
    if payload.source_type == "PUBLIC_DATASET" and (not payload.license or not payload.provenance_ref):
        raise HTTPException(status_code=422, detail="PUBLIC_DATASET requires both license and provenance_ref.")
    if payload.source_type == "SYNTHETIC_DEVELOPMENT_ONLY" and payload.consent_status != "NOT_APPLICABLE_SYNTHETIC":
        raise HTTPException(status_code=422, detail="SYNTHETIC_DEVELOPMENT_ONLY must use NOT_APPLICABLE_SYNTHETIC.")
    if db.query(AnnotationSample).filter(AnnotationSample.sample_id == payload.sample_id).first():
        raise HTTPException(status_code=409, detail=f"sample_id '{payload.sample_id}' already exists.")

    sample = AnnotationSample(
        sample_id=payload.sample_id,
        conversation_id=payload.conversation_id,
        segment_id=payload.segment_id,
        language=payload.language,
        original_text=payload.original_text.strip(),
        translated_text=payload.translated_text.strip() if payload.translated_text else None,
        context_before=payload.context_before.strip(),
        context_after=payload.context_after.strip(),
        source_type=payload.source_type,
        consent_status=payload.consent_status,
        license=payload.license,
        provenance_ref=payload.provenance_ref,
        dataset_version=payload.dataset_version,
        is_legal_privileged=False,
        created_by_id=current_user.id,
    )
    db.add(sample)
    db.flush()
    record_audit_event(
        db,
        action="ANNOTATION_SAMPLE_CREATED",
        resource_type="ANNOTATION_SAMPLE",
        resource_id=sample.id,
        actor=current_user,
        details={"sample_id": sample.sample_id, "source_type": sample.source_type, "language": sample.language},
        ip_address=request.client.host if request.client else None,
    )
    db.commit()
    db.refresh(sample)
    return _serialize_sample(sample, current_user)


@annotations_router.post("/import-synthetic-dev")
def import_synthetic_dev_fixtures(
    request: Request,
    current_user: User = Depends(require_permissions("annotations:import")),
    db: Session = Depends(get_db),
):
    """Explicit admin action to load the 30 clearly marked SYNTHETIC dev examples (never auto-seeded)."""
    path = PROJECT_ROOT / "ml" / "data" / "templates" / "synthetic_contextual_examples_dev_only.jsonl"
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Synthetic template fixture file not found.")

    added = 0
    skipped = 0
    for line in path.read_text(encoding="utf-8").splitlines():
        s = line.strip()
        if not s:
            continue
        row = json.loads(s)
        if db.query(AnnotationSample).filter(AnnotationSample.sample_id == row["sample_id"]).first():
            skipped += 1
            continue
        db.add(AnnotationSample(
            sample_id=row["sample_id"],
            conversation_id=row["conversation_id"],
            segment_id=row["segment_id"],
            language=row["language"],
            original_text=row["original_text"],
            translated_text=row.get("translated_text"),
            context_before=row.get("context_before", ""),
            context_after=row.get("context_after", ""),
            source_type="SYNTHETIC_DEVELOPMENT_ONLY",
            consent_status="NOT_APPLICABLE_SYNTHETIC",
            dataset_version=row.get("dataset_version", "2.0.0-syn"),
            is_legal_privileged=False,
            created_by_id=current_user.id,
        ))
        added += 1

    record_audit_event(
        db,
        action="ANNOTATION_SYNTHETIC_FIXTURES_LOADED",
        resource_type="ANNOTATION_DATASET",
        resource_id="SYNTHETIC_DEV",
        actor=current_user,
        details={"added": added, "skipped": skipped, "note": "Clearly marked SYNTHETIC_DEVELOPMENT_ONLY."},
        ip_address=request.client.host if request.client else None,
    )
    db.commit()
    return {"added": added, "skipped": skipped, "source_type": "SYNTHETIC_DEVELOPMENT_ONLY"}


@annotations_router.put("/samples/{sample_ref_id}/my-annotation")
def save_my_annotation(
    sample_ref_id: str,
    payload: AnnotationSaveRequest,
    request: Request,
    current_user: User = Depends(require_permissions("annotations:annotate")),
    db: Session = Depends(get_db),
):
    sample = db.query(AnnotationSample).filter(AnnotationSample.id == sample_ref_id).first()
    if not sample or sample.is_legal_privileged:
        raise HTTPException(status_code=404, detail="Annotation sample not found.")
    if payload.primary_label not in VALID_LABEL_CODES:
        raise HTTPException(status_code=422, detail=f"Invalid primary_label '{payload.primary_label}'.")
    if payload.context_type not in VALID_CONTEXT_TYPES:
        raise HTTPException(status_code=422, detail=f"Invalid context_type '{payload.context_type}'.")

    # Clean secondary labels
    sec_labels = [lb for lb in dict.fromkeys(payload.secondary_labels) if lb in VALID_LABEL_CODES and lb != payload.primary_label]

    # Validate evidence_span occurs inside original_text or translated_text
    span = (payload.evidence_span or "").strip() or None
    if span:
        low_span = span.lower()
        in_orig = low_span in sample.original_text.lower()
        in_trans = bool(sample.translated_text) and low_span in sample.translated_text.lower()
        if not in_orig and not in_trans:
            raise HTTPException(
                status_code=422,
                detail="Evidence span must be an exact substring of the original transcription or translated text.",
            )

    existing = (
        db.query(AnnotationEntry)
        .filter(
            AnnotationEntry.sample_ref_id == sample.id,
            AnnotationEntry.annotator_user_id == current_user.id,
        )
        .first()
    )

    # Enforce pass assignment & prevent editing locked submissions unless draft
    if existing is None:
        other_submitted_count = (
            db.query(AnnotationEntry)
            .filter(AnnotationEntry.sample_ref_id == sample.id, AnnotationEntry.status == "SUBMITTED")
            .count()
        )
        assigned_pass = 2 if (payload.pass_number == 2 or other_submitted_count >= 1) else 1
        entry = AnnotationEntry(
            sample_ref_id=sample.id,
            annotator_user_id=current_user.id,
            annotator_anon_id=_anon_id_for_user(current_user),
            pass_number=assigned_pass,
            primary_label=payload.primary_label,
            secondary_labels=sec_labels,
            context_type=payload.context_type,
            confidence=payload.confidence,
            evidence_span=span,
            status="SUBMITTED" if payload.submit else "DRAFT",
            submitted_at=datetime.now(timezone.utc) if payload.submit else None,
        )
        db.add(entry)
    else:
        entry = existing
        if entry.status == "SUBMITTED" and not payload.submit:
            raise HTTPException(status_code=409, detail="Submitted annotation cannot be reverted to draft.")
        entry.primary_label = payload.primary_label
        entry.secondary_labels = sec_labels
        entry.context_type = payload.context_type
        entry.confidence = payload.confidence
        entry.evidence_span = span
        entry.updated_at = datetime.now(timezone.utc)
        if payload.submit:
            entry.status = "SUBMITTED"
            entry.submitted_at = datetime.now(timezone.utc)

    db.flush()

    # Check agreement/disagreement across 2 independent SUBMITTED passes
    if payload.submit:
        submitted = (
            db.query(AnnotationEntry)
            .filter(AnnotationEntry.sample_ref_id == sample.id, AnnotationEntry.status == "SUBMITTED")
            .order_by(AnnotationEntry.submitted_at.asc())
            .all()
        )
        if len(submitted) >= 2 and sample.adjudication_status != "ADJUDICATED":
            a, b = submitted[0], submitted[1]
            if a.primary_label == b.primary_label and a.context_type == b.context_type:
                sample.adjudication_status = "AGREED"
                sample.final_primary_label = a.primary_label
                sample.final_context_type = a.context_type
            else:
                sample.adjudication_status = "DISAGREEMENT"
                record_audit_event(
                    db,
                    action="ANNOTATION_DISAGREEMENT_DETECTED",
                    resource_type="ANNOTATION_SAMPLE",
                    resource_id=sample.id,
                    actor=current_user,
                    details={"sample_id": sample.sample_id, "submitted_count": len(submitted)},
                    ip_address=request.client.host if request.client else None,
                )

    record_audit_event(
        db,
        action="ANNOTATION_SUBMITTED" if payload.submit else "ANNOTATION_DRAFT_SAVED",
        resource_type="ANNOTATION_ENTRY",
        resource_id=entry.id,
        actor=current_user,
        details={
            "sample_id": sample.sample_id,
            "pass_number": entry.pass_number,
            "primary_label": entry.primary_label,
            "context_type": entry.context_type,
            "status": entry.status,
        },
        ip_address=request.client.host if request.client else None,
    )
    db.commit()
    db.refresh(sample)
    return _serialize_sample(sample, current_user)


@annotations_router.post("/samples/{sample_ref_id}/adjudicate")
def adjudicate_sample(
    sample_ref_id: str,
    payload: AdjudicateRequest,
    request: Request,
    current_user: User = Depends(require_permissions("annotations:adjudicate")),
    db: Session = Depends(get_db),
):
    sample = db.query(AnnotationSample).filter(AnnotationSample.id == sample_ref_id).first()
    if not sample or sample.is_legal_privileged:
        raise HTTPException(status_code=404, detail="Annotation sample not found.")
    if payload.final_primary_label not in VALID_LABEL_CODES:
        raise HTTPException(status_code=422, detail=f"Invalid final_primary_label '{payload.final_primary_label}'.")
    if payload.final_context_type not in VALID_CONTEXT_TYPES:
        raise HTTPException(status_code=422, detail=f"Invalid final_context_type '{payload.final_context_type}'.")

    # Prohibit self-adjudication by original annotator
    authored = any(e.annotator_user_id == current_user.id for e in sample.entries)
    if authored and not _has_perm(current_user, "*"):
        raise HTTPException(
            status_code=403,
            detail="Self-adjudication is not allowed. An independent adjudicator must resolve disagreements.",
        )

    sample.adjudication_status = "ADJUDICATED"
    sample.final_primary_label = payload.final_primary_label
    sample.final_context_type = payload.final_context_type
    sample.adjudicated_by_id = current_user.id
    sample.adjudicator_anon_id = _anon_id_for_user(current_user)
    sample.adjudication_note = payload.adjudication_note.strip()
    sample.adjudicated_at = datetime.now(timezone.utc)

    record_audit_event(
        db,
        action="ANNOTATION_ADJUDICATED",
        resource_type="ANNOTATION_SAMPLE",
        resource_id=sample.id,
        actor=current_user,
        details={
            "sample_id": sample.sample_id,
            "final_primary_label": sample.final_primary_label,
            "final_context_type": sample.final_context_type,
        },
        ip_address=request.client.host if request.client else None,
    )
    db.commit()
    db.refresh(sample)
    return _serialize_sample(sample, current_user)


@annotations_router.get("/quality")
def annotation_quality_overview(
    current_user: User = Depends(require_permissions("annotations:view")),
    db: Session = Depends(get_db),
):
    samples = db.query(AnnotationSample).filter(AnnotationSample.is_legal_privileged == False).all()  # noqa: E712
    total = len(samples)
    synthetic_count = sum(1 for s in samples if s.source_type == "SYNTHETIC_DEVELOPMENT_ONLY")
    real_count = total - synthetic_count

    prim_a, prim_b, ctx_a, ctx_b = [], [], [], []
    disagreements = 0
    agreed = 0
    adjudicated = 0
    open_count = 0

    by_lang: collections.Counter = collections.Counter()
    by_label_real: collections.Counter = collections.Counter()
    by_consent: collections.Counter = collections.Counter()

    for s in samples:
        by_lang[s.language] += 1
        by_consent[s.consent_status] += 1
        if s.adjudication_status == "DISAGREEMENT":
            disagreements += 1
        elif s.adjudication_status == "AGREED":
            agreed += 1
        elif s.adjudication_status == "ADJUDICATED":
            adjudicated += 1
        else:
            open_count += 1

        if s.source_type != "SYNTHETIC_DEVELOPMENT_ONLY" and s.final_primary_label:
            by_label_real[s.final_primary_label] += 1

        submitted = sorted(
            [e for e in s.entries if e.status == "SUBMITTED"],
            key=lambda x: x.submitted_at or datetime.min.replace(tzinfo=timezone.utc),
        )
        if len(submitted) >= 2:
            prim_a.append(submitted[0].primary_label)
            prim_b.append(submitted[1].primary_label)
            ctx_a.append(submitted[0].context_type)
            ctx_b.append(submitted[1].context_type)

    paired = len(prim_a)
    prim_agree = round(sum(1 for x, y in zip(prim_a, prim_b) if x == y) / paired, 4) if paired else None
    ctx_agree = round(sum(1 for x, y in zip(ctx_a, ctx_b) if x == y) / paired, 4) if paired else None

    return {
        "total_samples": total,
        "real_samples": real_count,
        "synthetic_samples": synthetic_count,
        "status_counts": {
            "open": open_count,
            "agreed": agreed,
            "disagreement": disagreements,
            "adjudicated": adjudicated,
        },
        "paired_independent_count": paired,
        "primary_percent_agreement": prim_agree,
        "primary_cohens_kappa": _cohens_kappa(prim_a, prim_b),
        "context_type_percent_agreement": ctx_agree,
        "context_type_cohens_kappa": _cohens_kappa(ctx_a, ctx_b),
        "by_language": dict(by_lang),
        "by_consent_status": dict(by_consent),
        "real_final_labels": dict(by_label_real),
        "training_ready": False if real_count < 500 else None,
        "honest_note": (
            "Metrics reflect live database annotation records only. "
            "Synthetic examples are strictly separated from real-data readiness."
        ),
    }

