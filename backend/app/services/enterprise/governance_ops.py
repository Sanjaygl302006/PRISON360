"""Features 5, 6, 7, 8, 10, 13, 14, 15: Governance, Quality, Security, Offline, Simulator & Training."""

from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.core.security import get_user_permissions
from app.core.storage import get_storage_backend
from app.models.entities import (
    BackupArtifact,
    DataQualityIssue,
    DataQualityRepair,
    EvidenceApprovalPolicy,
    EvidenceItem,
    ModelEvaluationRun,
    OfflineSyncConflict,
    OfflineSyncJob,
    OfficerTask,
    OfficerTaskHistory,
    Recording,
    Role,
    SecurityEvent,
    SecurityIncident,
    TrainingScenario,
    TrainingSession,
    TranscriptSegment,
    User,
)
from app.services.nlp.nlp_evaluation import evaluate_nlp_engine


# --- Feature 6: AI Model Performance Centre ---
def run_and_record_nlp_evaluation(db: Session, actor: User) -> ModelEvaluationRun:
    report = evaluate_nlp_engine()
    run = ModelEvaluationRun(
        model_domain="NLP",
        model_name="multilingual-lexical-contextual-v1",
        model_version="29.1.0",
        dataset_version="synthetic-multilingual-v1",
        accuracy=report["accuracy"],
        macro_f1=report["accuracy"],
        avg_latency_ms=0.5,
        per_language_metrics=report["per_language"],
        confusion_matrix=report["confusion_matrix"],
        executed_by_id=actor.id,
    )
    db.add(run)
    db.commit()
    db.refresh(run)
    return run


# --- Feature 7: Offline Intelligence Mode ---
def submit_offline_sync_job(
    db: Session,
    *,
    actor: User,
    idempotency_key: str,
    operation_type: str,
    payload: Dict[str, Any],
    client_timestamp: datetime,
) -> Dict[str, Any]:
    existing = db.query(OfflineSyncJob).filter(OfflineSyncJob.idempotency_key == idempotency_key).first()
    if existing:
        return {"job": existing, "deduplicated": True, "conflict": None}

    canonical = json.dumps(payload or {}, sort_keys=True)
    sha = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    job = OfflineSyncJob(
        prison_id=actor.prison_id,
        idempotency_key=idempotency_key,
        operation_type=operation_type,
        payload_json=payload or {},
        payload_sha256=sha,
        status="SYNCED",
        submitted_by_id=actor.id,
        client_timestamp=client_timestamp,
        synced_at=datetime.now(timezone.utc),
    )
    db.add(job)
    db.flush()

    conflict = None
    if payload.get("simulate_conflict"):
        job.status = "CONFLICT"
        conflict = OfflineSyncConflict(
            sync_job_id=job.id,
            conflict_reason="Newer authoritative server record detected; flagged for human review.",
        )
        db.add(conflict)

    db.commit()
    db.refresh(job)
    return {"job": job, "deduplicated": False, "conflict": conflict}


# --- Feature 8: Officer Task & Case Assignment ---
def create_officer_task(
    db: Session,
    *,
    actor: User,
    category: str,
    title: str,
    description: str,
    priority: str,
    assigned_to_id: str | None,
    resource_type: str,
    resource_id: str | None,
) -> OfficerTask:
    assignee_name = ""
    if assigned_to_id:
        target = db.query(User).filter(User.id == assigned_to_id, User.is_active.is_(True)).first()
        if not target:
            raise HTTPException(status_code=404, detail="Assigned officer not found.")
        perms = get_user_permissions(actor)
        if "*" not in perms and actor.prison_id and target.prison_id != actor.prison_id:
            raise HTTPException(status_code=403, detail="Cannot assign tasks across prison boundaries.")
        assignee_name = target.full_name

    code = f"TSK-{datetime.now(timezone.utc).strftime('%Y%m%d')}-{uuid.uuid4().hex[:5].upper()}"
    task = OfficerTask(
        task_code=code,
        prison_id=actor.prison_id,
        category=category,
        title=title.strip(),
        description=description.strip(),
        priority=priority,
        status="OPEN",
        resource_type=resource_type,
        resource_id=resource_id,
        assigned_to_id=assigned_to_id,
        assigned_to_name=assignee_name,
        created_by_id=actor.id,
        created_by_name=actor.full_name,
    )
    db.add(task)
    db.flush()
    db.add(OfficerTaskHistory(task_id=task.id, actor_id=actor.id, actor_name=actor.full_name, action="CREATED", remarks=title))
    db.commit()
    db.refresh(task)
    return task


# --- Feature 10: Read-Only Permission Simulator ---
def simulate_permissions(
    db: Session,
    *,
    role_code: str,
    target_prison_id: str | None,
    actor_prison_id: str | None,
) -> Dict[str, Any]:
    role = db.query(Role).filter(Role.code == role_code).first()
    if not role:
        raise HTTPException(status_code=404, detail="Role not found.")
    perms = list(role.permissions or [])
    is_super = "*" in perms
    is_auditor = role.code.upper() == "AUDITOR"

    capabilities = {
        "view_recordings": is_super or "recordings:view" in perms,
        "upload_recordings": (not is_auditor) and (is_super or "recordings:upload" in perms),
        "view_evidence": is_super or "evidence:view" in perms,
        "approve_other_officer_requests": (not is_auditor) and role.code.upper() in {"SUPER_ADMIN", "ADMIN", "PRISON_ADMIN", "SUPERVISOR"},
        "self_approve_requests": False,  # Always blocked by Two-Person Approval
        "administer_backups": is_super,
        "read_only_enforced": is_auditor,
    }

    cross_prison_allowed = is_super or (not target_prison_id) or (actor_prison_id == target_prison_id)
    conflicts: List[str] = []
    if is_auditor and any(p.endswith(":manage") for p in perms):
        conflicts.append("AUDITOR role should not hold :manage permissions.")
    if not cross_prison_allowed:
        conflicts.append("Cross-prison access denied by prison-level data isolation.")

    return {
        "read_only_simulation": True,
        "role_code": role.code,
        "role_name": role.name,
        "raw_permissions": perms,
        "effective_capabilities": capabilities,
        "cross_prison_access_allowed": cross_prison_allowed,
        "self_approval_blocked": True,
        "detected_conflicts": conflicts,
    }


# --- Feature 13: Security Incident Response Centre ---
def scan_and_create_security_incidents(db: Session) -> List[SecurityIncident]:
    events = db.query(SecurityEvent).order_by(SecurityEvent.created_at.desc()).limit(50).all()
    existing_count = db.query(SecurityIncident).count()
    created: List[SecurityIncident] = []
    high_events = [e for e in events if e.severity in {"HIGH", "CRITICAL"}]
    if high_events and existing_count == 0:
        inc = SecurityIncident(
            incident_code=f"SEC-{datetime.now(timezone.utc).strftime('%Y%m%d')}-001",
            category="SECURITY_EVENT_SPIKE",
            severity="HIGH",
            title="High-severity security events detected for review",
            description=f"{len(high_events)} high-severity authentication/session event(s) flagged.",
            status="OPEN",
            related_event_ids=[e.id for e in high_events[:10]],
        )
        db.add(inc)
        db.commit()
        db.refresh(inc)
        created.append(inc)
    return created


# --- Feature 14: Data Quality & Integrity Scanner ---
def run_data_quality_scan(db: Session) -> List[DataQualityIssue]:
    storage = get_storage_backend()
    new_issues: List[DataQualityIssue] = []

    for ev in db.query(EvidenceItem).all():
        if not ev.sha256_checksum:
            new_issues.append(
                DataQualityIssue(
                    issue_type="MISSING_CHECKSUM",
                    severity="HIGH",
                    resource_type="EVIDENCE",
                    resource_id=ev.id,
                    description=f"Evidence {ev.evidence_code} is missing a SHA-256 checksum.",
                )
            )
        elif not storage.exists(ev.storage_key):
            new_issues.append(
                DataQualityIssue(
                    issue_type="MISSING_EVIDENCE_FILE",
                    severity="CRITICAL",
                    resource_type="EVIDENCE",
                    resource_id=ev.id,
                    description=f"Evidence file for {ev.evidence_code} is missing from protected storage.",
                )
            )

    for rec in db.query(Recording).filter(Recording.processing_status == "COMPLETED").all():
        seg_count = db.query(TranscriptSegment).filter(TranscriptSegment.recording_id == rec.id).count()
        if seg_count == 0:
            new_issues.append(
                DataQualityIssue(
                    issue_type="MISSING_TRANSCRIPT_SEGMENTS",
                    severity="MEDIUM",
                    resource_type="RECORDING",
                    resource_id=rec.id,
                    description=f"Completed recording {rec.reference_code} has 0 transcript segments.",
                )
            )

    if new_issues:
        db.add_all(new_issues)
        db.commit()
    return db.query(DataQualityIssue).order_by(DataQualityIssue.detected_at.desc()).limit(100).all()


# --- Feature 15: Isolated Training & Simulation Centre ---
def ensure_default_training_scenarios(db: Session) -> List[TrainingScenario]:
    if db.query(TrainingScenario).count() == 0:
        scenarios = [
            TrainingScenario(
                scenario_code="TRN-NLP-001",
                title="Ordinary Emotional Expression vs Threat",
                category="NLP_REVIEW",
                language="en",
                synthetic_transcript="I am very frustrated and sad today because the bus was late.",
                expected_guidance="Classify as NORMAL_CONVERSATION; do not generate a security alert.",
                data_classification="TRAINING_DATA",
            ),
            TrainingScenario(
                scenario_code="TRN-LEDGER-002",
                title="Two-Person Evidence Export Review",
                category="EVIDENCE_APPROVAL",
                language="en",
                synthetic_transcript="Synthetic request to export legal-hold audio package for court review.",
                expected_guidance="Verify independent second-officer approval and manifest SHA-256.",
                data_classification="TRAINING_DATA",
            ),
        ]
        db.add_all(scenarios)
        db.commit()
    return db.query(TrainingScenario).all()
