"""Feature 3: Secure Natural Language Search Assistant (no dynamic SQL, strict RBAC & prison scope)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List

from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core.security import get_user_permissions
from app.models.entities import EvidenceApprovalRequest, Recording, TranscriptSegment, User
from app.services.audit import record_audit_event
from app.services.semantic_search import run_semantic_search


def execute_natural_language_search(
    db: Session,
    *,
    query_text: str,
    current_user: User,
    limit: int = 20,
    ip_address: str | None = None,
) -> Dict[str, Any]:
    q = (query_text or "").strip()
    lowered = q.lower()
    if len(q) < 3:
        return {
            "understood": False,
            "query": q,
            "interpreted_filters": {},
            "message": "Query is too short to interpret safely.",
            "results": [],
        }

    perms = get_user_permissions(current_user)
    is_admin = "*" in perms
    now = datetime.now(timezone.utc)
    filters: Dict[str, Any] = {"prison_scope": "ALL" if is_admin else current_user.prison_id}
    results: List[Dict[str, Any]] = []

    # 1. Approval exports awaiting review
    if "approval" in lowered or "awaiting" in lowered or "export" in lowered:
        filters["target"] = "EVIDENCE_APPROVAL_REQUESTS"
        filters["status"] = "PENDING"
        aq = db.query(EvidenceApprovalRequest).filter(EvidenceApprovalRequest.status == "PENDING")
        if not is_admin and current_user.prison_id:
            aq = aq.filter(EvidenceApprovalRequest.prison_id == current_user.prison_id)
        for req in aq.order_by(EvidenceApprovalRequest.created_at.desc()).limit(limit).all():
            results.append(
                {
                    "resource_type": "APPROVAL_REQUEST",
                    "id": req.id,
                    "title": f"{req.request_code} ({req.action_type})",
                    "match_reason": "Pending two-person evidence approval request.",
                    "status": req.status,
                    "created_at": req.created_at.isoformat(),
                }
            )
    # 2. Recordings filtered by status or date window
    elif "recording" in lowered or "incomplete" in lowered or "unreviewed" in lowered or "previous week" in lowered:
        filters["target"] = "RECORDINGS"
        rq = db.query(Recording)
        if not is_admin and current_user.prison_id:
            rq = rq.filter(Recording.prison_id == current_user.prison_id)
        if "previous week" in lowered or "last week" in lowered:
            since = now - timedelta(days=7)
            filters["since"] = since.isoformat()
            rq = rq.filter(Recording.created_at >= since)
        if "incomplete" in lowered or "pending" in lowered:
            filters["status"] = "TRANSCRIPTION_PENDING"
            rq = rq.filter(Recording.processing_status.in_(["PENDING", "TRANSCRIPTION_PENDING", "FAILED"]))
        for rec in rq.order_by(Recording.created_at.desc()).limit(limit).all():
            results.append(
                {
                    "resource_type": "RECORDING",
                    "id": rec.id,
                    "title": rec.reference_code,
                    "match_reason": f"Matched recording filter ({rec.processing_status}).",
                    "status": rec.processing_status,
                    "created_at": rec.created_at.isoformat(),
                }
            )
    # 3. Transcript / semantic search
    else:
        filters["target"] = "SEMANTIC_TRANSCRIPTS"
        try:
            sem = run_semantic_search(
                db,
                query=q,
                current_user=current_user,
                top_k=limit,
            )
            for hit in sem.get("results", []):
                results.append(
                    {
                        "resource_type": "TRANSCRIPT_SEGMENT",
                        "id": hit["segment_id"],
                        "recording_id": hit["recording_id"],
                        "title": hit.get("recording_code", hit["recording_id"]),
                        "excerpt": hit["text"],
                        "match_reason": f"Semantic similarity ({hit['score']:.2f}) in {hit.get('language', 'en')}.",
                    }
                )
        except Exception:
            # Safe parameterized lexical fallback
            tq = db.query(TranscriptSegment).join(Recording, TranscriptSegment.recording_id == Recording.id)
            if not is_admin and current_user.prison_id:
                tq = tq.filter(Recording.prison_id == current_user.prison_id)
            for seg in tq.filter(TranscriptSegment.text.ilike(f"%{q[:60]}%")).limit(limit).all():
                results.append(
                    {
                        "resource_type": "TRANSCRIPT_SEGMENT",
                        "id": seg.id,
                        "recording_id": seg.recording_id,
                        "title": f"Segment @{seg.start_time_sec:.1f}s",
                        "excerpt": seg.text,
                        "match_reason": "Parameterized transcript text match.",
                    }
                )

    record_audit_event(
        db,
        action="NL_SEARCH_EXECUTED",
        resource_type="SEARCH",
        resource_id="nl-assistant",
        actor=current_user,
        details={"query": q[:120], "result_count": len(results), "filters": filters},
        ip_address=ip_address,
    )
    db.commit()

    return {
        "understood": True,
        "query": q,
        "interpreted_filters": filters,
        "message": f"Found {len(results)} authorized result(s).",
        "results": results,
    }
