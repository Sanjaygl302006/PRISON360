"""PS 7 Increment 6 tests: Category-wise incident reports in /api/v1/reports/analytics."""

from __future__ import annotations

import os

import pytest
from fastapi.testclient import TestClient

os.environ["DATABASE_URL"] = "sqlite:///./data/test_ps7_inc6_prison360.db"
os.environ["ASR_PROVIDER"] = "unavailable"
os.environ.pop("BOOTSTRAP_ADMIN_EMAIL", None)
os.environ.pop("BOOTSTRAP_ADMIN_PASSWORD", None)

from app.core.database import Base, SessionLocal, engine  # noqa: E402
from app.core.security import create_access_token, hash_password  # noqa: E402
from app.main import app  # noqa: E402
from app.models.entities import Incident, Role, User  # noqa: E402


@pytest.fixture(scope="module")
def client():
    Base.metadata.drop_all(bind=engine)
    with TestClient(app) as c:
        yield c
    Base.metadata.drop_all(bind=engine)


def test_reports_analytics_includes_incident_category_breakdown(client):
    db = SessionLocal()
    try:
        r_admin = db.query(Role).filter(Role.code == "ADMIN").first()
        u = User(
            email="admin.inc6@prison360.gov.in",
            full_name="Admin INC6",
            password_hash=hash_password("StrongPass@2026"),
            role_id=r_admin.id,
            is_active=True,
        )
        db.add(u)
        db.flush()
        db.add_all(
            [
                Incident(reference_code="INC-CAT-1", category_code="ESCAPE", category_name="Escape Indicator", priority="CRITICAL", status="OPEN", title="Escape 1"),
                Incident(reference_code="INC-CAT-2", category_code="ESCAPE", category_name="Escape Indicator", priority="HIGH", status="CLOSED", title="Escape 2"),
                Incident(reference_code="INC-CAT-3", category_code="CONTRABAND", category_name="Contraband", priority="HIGH", status="OPEN", title="Contraband 1"),
            ]
        )
        db.commit()
        headers = {"Authorization": f"Bearer {create_access_token(u.id, r_admin.code)}"}
    finally:
        db.close()

    res = client.get("/api/v1/reports/analytics", headers=headers)
    assert res.status_code == 200, res.text
    breakdown = res.json()["incident_category_breakdown"]
    by_code = {b["category_code"]: b for b in breakdown}
    assert by_code["ESCAPE"]["total"] == 2
    assert by_code["ESCAPE"]["open"] == 1
    assert by_code["ESCAPE"]["closed"] == 1
    assert by_code["CONTRABAND"]["total"] == 1
    assert by_code["CONTRABAND"]["open"] == 1
