"""Phase 25 automated tests: Tamper-Evident Evidence Ledger, Ed25519 checkpoints, custody transfers, and security."""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ed25519
from fastapi.testclient import TestClient

os.environ["DATABASE_URL"] = "sqlite:///./data/test_phase25_prison360.db"
os.environ["ASR_PROVIDER"] = "unavailable"
os.environ.pop("BOOTSTRAP_ADMIN_EMAIL", None)
os.environ.pop("BOOTSTRAP_ADMIN_PASSWORD", None)

from app.core.config import get_settings  # noqa: E402
from app.core.database import Base, SessionLocal, engine  # noqa: E402
from app.core.security import create_access_token, hash_password  # noqa: E402
from app.core.storage import get_storage_backend  # noqa: E402
from app.main import app  # noqa: E402
from app.models.entities import (  # noqa: E402
    EvidenceItem,
    EvidenceLedgerCheckpoint,
    EvidenceLedgerEvent,
    Prison,
    Role,
    User,
)
from app.services.evidence_ledger import (  # noqa: E402
    GENESIS_HASH,
    verify_chain_continuity,
    verify_checkpoint_signature,
)


def _gen_ed25519_pem() -> str:
    priv = ed25519.Ed25519PrivateKey.generate()
    return priv.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    ).decode("utf-8")


@pytest.fixture(scope="module")
def client():
    Base.metadata.drop_all(bind=engine)
    with TestClient(app) as c:
        yield c


def _tok(u: User) -> str:
    return create_access_token(u.id, u.role.code)


@pytest.fixture(scope="module")
def p25_data(client):
    db = SessionLocal()
    try:
        p1 = Prison(code="P25-A", name="P25 Prison A", location="BLR")
        p2 = Prison(code="P25-B", name="P25 Prison B", location="MYS")
        db.add_all([p1, p2])
        db.flush()

        def _u(email: str, name: str, role_code: str, prison_id: str | None) -> User:
            role = db.query(Role).filter(Role.code == role_code).first()
            u = User(
                email=email,
                full_name=name,
                password_hash=hash_password("StrongPass@2026"),
                role_id=role.id,
                prison_id=prison_id,
                is_active=True,
            )
            db.add(u)
            db.flush()
            return u

        off1 = _u("p25_off1@prison360.local", "P25 Officer 1", "OFFICER", p1.id)
        off1_b = _u("p25_off1b@prison360.local", "P25 Officer 1B", "OFFICER", p1.id)
        off2 = _u("p25_off2@prison360.local", "P25 Officer 2", "OFFICER", p2.id)
        admin = _u("p25_adm@prison360.local", "P25 Admin", "ADMIN", None)
        db.commit()

        return {
            "off1_id": off1.id,
            "off1_tok": _tok(off1),
            "off1b_id": off1_b.id,
            "off1b_tok": _tok(off1_b),
            "off2_tok": _tok(off2),
            "admin_tok": _tok(admin),
        }
    finally:
        db.close()


def test_ledger_upload_verify_checkpoint_and_key_rotation(client, p25_data):
    # 1. Upload evidence -> creates EVIDENCE_UPLOADED ledger event chained from genesis
    r_up = client.post(
        "/api/v1/evidence/upload",
        headers={"Authorization": f"Bearer {p25_data['off1_tok']}"},
        files={"file": ("report.txt", b"Chain of custody synthetic evidence payload", "text/plain")},
        data={"title": "P25 Evidence Doc", "evidence_type": "DOCUMENT"},
    )
    assert r_up.status_code == 201, r_up.text
    ev_id = r_up.json()["id"]

    # 2. Verify evidence -> VERIFIED + creates EVIDENCE_VERIFIED ledger event
    r_ver = client.get(
        f"/api/v1/evidence/{ev_id}/verify",
        headers={"Authorization": f"Bearer {p25_data['off1_tok']}"},
    )
    assert r_ver.status_code == 200
    assert r_ver.json()["verified"] is True
    assert r_ver.json()["outcome"] == "VERIFIED"

    r_led = client.get(
        f"/api/v1/evidence/{ev_id}/ledger",
        headers={"Authorization": f"Bearer {p25_data['off1_tok']}"},
    )
    assert r_led.status_code == 200
    events = r_led.json()
    assert len(events) >= 2
    assert events[0]["sequence_number"] == 1
    assert events[0]["previous_event_hash"] == GENESIS_HASH
    assert events[1]["previous_event_hash"] == events[0]["current_event_hash"]

    # 3. Signed Ed25519 checkpoint + key rotation preserving old public key verification
    settings = get_settings()
    orig_kid = settings.evidence_signing_key_id
    orig_pem = settings.evidence_signing_private_key_pem
    try:
        settings.evidence_signing_key_id = "rot-key-1"
        settings.evidence_signing_private_key_pem = _gen_ed25519_pem()
        cp1 = client.post(
            "/api/v1/evidence/ledger/checkpoints",
            headers={"Authorization": f"Bearer {p25_data['admin_tok']}"},
        )
        assert cp1.status_code == 201, cp1.text
        cp1_id = cp1.json()["id"]

        # Rotate to rot-key-2
        settings.evidence_signing_key_id = "rot-key-2"
        settings.evidence_signing_private_key_pem = _gen_ed25519_pem()
        cp2 = client.post(
            "/api/v1/evidence/ledger/checkpoints",
            headers={"Authorization": f"Bearer {p25_data['admin_tok']}"},
        )
        assert cp2.status_code == 201

        # Historical checkpoint signed with rot-key-1 must STILL verify!
        db = SessionLocal()
        try:
            c1_row = db.query(EvidenceLedgerCheckpoint).filter(EvidenceLedgerCheckpoint.id == cp1_id).first()
            ok, reason = verify_checkpoint_signature(db, c1_row)
            assert ok is True and reason == "VALID"
        finally:
            db.close()
    finally:
        settings.evidence_signing_key_id = orig_kid
        settings.evidence_signing_private_key_pem = orig_pem


def test_custody_transfer_workflow_and_isolation(client, p25_data):
    r_up = client.post(
        "/api/v1/evidence/upload",
        headers={"Authorization": f"Bearer {p25_data['off1_tok']}"},
        files={"file": ("custody.txt", b"Custody transfer evidence", "text/plain")},
        data={"title": "Custody Item", "evidence_type": "DOCUMENT"},
    )
    ev_id = r_up.json()["id"]

    # Initiate transfer from off1 -> off1b
    r_tr = client.post(
        f"/api/v1/evidence/{ev_id}/custody-transfers",
        headers={"Authorization": f"Bearer {p25_data['off1_tok']}"},
        json={"to_custodian_id": p25_data["off1b_id"], "reason": "Shift handover"},
    )
    assert r_tr.status_code == 201, r_tr.text
    tid = r_tr.json()["id"]

    # Cross-prison officer cannot view ledger or accept transfer -> 403
    assert (
        client.get(
            f"/api/v1/evidence/{ev_id}/ledger",
            headers={"Authorization": f"Bearer {p25_data['off2_tok']}"},
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/v1/evidence/custody-transfers/{tid}/accept",
            headers={"Authorization": f"Bearer {p25_data['off2_tok']}"},
            json={"remarks": "Unauthorized"},
        ).status_code
        == 403
    )

    # Designated recipient accepts transfer
    r_acc = client.post(
        f"/api/v1/evidence/custody-transfers/{tid}/accept",
        headers={"Authorization": f"Bearer {p25_data['off1b_tok']}"},
        json={"remarks": "Received intact"},
    )
    assert r_acc.status_code == 200
    assert r_acc.json()["status"] == "ACCEPTED"

    # Non-admin cannot create checkpoints or run admin verification
    assert (
        client.post(
            "/api/v1/evidence/ledger/checkpoints",
            headers={"Authorization": f"Bearer {p25_data['off1_tok']}"},
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/api/v1/admin/evidence-ledger/verify",
            headers={"Authorization": f"Bearer {p25_data['off1_tok']}"},
        ).status_code
        == 403
    )


def test_tamper_detection_modified_file_and_broken_chain(client, p25_data):
    r_up = client.post(
        "/api/v1/evidence/upload",
        headers={"Authorization": f"Bearer {p25_data['off1_tok']}"},
        files={"file": ("tamper.txt", b"Original untampered bytes", "text/plain")},
        data={"title": "Tamper Test", "evidence_type": "DOCUMENT"},
    )
    ev_id = r_up.json()["id"]

    # 1. Tamper stored file -> HASH_MISMATCH
    db = SessionLocal()
    try:
        item = db.query(EvidenceItem).filter(EvidenceItem.id == ev_id).first()
        file_path: Path = get_storage_backend().get_path(item.storage_key)
        file_path.write_bytes(b"TAMPERED BYTES")
    finally:
        db.close()

    r_bad = client.get(
        f"/api/v1/evidence/{ev_id}/verify",
        headers={"Authorization": f"Bearer {p25_data['off1_tok']}"},
    )
    assert r_bad.status_code == 200
    assert r_bad.json()["verified"] is False
    assert r_bad.json()["outcome"] == "HASH_MISMATCH"

    # 2. Tamper ledger event hash -> verify_chain_continuity detects CHAIN_BROKEN
    db = SessionLocal()
    try:
        ev = db.query(EvidenceLedgerEvent).filter(EvidenceLedgerEvent.evidence_id == ev_id).first()
        ev.current_event_hash = "f" * 64
        db.commit()
        valid, err, _ = verify_chain_continuity(db, "global")
        assert valid is False
        assert err is not None
    finally:
        db.close()
