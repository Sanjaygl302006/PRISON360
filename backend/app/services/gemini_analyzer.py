"""Optional Google Gemini second-stage contextual analyzer (backend-only, strict JSON, local fallback)."""

from __future__ import annotations

import hashlib
import json
import time
from collections import OrderedDict
from datetime import datetime, timezone
from typing import Dict, List, Literal, Optional

import httpx
import structlog
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.services.ai_provider_vault import _decrypt_key, _load_raw_vault

logger = structlog.get_logger(__name__)

VALID_CONTEXT_CLASSES = Literal[
    "DIRECT_INDICATOR",
    "REPORTED_SPEECH",
    "HYPOTHETICAL",
    "ROUTINE_CONTEXT",
    "NEGATED_STATEMENT",
    "UNCERTAIN_CONTEXT",
    "NEEDS_HUMAN_REVIEW",
]


class GeminiContextOut(BaseModel):
    category: str = Field(default="GENERAL_REVIEW", min_length=2, max_length=64)
    matched_terms: List[str] = Field(default_factory=list, max_length=20)
    context_class: VALID_CONTEXT_CLASSES = "UNCERTAIN_CONTEXT"
    explanation: str = Field(default="Optional AI observation; human review required.", min_length=3, max_length=500)
    requires_human_review: bool = True
    source_segment_ids: List[str] = Field(default_factory=list, max_length=20)
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)


_CACHE: "OrderedDict[str, GeminiContextOut]" = OrderedDict()
_CACHE_MAX = 256
_USAGE_DAY: str = ""
_USAGE_COUNT: int = 0
_ERROR_COUNT: int = 0
_LAST_ERROR: Optional[str] = None


def _resolve_api_key(db: Optional[Session]) -> Optional[str]:
    settings = get_settings()
    if settings.gemini_api_key and settings.gemini_api_key.strip():
        return settings.gemini_api_key.strip()
    if db is not None:
        raw = _load_raw_vault(db).get("gemini")
        if raw and raw.get("enabled") and raw.get("encrypted_api_key"):
            try:
                return _decrypt_key(str(raw["encrypted_api_key"])).strip()
            except Exception:
                return None
    return None


def get_gemini_status(db: Optional[Session] = None) -> Dict[str, object]:
    settings = get_settings()
    has_key = bool(_resolve_api_key(db))
    return {
        "enabled": bool(settings.gemini_enabled),
        "configured": has_key,
        "model": settings.gemini_model,
        "timeout_seconds": settings.gemini_timeout_seconds,
        "max_retries": settings.gemini_max_retries,
        "daily_limit": settings.gemini_daily_limit,
        "daily_used": _USAGE_COUNT,
        "error_count": _ERROR_COUNT,
        "last_error": _LAST_ERROR,
        "cache_entries": len(_CACHE),
    }


def analyze_context_with_gemini(
    text: str,
    segment_id: Optional[str] = None,
    db: Optional[Session] = None,
) -> Optional[GeminiContextOut]:
    """Run optional Gemini JSON contextual analysis. Returns None when disabled, over quota, or on any error."""
    global _USAGE_DAY, _USAGE_COUNT, _ERROR_COUNT, _LAST_ERROR

    settings = get_settings()
    if not settings.gemini_enabled:
        return None
    api_key = _resolve_api_key(db)
    if not api_key:
        return None

    clean_text = (text or "").strip()
    if not clean_text:
        return None
    truncated = clean_text[: settings.gemini_max_input_chars]

    cache_key = hashlib.sha256(f"{settings.gemini_model}:{truncated}".encode("utf-8")).hexdigest()
    if cache_key in _CACHE:
        _CACHE.move_to_end(cache_key)
        return _CACHE[cache_key]

    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    if _USAGE_DAY != today:
        _USAGE_DAY = today
        _USAGE_COUNT = 0

    if _USAGE_COUNT >= settings.gemini_daily_limit:
        _LAST_ERROR = "Daily Gemini request limit reached; using local fallback."
        logger.warning("gemini_daily_limit_reached", limit=settings.gemini_daily_limit)
        return None

    prompt = (
        "You are an objective safety-review assistant for authorized synthetic/approved prison-call text.\n"
        "Classify the context of the text below and return ONLY valid JSON matching this schema:\n"
        '{"category":"GENERAL_REVIEW","matched_terms":[],"context_class":"UNCERTAIN_CONTEXT",'
        '"explanation":"Short evidence-based explanation","requires_human_review":true,'
        '"source_segment_ids":[],"confidence":0.0}\n'
        "Allowed context_class: DIRECT_INDICATOR, REPORTED_SPEECH, HYPOTHETICAL, ROUTINE_CONTEXT, "
        "NEGATED_STATEMENT, UNCERTAIN_CONTEXT, NEEDS_HUMAN_REVIEW.\n"
        "Do NOT invent words, timestamps, or identities. Always set requires_human_review=true.\n"
        f"Segment ID: {segment_id or 'none'}\n"
        f"Text: {truncated}"
    )

    url = f"https://generativelanguage.googleapis.com/v1beta/models/{settings.gemini_model}:generateContent"
    body = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.1, "responseMimeType": "application/json"},
    }

    last_err: Optional[str] = None
    for attempt in range(settings.gemini_max_retries + 1):
        try:
            _USAGE_COUNT += 1
            with httpx.Client(timeout=float(settings.gemini_timeout_seconds)) as client:
                resp = client.post(url, params={"key": api_key}, json=body)
            if resp.status_code == 429:
                last_err = "Gemini API quota exceeded (HTTP 429)."
                break
            resp.raise_for_status()
            data = resp.json()
            raw_text = data["candidates"][0]["content"]["parts"][0]["text"]
            parsed_json = json.loads(raw_text)
            validated = GeminiContextOut.model_validate(parsed_json)
            if segment_id and segment_id not in validated.source_segment_ids:
                validated.source_segment_ids.append(segment_id)
            validated.requires_human_review = True
            _CACHE[cache_key] = validated
            if len(_CACHE) > _CACHE_MAX:
                _CACHE.popitem(last=False)
            return validated
        except (httpx.TimeoutException, httpx.HTTPError, KeyError, IndexError, json.JSONDecodeError, ValidationError) as exc:
            last_err = type(exc).__name__
            if attempt < settings.gemini_max_retries:
                time.sleep(0.2 * (attempt + 1))

    _ERROR_COUNT += 1
    _LAST_ERROR = last_err
    logger.warning("gemini_fallback_to_local", error_type=last_err)
    return None
