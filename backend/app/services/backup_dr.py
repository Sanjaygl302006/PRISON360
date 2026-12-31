from __future__ import annotations

import hashlib
import io
import json
import os
import sqlite3
import tempfile
import threading
import time
import uuid
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.core.config import BACKEND_ROOT, get_settings
from app.core.storage import get_storage_backend
from app.models.entities import (
    BackupArtifact,
    BackupJob,
    BackupSchedule,
    BackupVerification,
    EvidenceApprovalPolicy,
    EvidenceItem,
    EvidenceLedgerEvent,
    Notification,
    RecoveryEvent,
    RestoreJob,
    SystemSetting,
    User,
)
from app.services.audit import record_audit_event

_BACKUP_LOCK = threading.RLock()
_MAX_ARCHIVE_UNCOMPRESSED_BYTES = 512 * 1024 * 1024  # 512 MB decompression bomb guard

DEFAULT_SCHEDULES = [
    {
        "name": "Daily Full System Backup",
        "frequency": "DAILY",
        "backup_type": "FULL",
        "categories": ["DATABASE", "EVIDENCE_FILES", "CONFIG_TEMPLATES", "AUDIT_LEDGER"],
        "retention_days": 14,
        "storage_destination": "LOCAL",
        "verification_enabled": True,
        "notify_on_failure": True,
        "is_enabled": True,
    },
    {
        "name": "Weekly Archival Backup",
        "frequency": "WEEKLY",
        "backup_type": "FULL",
        "categories": ["DATABASE", "EVIDENCE_FILES", "CONFIG_TEMPLATES", "AUDIT_LEDGER"],
        "retention_days": 60,
        "storage_destination": "LOCAL",
        "verification_enabled": True,
        "notify_on_failure": True,
        "is_enabled": True,
    },
    {
        "name": "Monthly Compliance Snapshot",
        "frequency": "MONTHLY",
        "backup_type": "FULL",
        "categories": ["DATABASE", "EVIDENCE_FILES", "CONFIG_TEMPLATES", "AUDIT_LEDGER"],
        "retention_days": 365,
        "storage_destination": "LOCAL",
        "verification_enabled": True,
        "notify_on_failure": True,
        "is_enabled": True,
    },
]


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _backup_root() -> Path:
    settings = get_settings()
    root = Path(settings.backup_storage_path)
    if not root.is_absolute():
        root = (BACKEND_ROOT / root).resolve()
    root.mkdir(parents=True, exist_ok=True)
    return root


def _derive_aes_key(secret: str) -> bytes:
    return hashlib.sha256(secret.encode("utf-8")).digest()


def encrypt_bytes_aes_gcm(plaintext: bytes, secret: str) -> bytes:
    key = _derive_aes_key(secret)
    nonce = os.urandom(12)
    ct = AESGCM(key).encrypt(nonce, plaintext, b"PRISON360-BACKUP-V1")
    return b"P360ENC1" + nonce + ct


def decrypt_bytes_aes_gcm(ciphertext: bytes, secret: str) -> bytes:
    if not ciphertext.startswith(b"P360ENC1") or len(ciphertext) < 21:
        raise ValueError("Invalid encrypted backup header.")
    nonce = ciphertext[8:20]
    ct = ciphertext[20:]
    key = _derive_aes_key(secret)
    return AESGCM(key).decrypt(nonce, ct, b"PRISON360-BACKUP-V1")


def _safe_zip_member_name(name: str) -> bool:
    if not name or name.startswith("/") or name.startswith("\\"):
        return False
    norm = Path(name).as_posix()
    if ".." in norm.split("/"):
        return False
    if ":" in norm:
        return False
    return True


def _log_recovery_event(
    db: Session,
    *,
    event_type: str,
    severity: str,
    description: str,
    related_job_id: Optional[str] = None,
) -> RecoveryEvent:
    ev = RecoveryEvent(
        event_type=event_type,
        severity=severity,
        description=description,
        related_job_id=related_job_id,
    )
    db.add(ev)
    return ev


def ensure_default_backup_schedules(db: Session) -> List[BackupSchedule]:
    existing = {s.name: s for s in db.query(BackupSchedule).all()}
    created = False
    now = _utcnow()
    for spec in DEFAULT_SCHEDULES:
        if spec["name"] not in existing:
            delta = timedelta(days=1 if spec["frequency"] == "DAILY" else 7 if spec["frequency"] == "WEEKLY" else 30)
            row = BackupSchedule(**spec, next_run_at=now + delta)
            db.add(row)
            existing[spec["name"]] = row
            created = True
    if created:
        db.flush()
    return list(existing.values())


def _safe_config_template() -> Dict[str, Any]:
    settings = get_settings()
    return {
        "app_name": settings.app_name,
        "app_env": settings.app_env,
        "storage_backend": settings.storage_backend,
        "retention_days_default": settings.retention_days_default,
        "asr_provider": settings.asr_provider,
        "whisper_model_size": settings.whisper_model_size,
        "semantic_search_enabled": settings.semantic_search_enabled,
        "diarization_enabled": settings.diarization_enabled,
        "mfa_enabled": settings.mfa_enabled,
        "backup_rpo_minutes": settings.backup_rpo_minutes,
        "backup_rto_minutes": settings.backup_rto_minutes,
        "secrets_included": False,
    }


def create_backup(
    db: Session,
    *,
    actor: Optional[User],
    backup_type: str = "FULL",
    trigger_mode: str = "MANUAL",
    retention_days: Optional[int] = None,
    encryption_key: Optional[str] = None,
    schedule_id: Optional[str] = None,
    ip_address: Optional[str] = None,
) -> tuple[BackupJob, BackupArtifact]:
    settings = get_settings()
    effective_key = encryption_key if encryption_key is not None else settings.backup_encryption_key
    ret_days = max(1, int(retention_days or settings.backup_default_retention_days or 30))

    if not _BACKUP_LOCK.acquire(blocking=False):
        raise HTTPException(status_code=409, detail="Another backup job is already running.")

    job: Optional[BackupJob] = None
    try:
        active = db.query(BackupJob).filter(BackupJob.status == "RUNNING").first()
        if active:
            raise HTTPException(status_code=409, detail=f"Backup job {active.backup_name} is already running.")

        now = _utcnow()
        backup_name = f"BKP-{now.strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:6].upper()}"
        job = BackupJob(
            backup_name=backup_name,
            backup_type=backup_type,
            trigger_mode=trigger_mode,
            schedule_id=schedule_id,
            status="RUNNING",
            created_by_id=actor.id if actor else None,
            created_by_name=actor.full_name if actor else "Automated Scheduler",
            started_at=now,
        )
        db.add(job)
        db.flush()

        file_inventory: List[Dict[str, Any]] = []
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            def add_entry(arc_path: str, data: bytes) -> None:
                sha = hashlib.sha256(data).hexdigest()
                zf.writestr(arc_path, data)
                file_inventory.append({"path": arc_path, "size_bytes": len(data), "sha256": sha})

            # 1. Database snapshot (SQLite online backup API; sanitized JSON snapshot for Postgres)
            if settings.is_sqlite:
                db_path_str = settings.database_url.replace("sqlite:///", "", 1)
                db_path = Path(db_path_str)
                if db_path.exists():
                    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as tmp:
                        tmp_path = Path(tmp.name)
                    try:
                        src_conn = sqlite3.connect(str(db_path))
                        dst_conn = sqlite3.connect(str(tmp_path))
                        src_conn.backup(dst_conn)
                        dst_conn.close()
                        src_conn.close()
                        add_entry("database/prison360.db", tmp_path.read_bytes())
                    finally:
                        tmp_path.unlink(missing_ok=True)
            else:
                # Non-secret logical snapshot metadata for PostgreSQL deployments
                policies = [
                    {"action_type": p.action_type, "requires_dual_approval": p.requires_dual_approval}
                    for p in db.query(EvidenceApprovalPolicy).all()
                ]
                add_entry("database/pg_logical_metadata.json", json.dumps({"policies": policies}, indent=2).encode("utf-8"))

            # 2. Evidence & audio files from protected storage
            storage = get_storage_backend()
            for item in db.query(EvidenceItem).all():
                p = storage.get_path(item.storage_key)
                if p.exists() and p.is_file():
                    safe_rel = f"evidence/{item.evidence_code}_{Path(item.original_filename).name}"
                    add_entry(safe_rel, p.read_bytes())

            # 3. Sanitized config templates (zero secrets)
            add_entry("config/config_template.json", json.dumps(_safe_config_template(), indent=2).encode("utf-8"))

            # 4. Governance & ledger metadata
            ledger_rows = [
                {
                    "id": e.id,
                    "evidence_id": e.evidence_id,
                    "event_type": e.event_type,
                    "sequence_number": e.sequence_number,
                    "current_event_hash": e.current_event_hash,
                }
                for e in db.query(EvidenceLedgerEvent).limit(5000).all()
            ]
            add_entry("metadata/evidence_ledger_index.json", json.dumps(ledger_rows, indent=2).encode("utf-8"))

            manifest = {
                "backup_id": job.id,
                "backup_name": backup_name,
                "backup_type": backup_type,
                "created_at": now.isoformat(),
                "database_identifier": "sqlite" if settings.is_sqlite else "postgresql",
                "app_version": "28.0.0",
                "included_categories": ["DATABASE", "EVIDENCE_FILES", "CONFIG_TEMPLATES", "AUDIT_LEDGER"],
                "file_inventory": file_inventory,
                "encryption_metadata": {
                    "encrypted": bool(effective_key),
                    "algorithm": "AES-256-GCM" if effective_key else "NONE",
                    "key_id": "env:BACKUP_ENCRYPTION_KEY" if effective_key else "",
                },
                "retention_expires_at": (now + timedelta(days=ret_days)).isoformat(),
                "completion_status": "COMPLETED",
            }
            zf.writestr("manifest.json", json.dumps(manifest, indent=2).encode("utf-8"))

        raw_archive = buf.getvalue()
        is_encrypted = bool(effective_key)
        final_bytes = encrypt_bytes_aes_gcm(raw_archive, effective_key) if effective_key else raw_archive
        ext = ".zip.enc" if is_encrypted else ".zip"
        filename = f"{backup_name}{ext}"
        dest_path = _backup_root() / filename
        dest_path.write_bytes(final_bytes)
        artifact_sha = hashlib.sha256(final_bytes).hexdigest()

        artifact = BackupArtifact(
            backup_job_id=job.id,
            storage_destination="LOCAL",
            storage_reference=filename,
            file_size_bytes=len(final_bytes),
            sha256_checksum=artifact_sha,
            encryption_algorithm="AES-256-GCM" if is_encrypted else "NONE",
            is_encrypted=is_encrypted,
            key_id="env:BACKUP_ENCRYPTION_KEY" if is_encrypted else "",
            manifest_json=manifest,
            verification_status="PENDING",
            retention_expires_at=now + timedelta(days=ret_days),
        )
        db.add(artifact)
        job.status = "COMPLETED"
        job.completed_at = _utcnow()
        _log_recovery_event(
            db,
            event_type="BACKUP_COMPLETED",
            severity="INFO",
            description=f"Backup {backup_name} created ({len(final_bytes)} bytes, encrypted={is_encrypted}).",
            related_job_id=job.id,
        )
        if actor:
            record_audit_event(
                db,
                action="BACKUP_CREATED",
                resource_type="BACKUP",
                resource_id=job.id,
                actor=actor,
                details={"backup_name": backup_name, "encrypted": is_encrypted, "size_bytes": len(final_bytes)},
                ip_address=ip_address,
            )
        db.commit()
        db.refresh(job)
        db.refresh(artifact)
        return job, artifact
    except HTTPException:
        raise
    except Exception as exc:
        if job is not None:
            job.status = "FAILED"
            job.completed_at = _utcnow()
            job.last_error_summary = str(exc)
            _log_recovery_event(
                db,
                event_type="BACKUP_FAILED",
                severity="HIGH",
                description=f"Backup {job.backup_name} failed: {exc}",
                related_job_id=job.id,
            )
            db.commit()
        raise HTTPException(status_code=500, detail=f"Backup failed: {exc}") from exc
    finally:
        _BACKUP_LOCK.release()


def verify_backup_artifact(
    db: Session,
    *,
    artifact_id: str,
    actor: Optional[User],
    encryption_key: Optional[str] = None,
    ip_address: Optional[str] = None,
) -> BackupVerification:
    artifact = db.query(BackupArtifact).filter(BackupArtifact.id == artifact_id).first()
    if not artifact:
        raise HTTPException(status_code=404, detail="Backup artifact not found.")
    job = db.query(BackupJob).filter(BackupJob.id == artifact.backup_job_id).first()

    settings = get_settings()
    effective_key = encryption_key if encryption_key is not None else settings.backup_encryption_key
    file_path = (_backup_root() / Path(artifact.storage_reference).name).resolve()

    errors: List[str] = []
    checked_files = 0

    if not file_path.exists():
        errors.append("Backup archive file is missing from storage.")
    else:
        raw = file_path.read_bytes()
        actual_sha = hashlib.sha256(raw).hexdigest()
        if actual_sha != artifact.sha256_checksum:
            errors.append("Archive SHA-256 checksum mismatch (tampered or corrupted).")
        else:
            zip_bytes = raw
            if artifact.is_encrypted:
                if not effective_key:
                    errors.append("Encryption key is unavailable; backup cannot be decrypted or verified.")
                else:
                    try:
                        zip_bytes = decrypt_bytes_aes_gcm(raw, effective_key)
                    except Exception as exc:
                        errors.append(f"Backup decryption failed: {exc}")

            if not errors:
                try:
                    with zipfile.ZipFile(io.BytesIO(zip_bytes), "r") as zf:
                        total_uncompressed = sum(info.file_size for info in zf.infolist())
                        if total_uncompressed > _MAX_ARCHIVE_UNCOMPRESSED_BYTES:
                            errors.append("Archive exceeds maximum safe uncompressed size limit.")
                        for info in zf.infolist():
                            if not _safe_zip_member_name(info.filename):
                                errors.append(f"Unsafe archive entry path detected: {info.filename}")
                                break
                        if not errors:
                            if "manifest.json" not in zf.namelist():
                                errors.append("manifest.json missing from archive.")
                            else:
                                manifest = json.loads(zf.read("manifest.json").decode("utf-8"))
                                for entry in manifest.get("file_inventory", []):
                                    arc_p = entry.get("path", "")
                                    if arc_p not in zf.namelist():
                                        errors.append(f"Missing file in archive: {arc_p}")
                                    else:
                                        data = zf.read(arc_p)
                                        if hashlib.sha256(data).hexdigest() != entry.get("sha256"):
                                            errors.append(f"Checksum mismatch for archived file: {arc_p}")
                                        else:
                                            checked_files += 1
                except zipfile.BadZipFile:
                    errors.append("Corrupted or incomplete ZIP archive.")

    passed = len(errors) == 0
    ver = BackupVerification(
        backup_artifact_id=artifact.id,
        verification_result="PASSED" if passed else "FAILED",
        verification_details={"checked_files": checked_files, "errors": errors},
        verified_by_id=actor.id if actor else None,
        verified_by_name=actor.full_name if actor else "Verification Service",
    )
    db.add(ver)
    artifact.verification_status = "VERIFIED" if passed else "FAILED"
    if job:
        job.status = "VERIFIED" if passed else "CORRUPTED"

    _log_recovery_event(
        db,
        event_type="BACKUP_VERIFIED" if passed else "BACKUP_VERIFICATION_FAILED",
        severity="INFO" if passed else "CRITICAL",
        description=(
            f"Backup verification {'PASSED' if passed else 'FAILED'} ({checked_files} files checked)."
            + (f" Errors: {'; '.join(errors)}" if errors else "")
        ),
        related_job_id=artifact.backup_job_id,
    )
    if actor:
        record_audit_event(
            db,
            action="BACKUP_VERIFIED" if passed else "BACKUP_VERIFICATION_FAILED",
            resource_type="BACKUP_ARTIFACT",
            resource_id=artifact.id,
            actor=actor,
            details={"result": ver.verification_result, "errors": errors},
            ip_address=ip_address,
        )
    db.commit()
    db.refresh(ver)
    return ver


def create_restore_request(
    db: Session,
    *,
    artifact_id: str,
    restore_target: str,
    recovery_reason: str,
    expected_scope: str,
    actor: User,
    target_path_label: str = "isolated-recovery-target",
    ip_address: Optional[str] = None,
) -> RestoreJob:
    if restore_target not in {"ISOLATED_SANDBOX", "STAGING", "PRODUCTION"}:
        raise HTTPException(status_code=400, detail="Invalid restore_target.")
    artifact = db.query(BackupArtifact).filter(BackupArtifact.id == artifact_id).first()
    if not artifact:
        raise HTTPException(status_code=404, detail="Backup artifact not found.")
    if artifact.verification_status != "VERIFIED":
        raise HTTPException(
            status_code=409,
            detail=f"Backup artifact must be VERIFIED before restoration (current: {artifact.verification_status}).",
        )
    if artifact.is_encrypted and not get_settings().backup_encryption_key:
        raise HTTPException(status_code=409, detail="Required backup recovery key is not configured.")

    code = f"RST-{_utcnow().strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"
    rj = RestoreJob(
        restore_code=code,
        backup_artifact_id=artifact.id,
        restore_target=restore_target,
        target_path_label=target_path_label,
        recovery_reason=recovery_reason.strip(),
        expected_scope=expected_scope,
        requested_by_id=actor.id,
        requested_by_name=actor.full_name,
        status="PENDING_APPROVAL",
    )
    db.add(rj)
    db.flush()
    _log_recovery_event(
        db,
        event_type="RESTORE_REQUESTED",
        severity="HIGH" if restore_target == "PRODUCTION" else "MEDIUM",
        description=f"Restore {code} requested for target {restore_target} by {actor.full_name}.",
        related_job_id=rj.id,
    )
    record_audit_event(
        db,
        action="RESTORE_REQUESTED",
        resource_type="RESTORE_JOB",
        resource_id=rj.id,
        actor=actor,
        details={"restore_code": code, "restore_target": restore_target, "artifact_id": artifact.id},
        ip_address=ip_address,
    )
    db.commit()
    db.refresh(rj)
    return rj


def approve_and_execute_restore(
    db: Session,
    *,
    restore_id: str,
    approver: User,
    remarks: str = "",
    isolated_target_dir: Optional[Path] = None,
    encryption_key: Optional[str] = None,
    ip_address: Optional[str] = None,
) -> RestoreJob:
    rj = db.query(RestoreJob).filter(RestoreJob.id == restore_id).first()
    if not rj:
        raise HTTPException(status_code=404, detail="Restore job not found.")
    if rj.status != "PENDING_APPROVAL":
        raise HTTPException(status_code=409, detail=f"Restore job is already {rj.status}.")
    if rj.requested_by_id == approver.id:
        raise HTTPException(status_code=403, detail="Self-approval of disaster recovery restore is prohibited.")

    artifact = db.query(BackupArtifact).filter(BackupArtifact.id == rj.backup_artifact_id).first()
    if not artifact or artifact.verification_status != "VERIFIED":
        raise HTTPException(status_code=409, detail="Backup artifact is not verified.")

    # Re-verify integrity immediately before restore
    ver = verify_backup_artifact(db, artifact_id=artifact.id, actor=approver, encryption_key=encryption_key, ip_address=ip_address)
    if ver.verification_result != "PASSED":
        rj.status = "FAILED"
        rj.error_summary = "Pre-restore integrity verification failed."
        db.commit()
        raise HTTPException(status_code=409, detail=rj.error_summary)

    # Pre-restore safeguard snapshot for PRODUCTION
    if rj.restore_target == "PRODUCTION":
        _, pre_art = create_backup(
            db,
            actor=approver,
            backup_type="PRE_RESTORE",
            trigger_mode="MANUAL",
            encryption_key=encryption_key,
            ip_address=ip_address,
        )
        rj.pre_restore_snapshot_id = pre_art.id

    t0 = time.monotonic()
    rj.approved_by_id = approver.id
    rj.approved_by_name = approver.full_name
    rj.approval_remarks = (remarks or "Approved for recovery execution.").strip()
    rj.status = "RESTORING"
    rj.started_at = _utcnow()
    db.flush()

    settings = get_settings()
    effective_key = encryption_key if encryption_key is not None else settings.backup_encryption_key
    archive_path = (_backup_root() / Path(artifact.storage_reference).name).resolve()

    try:
        raw = archive_path.read_bytes()
        zip_bytes = decrypt_bytes_aes_gcm(raw, effective_key) if artifact.is_encrypted else raw

        target_dir = isolated_target_dir or (_backup_root() / "restored_sandboxes" / rj.restore_code)
        target_dir.mkdir(parents=True, exist_ok=True)

        restored_files = 0
        db_integrity = "SKIPPED"
        with zipfile.ZipFile(io.BytesIO(zip_bytes), "r") as zf:
            for info in zf.infolist():
                if not _safe_zip_member_name(info.filename):
                    raise ValueError(f"Unsafe path in backup archive: {info.filename}")
                dest = (target_dir / info.filename).resolve()
                if not str(dest).startswith(str(target_dir.resolve())):
                    raise ValueError("Path traversal attempt blocked during extraction.")
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(zf.read(info.filename))
                restored_files += 1

        restored_db = target_dir / "database" / "prison360.db"
        if restored_db.exists():
            conn = sqlite3.connect(str(restored_db))
            res = conn.execute("PRAGMA integrity_check").fetchone()
            conn.close()
            db_integrity = str(res[0]) if res else "FAILED"
            if db_integrity.lower() != "ok":
                raise ValueError(f"Restored SQLite integrity check failed: {db_integrity}")

        rj.status = "COMPLETED"
        rj.completed_at = _utcnow()
        rj.duration_seconds = round(time.monotonic() - t0, 3)
        rj.recovery_result = {
            "restored_files": restored_files,
            "db_integrity": db_integrity,
            "target": rj.restore_target,
            "isolated_output": rj.restore_target != "PRODUCTION",
        }
        _log_recovery_event(
            db,
            event_type="RESTORE_COMPLETED",
            severity="INFO",
            description=f"Restore {rj.restore_code} completed in {rj.duration_seconds}s ({restored_files} files).",
            related_job_id=rj.id,
        )
        record_audit_event(
            db,
            action="RESTORE_COMPLETED",
            resource_type="RESTORE_JOB",
            resource_id=rj.id,
            actor=approver,
            details=rj.recovery_result,
            ip_address=ip_address,
        )
        db.commit()
        db.refresh(rj)
        return rj
    except Exception as exc:
        rj.status = "FAILED"
        rj.completed_at = _utcnow()
        rj.duration_seconds = round(time.monotonic() - t0, 3)
        rj.error_summary = str(exc)
        _log_recovery_event(
            db,
            event_type="RESTORE_FAILED",
            severity="CRITICAL",
            description=f"Restore {rj.restore_code} failed: {exc}",
            related_job_id=rj.id,
        )
        db.commit()
        db.refresh(rj)
        raise HTTPException(status_code=500, detail=f"Restore failed: {exc}") from exc
