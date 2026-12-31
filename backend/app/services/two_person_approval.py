from __future__ import annotations

import asyncio
import hashlib
import io
import json
import threading
import uuid
import zipfile
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.core.security import get_user_permissions
from app.core.storage import get_storage_backend
from app.models.entities import (
    EvidenceApprovalHistory,
    EvidenceApprovalPolicy,
    EvidenceApprovalRequest,
    EvidenceCustodyEvent,
    EvidenceCustodyTransfer,
    EvidenceExportPackage,
    EvidenceItem,
    Notification,
    User,
)
from app.services.audit import record_audit_event
from app.services.evidence_ledger import append_ledger_event, canonical_json
from app.services.live_hub import alert_hub

_APPROVAL_LOCK = threading.RLock()

VALID_ACTION_TYPES = (
    "RESTRICTED_EXPORT",
    "CUSTODY_TRANSFER",
    "EXCEPTIONAL_ACCESS",
    "RETENTION_EXCEPTION",
)

DEFAULT_POLICIES: List[Dict[str, Any]] = [
    {
        "action_type": "RESTRICTED_EXPORT",
        "display_name": "Restricted Evidence Export",
        "description": "Exporting protected or legal-hold evidence packages outside the vault.",
        "requires_dual_approval": True,
        "risk_level": "CRITICAL",
        "eligible_approver_roles": ["SUPER_ADMIN", "ADMIN", "PRISON_ADMIN", "SUPERVISOR"],
        "default_expiry_hours": 24,
        "require_same_prison_or_superadmin": True,
        "is_active": True,
    },
    {
        "action_type": "CUSTODY_TRANSFER",
        "display_name": "Evidence Custody Transfer",
        "description": "Transferring formal custody of an evidence item to another officer or unit.",
        "requires_dual_approval": True,
        "risk_level": "HIGH",
        "eligible_approver_roles": ["SUPER_ADMIN", "ADMIN", "PRISON_ADMIN", "SUPERVISOR"],
        "default_expiry_hours": 48,
        "require_same_prison_or_superadmin": True,
        "is_active": True,
    },
    {
        "action_type": "EXCEPTIONAL_ACCESS",
        "display_name": "Exceptional Restricted Access",
        "description": "Granting exceptional time-bound access to legal-hold or restricted evidence.",
        "requires_dual_approval": True,
        "risk_level": "HIGH",
        "eligible_approver_roles": ["SUPER_ADMIN", "ADMIN", "PRISON_ADMIN"],
        "default_expiry_hours": 12,
        "require_same_prison_or_superadmin": True,
        "is_active": True,
    },
    {
        "action_type": "RETENTION_EXCEPTION",
        "display_name": "Retention & Legal-Hold Exception",
        "description": "Modifying retention period or legal-hold status (never permanently deletes evidence).",
        "requires_dual_approval": True,
        "risk_level": "CRITICAL",
        "eligible_approver_roles": ["SUPER_ADMIN", "ADMIN", "PRISON_ADMIN"],
        "default_expiry_hours": 24,
        "require_same_prison_or_superadmin": True,
        "is_active": True,
    },
]


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _as_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def ensure_default_approval_policies(db: Session) -> List[EvidenceApprovalPolicy]:
    existing = {p.action_type: p for p in db.query(EvidenceApprovalPolicy).all()}
    created = False
    for spec in DEFAULT_POLICIES:
        if spec["action_type"] not in existing:
            policy = EvidenceApprovalPolicy(**spec)
            db.add(policy)
            existing[spec["action_type"]] = policy
            created = True
    if created:
        db.flush()
    return [existing[k] for k in sorted(existing.keys())]


def compute_payload_hash(action_type: str, evidence_id: str, payload: Dict[str, Any]) -> str:
    canonical = canonical_json(
        {
            "action_type": action_type,
            "evidence_id": evidence_id,
            "payload": payload or {},
        }
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _record_history(
    db: Session,
    *,
    request_id: str,
    actor: Optional[User],
    event_type: str,
    previous_status: str,
    new_status: str,
    remarks: str = "",
    metadata_json: Optional[Dict[str, Any]] = None,
) -> EvidenceApprovalHistory:
    entry = EvidenceApprovalHistory(
        approval_request_id=request_id,
        actor_id=actor.id if actor else None,
        actor_name=actor.full_name if actor else "System",
        actor_role=(actor.role.name if actor and actor.role else ("SYSTEM" if not actor else "")),
        event_type=event_type,
        previous_status=previous_status,
        new_status=new_status,
        remarks=remarks,
        metadata_json=metadata_json or {},
    )
    db.add(entry)
    return entry


def _notify_user(db: Session, user_id: str, title: str, message: str) -> None:
    db.add(Notification(user_id=user_id, title=title[:160], message=message))


def _broadcast_event(event_type: str, req: EvidenceApprovalRequest) -> None:
    try:
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            return
        coro = alert_hub.broadcast(
            event_type,
            {
                "approval_request_id": req.id,
                "request_code": req.request_code,
                "evidence_id": req.evidence_id,
                "action_type": req.action_type,
                "status": req.status,
                "risk_classification": req.risk_classification,
            },
            prison_id=req.prison_id,
            severity=req.risk_classification,
            reference_id=req.id,
        )
        loop.create_task(coro)
    except Exception:
        pass


def expire_stale_requests(db: Session, prison_id: Optional[str] = None) -> int:
    now = _utcnow()
    q = db.query(EvidenceApprovalRequest).filter(
        EvidenceApprovalRequest.status == "PENDING",
        EvidenceApprovalRequest.expires_at <= now,
    )
    if prison_id:
        q = q.filter(EvidenceApprovalRequest.prison_id == prison_id)
    stale = q.all()
    for req in stale:
        req.status = "EXPIRED"
        _record_history(
            db,
            request_id=req.id,
            actor=None,
            event_type="EXPIRED",
            previous_status="PENDING",
            new_status="EXPIRED",
            remarks="Approval request expired before dual authorization was completed.",
        )
    if stale:
        db.flush()
    return len(stale)


def create_approval_request(
    db: Session,
    *,
    evidence: EvidenceItem,
    requester: User,
    action_type: str,
    reason: str,
    request_payload: Optional[Dict[str, Any]] = None,
    assigned_approver_id: Optional[str] = None,
    expiry_hours: Optional[int] = None,
    ip_address: Optional[str] = None,
) -> EvidenceApprovalRequest:
    if action_type not in VALID_ACTION_TYPES:
        raise HTTPException(status_code=400, detail=f"Unsupported approval action_type: {action_type}")
    if not reason or len(reason.strip()) < 5:
        raise HTTPException(status_code=400, detail="A clear operational reason (at least 5 characters) is required.")

    policies = {p.action_type: p for p in ensure_default_approval_policies(db)}
    policy = policies.get(action_type)
    if not policy or not policy.is_active:
        raise HTTPException(status_code=400, detail=f"Approval policy for {action_type} is disabled.")

    if assigned_approver_id:
        if assigned_approver_id == requester.id:
            raise HTTPException(status_code=400, detail="Assigned approver cannot be the requesting officer.")
        target_approver = db.query(User).filter(User.id == assigned_approver_id, User.is_active.is_(True)).first()
        if not target_approver:
            raise HTTPException(status_code=404, detail="Assigned approver not found or inactive.")

    payload = dict(request_payload or {})
    payload_hash = compute_payload_hash(action_type, evidence.id, payload)
    hours = max(1, min(int(expiry_hours or policy.default_expiry_hours or 24), 168))
    expires_at = _utcnow() + timedelta(hours=hours)
    req_code = f"APR-{_utcnow().strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"

    req = EvidenceApprovalRequest(
        request_code=req_code,
        evidence_id=evidence.id,
        prison_id=evidence.prison_id,
        action_type=action_type,
        risk_classification=policy.risk_level,
        status="PENDING",
        requester_id=requester.id,
        requester_name=requester.full_name,
        requester_role=(requester.role.code or requester.role.name) if requester.role else "",
        assigned_approver_id=assigned_approver_id,
        reason=reason.strip(),
        request_payload=payload,
        payload_hash=payload_hash,
        evidence_checksum_at_request=evidence.sha256_checksum,
        expires_at=expires_at,
    )
    db.add(req)
    db.flush()

    _record_history(
        db,
        request_id=req.id,
        actor=requester,
        event_type="REQUESTED",
        previous_status="",
        new_status="PENDING",
        remarks=req.reason,
        metadata_json={"payload_hash": payload_hash, "action_type": action_type},
    )
    record_audit_event(
        db,
        action="EVIDENCE_APPROVAL_REQUESTED",
        resource_type="EVIDENCE_APPROVAL",
        resource_id=req.id,
        actor=requester,
        details={"request_code": req.request_code, "evidence_id": evidence.id, "action_type": action_type},
        ip_address=ip_address,
    )
    if assigned_approver_id:
        _notify_user(
            db,
            assigned_approver_id,
            f"Approval Required: {req.request_code}",
            f"{requester.full_name} requested dual authorization for {action_type} on {evidence.evidence_code}.",
        )
    db.commit()
    db.refresh(req)
    _broadcast_event("EVIDENCE_APPROVAL_REQUESTED", req)
    return req


def _assert_can_decide(db: Session, req: EvidenceApprovalRequest, approver: User, policy: EvidenceApprovalPolicy) -> None:
    if req.requester_id == approver.id:
        raise HTTPException(
            status_code=403,
            detail="Self-approval is strictly prohibited under Two-Person Evidence Approval.",
        )

    approver_role = (approver.role.code or approver.role.name) if approver.role else ""
    perms = get_user_permissions(approver)
    if approver_role == "AUDITOR":
        raise HTTPException(status_code=403, detail="Auditors have read-only access and cannot decide approvals.")

    eligible = set(policy.eligible_approver_roles or [])
    if eligible and approver_role not in eligible and "*" not in perms:
        raise HTTPException(
            status_code=403,
            detail=f"Role '{approver_role}' is not authorized to approve {req.action_type}.",
        )

    if req.assigned_approver_id and req.assigned_approver_id != approver.id and "*" not in perms:
        raise HTTPException(
            status_code=403,
            detail="This request is assigned to a specific reviewing officer.",
        )

    if policy.require_same_prison_or_superadmin and req.prison_id and "*" not in perms:
        if approver.prison_id != req.prison_id:
            raise HTTPException(
                status_code=403,
                detail="Cross-prison approval is prohibited for this evidence item.",
            )


def _execute_approved_request(
    db: Session,
    req: EvidenceApprovalRequest,
    evidence: EvidenceItem,
    approver: User,
    ip_address: Optional[str] = None,
) -> Dict[str, Any]:
    expected_hash = compute_payload_hash(req.action_type, req.evidence_id, req.request_payload or {})
    if expected_hash != req.payload_hash:
        raise ValueError("Request payload integrity check failed (payload_hash mismatch).")

    storage = get_storage_backend()

    if req.action_type == "RESTRICTED_EXPORT":
        if not storage.exists(evidence.storage_key):
            raise ValueError("Evidence file is missing from protected storage.")
        if not storage.verify_integrity(evidence.storage_key, evidence.sha256_checksum):
            raise ValueError("Evidence SHA-256 integrity verification failed; export blocked.")

        file_path = storage.get_path(evidence.storage_key)
        raw_bytes = file_path.read_bytes()
        manifest = {
            "approval_request_id": req.id,
            "request_code": req.request_code,
            "evidence_id": evidence.id,
            "evidence_code": evidence.evidence_code,
            "original_filename": evidence.original_filename,
            "evidence_sha256": evidence.sha256_checksum,
            "requester_id": req.requester_id,
            "requester_name": req.requester_name,
            "approver_id": approver.id,
            "approver_name": approver.full_name,
            "payload_hash": req.payload_hash,
            "exported_at": _utcnow().isoformat(),
        }

        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.writestr(evidence.original_filename, raw_bytes)
            zf.writestr("manifest.json", json.dumps(manifest, indent=2))
        pkg_bytes = buf.getvalue()
        pkg_filename = f"{req.request_code}_{evidence.evidence_code}.zip"
        storage_key, pkg_sha256, pkg_size = storage.save_bytes(pkg_bytes, pkg_filename, prefix="evidence_exports")

        pkg = EvidenceExportPackage(
            approval_request_id=req.id,
            evidence_id=evidence.id,
            prison_id=evidence.prison_id,
            package_filename=pkg_filename,
            storage_key=storage_key,
            package_sha256=pkg_sha256,
            package_size_bytes=pkg_size,
            manifest_json=manifest,
            expires_at=_utcnow() + timedelta(days=7),
        )
        db.add(pkg)
        db.add(
            EvidenceCustodyEvent(
                evidence_id=evidence.id,
                actor_id=approver.id,
                actor_name=approver.full_name,
                action="DUAL_AUTH_EXPORT_GENERATED",
                purpose=f"Approved by {approver.full_name} for {req.requester_name} ({req.request_code}).",
                source_or_destination=ip_address or "Approval Centre",
                checksum_sha256=evidence.sha256_checksum,
            )
        )
        append_ledger_event(
            db,
            evidence_id=evidence.id,
            event_type="EVIDENCE_EXPORTED",
            actor_id=approver.id,
            prison_id=evidence.prison_id,
            content_hash=evidence.sha256_checksum,
            metadata={
                "approval_request_id": req.id,
                "request_code": req.request_code,
                "package_sha256": pkg_sha256,
                "requester_id": req.requester_id,
            },
        )
        return {"package_filename": pkg_filename, "package_sha256": pkg_sha256, "package_size_bytes": pkg_size}

    if req.action_type == "CUSTODY_TRANSFER":
        to_custodian_id = (req.request_payload or {}).get("to_custodian_id")
        if not to_custodian_id:
            raise ValueError("CUSTODY_TRANSFER requires 'to_custodian_id' in request_payload.")
        recipient = db.query(User).filter(User.id == to_custodian_id, User.is_active.is_(True)).first()
        if not recipient:
            raise ValueError("Target custodian user not found or inactive.")
        transfer = EvidenceCustodyTransfer(
            evidence_id=evidence.id,
            prison_id=evidence.prison_id,
            from_custodian_id=req.requester_id,
            to_custodian_id=recipient.id,
            reason=f"[Dual-Auth {req.request_code}] {req.reason}",
            status="ACCEPTED",
            remarks=f"Dual-authorized by {approver.full_name}",
            responded_at=_utcnow(),
        )
        db.add(transfer)
        db.add(
            EvidenceCustodyEvent(
                evidence_id=evidence.id,
                actor_id=approver.id,
                actor_name=approver.full_name,
                action="CUSTODY_TRANSFERRED",
                purpose=f"Dual-auth custody transfer to {recipient.full_name} ({req.request_code}).",
                source_or_destination=recipient.email,
                checksum_sha256=evidence.sha256_checksum,
            )
        )
        append_ledger_event(
            db,
            evidence_id=evidence.id,
            event_type="EVIDENCE_TRANSFERRED",
            actor_id=approver.id,
            prison_id=evidence.prison_id,
            content_hash=evidence.sha256_checksum,
            metadata={"approval_request_id": req.id, "to_custodian_id": recipient.id},
        )
        return {"to_custodian_id": recipient.id, "to_custodian_name": recipient.full_name}

    if req.action_type == "EXCEPTIONAL_ACCESS":
        db.add(
            EvidenceCustodyEvent(
                evidence_id=evidence.id,
                actor_id=approver.id,
                actor_name=approver.full_name,
                action="EXCEPTIONAL_ACCESS_GRANTED",
                purpose=f"Granted to {req.requester_name} ({req.request_code}): {req.reason}",
                source_or_destination=ip_address or "Approval Centre",
                checksum_sha256=evidence.sha256_checksum,
            )
        )
        append_ledger_event(
            db,
            evidence_id=evidence.id,
            event_type="EVIDENCE_ACCESSED",
            actor_id=approver.id,
            prison_id=evidence.prison_id,
            content_hash=evidence.sha256_checksum,
            metadata={"approval_request_id": req.id, "grantee_id": req.requester_id, "mode": "exceptional_access"},
        )
        return {"granted_to": req.requester_id, "access_mode": "EXCEPTIONAL_TIME_BOUND"}

    if req.action_type == "RETENTION_EXCEPTION":
        payload = req.request_payload or {}
        if "retention_days" in payload:
            new_days = max(30, int(payload["retention_days"]))
            evidence.retention_days = new_days
        if "legal_hold" in payload:
            evidence.legal_hold = bool(payload["legal_hold"])
            evidence.status = "LEGAL_HOLD" if evidence.legal_hold else "STORED"
        db.add(
            EvidenceCustodyEvent(
                evidence_id=evidence.id,
                actor_id=approver.id,
                actor_name=approver.full_name,
                action="RETENTION_EXCEPTION_APPLIED",
                purpose=f"Retention/Legal-Hold updated ({req.request_code}): {req.reason}",
                source_or_destination=ip_address or "Approval Centre",
                checksum_sha256=evidence.sha256_checksum,
            )
        )
        append_ledger_event(
            db,
            evidence_id=evidence.id,
            event_type="EVIDENCE_REVIEWED",
            actor_id=approver.id,
            prison_id=evidence.prison_id,
            content_hash=evidence.sha256_checksum,
            metadata={
                "approval_request_id": req.id,
                "retention_days": evidence.retention_days,
                "legal_hold": evidence.legal_hold,
            },
        )
        return {"retention_days": evidence.retention_days, "legal_hold": evidence.legal_hold}

    raise ValueError(f"Unsupported action_type: {req.action_type}")


def approve_request(
    db: Session,
    *,
    request_id: str,
    approver: User,
    remarks: str = "",
    ip_address: Optional[str] = None,
) -> EvidenceApprovalRequest:
    with _APPROVAL_LOCK:
        req = db.query(EvidenceApprovalRequest).filter(EvidenceApprovalRequest.id == request_id).first()
        if not req:
            raise HTTPException(status_code=404, detail="Approval request not found.")
        if req.status != "PENDING":
            raise HTTPException(status_code=409, detail=f"Approval request is already {req.status}.")
        if _as_utc(req.expires_at) <= _utcnow():
            req.status = "EXPIRED"
            _record_history(
                db,
                request_id=req.id,
                actor=None,
                event_type="EXPIRED",
                previous_status="PENDING",
                new_status="EXPIRED",
                remarks="Expired prior to approval decision.",
            )
            db.commit()
            raise HTTPException(status_code=409, detail="Approval request has expired.")

        policies = {p.action_type: p for p in ensure_default_approval_policies(db)}
        policy = policies.get(req.action_type)
        if not policy:
            raise HTTPException(status_code=400, detail="Approval policy missing.")
        _assert_can_decide(db, req, approver, policy)

        evidence = db.query(EvidenceItem).filter(EvidenceItem.id == req.evidence_id).first()
        if not evidence:
            raise HTTPException(status_code=404, detail="Target evidence item not found.")

        req.status = "APPROVED"
        req.approver_id = approver.id
        req.approver_name = approver.full_name
        req.approver_role = (approver.role.code or approver.role.name) if approver.role else ""
        req.decision_remarks = (remarks or "Approved after independent review.").strip()
        req.decided_at = _utcnow()
        _record_history(
            db,
            request_id=req.id,
            actor=approver,
            event_type="APPROVED",
            previous_status="PENDING",
            new_status="APPROVED",
            remarks=req.decision_remarks,
        )

        try:
            result = _execute_approved_request(db, req, evidence, approver, ip_address=ip_address)
            req.status = "EXECUTED"
            req.executed_at = _utcnow()
            req.execution_result = result
            _record_history(
                db,
                request_id=req.id,
                actor=approver,
                event_type="EXECUTED",
                previous_status="APPROVED",
                new_status="EXECUTED",
                remarks="Protected evidence action executed cleanly.",
                metadata_json=result,
            )
        except Exception as exc:
            req.status = "EXECUTION_FAILED"
            req.execution_error = str(exc)
            _record_history(
                db,
                request_id=req.id,
                actor=approver,
                event_type="EXECUTION_FAILED",
                previous_status="APPROVED",
                new_status="EXECUTION_FAILED",
                remarks=str(exc),
            )

        record_audit_event(
            db,
            action=f"EVIDENCE_APPROVAL_{req.status}",
            resource_type="EVIDENCE_APPROVAL",
            resource_id=req.id,
            actor=approver,
            details={"request_code": req.request_code, "status": req.status, "evidence_id": req.evidence_id},
            ip_address=ip_address,
        )
        _notify_user(
            db,
            req.requester_id,
            f"Request {req.status}: {req.request_code}",
            f"{approver.full_name} reviewed your {req.action_type} request ({req.status}).",
        )
        db.commit()
        db.refresh(req)
        _broadcast_event(f"EVIDENCE_APPROVAL_{req.status}", req)
        return req


def reject_request(
    db: Session,
    *,
    request_id: str,
    approver: User,
    remarks: str,
    ip_address: Optional[str] = None,
) -> EvidenceApprovalRequest:
    if not remarks or len(remarks.strip()) < 3:
        raise HTTPException(status_code=400, detail="Rejection remarks are required.")
    with _APPROVAL_LOCK:
        req = db.query(EvidenceApprovalRequest).filter(EvidenceApprovalRequest.id == request_id).first()
        if not req:
            raise HTTPException(status_code=404, detail="Approval request not found.")
        if req.status != "PENDING":
            raise HTTPException(status_code=409, detail=f"Approval request is already {req.status}.")

        policies = {p.action_type: p for p in ensure_default_approval_policies(db)}
        policy = policies.get(req.action_type)
        if not policy:
            raise HTTPException(status_code=400, detail="Approval policy missing.")
        _assert_can_decide(db, req, approver, policy)

        req.status = "REJECTED"
        req.approver_id = approver.id
        req.approver_name = approver.full_name
        req.approver_role = (approver.role.code or approver.role.name) if approver.role else ""
        req.decision_remarks = remarks.strip()
        req.decided_at = _utcnow()
        _record_history(
            db,
            request_id=req.id,
            actor=approver,
            event_type="REJECTED",
            previous_status="PENDING",
            new_status="REJECTED",
            remarks=req.decision_remarks,
        )
        record_audit_event(
            db,
            action="EVIDENCE_APPROVAL_REJECTED",
            resource_type="EVIDENCE_APPROVAL",
            resource_id=req.id,
            actor=approver,
            details={"request_code": req.request_code, "remarks": req.decision_remarks},
            ip_address=ip_address,
        )
        _notify_user(
            db,
            req.requester_id,
            f"Request Rejected: {req.request_code}",
            f"{approver.full_name} rejected your {req.action_type} request: {req.decision_remarks}",
        )
        db.commit()
        db.refresh(req)
        _broadcast_event("EVIDENCE_APPROVAL_REJECTED", req)
        return req


def cancel_request(
    db: Session,
    *,
    request_id: str,
    actor: User,
    remarks: str = "",
    ip_address: Optional[str] = None,
) -> EvidenceApprovalRequest:
    with _APPROVAL_LOCK:
        req = db.query(EvidenceApprovalRequest).filter(EvidenceApprovalRequest.id == request_id).first()
        if not req:
            raise HTTPException(status_code=404, detail="Approval request not found.")
        if req.status != "PENDING":
            raise HTTPException(status_code=409, detail=f"Only PENDING requests can be cancelled (current: {req.status}).")
        perms = get_user_permissions(actor)
        if req.requester_id != actor.id and "*" not in perms:
            raise HTTPException(status_code=403, detail="Only the requesting officer or a system admin can cancel.")

        req.status = "CANCELLED"
        req.decision_remarks = (remarks or "Cancelled by requester.").strip()
        req.decided_at = _utcnow()
        _record_history(
            db,
            request_id=req.id,
            actor=actor,
            event_type="CANCELLED",
            previous_status="PENDING",
            new_status="CANCELLED",
            remarks=req.decision_remarks,
        )
        record_audit_event(
            db,
            action="EVIDENCE_APPROVAL_CANCELLED",
            resource_type="EVIDENCE_APPROVAL",
            resource_id=req.id,
            actor=actor,
            details={"request_code": req.request_code},
            ip_address=ip_address,
        )
        db.commit()
        db.refresh(req)
        _broadcast_event("EVIDENCE_APPROVAL_CANCELLED", req)
        return req
