"""PS 7 Increment 8 tests: External & unknown participant records (no voice identification)."""

from __future__ import annotations

import os

import pytest
from fastapi.testclient import TestClient

os.environ["DATABASE_URL"] = "sqlite:///./data/test_ps7_inc8_prison360.db"
os.environ["ASR_PROVIDER"] = "unavailable"
os.environ.pop("BOOTSTRAP_ADMIN_EMAIL", None)
os.environ.pop("BOOTSTRAP_ADMIN_PASSWORD", None)

from app.core.database import Base, SessionLocal, engine  # noqa: E402
from app.core.security import create_access_token, hash_password  # noqa: E402
from app.main import app  # noqa: E402
from app.models.entities import Prison, Role, User  # noqa: E402


@pytest.fixture(scope="module")
def client():
    Base.metadata.drop_all(bind=engine)
    with TestClient(app) as c:
        yield c
    Base.metadata.drop_all(bind=engine)


def test_external_unknown_participants_no_voice_id_and_manual_verification(client):
    db = SessionLocal()
    try:
        r_off = db.query(Role).filter(Role.code == "OFFICER").first()
        r_aud = db.query(Role).filter(Role.code == "AUDITOR").first()
        p_a = Prison(code="KA-BLR-INC8A", name="Prison A", location="Bengaluru")
        p_b = Prison(code="KA-MYS-INC8B", name="Prison B", location="Mysuru")
        db.add_all([p_a, p_b])
        db.flush()

        u_a = User(email="off.a.inc8@prison360.gov.in", full_name="Officer A", password_hash=hash_password("StrongPass@2026"), role_id=r_off.id, prison_id=p_a.id, is_active=True)
        u_b = User(email="off.b.inc8@prison360.gov.in", full_name="Officer B", password_hash=hash_password("StrongPass@2026"), role_id=r_off.id, prison_id=p_b.id, is_active=True)
        u_aud = User(email="aud.a.inc8@prison360.gov.in", full_name="Auditor A", password_hash=hash_password("StrongPass@2026"), role_id=r_aud.id, prison_id=p_a.id, is_active=True)
        db.add_all([u_a, u_b, u_aud])
        db.commit()

        h_a = {"Authorization": f"Bearer {create_access_token(u_a.id, r_off.code)}"}
        h_b = {"Authorization": f"Bearer {create_access_token(u_b.id, r_off.code)}"}
        h_aud = {"Authorization": f"Bearer {create_access_token(u_aud.id, r_aud.code)}"}
    finally:
        db.close()

    # Auditor cannot create
    assert client.post("/api/v1/participants/external", headers=h_aud, json={"speaker_label": "Unknown Participant"}).status_code == 403

    # Officer A creates Unknown Participant
    res = client.post(
        "/api/v1/participants/external",
        headers=h_a,
        json={"participant_type": "UNKNOWN_PARTICIPANT", "speaker_label": "Unknown Participant"},
    )
    assert res.status_code == 201, res.text
    part = res.json()
    assert part["voice_identification_used"] is False
    assert part["verification_status"] == "UNVERIFIED"

    # Cross-prison Officer B cannot verify
    assert client.post(
        f"/api/v1/participants/external/{part['id']}/verify",
        headers=h_b,
        json={"verification_status": "VERIFIED", "verification_notes": "Cross-prison attempt"},
    ).status_code == 403

    # Officer A manually verifies with documented notes
    ver = client.post(
        f"/api/v1/participants/external/{part['id']}/verify",
        headers=h_a,
        json={
            "verification_status": "VERIFIED",
            "display_name": "Verified Visitor (Gate Register #42)",
            "verification_notes": "Confirmed against visitor gate register #42.",
        },
    )
    assert ver.status_code == 200, ver.text
    assert ver.json()["verification_status"] == "VERIFIED"
    assert ver.json()["voice_identification_used"] is False
    assert ver.json()["verified_by_name"] == "Officer A"
