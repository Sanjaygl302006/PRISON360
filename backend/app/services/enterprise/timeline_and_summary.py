"""Feature 4 (Explainable Intelligence Timeline) & Feature 11 (Multilingual Case Summarization)."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List

from sqlalchemy.orm import Session

from app.models.entities import (
    Alert,
    EvidenceApprovalRequest,
    EvidenceCustodyEvent,
    EvidenceItem,
    GeneratedCaseSummary,
    Incident,
    Recording,
    TranscriptCorrection,
    TranscriptNlpAnalysis,
    TranscriptSegment,
    User,
)


def build_recording_timeline(db: Session, rec: Recording) -> List[Dict[str, Any]]:
    events: List[Dict[str, Any]] = [
        {
            "timestamp": rec.created_at.isoformat(),
            "category": "RECORDING",
            "actor_type": "SYSTEM",
            "actor": "Ingestion Pipeline",
            "title": f"Recording {rec.reference_code} created",
            "details": f"Status: {rec.processing_status}, Duration: {rec.duration_seconds}s",
            "resource_id": rec.id,
        }
    ]

    for seg in db.query(TranscriptSegment).filter(TranscriptSegment.recording_id == rec.id).limit(20).all():
        events.append(
            {
                "timestamp": seg.created_at.isoformat(),
                "category": "TRANSCRIPT",
                "actor_type": "AI_ASR",
                "actor": "ASR Engine",
                "title": f"Segment transcribed ({seg.language_code})",
                "details": seg.text[:120],
                "resource_id": seg.id,
            }
        )

    for nlp in db.query(TranscriptNlpAnalysis).filter(TranscriptNlpAnalysis.recording_id == rec.id).limit(20).all():
        events.append(
            {
                "timestamp": nlp.created_at.isoformat(),
                "category": "NLP_ANALYSIS",
                "actor_type": "AI_NLP",
                "actor": f"{nlp.model_name} v{nlp.model_version}",
                "title": f"NLP: {nlp.sentiment} / {nlp.intent}",
                "details": nlp.explanation[:120],
                "resource_id": nlp.id,
            }
        )

    for corr in (
        db.query(TranscriptCorrection)
        .join(TranscriptSegment, TranscriptCorrection.segment_id == TranscriptSegment.id)
        .filter(TranscriptSegment.recording_id == rec.id)
        .all()
    ):
        events.append(
            {
                "timestamp": corr.created_at.isoformat(),
                "category": "HUMAN_CORRECTION",
                "actor_type": "HUMAN",
                "actor": corr.editor_name or "Reviewing Officer",
                "title": "Transcript segment corrected",
                "details": f"Reason: {corr.reason}",
                "resource_id": corr.id,
            }
        )

    for al in db.query(Alert).filter(Alert.recording_id == rec.id).all():
        events.append(
            {
                "timestamp": al.created_at.isoformat(),
                "category": "ALERT",
                "actor_type": "AI_RULES",
                "actor": "Contextual Rules Engine",
                "title": f"Alert {al.alert_code} ({al.priority})",
                "details": al.title,
                "resource_id": al.id,
            }
        )

    for inc in db.query(Incident).filter(Incident.recording_id == rec.id).all():
        events.append(
            {
                "timestamp": inc.created_at.isoformat(),
                "category": "INCIDENT",
                "actor_type": "HUMAN",
                "actor": "Case Officer",
                "title": f"Incident {inc.reference_code} ({inc.status})",
                "details": inc.title,
                "resource_id": inc.id,
            }
        )

    for ev in db.query(EvidenceItem).filter(EvidenceItem.recording_id == rec.id).all():
        for ce in db.query(EvidenceCustodyEvent).filter(EvidenceCustodyEvent.evidence_id == ev.id).all():
            events.append(
                {
                    "timestamp": ce.created_at.isoformat(),
                    "category": "EVIDENCE_CUSTODY",
                    "actor_type": "HUMAN",
                    "actor": ce.actor_name,
                    "title": f"Evidence {ev.evidence_code}: {ce.action}",
                    "details": ce.purpose,
                    "resource_id": ce.id,
                }
            )
        for apr in db.query(EvidenceApprovalRequest).filter(EvidenceApprovalRequest.evidence_id == ev.id).all():
            events.append(
                {
                    "timestamp": apr.created_at.isoformat(),
                    "category": "APPROVAL",
                    "actor_type": "HUMAN",
                    "actor": apr.requester_name,
                    "title": f"Dual-Auth {apr.request_code} ({apr.status})",
                    "details": apr.reason,
                    "resource_id": apr.id,
                }
            )

    events.sort(key=lambda e: e["timestamp"])
    return events


def generate_grounded_case_summary(
    db: Session,
    *,
    rec: Recording,
    actor: User,
    language: str = "en",
) -> GeneratedCaseSummary:
    segments = (
        db.query(TranscriptSegment)
        .filter(TranscriptSegment.recording_id == rec.id)
        .order_by(TranscriptSegment.start_time_sec.asc())
        .all()
    )
    prev_max = (
        db.query(GeneratedCaseSummary)
        .filter(GeneratedCaseSummary.recording_id == rec.id)
        .count()
    )

    citations: List[Dict[str, Any]] = []
    uncertainties: List[str] = []
    topics: List[str] = []
    lines: List[str] = [
        f"Draft Summary (Source-Grounded) for {rec.reference_code} [Status: {rec.processing_status}]:",
    ]

    if not segments:
        uncertainties.append("No transcript segments available yet; summary cannot be completed.")
        lines.append("- No transcript segments present.")
    else:
        for seg in segments[:12]:
            citations.append(
                {
                    "segment_id": seg.id,
                    "timestamp_sec": seg.start_time_sec,
                    "speaker": seg.speaker_label,
                    "language": seg.language_code,
                    "excerpt": seg.text,
                }
            )
            lines.append(f"- [{seg.start_time_sec:.1f}s | {seg.speaker_label} | {seg.language_code}] \"{seg.text}\"")
            if seg.asr_confidence is not None and seg.asr_confidence < 0.6:
                uncertainties.append(f"Low ASR confidence ({seg.asr_confidence:.2f}) at {seg.start_time_sec:.1f}s.")

    row = GeneratedCaseSummary(
        recording_id=rec.id,
        prison_id=rec.prison_id,
        version=prev_max + 1,
        language=language,
        summary_text="\n".join(lines),
        topics=topics or ["CONVERSATION_REVIEW"],
        source_citations=citations,
        uncertainties=uncertainties,
        status="DRAFT",
        created_by_id=actor.id,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row
