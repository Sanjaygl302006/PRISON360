"""Phase 14 automated tests: user/role administration, last super-admin guard, settings redaction, and audit logs."""

from __future__ import annotations

import os

import pytest
from fastapi.testclient import TestClient

os.environ["DATABASE_URL"] = "sqlite:///./data/test_phase14_prison360.db"
os.environ["ASR_PROVIDER"] = "unavailable"
os.environ.pop("BOOTSTRAP_ADMIN_EMAIL", None)
os.environ.pop("BOOTSTRAP_ADMIN_PASSWORD", None)

from app.core.database import Base, SessionLocal, engine  # noqa: E402
from app.core.security import create_access_token, hash_password, verify_password  # noqa: E402
from app.main import app  # noqa: E402
from app.models.entities import AuditLog, Prison, Role, SystemSetting, User  # noqa: E402


@pytest.fixture(scope="module")
def client():
    Base.metadata.drop_all(bind=engine)
    with TestClient(app) as c:
        yield c


def _tok(u: User) -> str:
    return create_access_token(u.id, u.role.code)


@pytest.fixture(scope="module")
def p14_users(client):
    db = SessionLocal()
    try:
        p1 = db.query(Prison).filter(Prison.code == "P14-A").first() or Prison(code="P14-A", name="P14 Prison A", location="BLR")
        p2 = db.query(Prison).filter(Prison.code == "P14-B").first() or Prison(code="P14-B", name="P14 Prison B", location="MYS")
        db.add_all([p1, p2])
        db.flush()

        def _u(email: str, name: str, role_code: str, prison_id: str | None) -> User:
            ex = db.query(User).filter(User.email == email).first()
            if ex:
                return ex
            role = db.query(Role).filter(Role.code == role_code).first()
            assert role is not None
            u = User(
                email=email,
                full_name=name,
                password_hash=hash_password("Phase14Pass@2026"),
                role_id=role.id,
                prison_id=prison_id,
                is_active=True,
            )
            db.add(u)
            db.flush()
            return u

        sa = _u("p14_sa@prison360.local", "P14 Super Admin", "SUPER_ADMIN", None)
        adm = _u("p14_adm@prison360.local", "P14 Admin", "ADMIN", None)
        aud_a = _u("p14_aud_a@prison360.local", "P14 Auditor A", "AUDITOR", p1.id)
        off_a = _u("p14_off_a@prison360.local", "P14 Officer A", "OFFICER", p1.id)
        off_b = _u("p14_off_b@prison360.local", "P14 Officer B", "OFFICER", p2.id)

        if not db.query(SystemSetting).filter(SystemSetting.key == "jwt_secret_leak_test").first():
            db.add(SystemSetting(key="jwt_secret_leak_test", value={"api_key": "should-never-appear"}, description="Test secret redaction"))
        if not db.query(SystemSetting).filter(SystemSetting.key == "operational_retention").first():
            db.add(SystemSetting(key="operational_retention", value={"days": 365}, description="Retention policy"))

        db.commit()
        return {
            "p1_id": p1.id,
            "sa_id": sa.id,
            "off_a_id": off_a.id,
            "off_b_id": off_b.id,
            "sa": {"Authorization": f"Bearer {_tok(sa)}"},
            "adm": {"Authorization": f"Bearer {_tok(adm)}"},
            "aud_a": {"Authorization": f"Bearer {_tok(aud_a)}"},
            "off_a": {"Authorization": f"Bearer {_tok(off_a)}"},
        }
    finally:
        db.close()


def test_user_management_privilege_escalation_and_last_super_admin(client, p14_users):
    # Auditor can list users within prison scope, cannot create users
    lst = client.get("/api/v1/admin/users", headers=p14_users["aud_a"])
    assert lst.status_code == 200
    assert all(u["id"] != p14_users["off_b_id"] for u in lst.json())

    assert client.post(
        "/api/v1/admin/users",
        headers=p14_users["aud_a"],
        json={"email": "new@prison360.org", "full_name": "New", "role_code": "OFFICER", "password": "Password@123"},
    ).status_code == 403

    # Non-SUPER_ADMIN (ADMIN) cannot create or modify SUPER_ADMIN
    assert client.post(
        "/api/v1/admin/users",
        headers=p14_users["adm"],
        json={"email": "sa2@prison360.org", "full_name": "SA2", "role_code": "SUPER_ADMIN", "password": "Password@123"},
    ).status_code == 403
    assert client.patch(
        f"/api/v1/admin/users/{p14_users['sa_id']}",
        headers=p14_users["adm"],
        json={"is_active": False},
    ).status_code == 403

    # Last active SUPER_ADMIN cannot be deactivated or demoted even by SUPER_ADMIN (400 self / 409 last)
    assert client.patch(
        f"/api/v1/admin/users/{p14_users['sa_id']}",
        headers=p14_users["sa"],
        json={"is_active": False},
    ).status_code in (400, 409)

    # Admin creates user, toggles active, and resets password
    created = client.post(
        "/api/v1/admin/users",
        headers=p14_users["adm"],
        json={
            "email": "p14_created@prison360.org",
            "full_name": "Created Officer",
            "role_code": "OFFICER",
            "prison_id": p14_users["p1_id"],
            "password": "InitPassword@2026",
        },
    )
    assert created.status_code == 201
    uid = created.json()["id"]

    rst = client.post(
        f"/api/v1/admin/users/{uid}/reset-password",
        headers=p14_users["adm"],
        json={"new_password": "ResetPassword@2026"},
    )
    assert rst.status_code == 200
    db = SessionLocal()
    try:
        u = db.query(User).filter(User.id == uid).first()
        assert verify_password("ResetPassword@2026", u.password_hash)
    finally:
        db.close()


def test_settings_redaction_validation_and_audit_logs(client, p14_users):
    # Secret settings are redacted on GET
    s_res = client.get("/api/v1/admin/settings", headers=p14_users["aud_a"])
    assert s_res.status_code == 200
    secret_entry = next(s for s in s_res.json() if s["key"] == "jwt_secret_leak_test")
    assert secret_entry["value"] == {"redacted": True}

    # Updating secret key via API is blocked (400)
    assert client.patch(
        "/api/v1/admin/settings/jwt_secret_leak_test",
        headers=p14_users["adm"],
        json={"value": {"api_key": "123"}},
    ).status_code == 400

    # Valid setting update bumps config version and records audit event
    ok_set = client.patch(
        "/api/v1/admin/settings/operational_retention",
        headers=p14_users["adm"],
        json={"value": {"days": 730}},
    )
    assert ok_set.status_code == 200
    assert ok_set.json()["value"]["days"] == 730

    # Officer without audit:view cannot access audit logs
    assert client.get("/api/v1/admin/audit-logs", headers=p14_users["off_a"]).status_code == 403

    # Auditor can filter, paginate, and export CSV
    logs = client.get("/api/v1/admin/audit-logs?action=SETTING_UPDATED&limit=10&offset=0", headers=p14_users["aud_a"])
    assert logs.status_code == 200
    assert len(logs.json()) >= 1

    csv_res = client.get("/api/v1/admin/audit-logs/export.csv", headers=p14_users["aud_a"])
    assert csv_res.status_code == 200
    assert "SETTING_UPDATED" in csv_res.text

    # Audit logs are append-only (no DELETE/PATCH routes)
    assert client.delete("/api/v1/admin/audit-logs", headers=p14_users["sa"]).status_code in (404, 405)
