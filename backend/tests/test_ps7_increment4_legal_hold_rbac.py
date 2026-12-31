"""PS 7 Increment 4 tests: Block deletion under legal hold / open incident & enforce transcripts:correct."""

from __future__ import annotations

import io
import os
import wave

import pytest
from fastapi.testclient import TestClient

os.environ["DATABASE_URL"] = "sqlite:///./data/test_ps7_inc4_prison360.db"
os.environ["ASR_PROVIDER"] = "unavailable"
os.environ.pop("BOOTSTRAP_ADMIN_EMAIL", None)
os.environ.pop("BOOTSTRAP_ADMIN_PASSWORD", None)

from app.core.database import Base, SessionLocal, engine  # noqa: E402
from app.core.security import create_access_token, hash_password  # noqa: E402
from app.main import app  # noqa: E402
from app.models.entities import EvidenceItem, Incident, Prison, Role, TranscriptSegment, User  # noqa: E402


def _wav_bytes() -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(16000)
        wf.writeframes(b"\x01\x00" * 8000)
    return buf.getvalue()


@pytest.fixture(scope="module")
def client():
    Base.metadata.drop_all(bind=engine)
    with TestClient(app) as c:
        yield c
    Base.metadata.drop_all(bind=engine)


def test_block_deletion_under_legal_hold_and_open_incident_and_transcripts_correct_rbac(client):
    db = SessionLocal()
    try:
        r_admin = db.query(Role).filter(Role.code == "ADMIN").first()
        r_viewer = Role(code="VIEWER_ONLY", name="Viewer Only", permissions=["recordings:view"])
        r_corrector = Role(code="CORRECTOR", name="Corrector", permissions=["recordings:view", "transcripts:correct"])
        db.add_all([r_viewer, r_corrector])
        db.flush()

        p_a = Prison(code="KA-BLR-INC4", name="Bengaluru Central INC4", location="Bengaluru")
        db.add(p_a)
        db.flush()

        u_admin = User(email="admin.inc4@prison360.gov.in", full_name="Admin INC4", password_hash=hash_password("StrongPass@2026"), role_id=r_admin.id, is_active=True)
        u_view = User(email="view.inc4@prison360.gov.in", full_name="Viewer INC4", password_hash=hash_password("StrongPass@2026"), role_id=r_viewer.id, prison_id=p_a.id, is_active=True)
        u_corr = User(email="corr.inc4@prison360.gov.in", full_name="Corrector INC4", password_hash=hash_password("StrongPass@2026"), role_id=r_corrector.id, prison_id=p_a.id, is_active=True)
        db.add_all([u_admin, u_view, u_corr])
        db.commit()

        h_admin = {"Authorization": f"Bearer {create_access_token(u_admin.id, r_admin.code)}"}
        h_view = {"Authorization": f"Bearer {create_access_token(u_view.id, r_viewer.code)}"}
        h_corr = {"Authorization": f"Bearer {create_access_token(u_corr.id, r_corrector.code)}"}
        prison_id = p_a.id
    finally:
        db.close()

    # Upload recording
    up = client.post(
        "/api/v1/recordings/upload",
        headers=h_admin,
        data={"prison_id": prison_id, "manual_transcript": "Routine check."},
        files={"file": ("inc4.wav", _wav_bytes(), "audio/wav")},
    )
    assert up.status_code in (200, 201), up.text
    rec_id = up.json()["id"]
    seg_id = up.json()["segments"][0]["id"]

    # 1. transcripts:correct RBAC check
    deny_corr = client.post(
        f"/api/v1/transcripts/segments/{seg_id}/corrections",
        headers=h_view,
        json={"corrected_text": "Routine check verified.", "reason": "Test RBAC"},
    )
    assert deny_corr.status_code == 403

    ok_corr = client.post(
        f"/api/v1/transcripts/segments/{seg_id}/corrections",
        headers=h_corr,
        json={"corrected_text": "Routine check verified.", "reason": "Authorized officer correction"},
    )
    assert ok_corr.status_code == 201

    # 2. Block deletion when open incident exists
    db = SessionLocal()
    try:
        inc = Incident(
            reference_code="INC-2026-INC4",
            title="Open Investigation",
            recording_id=rec_id,
            category_code="ESCAPE",
            category_name="Escape Indicator",
            status="OPEN",
            priority="HIGH",
        )
        db.add(inc)
        db.commit()
        inc_id = inc.id
    finally:
        db.close()

    del_open = client.delete(f"/api/v1/recordings/{rec_id}", headers=h_admin)
    assert del_open.status_code == 409
    assert "incident" in del_open.json()["detail"].lower()

    # Close incident, then add Legal Hold evidence -> still blocked
    db = SessionLocal()
    try:
        inc_row = db.query(Incident).filter(Incident.id == inc_id).first()
        inc_row.status = "CLOSED"
        ev = EvidenceItem(
            evidence_code="EV-2026-INC4",
            title="Held Evidence",
            recording_id=rec_id,
            prison_id=prison_id,
            storage_key="dummy/inc4.wav",
            original_filename="inc4.wav",
            sha256_checksum="0" * 64,
            legal_hold=True,
            status="LEGAL_HOLD",
        )
        db.add(ev)
        db.commit()
        ev_id = ev.id
    finally:
        db.close()

    del_hold = client.delete(f"/api/v1/recordings/{rec_id}", headers=h_admin)
    assert del_hold.status_code == 409
    assert "legal hold" in del_hold.json()["detail"].lower()

    # Release legal hold -> deletion succeeds cleanly
    db = SessionLocal()
    try:
        ev_row = db.query(EvidenceItem).filter(EvidenceItem.id == ev_id).first()
        ev_row.legal_hold = False
        ev_row.status = "STORED"
        db.commit()
    finally:
        db.close()

    del_ok = client.delete(f"/api/v1/recordings/{rec_id}", headers=h_admin)
    assert del_ok.status_code == 204
