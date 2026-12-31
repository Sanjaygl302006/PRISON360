"""Phase 30 automated tests: Smart Alert Escalation rules, assignment, SLA summary, and prison isolation."""

from __future__ import annotations

import os

import pytest
from fastapi.testclient import TestClient

os.environ["DATABASE_URL"] = "sqlite:///./data/test_phase30_escalation.db"
os.environ["ASR_PROVIDER"] = "unavailable"
os.environ.pop("BOOTSTRAP_ADMIN_EMAIL", None)
os.environ.pop("BOOTSTRAP_ADMIN_PASSWORD", None)

from app.core.database import Base, SessionLocal, engine  # noqa: E402
from app.core.security import hash_password  # noqa: E402
from app.main import app  # noqa: E402
from app.models.entities import Alert, Prison, Recording, Role, User  # noqa: E402
from app.services.pipeline import analyze_and_persist_segment  # noqa: E402


@pytest.fixture(scope="module")
def client():
    Base.metadata.drop_all(bind=engine)
    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="module")
def p30_data(client):
    db = SessionLocal()
    try:
        p1 = Prison(code="P30-A", name="P30 Prison A", location="BLR")
        p2 = Prison(code="P30-B", name="P30 Prison B", location="MYS")
        db.add_all([p1, p2])
        db.flush()

        adm_role = db.query(Role).filter(Role.code == "ADMIN").first()
        sup_role = db.query(Role).filter(Role.code == "SUPERVISOR").first()
        off_role = db.query(Role).filter(Role.code == "OFFICER").first()

        adm = User(
            email="p30_adm@prison360.gov.in",
            full_name="P30 Admin",
            password_hash=hash_password("StrongPass@2026"),
            role_id=adm_role.id,
            prison_id=None,
            is_active=True,
        )
        sup_p1 = User(
            email="p30_sup_a@prison360.gov.in",
            full_name="P30 Sup A",
            password_hash=hash_password("StrongPass@2026"),
            role_id=sup_role.id,
            prison_id=p1.id,
            is_active=True,
        )
        off_p2 = User(
            email="p30_off_b@prison360.gov.in",
            full_name="P30 Off B",
            password_hash=hash_password("StrongPass@2026"),
            role_id=off_role.id,
            prison_id=p2.id,
            is_active=True,
        )
        db.add_all([adm, sup_p1, off_p2])
        db.flush()

        rec = Recording(
            reference_code="REC-P30-1",
            prison_id=p1.id,
            title="P30 Test Rec",
            original_filename="p30.wav",
            storage_key="p30/p30.wav",
            integrity_hash_sha256="a" * 64,
            processing_status="COMPLETED",
            uploaded_by_id=sup_p1.id,
        )
        db.add(rec)
        db.flush()

        _, _, alert, _ = analyze_and_persist_segment(
            db=db,
            text="I will jump the jail wall and escape tonight",
            start_time_sec=0.0,
            end_time_sec=4.0,
            recording=rec,
            segment_index=0,
        )
        assert alert is not None
        db.commit()
        return {
            "adm": adm.email,
            "sup_a": sup_p1.email,
            "sup_a_id": sup_p1.id,
            "off_b": off_p2.email,
            "alert_id": alert.id,
        }
    finally:
        db.close()


def _login(client: TestClient, email: str) -> str:
    r = client.post("/api/v1/auth/login", json={"email": email, "password": "StrongPass@2026"})
    assert r.status_code == 200, r.text
    return r.json()["access_token"]


def test_escalation_rules_assign_escalate_and_isolation(client, p30_data):
    adm_tok = _login(client, p30_data["adm"])
    sup_a_tok = _login(client, p30_data["sup_a"])
    off_b_tok = _login(client, p30_data["off_b"])

    # Create escalation rule (Admin)
    r_rule = client.post(
        "/api/v1/alerts/escalation-rules",
        headers={"Authorization": f"Bearer {adm_tok}"},
        json={
            "name": "High Priority 15m SLA",
            "priority": "HIGH",
            "escalation_level": 2,
            "target_role_code": "SUPERVISOR",
            "sla_minutes": 15,
        },
    )
    assert r_rule.status_code == 201, r_rule.text
    rule_id = r_rule.json()["id"]

    # List & patch rule
    r_list = client.get("/api/v1/alerts/escalation-rules", headers={"Authorization": f"Bearer {sup_a_tok}"})
    assert r_list.status_code == 200
    assert any(r["id"] == rule_id for r in r_list.json())

    # Assign & escalate P1 alert as P1 supervisor
    r_assign = client.post(
        f"/api/v1/alerts/{p30_data['alert_id']}/assign",
        headers={"Authorization": f"Bearer {sup_a_tok}"},
        json={"assigned_to_id": p30_data["sup_a_id"]},
    )
    assert r_assign.status_code == 200

    r_esc = client.post(
        f"/api/v1/alerts/{p30_data['alert_id']}/escalate",
        headers={"Authorization": f"Bearer {sup_a_tok}"},
        json={"officer_remarks": "Escalating for supervisor review"},
    )
    assert r_esc.status_code == 200
    assert r_esc.json()["status"] == "ESCALATED"

    # Cross-prison officer cannot escalate P1 alert
    r_cross = client.post(
        f"/api/v1/alerts/{p30_data['alert_id']}/escalate",
        headers={"Authorization": f"Bearer {off_b_tok}"},
        json={"officer_remarks": "Cross prison attempt"},
    )
    assert r_cross.status_code == 403

    # Summary endpoint
    r_sum = client.get("/api/v1/alerts/escalation-summary", headers={"Authorization": f"Bearer {sup_a_tok}"})
    assert r_sum.status_code == 200
    assert r_sum.json()["escalated"] >= 1
