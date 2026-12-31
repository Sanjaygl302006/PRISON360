"""Tamper-Evident Evidence Ledger, SHA-256 Hash Chain, Ed25519 Checkpoints & Verification."""

from __future__ import annotations

import base64
import hashlib
import json
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ed25519
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.storage import get_storage_backend
from app.models.entities import (
    EvidenceCustodyEvent,
    EvidenceItem,
    EvidenceLedgerCheckpoint,
    EvidenceLedgerEvent,
    EvidenceSigningKey,
    EvidenceVerificationRun,
    Incident,
)

GENESIS_HASH = "0" * 64
SCHEMA_VERSION = "1.0"
VALID_LEDGER_EVENT_TYPES = {
    "EVIDENCE_CREATED",
    "EVIDENCE_UPLOADED",
    "EVIDENCE_VERIFIED",
    "EVIDENCE_ACCESSED",
    "EVIDENCE_EXPORTED",
    "EVIDENCE_ANNOTATED",
    "EVIDENCE_CORRECTED",
    "EVIDENCE_TRANSFERRED",
    "EVIDENCE_REVIEWED",
    "EVIDENCE_ARCHIVED",
}

_ledger_lock = threading.Lock()


class SigningKeyUnavailableError(RuntimeError):
    """Raised when Ed25519 private signing key is not configured."""


def canonical_json(obj: Any) -> str:
    """Deterministic canonical JSON serialization (sorted keys, compact separators, UTF-8)."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def compute_metadata_hash(metadata: Dict[str, Any]) -> str:
    return hashlib.sha256(canonical_json(metadata).encode("utf-8")).hexdigest()


def compute_event_hash(canonical_payload: Dict[str, Any], previous_event_hash: str) -> str:
    material = f"{canonical_json(canonical_payload)}{previous_event_hash}".encode("utf-8")
    return hashlib.sha256(material).hexdigest()


def _load_private_signing_key() -> Tuple[str, ed25519.Ed25519PrivateKey]:
    settings = get_settings()
    key_id = (settings.evidence_signing_key_id or "prison360-key-1").strip()
    pem_text = (settings.evidence_signing_private_key_pem or "").strip()
    if not pem_text and settings.evidence_signing_key_path:
        p = Path(settings.evidence_signing_key_path)
        if p.is_file():
            pem_text = p.read_text(encoding="utf-8").strip()
    if not pem_text:
        raise SigningKeyUnavailableError(
            "Ed25519 signing private key is not configured (set EVIDENCE_SIGNING_PRIVATE_KEY_PEM or EVIDENCE_SIGNING_KEY_PATH)."
        )
    # Support escaped \n in env vars
    pem_text = pem_text.replace("\\n", "\n")
    key = serialization.load_pem_private_key(pem_text.encode("utf-8"), password=None)
    if not isinstance(key, ed25519.Ed25519PrivateKey):
        raise SigningKeyUnavailableError("Configured signing key is not an Ed25519 private key.")
    return key_id, key


def register_public_key_if_needed(db: Session, key_id: str, priv_key: ed25519.Ed25519PrivateKey) -> EvidenceSigningKey:
    pub_pem = (
        priv_key.public_key()
        .public_bytes(encoding=serialization.Encoding.PEM, format=serialization.PublicFormat.SubjectPublicKeyInfo)
        .decode("utf-8")
    )
    existing = db.query(EvidenceSigningKey).filter(EvidenceSigningKey.key_id == key_id).first()
    if existing:
        return existing
    # Retire previous active keys when a new key_id is introduced (preserving historical public keys)
    db.query(EvidenceSigningKey).filter(EvidenceSigningKey.is_active == True).update(  # noqa: E712
        {"is_active": False, "retired_at": datetime.now(timezone.utc)}
    )
    row = EvidenceSigningKey(key_id=key_id, algorithm="Ed25519", public_key_pem=pub_pem, is_active=True)
    db.add(row)
    db.flush()
    return row


def append_ledger_event(
    db: Session,
    *,
    evidence_id: str,
    event_type: str,
    actor_id: Optional[str],
    prison_id: Optional[str],
    content_hash: Optional[str] = None,
    metadata: Optional[Dict[str, Any]] = None,
    ledger_scope: str = "global",
) -> EvidenceLedgerEvent:
    """Append a hash-chained event safely under a concurrency lock."""
    ev_type = event_type.strip().upper()
    if ev_type not in VALID_LEDGER_EVENT_TYPES:
        raise ValueError(f"Unsupported ledger event type '{ev_type}'.")

    meta = metadata or {}
    meta_hash = compute_metadata_hash(meta)
    ev_id = str(uuid.uuid4())
    ev_ts = datetime.now(timezone.utc).isoformat()

    with _ledger_lock:
        last = (
            db.query(EvidenceLedgerEvent)
            .filter(EvidenceLedgerEvent.ledger_scope == ledger_scope)
            .order_by(EvidenceLedgerEvent.sequence_number.desc())
            .first()
        )
        next_seq = (last.sequence_number + 1) if last else 1
        prev_hash = last.current_event_hash if last else GENESIS_HASH

        payload = {
            "event_id": ev_id,
            "ledger_scope": ledger_scope,
            "sequence_number": next_seq,
            "evidence_id": evidence_id,
            "event_type": ev_type,
            "actor_id": actor_id or "",
            "prison_id": prison_id or "",
            "event_timestamp": ev_ts,
            "content_hash": content_hash or "",
            "metadata_hash": meta_hash,
            "schema_version": SCHEMA_VERSION,
        }
        cur_hash = compute_event_hash(payload, prev_hash)
        row = EvidenceLedgerEvent(
            id=ev_id,
            ledger_scope=ledger_scope,
            sequence_number=next_seq,
            evidence_id=evidence_id,
            event_type=ev_type,
            actor_id=actor_id,
            prison_id=prison_id,
            event_timestamp=ev_ts,
            previous_event_hash=prev_hash,
            current_event_hash=cur_hash,
            content_hash=content_hash,
            metadata_hash=meta_hash,
            schema_version=SCHEMA_VERSION,
            signature_metadata={},
            payload_snapshot=payload,
        )
        db.add(row)
        db.flush()
        return row


def create_signed_checkpoint(
    db: Session,
    created_by_id: Optional[str] = None,
    ledger_scope: str = "global",
) -> EvidenceLedgerCheckpoint:
    """Sign the latest ledger tip with Ed25519 and persist the checkpoint."""
    key_id, priv_key = _load_private_signing_key()
    register_public_key_if_needed(db, key_id, priv_key)

    last = (
        db.query(EvidenceLedgerEvent)
        .filter(EvidenceLedgerEvent.ledger_scope == ledger_scope)
        .order_by(EvidenceLedgerEvent.sequence_number.desc())
        .first()
    )
    highest_seq = last.sequence_number if last else 0
    latest_hash = last.current_event_hash if last else GENESIS_HASH

    cp_payload = {
        "ledger_scope": ledger_scope,
        "highest_sequence": highest_seq,
        "latest_event_hash": latest_hash,
        "key_id": key_id,
    }
    sig_bytes = priv_key.sign(canonical_json(cp_payload).encode("utf-8"))
    sig_b64 = base64.b64encode(sig_bytes).decode("ascii")

    cp = EvidenceLedgerCheckpoint(
        ledger_scope=ledger_scope,
        highest_sequence=highest_seq,
        latest_event_hash=latest_hash,
        key_id=key_id,
        signature_algorithm="Ed25519",
        signature=sig_b64,
        created_by_id=created_by_id,
    )
    db.add(cp)
    db.flush()
    return cp


def verify_checkpoint_signature(db: Session, cp: EvidenceLedgerCheckpoint) -> Tuple[bool, str]:
    """Verify a checkpoint's Ed25519 signature against its historical public key."""
    key_row = db.query(EvidenceSigningKey).filter(EvidenceSigningKey.key_id == cp.key_id).first()
    if not key_row:
        return False, "PUBLIC_KEY_MISSING"
    try:
        pub = serialization.load_pem_public_key(key_row.public_key_pem.encode("utf-8"))
        if not isinstance(pub, ed25519.Ed25519PublicKey):
            return False, "INVALID_KEY_TYPE"
        cp_payload = {
            "ledger_scope": cp.ledger_scope,
            "highest_sequence": cp.highest_sequence,
            "latest_event_hash": cp.latest_event_hash,
            "key_id": cp.key_id,
        }
        pub.verify(base64.b64decode(cp.signature), canonical_json(cp_payload).encode("utf-8"))
        return True, "VALID"
    except Exception:
        return False, "SIGNATURE_INVALID"


def verify_chain_continuity(db: Session, ledger_scope: str = "global") -> Tuple[bool, Optional[str], int]:
    """Verify monotonic sequences and SHA-256 links across all events in a scope."""
    events = (
        db.query(EvidenceLedgerEvent)
        .filter(EvidenceLedgerEvent.ledger_scope == ledger_scope)
        .order_by(EvidenceLedgerEvent.sequence_number.asc())
        .all()
    )
    expected_prev = GENESIS_HASH
    expected_seq = 1
    for ev in events:
        if ev.sequence_number != expected_seq:
            return False, f"Sequence gap at {ev.sequence_number} (expected {expected_seq})", len(events)
        if ev.previous_event_hash != expected_prev:
            return False, f"Previous hash mismatch at sequence {ev.sequence_number}", len(events)
        payload = {
            "event_id": ev.id,
            "ledger_scope": ev.ledger_scope,
            "sequence_number": ev.sequence_number,
            "evidence_id": ev.evidence_id,
            "event_type": ev.event_type,
            "actor_id": ev.actor_id or "",
            "prison_id": ev.prison_id or "",
            "event_timestamp": ev.event_timestamp,
            "content_hash": ev.content_hash or "",
            "metadata_hash": ev.metadata_hash,
            "schema_version": ev.schema_version,
        }
        recomputed = compute_event_hash(payload, ev.previous_event_hash)
        if recomputed != ev.current_event_hash:
            return False, f"Event hash mismatch at sequence {ev.sequence_number}", len(events)
        expected_prev = ev.current_event_hash
        expected_seq += 1
    return True, None, len(events)


def verify_evidence_integrity(
    db: Session,
    item: EvidenceItem,
    checked_by_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Run full file + hash-chain + checkpoint + reference verification for an EvidenceItem."""
    settings = get_settings()
    storage = get_storage_backend()

    file_exists = storage.exists(item.storage_key)
    current_sha256 = storage.compute_sha256(item.storage_key) if file_exists else None
    hash_matches = bool(current_sha256 and current_sha256.lower() == item.sha256_checksum.lower())

    chain_valid, chain_err, total_chain_events = verify_chain_continuity(db, "global")
    item_events = (
        db.query(EvidenceLedgerEvent)
        .filter(EvidenceLedgerEvent.evidence_id == item.id)
        .order_by(EvidenceLedgerEvent.sequence_number.asc())
        .all()
    )
    custody_count = db.query(EvidenceCustodyEvent).filter(EvidenceCustodyEvent.evidence_id == item.id).count()
    incident_valid = True
    if item.incident_id:
        incident_valid = db.query(Incident).filter(Incident.id == item.incident_id).first() is not None

    latest_cp = (
        db.query(EvidenceLedgerCheckpoint)
        .filter(EvidenceLedgerCheckpoint.ledger_scope == "global")
        .order_by(EvidenceLedgerCheckpoint.highest_sequence.desc())
        .first()
    )
    cp_valid: Optional[bool] = None
    cp_reason = "NO_CHECKPOINT"
    if latest_cp:
        cp_valid, cp_reason = verify_checkpoint_signature(db, latest_cp)

    if not file_exists or not current_sha256:
        outcome = "EVIDENCE_MISSING"
    elif not hash_matches:
        outcome = "HASH_MISMATCH"
    elif not chain_valid:
        outcome = "CHAIN_BROKEN"
    elif latest_cp and cp_valid is False:
        outcome = "VERIFICATION_INCOMPLETE" if cp_reason == "PUBLIC_KEY_MISSING" else "SIGNATURE_INVALID"
    elif not item_events or not incident_valid:
        outcome = "VERIFICATION_INCOMPLETE"
    elif settings.evidence_require_checkpoint_verification and not latest_cp:
        outcome = "CHECKPOINT_MISSING"
    else:
        outcome = "VERIFIED"

    run = EvidenceVerificationRun(
        evidence_id=item.id,
        outcome=outcome,
        details={
            "file_exists": file_exists,
            "hash_matches": hash_matches,
            "chain_valid": chain_valid,
            "chain_error": chain_err,
            "item_ledger_events": len(item_events),
            "total_chain_events": total_chain_events,
            "checkpoint_present": latest_cp is not None,
            "checkpoint_valid": cp_valid,
            "checkpoint_reason": cp_reason,
            "custody_events": custody_count,
            "incident_valid": incident_valid,
        },
        checked_by_id=checked_by_id,
    )
    db.add(run)
    db.flush()

    return {
        "verified": outcome == "VERIFIED",
        "outcome": outcome,
        "expected_sha256": item.sha256_checksum,
        "current_sha256": current_sha256,
        "chain_valid": chain_valid,
        "chain_error": chain_err,
        "ledger_events_count": len(item_events),
        "checkpoint_id": latest_cp.id if latest_cp else None,
        "checkpoint_valid": cp_valid,
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "note": (
            "File SHA-256 and cryptographic ledger verified."
            if outcome == "VERIFIED"
            else f"Verification outcome: {outcome}."
        ),
    }
