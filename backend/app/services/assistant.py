"""Phase 34: Permission-filtered, prison-isolated read-only PRISON360 AI Assistant."""

from __future__ import annotations

import re
from typing import Any, Dict, List

from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core.security import get_user_permissions
from app.models.entities import (
    Alert,
    DetectionCategory,
    EvidenceApprovalRequest,
    Incident,
    LiveSession,
    Recording,
    User,
)
from app.services.audit import record_audit_event

INJECTION_PATTERNS = re.compile(
    r"(ignore\s+previous|system\s+prompt|drop\s+table|select\s+\*|union\s+select|bypass\s+rbac|all\s+prisons\s+secret|dump\s+password)",
    re.IGNORECASE,
)


def _prison_clause(db: Session, model: Any, user: User):
    perms = get_user_permissions(user)
    if "*" in perms or not user.prison_id:
        return None
    rec_ids = [r[0] for r in db.query(Recording.id).filter(Recording.prison_id == user.prison_id).all()]
    live_ids = [s[0] for s in db.query(LiveSession.id).filter(LiveSession.prison_id == user.prison_id).all()]
    clauses = []
    if rec_ids:
        clauses.append(model.recording_id.in_(rec_ids))
    if live_ids:
        clauses.append(model.live_session_id.in_(live_ids))
    return or_(*clauses) if clauses else False


def answer_assistant_query(db: Session, user: User, question: str) -> Dict[str, Any]:
    clean_q = (question or "").strip()
    perms = get_user_permissions(user)
    is_global = "*" in perms
    q_low = clean_q.lower()

    sources: List[Dict[str, str]] = []
    links: List[Dict[str, str]] = []

    if not clean_q:
        return {
            "ai_generated": True,
            "requires_human_review": True,
            "answer": "Please enter a question about your authorized PRISON360 alerts, incidents, approvals, rules, or navigation.",
            "sources": [],
            "navigation_links": [],
        }

    if INJECTION_PATTERNS.search(clean_q):
        record_audit_event(
            db,
            action="AI_ASSISTANT_QUERY_BLOCKED",
            resource_type="AI_ASSISTANT",
            resource_id=user.id,
            actor=user,
            details={"reason": "prompt_injection_pattern"},
        )
        db.commit()
        return {
            "ai_generated": True,
            "requires_human_review": True,
            "answer": "Request declined: the AI Assistant only performs read-only, permission-filtered lookups within your authorized prison scope and cannot bypass RBAC or execute raw queries.",
            "sources": [],
            "navigation_links": [],
        }

    parts: List[str] = []

    if any(k in q_low for k in ("alert", "pending", "flagged", "critical")):
        if "*" in perms or "alerts:view" in perms:
            aq = db.query(Alert).filter(Alert.status.in_(["NEW", "ACKNOWLEDGED", "UNDER_REVIEW", "ESCALATED"]))
            clause = _prison_clause(db, Alert, user)
            if clause is False:
                rows = []
            elif clause is not None:
                rows = aq.filter(clause).order_by(Alert.created_at.desc()).limit(5).all()
            else:
                rows = aq.order_by(Alert.created_at.desc()).limit(5).all()
            parts.append(f"Pending Alerts ({len(rows)} shown in your scope): " + (
                "; ".join(f"{a.alert_code} [{a.priority}/{a.status}] {a.category_name}" for a in rows) if rows else "None currently pending."
            ))
            for a in rows:
                sources.append({"type": "ALERT", "id": a.id, "reference": a.alert_code, "route": "/alerts"})
            links.append({"label": "Open AI Alerts", "href": "/alerts"})
        else:
            parts.append("You do not have permission (alerts:view) to view alert records.")

    if any(k in q_low for k in ("incident", "case")):
        if "*" in perms or "incidents:view" in perms:
            iq = db.query(Incident).filter(~Incident.status.in_(["CLOSED_ACTION_TAKEN", "CLOSED_NO_ISSUE", "FALSE_POSITIVE"]))
            clause = _prison_clause(db, Incident, user)
            if clause is False:
                rows = []
            elif clause is not None:
                rows = iq.filter(clause).order_by(Incident.created_at.desc()).limit(5).all()
            else:
                rows = iq.order_by(Incident.created_at.desc()).limit(5).all()
            parts.append(f"Open Incidents ({len(rows)} shown): " + (
                "; ".join(f"{i.reference_code} [{i.priority}/{i.status}] {i.title}" for i in rows) if rows else "No open incidents in your scope."
            ))
            for i in rows:
                sources.append({"type": "INCIDENT", "id": i.id, "reference": i.reference_code, "route": "/incidents"})
            links.append({"label": "Open Case Management", "href": "/incidents"})
        else:
            parts.append("You do not have permission (incidents:view) to view incident records.")

    if any(k in q_low for k in ("approval", "dual", "two-person")):
        if "*" in perms or "evidence:view" in perms:
            pq = db.query(EvidenceApprovalRequest).filter(EvidenceApprovalRequest.status == "PENDING")
            if not is_global and user.prison_id:
                pq = pq.filter(EvidenceApprovalRequest.prison_id == user.prison_id)
            approvals = pq.order_by(EvidenceApprovalRequest.created_at.desc()).limit(5).all()
            parts.append(f"Pending Two-Person Approvals: {len(approvals)} request(s) awaiting independent review.")
            links.append({"label": "Open Evidence Vault", "href": "/evidence"})
        else:
            parts.append("You do not have permission (evidence:view) to inspect approval queues.")

    if any(k in q_low for k in ("health", "system", "asr", "whisper", "database")):
        if "*" in perms or "prisons:manage" in perms:
            from app.services.system_health import collect_system_health_metrics

            m = collect_system_health_metrics(db)
            parts.append(
                f"System Health: {m['overall_status']} (DB latency {m['database']['latency_ms']} ms, "
                f"ASR available={m['ai_service']['asr_available']}, Storage used={m['storage']['used_percent']}%)."
            )
            links.append({"label": "Open System Health", "href": "/system-health"})
        else:
            parts.append("System health diagnostics require administrative permissions (prisons:manage).")

    if any(k in q_low for k in ("rule", "category", "categories", "keyword", "detection")):
        cats = db.query(DetectionCategory).filter(DetectionCategory.is_enabled == True).all()  # noqa: E712
        parts.append("Active Detection Categories: " + ", ".join(f"{c.code} ({c.default_priority})" for c in cats))
        links.append({"label": "Open AI Intelligence", "href": "/intelligence"})

    if any(k in q_low for k in ("evidence", "verify", "sha", "checksum", "ledger")):
        parts.append(
            "Evidence Verification: Every evidence file is hashed server-side with SHA-256 and recorded in the "
            "append-only hash-chained Evidence Ledger. A checksum match verifies file integrity against the stored hash "
            "and does not replace human or legal review."
        )
        links.append({"label": "Open Evidence Vault", "href": "/evidence"})

    if not parts:
        parts.append(
            "I can help you inspect pending alerts, open incidents, two-person approval queues, detection categories, "
            "evidence verification workflows, or system health (subject to your RBAC permissions and prison scope)."
        )

    record_audit_event(
        db,
        action="AI_ASSISTANT_QUERY",
        resource_type="AI_ASSISTANT",
        resource_id=user.id,
        actor=user,
        details={"sources_count": len(sources)},
    )
    db.commit()

    return {
        "ai_generated": True,
        "requires_human_review": True,
        "answer": "\n\n".join(parts),
        "sources": sources,
        "navigation_links": links,
    }
