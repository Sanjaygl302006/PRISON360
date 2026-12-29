"""End-to-end analysis pipeline: segments -> language ID -> context classification -> alerts -> incidents."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import List, Optional

from sqlalchemy.orm import Session

from app.models.entities import Alert, Detection, Incident, LiveSession, Recording, TranscriptSegment
from app.services.contextual_classifier import ClassificationOutput, get_contextual_classifier
from app.services.language_id import identify_segment_language


def _short_code(prefix: str) -> str:
    return f"{prefix}-{datetime.now(timezone.utc).strftime('%Y%m%d')}-{uuid.uuid4().hex[:5].upper()}"


def analyze_and_persist_segment(
    db: Session,
    text: str,
    start_time_sec: float,
    end_time_sec: float,
    speaker_label: str = "Speaker Unknown",
    asr_confidence: Optional[float] = None,
    recording: Optional[Recording] = None,
    live_session: Optional[LiveSession] = None,
    segment_index: int = 0,
    neighbor_context: str = "",
    is_demo_data: bool = False,
) -> tuple[TranscriptSegment, Detection, Optional[Alert], Optional[Incident]]:
    """Persist a transcript segment, run language ID + contextual AI, and auto-create alert/incident when warranted."""
    lang = identify_segment_language(text)
    classifier = get_contextual_classifier()
    result: ClassificationOutput = classifier.classify_segment(
        text=text,
        language_code=lang.code,
        db=db,
        neighbor_context=neighbor_context,
    )

    segment = TranscriptSegment(
        recording_id=recording.id if recording else None,
        live_session_id=live_session.id if live_session else None,
        segment_index=segment_index,
        start_time_sec=round(float(start_time_sec), 2),
        end_time_sec=round(float(end_time_sec), 2),
        speaker_label=speaker_label,
        language_code=lang.code,
        language_label=lang.label,
        text=text.strip(),
        asr_confidence=asr_confidence,
        is_flagged=result.should_alert or result.context_classification == "REPORTED_SPEECH",
    )
    db.add(segment)
    db.flush()

    detection = Detection(
        recording_id=recording.id if recording else None,
        live_session_id=live_session.id if live_session else None,
        segment_id=segment.id,
        category_code=result.category_code,
        category_name=result.category_name,
        priority=result.priority,
        context_classification=result.context_classification,
        transcript_excerpt=text.strip()[:500],
        start_time_sec=segment.start_time_sec,
        end_time_sec=segment.end_time_sec,
        language_code=lang.code,
        confidence=result.confidence,
        explanation=result.explanation,
        matched_signals=result.matched_signals,
        model_name=result.model_name,
        config_version=result.config_version,
        review_status="PENDING_REVIEW" if result.should_alert else "AUTO_ROUTINE",
        is_demo_data=is_demo_data,
    )
    db.add(detection)
    db.flush()

    alert: Optional[Alert] = None
    incident: Optional[Incident] = None
    now_iso = datetime.now(timezone.utc).isoformat()

    if result.should_alert:
        source_label = recording.reference_code if recording else (live_session.session_code if live_session else "STREAM")
        alert = Alert(
            alert_code=_short_code("ALT"),
            detection_id=detection.id,
            recording_id=recording.id if recording else None,
            live_session_id=live_session.id if live_session else None,
            category_code=result.category_code,
            category_name=result.category_name,
            priority=result.priority,
            status="NEW",
            summary=f"{result.category_name} indicator in {source_label}",
            excerpt=text.strip()[:300],
            timestamp_sec=segment.start_time_sec,
            history=[
                {
                    "timestamp": now_iso,
                    "actor": "PRISON360 Detection Engine",
                    "action": "ALERT_CREATED",
                    "note": f"Preliminary {result.priority} alert generated ({result.model_name} v{result.config_version}). Requires human verification.",
                }
            ],
            is_demo_data=is_demo_data,
        )
        db.add(alert)
        db.flush()

    if result.should_create_incident and alert is not None:
        source_label = recording.reference_code if recording else (live_session.session_code if live_session else "STREAM")
        incident = Incident(
            reference_code=_short_code("INC"),
            alert_id=alert.id,
            detection_id=detection.id,
            recording_id=recording.id if recording else None,
            live_session_id=live_session.id if live_session else None,
            category_code=result.category_code,
            category_name=result.category_name,
            priority=result.priority,
            status="PENDING_REVIEW",
            title=f"Pending Review: {result.category_name} ({source_label})",
            transcript_excerpt=text.strip()[:500],
            start_time_sec=segment.start_time_sec,
            end_time_sec=segment.end_time_sec,
            detection_metadata={
                "model_name": result.model_name,
                "config_version": result.config_version,
                "confidence": result.confidence,
                "context_classification": result.context_classification,
                "language_code": lang.code,
                "matched_signals": result.matched_signals,
                "disclaimer": "Auto-generated preliminary review record. Not a confirmed criminal case.",
            },
            review_history=[
                {
                    "timestamp": now_iso,
                    "actor": "PRISON360 Detection Engine",
                    "action": "INCIDENT_REGISTERED",
                    "note": "Automatically registered for officer review based on configured alert criteria.",
                }
            ],
            is_auto_generated=True,
            is_demo_data=is_demo_data,
        )
        db.add(incident)
        db.flush()

    if recording:
        langs: List[str] = list(recording.detected_languages or [])
        if lang.code != "und" and lang.code not in langs:
            langs.append(lang.code)
            recording.detected_languages = langs

    return segment, detection, alert, incident

