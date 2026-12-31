"""Automated tests for Authorized Camera Registry, credential redaction, and Video Intelligence."""

from __future__ import annotations

import os
from pathlib import Path

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient

os.environ["DATABASE_URL"] = "sqlite:///./data/test_video_cctv.db"
os.environ["ASR_PROVIDER"] = "unavailable"
os.environ.pop("BOOTSTRAP_ADMIN_EMAIL", None)
os.environ.pop("BOOTSTRAP_ADMIN_PASSWORD", None)

from app.core.database import Base, SessionLocal, engine  # noqa: E402
from app.core.security import hash_password  # noqa: E402
from app.core.storage import get_storage_backend  # noqa: E402
from app.main import app  # noqa: E402
from app.models.entities import Prison, Recording, Role, User  # noqa: E402


@pytest.fixture(scope="module")
def client():
    Base.metadata.drop_all(bind=engine)
    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="module")
def vc_data(client, tmp_path_factory):
    db = SessionLocal()
    try:
        p1 = Prison(code="VC-P1", name="VC Prison 1", location="BLR")
        p2 = Prison(code="VC-P2", name="VC Prison 2", location="MYS")
        db.add_all([p1, p2])
        db.flush()

        adm_role = db.query(Role).filter(Role.code == "ADMIN").first()
        pa_role = db.query(Role).filter(Role.code == "PRISON_ADMIN").first()
        off_role = db.query(Role).filter(Role.code == "OFFICER").first()

        adm = User(
            email="vc_adm@prison360.gov.in",
            full_name="VC Admin",
            password_hash=hash_password("StrongPass@2026"),
            role_id=adm_role.id,
            prison_id=None,
            is_active=True,
        )
        p1_adm = User(
            email="vc_p1_adm@prison360.gov.in",
            full_name="VC P1 Admin",
            password_hash=hash_password("StrongPass@2026"),
            role_id=pa_role.id,
            prison_id=p1.id,
            is_active=True,
        )
        p2_off = User(
            email="vc_p2_off@prison360.gov.in",
            full_name="VC P2 Officer",
            password_hash=hash_password("StrongPass@2026"),
            role_id=off_role.id,
            prison_id=p2.id,
            is_active=True,
        )
        db.add_all([adm, p1_adm, p2_off])
        db.flush()

        # Create synthetic AVI with dark->bright motion transition
        tmp_dir = tmp_path_factory.mktemp("vid")
        avi_path = Path(tmp_dir) / "synth_test.avi"
        writer = cv2.VideoWriter(str(avi_path), cv2.VideoWriter_fourcc(*"MJPG"), 5.0, (320, 180))
        for idx in range(15):
            if idx < 6:
                frame = np.zeros((180, 320, 3), dtype=np.uint8)
            else:
                frame = np.full((180, 320, 3), 240, dtype=np.uint8)
            writer.write(frame)
        writer.release()

        storage = get_storage_backend()
        storage_key, sha_hex, _ = storage.save_bytes(avi_path.read_bytes(), "synth_test.avi", prefix="vc_test")

        rec = Recording(
            reference_code="REC-VC-1",
            prison_id=p1.id,
            title="Synthetic CCTV Clip",
            original_filename="synth_test.avi",
            storage_key=storage_key,
            content_type="video/x-msvideo",
            integrity_hash_sha256=sha_hex,
            processing_status="COMPLETED",
            uploaded_by_id=p1_adm.id,
        )
        db.add(rec)
        db.commit()
        return {"adm": adm.email, "p1_adm": p1_adm.email, "p2_off": p2_off.email, "p1_id": p1.id, "rec_id": rec.id}
    finally:
        db.close()


def _login(client: TestClient, email: str) -> str:
    r = client.post("/api/v1/auth/login", json={"email": email, "password": "StrongPass@2026"})
    assert r.status_code == 200, r.text
    return r.json()["access_token"]


def test_camera_registry_credential_redaction_and_video_events(client, vc_data):
    adm_tok = _login(client, vc_data["adm"])
    p1_tok = _login(client, vc_data["p1_adm"])
    p2_tok = _login(client, vc_data["p2_off"])

    # Register camera with RTSP credentials — password must be redacted in response
    r_cam = client.post(
        "/api/v1/cameras",
        headers={"Authorization": f"Bearer {adm_tok}"},
        json={
            "name": "Yard Gate Cam 1",
            "prison_id": vc_data["p1_id"],
            "location_area": "Main Yard",
            "stream_type": "RTSP",
            "authorization_ref": "AUTH-CAM-2026-01",
            "stream_uri": "rtsp://admin:SuperSecretPass99@10.0.0.12:554/stream1",
        },
    )
    assert r_cam.status_code == 201, r_cam.text
    cam = r_cam.json()
    assert "SuperSecretPass99" not in str(cam)
    assert "***:***" in cam["stream_uri_redacted"]

    # Test connection
    r_conn = client.post(f"/api/v1/cameras/{cam['id']}/test-connection", headers={"Authorization": f"Bearer {p1_tok}"})
    assert r_conn.status_code == 200

    # Cross-prison officer cannot inspect P1 camera
    r_p2_list = client.get("/api/v1/cameras", headers={"Authorization": f"Bearer {p2_tok}"})
    assert r_p2_list.status_code == 200
    assert all(c["id"] != cam["id"] for c in r_p2_list.json())

    # Analyze synthetic AVI video
    r_vid = client.post(
        f"/api/v1/video/recordings/{vc_data['rec_id']}/analyze-video",
        headers={"Authorization": f"Bearer {p1_tok}"},
    )
    assert r_vid.status_code == 200, r_vid.text
    vbody = r_vid.json()
    assert vbody["metadata"]["resolution"] == "320x180"
    assert len(vbody["events"]) >= 1
    ev_id = vbody["events"][0]["id"]

    # Officer review of visual event
    r_rev = client.patch(
        f"/api/v1/video/events/{ev_id}/review",
        headers={"Authorization": f"Bearer {p1_tok}"},
        json={"review_status": "CONFIRMED", "reviewer_remarks": "Verified synthetic motion test"},
    )
    assert r_rev.status_code == 200
    assert r_rev.json()["review_status"] == "CONFIRMED"
