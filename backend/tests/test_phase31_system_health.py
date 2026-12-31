"""Phase 31 automated tests: System Health Monitoring metrics, alerts, and RBAC."""

from __future__ import annotations

import os

import pytest
from fastapi.testclient import TestClient

os.environ["DATABASE_URL"] = "sqlite:///./data/test_phase31_health.db"
os.environ["ASR_PROVIDER"] = "unavailable"
os.environ.pop("BOOTSTRAP_ADMIN_EMAIL", None)
os.environ.pop("BOOTSTRAP_ADMIN_PASSWORD", None)

from app.core.database import Base, SessionLocal, engine  # noqa: E402
from app.core.security import hash_password  # noqa: E402
from app.main import app  # noqa: E402
from app.models.entities import Prison, Role, User  # noqa: E402


@pytest.fixture(scope="module")
def client():
    Base.metadata.drop_all(bind=engine)
    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="module")
def p31_users(client):
    db = SessionLocal()
    try:
        p1 = Prison(code="P31-A", name="P31 Prison", location="BLR")
        db.add(p1)
        db.flush()
        adm_role = db.query(Role).filter(Role.code == "ADMIN").first()
        off_role = db.query(Role).filter(Role.code == "OFFICER").first()
        adm = User(
            email="p31_adm@prison360.gov.in",
            full_name="P31 Admin",
            password_hash=hash_password("StrongPass@2026"),
            role_id=adm_role.id,
            prison_id=None,
            is_active=True,
        )
        off = User(
            email="p31_off@prison360.gov.in",
            full_name="P31 Officer",
            password_hash=hash_password("StrongPass@2026"),
            role_id=off_role.id,
            prison_id=p1.id,
            is_active=True,
        )
        db.add_all([adm, off])
        db.commit()
        return {"adm": adm.email, "off": off.email}
    finally:
        db.close()


def test_system_health_metrics_alerts_and_rbac(client, p31_users):
    # Unauthenticated blocked
    assert client.get("/api/v1/system-health/metrics").status_code == 401

    off_tok = client.post("/api/v1/auth/login", json={"email": p31_users["off"], "password": "StrongPass@2026"}).json()["access_token"]
    assert client.get("/api/v1/system-health/metrics", headers={"Authorization": f"Bearer {off_tok}"}).status_code == 403

    adm_tok = client.post("/api/v1/auth/login", json={"email": p31_users["adm"], "password": "StrongPass@2026"}).json()["access_token"]
    r_m = client.get("/api/v1/system-health/metrics", headers={"Authorization": f"Bearer {adm_tok}"})
    assert r_m.status_code == 200, r_m.text
    body = r_m.json()
    assert body["database"]["connected"] is True
    assert "storage" in body and "ai_service" in body
    assert "SECRET_KEY" not in str(body)

    r_a = client.get("/api/v1/system-health/alerts", headers={"Authorization": f"Bearer {adm_tok}"})
    assert r_a.status_code == 200
    assert isinstance(r_a.json()["alerts"], list)
