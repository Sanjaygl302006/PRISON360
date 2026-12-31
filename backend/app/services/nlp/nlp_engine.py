"""Unified Phase 29 Advanced NLP Engine & Evaluation Utilities."""

from __future__ import annotations

import time
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from app.core.config import get_settings
from app.services.contextual_classifier import HYPOTHETICAL_MARKERS, REPORTED_SPEECH_MARKERS
from app.services.language_id import identify_segment_language
from app.services.nlp.emotion_classifier import classify_emotions
from app.services.nlp.intent_classifier import classify_intent
from app.services.nlp.negation_detector import detect_negation_and_clause_type
from app.services.nlp.normal_language_detector import detect_normal_language
from app.services.nlp.sentiment_analyzer import analyze_sentiment

NLP_MODEL_VERSION = "29.1.0"


@dataclass
class NlpAnalysisResult:
    segment_id: Optional[str]
    original_text: str
    language: str
    language_type: str  # MONOLINGUAL | CODE_MIXED | UNCERTAIN
    sentiment: str  # POSITIVE | NEGATIVE | NEUTRAL | MIXED | UNCERTAIN
    sentiment_confidence: float
    emotions: List[Dict[str, Any]]
    intent: str
    negation_detected: bool
    reported_speech: bool
    hypothetical_expression: bool
    normal_language: bool
    context_category: str
    explanation: str
    model_name: str
    model_version: str
    analysis_timestamp: str
    uncertainty_reason: str = ""
    processing_ms: float = 0.0
    security_interpretation: str = "NO_AUTOMATIC_ALERT"

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def get_nlp_model_status() -> Dict[str, Any]:
    settings = get_settings()
    return {
        "model_name": settings.nlp_model_backend,
        "model_version": NLP_MODEL_VERSION,
        "device": settings.nlp_device,
        "confidence_floor": settings.nlp_confidence_floor,
        "supported_languages": ["en", "kn", "hi", "ta", "te", "ml", "kn-en", "hi-en", "ta-en", "te-en", "ml-en"],
        "offline_ready": True,
        "security_policy": "Sentiment and emotion never independently generate security alerts or risk scores.",
    }


def analyze_text(
    text: str,
    *,
    segment_id: Optional[str] = None,
    language_hint: Optional[str] = None,
) -> NlpAnalysisResult:
    t0 = time.perf_counter()
    settings = get_settings()
    original_text = text or ""
    lowered = original_text.strip().lower()

    lid = identify_segment_language(original_text)
    lang_code = language_hint or lid.code
    if lang_code == "und":
        lang_type = "UNCERTAIN"
    elif lid.is_code_mixed or "-" in lang_code:
        lang_type = "CODE_MIXED"
    else:
        lang_type = "MONOLINGUAL"

    neg = detect_negation_and_clause_type(original_text)
    extra_reported = ("said he ", "said she ", "said they ", "brother said", "sister said", "mother said", "father said", "friend said", "told me that")
    reported = any(m in lowered for m in REPORTED_SPEECH_MARKERS) or any(m in lowered for m in extra_reported)
    hypothetical = neg.is_conditional or any(m in lowered for m in HYPOTHETICAL_MARKERS)

    sent = analyze_sentiment(
        original_text,
        negation_detected=neg.negation_detected,
        negation_tokens=neg.negation_tokens,
    )
    emotions = classify_emotions(
        original_text,
        negation_detected=neg.negation_detected,
        negation_tokens=neg.negation_tokens,
    )
    intent = classify_intent(
        original_text,
        is_question=neg.is_question,
        is_conditional=neg.is_conditional,
        reported_speech=reported,
        hypothetical_expression=hypothetical,
    )
    norm = detect_normal_language(
        original_text,
        is_complaint=(intent == "COMPLAINT"),
        is_family=(intent == "FAMILY_DISCUSSION"),
    )

    uncertainty_reason = sent.uncertainty_reason
    final_sentiment = sent.sentiment
    if sent.confidence < settings.nlp_confidence_floor and final_sentiment != "UNCERTAIN":
        final_sentiment = "UNCERTAIN"
        uncertainty_reason = uncertainty_reason or "BELOW_CONFIDENCE_FLOOR"

    explanation_parts = [sent.explanation]
    if reported:
        explanation_parts.append("Reported speech detected; quoted emotion is not attributed as speaker intent.")
    if hypothetical:
        explanation_parts.append("Hypothetical or conditional framing detected.")
    if neg.negation_detected:
        explanation_parts.append(f"Negation markers applied: {', '.join(neg.negation_tokens)}.")
    explanation_parts.append("Human review remains final; sentiment never triggers automatic alerts.")

    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    return NlpAnalysisResult(
        segment_id=segment_id,
        original_text=original_text,
        language=lang_code,
        language_type=lang_type,
        sentiment=final_sentiment,
        sentiment_confidence=sent.confidence,
        emotions=emotions,
        intent=intent,
        negation_detected=neg.negation_detected,
        reported_speech=reported,
        hypothetical_expression=hypothetical,
        normal_language=norm.normal_language,
        context_category=norm.context_category,
        explanation=" ".join(p for p in explanation_parts if p),
        model_name=settings.nlp_model_backend,
        model_version=NLP_MODEL_VERSION,
        analysis_timestamp=datetime.now(timezone.utc).isoformat(),
        uncertainty_reason=uncertainty_reason,
        processing_ms=elapsed_ms,
        security_interpretation="NO_AUTOMATIC_ALERT",
    )
