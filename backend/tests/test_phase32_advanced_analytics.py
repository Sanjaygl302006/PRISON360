"""Phase 32 automated tests: Advanced Intelligence Analytics, time granularity, and prison isolation."""

from __future__ import annotations

import os

import pytest
from fastapi.testclient import TestClient

os.environ["DATABASE_URL"] = "sqlite:///./data/test_phase32_analytics.db"
os.environ["ASR_PROVIDER"] = "unavailable"
os.environ.pop("BOOTSTRAP_ADMIN_EMAIL", None)
os.environ.pop("BOOTSTRAP_ADMIN_PASSWORD", None)

from app.core.database import Base, SessionLocal, engine  # noqa: E402
from app.core.security import hash_password  # noqa: E402
from app.main import app  # noqa: E402
from app.models.entities import Prison, Recording, Role, User  # noqa: E402
from app.services.pipeline import analyze_and_persist_segment  # noqa: E402


@pytest.fixture(scope="module")
def client():
    Base.metadata.drop_all(bind=engine)
    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="module")
def p32_data(client):
    db = SessionLocal()
    try:
        p1 = Prison(code="P32-A", name="P32 Prison A", location="BLR")
        p2 = Prison(code="P32-B", name="P32 Prison B", location="MYS")
        db.add_all([p1, p2])
        db.flush()

        adm_role = db.query(Role).filter(Role.code == "ADMIN").first()
        pa_role = db.query(Role).filter(Role.code == "PRISON_ADMIN").first()

        adm = User(
            email="p32_adm@prison360.gov.in",
            full_name="P32 Admin",
            password_hash=hash_password("StrongPass@2026"),
            role_id=adm_role.id,
            prison_id=None,
            is_active=True,
        )
        p1_adm = User(
            email="p32_p1_adm@prison360.gov.in",
            full_name="P32 P1 Admin",
            password_hash=hash_password("StrongPass@2026"),
            role_id=pa_role.id,
            prison_id=p1.id,
            is_active=True,
        )
        db.add_all([adm, p1_adm])
        db.flush()

        rec1 = Recording(
            reference_code="REC-P32-1",
            prison_id=p1.id,
            title="P32 Rec 1",
            original_filename="p32_1.wav",
            storage_key="p32/1.wav",
            integrity_hash_sha256="a" * 64,
            processing_status="COMPLETED",
            uploaded_by_id=p1_adm.id,
        )
        db.add(rec1)
        db.flush()

        analyze_and_persist_segment(
            db=db,
            text="I will jump the jail wall and escape tonight",
            start_time_sec=0.0,
            end_time_sec=3.0,
            recording=rec1,
            segment_index=0,
        )
        db.commit()
        return {"adm": adm.email, "p1_adm": p1_adm.email, "p1_id": p1.id, "p2_id": p2.id}
    finally:
        db.close()


def test_advanced_analytics_granularity_and_isolation(client, p32_data):
    adm_tok = client.post("/api/v1/auth/login", json={"email": p32_data["adm"], "password": "StrongPass@2026"}).json()["access_token"]
    p1_tok = client.post("/api/v1/auth/login", json={"email": p32_data["p1_adm"], "password": "StrongPass@2026"}).json()["access_token"]

    for gran in ("daily", "weekly", "monthly"):
        r = client.get(
            f"/api/v1/reports/analytics/advanced?granularity={gran}",
            headers={"Authorization": f"Bearer {adm_tok}"},
        )
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["granularity"] == gran
        assert body["totals"]["alerts"] >= 1
        assert body["explainable_review_breakdown"]["ai_observations_total"] >= 1

    # Cross-prison query blocked for prison-scoped admin
    r_cross = client.get(
        f"/api/v1/reports/analytics/advanced?prison_id={p32_data['p2_id']}",
        headers={"Authorization": f"Bearer {p1_tok}"},
    )
    assert r_cross.status_code == 403
