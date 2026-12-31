"""Phase 26 automated tests: Zero-Trust Security, TOTP MFA, Refresh Rotation, Sessions, and RBAC."""

from __future__ import annotations

import os

import pytest
from fastapi.testclient import TestClient

os.environ["DATABASE_URL"] = "sqlite:///./data/test_phase26_prison360.db"
os.environ["ASR_PROVIDER"] = "unavailable"
os.environ.pop("BOOTSTRAP_ADMIN_EMAIL", None)
os.environ.pop("BOOTSTRAP_ADMIN_PASSWORD", None)

from app.core.database import Base, SessionLocal, engine  # noqa: E402
from app.core.security import hash_password  # noqa: E402
from app.main import app  # noqa: E402
from app.models.entities import Prison, Role, SecurityEvent, User  # noqa: E402
from app.services.zero_trust import compute_totp  # noqa: E402


@pytest.fixture(scope="module")
def client():
    Base.metadata.drop_all(bind=engine)
    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="module")
def p26_data(client):
    db = SessionLocal()
    try:
        p1 = Prison(code="P26-A", name="P26 Prison A", location="BLR")
        db.add(p1)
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

        off = _u("p26_off@prison360.gov.in", "P26 Officer", "OFFICER", p1.id)
        adm = _u("p26_adm@prison360.gov.in", "P26 Admin", "ADMIN", None)
        db.commit()
        return {"off_email": off.email, "off_id": off.id, "adm_email": adm.email}
    finally:
        db.close()


def test_mfa_enroll_verify_single_use_recovery_and_disable(client, p26_data):
    r_login = client.post(
        "/api/v1/auth/login",
        json={"email": p26_data["off_email"], "password": "StrongPass@2026"},
    )
    assert r_login.status_code == 200, r_login.text
    tok = r_login.json()["access_token"]

    # 1. Enroll MFA
    r_enr = client.post("/api/v1/auth/mfa/enroll", headers={"Authorization": f"Bearer {tok}"})
    assert r_enr.status_code == 200
    secret = r_enr.json()["manual_secret"]

    # 2. Invalid OTP fails
    r_bad = client.post(
        "/api/v1/auth/mfa/verify-enrollment",
        headers={"Authorization": f"Bearer {tok}"},
        json={"otp_code": "000000"},
    )
    assert r_bad.status_code == 400

    # 3. Valid OTP enables MFA and returns single-use recovery codes
    otp = compute_totp(secret)
    r_ok = client.post(
        "/api/v1/auth/mfa/verify-enrollment",
        headers={"Authorization": f"Bearer {tok}"},
        json={"otp_code": otp},
    )
    assert r_ok.status_code == 200
    assert r_ok.json()["mfa_enabled"] is True
    recovery_codes = r_ok.json()["recovery_codes"]
    assert len(recovery_codes) == 8

    # 4. Login without OTP -> 401 with X-MFA-Required
    r_need = client.post(
        "/api/v1/auth/login",
        json={"email": p26_data["off_email"], "password": "StrongPass@2026"},
    )
    assert r_need.status_code == 401
    assert r_need.headers.get("X-MFA-Required") == "true"

    # 5. Login with recovery code succeeds once, second attempt fails
    rc = recovery_codes[0]
    r_rec1 = client.post(
        "/api/v1/auth/login",
        json={"email": p26_data["off_email"], "password": "StrongPass@2026", "recovery_code": rc},
    )
    assert r_rec1.status_code == 200
    r_rec2 = client.post(
        "/api/v1/auth/login",
        json={"email": p26_data["off_email"], "password": "StrongPass@2026", "recovery_code": rc},
    )
    assert r_rec2.status_code == 401

    # 6. Disable MFA (after reauth)
    r_dis = client.post(
        "/api/v1/auth/mfa/disable",
        headers={"Authorization": f"Bearer {r_rec1.json()['access_token']}"},
        json={"password": "StrongPass@2026"},
    )
    assert r_dis.status_code == 200
    assert r_dis.json()["mfa_enabled"] is False


def test_refresh_rotation_reuse_detection_and_session_revocation(client, p26_data):
    r1 = client.post(
        "/api/v1/auth/login",
        json={"email": p26_data["off_email"], "password": "StrongPass@2026"},
    )
    assert r1.status_code == 200
    tok1 = r1.json()["access_token"]
    ref1 = r1.json()["refresh_token"]
    sid1 = r1.json()["session_id"]

    # 1. Rotate refresh token
    r_rot = client.post("/api/v1/auth/refresh", json={"refresh_token": ref1})
    assert r_rot.status_code == 200, r_rot.text
    ref2 = r_rot.json()["refresh_token"]
    tok2 = r_rot.json()["access_token"]
    assert ref2 != ref1

    # 2. Reuse old refresh token ref1 -> revokes session & logs REFRESH_TOKEN_REUSE_DETECTED
    r_reuse = client.post("/api/v1/auth/refresh", json={"refresh_token": ref1})
    assert r_reuse.status_code == 401

    # 3. Access token bound to revoked session is rejected
    r_me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {tok2}"})
    assert r_me.status_code == 401

    db = SessionLocal()
    try:
        ev = db.query(SecurityEvent).filter(SecurityEvent.event_type == "REFRESH_TOKEN_REUSE_DETECTED").first()
        assert ev is not None
    finally:
        db.close()

    # 4. Login again, list sessions, logout-all
    r2 = client.post("/api/v1/auth/login", json={"email": p26_data["off_email"], "password": "StrongPass@2026"})
    tok_new = r2.json()["access_token"]
    s_list = client.get("/api/v1/auth/sessions", headers={"Authorization": f"Bearer {tok_new}"})
    assert s_list.status_code == 200
    assert any(s["id"] == sid1 and s["status"] == "REVOKED" for s in s_list.json())

    r_lout = client.post("/api/v1/auth/logout-all", headers={"Authorization": f"Bearer {tok_new}"})
    assert r_lout.status_code == 200
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {tok_new}"}).status_code == 401


def test_admin_security_events_and_session_revoke_rbac(client, p26_data):
    r_off = client.post("/api/v1/auth/login", json={"email": p26_data["off_email"], "password": "StrongPass@2026"})
    off_tok = r_off.json()["access_token"]
    off_sid = r_off.json()["session_id"]

    # Officer cannot read admin security events or admin-revoke sessions
    assert client.get("/api/v1/admin/security/events", headers={"Authorization": f"Bearer {off_tok}"}).status_code == 403
    assert client.post(f"/api/v1/admin/security/sessions/{off_sid}/revoke", headers={"Authorization": f"Bearer {off_tok}"}).status_code == 403

    r_adm = client.post("/api/v1/auth/login", json={"email": p26_data["adm_email"], "password": "StrongPass@2026"})
    adm_tok = r_adm.json()["access_token"]

    assert client.get("/api/v1/admin/security/events", headers={"Authorization": f"Bearer {adm_tok}"}).status_code == 200
    r_rev = client.post(
        f"/api/v1/admin/security/sessions/{off_sid}/revoke",
        headers={"Authorization": f"Bearer {adm_tok}"},
    )
    assert r_rev.status_code == 200
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {off_tok}"}).status_code == 401
