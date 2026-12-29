"""Phase 10 automated tests: alert management, status transitions, escalation, and RBAC."""

from __future__ import annotations

import os

import pytest
from fastapi.testclient import TestClient

os.environ["DATABASE_URL"] = "sqlite:///./data/test_phase10_prison360.db"
os.environ["ASR_PROVIDER"] = "unavailable"
os.environ.pop("BOOTSTRAP_ADMIN_EMAIL", None)
os.environ.pop("BOOTSTRAP_ADMIN_PASSWORD", None)

from app.core.database import Base, SessionLocal, engine  # noqa: E402
from app.core.security import create_access_token, hash_password  # noqa: E402
from app.main import app  # noqa: E402
from app.models.entities import Alert, AuditLog, Incident, Prison, Recording, Role, User  # noqa: E402
from app.services.pipeline import analyze_and_persist_segment  # noqa: E402


@pytest.fixture(scope="module")
def client():
    Base.metadata.drop_all(bind=engine)
    with TestClient(app) as c:
        yield c


def _tok(u: User) -> str:
    return create_access_token(u.id, u.role.code)


@pytest.fixture(scope="module")
def p10_data(client):
    db = SessionLocal()
    try:
        p1 = db.query(Prison).filter(Prison.code == "P10-A").first() or Prison(code="P10-A", name="P10 Prison A", location="BLR")
        p2 = db.query(Prison).filter(Prison.code == "P10-B").first() or Prison(code="P10-B", name="P10 Prison B", location="MYS")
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
                password_hash=hash_password("Phase10Pass@2026"),
                role_id=role.id,
                prison_id=prison_id,
                is_active=True,
            )
            db.add(u)
            db.flush()
            return u

        off_a = _u("p10_off_a@prison360.local", "P10 Officer A", "OFFICER", p1.id)
        off_b = _u("p10_off_b@prison360.local", "P10 Officer B", "OFFICER", p2.id)
        aud_a = _u("p10_aud_a@prison360.local", "P10 Auditor A", "AUDITOR", p1.id)
        rec_a = _u("p10_rec_a@prison360.local", "P10 Records A", "RECORDS_OFFICER", p1.id)

        rec = Recording(
            reference_code="REC-P10-1",
            title="Phase 10 Review Recording",
            original_filename="p10.wav",
            prison_id=p1.id,
            processing_status="COMPLETED",
        )
        db.add(rec)
        db.flush()

        _, _, a1, _ = analyze_and_persist_segment(
            db=db,
            text="I will escape from jail tonight",
            start_time_sec=1.0,
            end_time_sec=4.0,
            recording=rec,
            segment_index=0,
        )
        _, _, a2, _ = analyze_and_persist_segment(
            db=db,
            text="Bring the knife inside tomorrow",
            start_time_sec=25.0,
            end_time_sec=28.0,
            recording=rec,
            segment_index=1,
        )
        db.commit()
        assert a1 is not None and a2 is not None
        return {
            "p1_id": p1.id,
            "off_a": {"Authorization": f"Bearer {_tok(off_a)}"},
            "off_b": {"Authorization": f"Bearer {_tok(off_b)}"},
            "aud_a": {"Authorization": f"Bearer {_tok(aud_a)}"},
            "rec_a": {"Authorization": f"Bearer {_tok(rec_a)}"},
            "a1_id": a1.id,
            "a2_id": a2.id,
        }
    finally:
        db.close()


def test_alert_listing_filters_isolation_and_rbac(client, p10_data):
    # Pagination & filtering
    res = client.get("/api/v1/alerts?priority=CRITICAL&limit=1&offset=0", headers=p10_data["off_a"])
    assert res.status_code == 200
    assert len(res.json()) == 1

    # Invalid date_from returns 400
    bad_date = client.get("/api/v1/alerts?date_from=not-a-date", headers=p10_data["off_a"])
    assert bad_date.status_code == 400

    # Prison-level isolation: Prison B officer cannot view or update Prison A alerts
    res_b = client.get("/api/v1/alerts", headers=p10_data["off_b"])
    assert res_b.status_code == 200
    assert all(a["id"] not in (p10_data["a1_id"], p10_data["a2_id"]) for a in res_b.json())
    assert client.patch(
        f"/api/v1/alerts/{p10_data['a1_id']}",
        headers=p10_data["off_b"],
        json={"status": "CONFIRMED"},
    ).status_code == 403

    # Auditor is read-only (can GET, cannot PATCH)
    assert client.get("/api/v1/alerts", headers=p10_data["aud_a"]).status_code == 200
    assert client.patch(
        f"/api/v1/alerts/{p10_data['a1_id']}",
        headers=p10_data["aud_a"],
        json={"status": "CONFIRMED"},
    ).status_code == 403

    # Records Officer cannot view or manage alerts
    assert client.get("/api/v1/alerts", headers=p10_data["rec_a"]).status_code == 403


def test_status_transitions_false_positive_and_escalation(client, p10_data):
    a1_id = p10_data["a1_id"]
    a2_id = p10_data["a2_id"]
    headers = p10_data["off_a"]

    # False positive without remarks -> 400
    no_rem = client.patch(f"/api/v1/alerts/{a2_id}", headers=headers, json={"status": "FALSE_POSITIVE"})
    assert no_rem.status_code == 400

    # False positive with remarks -> 200
    fp = client.patch(
        f"/api/v1/alerts/{a2_id}",
        headers=headers,
        json={"status": "FALSE_POSITIVE", "officer_remarks": "Benign context verified"},
    )
    assert fp.status_code == 200
    assert fp.json()["status"] == "FALSE_POSITIVE"

    # Terminal state cannot regress to CONFIRMED -> 400
    regress = client.patch(f"/api/v1/alerts/{a2_id}", headers=headers, json={"status": "CONFIRMED"})
    assert regress.status_code == 400

    # Valid workflow: NEW -> UNDER_REVIEW -> CONFIRMED -> ESCALATED -> RESOLVED
    r1 = client.patch(f"/api/v1/alerts/{a1_id}", headers=headers, json={"status": "UNDER_REVIEW"})
    assert r1.status_code == 200
    r2 = client.patch(f"/api/v1/alerts/{a1_id}", headers=headers, json={"status": "CONFIRMED", "officer_remarks": "Verified threat"})
    assert r2.status_code == 200

    # Escalate creates 1 linked Incident (and prevents duplicates if escalated)
    r3 = client.patch(
        f"/api/v1/alerts/{a1_id}",
        headers=headers,
        json={"status": "ESCALATED", "officer_remarks": "Escalating to supervisor"},
    )
    assert r3.status_code == 200
    assert r3.json()["status"] == "ESCALATED"
    assert len(r3.json()["history"]) >= 4

    # Invalid transition ESCALATED -> CONFIRMED -> 400
    inv = client.patch(f"/api/v1/alerts/{a1_id}", headers=headers, json={"status": "CONFIRMED"})
    assert inv.status_code == 400

    # Resolve escalated alert
    r4 = client.patch(f"/api/v1/alerts/{a1_id}", headers=headers, json={"status": "RESOLVED"})
    assert r4.status_code == 200

    db = SessionLocal()
    try:
        incidents = db.query(Incident).filter(Incident.alert_id == a1_id).all()
        assert len(incidents) == 1
        assert incidents[0].status == "ESCALATED"
        actions = {a.action for a in db.query(AuditLog).all()}
        assert "ALERT_ESCALATED" in actions
        assert "ALERT_UPDATED" in actions
    finally:
        db.close()
