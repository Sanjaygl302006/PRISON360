"""Automated tests for Synchronized Audio-Video Unified Intelligence & timeline."""

from __future__ import annotations

import os

import pytest
from fastapi.testclient import TestClient

os.environ["DATABASE_URL"] = "sqlite:///./data/test_unified_av.db"
os.environ["ASR_PROVIDER"] = "unavailable"
os.environ.pop("BOOTSTRAP_ADMIN_EMAIL", None)
os.environ.pop("BOOTSTRAP_ADMIN_PASSWORD", None)

from app.core.database import Base, SessionLocal, engine  # noqa: E402
from app.core.security import hash_password  # noqa: E402
from app.main import app  # noqa: E402
from app.models.entities import Prison, Recording, Role, User, VisualEvent  # noqa: E402
from app.services.pipeline import analyze_and_persist_segment  # noqa: E402


@pytest.fixture(scope="module")
def client():
    Base.metadata.drop_all(bind=engine)
    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="module")
def uav_data(client):
    db = SessionLocal()
    try:
        p1 = Prison(code="UAV-P1", name="UAV Prison 1", location="BLR")
        p2 = Prison(code="UAV-P2", name="UAV Prison 2", location="MYS")
        db.add_all([p1, p2])
        db.flush()

        pa_role = db.query(Role).filter(Role.code == "PRISON_ADMIN").first()
        off_role = db.query(Role).filter(Role.code == "OFFICER").first()

        p1_adm = User(
            email="uav_p1_adm@prison360.gov.in",
            full_name="UAV P1 Admin",
            password_hash=hash_password("StrongPass@2026"),
            role_id=pa_role.id,
            prison_id=p1.id,
            is_active=True,
        )
        p2_off = User(
            email="uav_p2_off@prison360.gov.in",
            full_name="UAV P2 Officer",
            password_hash=hash_password("StrongPass@2026"),
            role_id=off_role.id,
            prison_id=p2.id,
            is_active=True,
        )
        db.add_all([p1_adm, p2_off])
        db.flush()

        rec = Recording(
            reference_code="REC-UAV-1",
            prison_id=p1.id,
            title="Synchronized Test Recording",
            original_filename="uav_test.mp4",
            storage_key="uav/uav_test.mp4",
            content_type="video/mp4",
            duration_seconds=12.0,
            integrity_hash_sha256="d" * 64,
            processing_status="COMPLETED",
            uploaded_by_id=p1_adm.id,
        )
        db.add(rec)
        db.flush()

        analyze_and_persist_segment(
            db=db,
            text="I will jump the jail wall and escape tonight",
            start_time_sec=1.0,
            end_time_sec=4.0,
            recording=rec,
            segment_index=0,
        )

        vev = VisualEvent(
            event_code="VEV-UAV-1",
            prison_id=p1.id,
            recording_id=rec.id,
            event_category="PHYSICAL_ALTERCATION",
            severity="HIGH",
            start_time_sec=2.0,
            end_time_sec=3.0,
            confidence=0.82,
            explanation="Synthetic overlapping motion event",
        )
        db.add(vev)
        db.commit()
        return {"p1_adm": p1_adm.email, "p2_off": p2_off.email, "rec_id": rec.id}
    finally:
        db.close()


def _login(client: TestClient, email: str) -> str:
    r = client.post("/api/v1/auth/login", json={"email": email, "password": "StrongPass@2026"})
    assert r.status_code == 200, r.text
    return r.json()["access_token"]


def test_unified_correlation_timeline_review_and_isolation(client, uav_data):
    p1_tok = _login(client, uav_data["p1_adm"])
    p2_tok = _login(client, uav_data["p2_off"])

    r_ana = client.post(
        "/api/v1/unified-intelligence/analyze",
        headers={"Authorization": f"Bearer {p1_tok}"},
        json={"recording_id": uav_data["rec_id"], "window_sec": 5.0},
    )
    assert r_ana.status_code == 200, r_ana.text
    body = r_ana.json()
    assert body["events_created"] == 1
    ue_id = body["events"][0]["id"]
    assert "does not establish causation" in body["events"][0]["correlation_explanation"]

    # Synchronized timeline includes both modalities + unified event
    r_tl = client.get(
        f"/api/v1/unified-intelligence/timeline/{uav_data['rec_id']}",
        headers={"Authorization": f"Bearer {p1_tok}"},
    )
    assert r_tl.status_code == 200
    tl = r_tl.json()
    assert len(tl["audio_detections"]) >= 1
    assert len(tl["visual_events"]) == 1
    assert len(tl["unified_events"]) == 1

    # Human review
    r_rev = client.patch(
        f"/api/v1/unified-intelligence/events/{ue_id}/review",
        headers={"Authorization": f"Bearer {p1_tok}"},
        json={"review_status": "CONFIRMED", "reviewer_remarks": "Reviewed both timelines"},
    )
    assert r_rev.status_code == 200
    assert r_rev.json()["review_status"] == "CONFIRMED"

    # Cross-prison officer blocked
    r_cross = client.get(
        f"/api/v1/unified-intelligence/timeline/{uav_data['rec_id']}",
        headers={"Authorization": f"Bearer {p2_tok}"},
    )
    assert r_cross.status_code == 403
