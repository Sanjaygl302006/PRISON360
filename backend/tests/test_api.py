"""Isolated automated tests for PRISON360 production (zero-demo-data) backend."""

from __future__ import annotations

import io
import os
import struct
import wave

import pytest
from fastapi.testclient import TestClient

os.environ["DATABASE_URL"] = "sqlite:///./data/test_prison360.db"
os.environ["ASR_PROVIDER"] = "unavailable"
os.environ.pop("BOOTSTRAP_ADMIN_EMAIL", None)
os.environ.pop("BOOTSTRAP_ADMIN_PASSWORD", None)

from app.core.database import Base, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.services.language_id import identify_segment_language  # noqa: E402


@pytest.fixture(scope="module")
def client():
    Base.metadata.drop_all(bind=engine)
    with TestClient(app) as c:
        yield c


def _make_wav_bytes(duration_sec: float = 0.5, sample_rate: int = 16000) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        n = int(duration_sec * sample_rate)
        wf.writeframes(struct.pack(f"<{n}h", *([0] * n)))
    return buf.getvalue()


def test_language_identification():
    assert identify_segment_language("Please bring the family papers tomorrow morning.").code == "en"
    assert identify_segment_language("ನಮಸ್ಕಾರ ನಾಳೆ ಬನ್ನಿ").code == "kn"
    assert identify_segment_language("नमस्ते कल सुबह आना").code == "hi"
    assert identify_segment_language("வணக்கம் நாளை வாருங்கள்").code == "ta"
    assert identify_segment_language("ನಮಸ್ಕಾರ tomorrow morning gate ಬಳಿ ಬನ್ನಿ").code == "kn-en"
    assert identify_segment_language("कल visit के time आना है").code == "hi-en"


def test_empty_db_setup_and_zero_demo_data(client: TestClient):
    # Fresh DB must require one-time admin setup and contain zero recordings/alerts
    st = client.get("/api/v1/auth/setup-status")
    assert st.status_code == 200
    assert st.json()["setup_required"] is True

    # Complete one-time setup with test admin fixture
    setup = client.post(
        "/api/v1/auth/setup",
        json={
            "email": "test-admin@example.org",
            "full_name": "Test Admin",
            "password": "TestPassword!2026",
            "role_code": "ADMIN",
            "facility": "Test Facility",
        },
    )
    assert setup.status_code == 201, setup.text
    admin_token = setup.json()["access_token"]
    headers = {"Authorization": f"Bearer {admin_token}"}

    # Second setup attempt MUST be permanently blocked
    blocked = client.post(
        "/api/v1/auth/setup",
        json={
            "email": "attacker@example.org",
            "full_name": "Blocked",
            "password": "TestPassword!2026",
            "role_code": "ADMIN",
        },
    )
    assert blocked.status_code == 403

    # Verify ZERO fabricated operational records exist
    ov = client.get("/api/v1/dashboard/overview", headers=headers)
    assert ov.status_code == 200
    m = ov.json()["metrics"]
    assert m["total_recordings"] == 0
    assert m["active_live_sessions"] == 0
    assert m["pending_officer_reviews"] == 0
    assert m["open_incidents"] == 0
    assert ov.json()["audio_sources"] == []

    # Create an isolated test OFFICER user via admin endpoint
    off = client.post(
        "/api/v1/admin/users",
        headers=headers,
        json={
            "email": "test-officer@example.org",
            "full_name": "Test Officer",
            "password": "OfficerPassword!2026",
            "role_code": "OFFICER",
            "facility": "Test Facility",
        },
    )
    assert off.status_code == 201, off.text


def _login_officer(client: TestClient) -> dict:
    res = client.post(
        "/api/v1/auth/login",
        json={"email": "test-officer@example.org", "password": "OfficerPassword!2026"},
    )
    assert res.status_code == 200
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def test_contextual_distinction(client: TestClient):
    headers = _login_officer(client)

    r1 = client.post(
        "/api/v1/intelligence/evaluate-text",
        json={"text": "Tomorrow I will break his legs if he speaks."},
        headers=headers,
    )
    assert r1.status_code == 200
    assert r1.json()["classification"]["context_classification"] == "DIRECT_INDICATOR"

    r2 = client.post(
        "/api/v1/intelligence/evaluate-text",
        json={"text": "He told me he will hurt you if I do not stay quiet."},
        headers=headers,
    )
    assert r2.json()["classification"]["context_classification"] == "REPORTED_SPEECH"

    r3 = client.post(
        "/api/v1/intelligence/evaluate-text",
        json={"text": "In the movie the hero tried to jump the wall and break out, just joking."},
        headers=headers,
    )
    assert r3.json()["classification"]["context_classification"] == "HYPOTHETICAL"
    assert r3.json()["classification"]["should_alert"] is False


def test_upload_search_reprocess_delete_and_rbac(client: TestClient):
    headers = _login_officer(client)

    wav = _make_wav_bytes(0.8)
    upload = client.post(
        "/api/v1/recordings/upload",
        headers=headers,
        files={"file": ("test_call.wav", wav, "audio/wav")},
        data={
            "title": "Automated Test Recording",
            "facility_zone": "Test Zone",
            "manual_transcript": "Hello family, bring papers tomorrow.\nI will kill him tonight.",
        },
    )
    assert upload.status_code == 201, upload.text
    rec = upload.json()
    assert rec["has_audio_file"] is True
    assert rec["detection_count"] >= 1

    # Integrity verification
    ver = client.post(f"/api/v1/recordings/{rec['id']}/verify-integrity", headers=headers)
    assert ver.status_code == 200
    assert ver.json()["verified"] is True

    # RBAC check: officer cannot create users
    deny = client.post(
        "/api/v1/admin/users",
        headers=headers,
        json={"email": "denied@example.org", "full_name": "Denied", "password": "Password123!", "role_code": "OFFICER"},
    )
    assert deny.status_code == 403

    # Search by transcript text + flagged_only filter
    found = client.get("/api/v1/recordings?search=kill%20him&flagged_only=true", headers=headers)
    assert found.status_code == 200
    assert any(r["id"] == rec["id"] for r in found.json())

    # Reprocess ASR preserves existing manual transcript and reports honest ASR disabled note
    reproc = client.post(f"/api/v1/recordings/{rec['id']}/reprocess", headers=headers)
    assert reproc.status_code == 200
    assert reproc.json()["segment_count"] == 2
    assert "Preserved 2 existing transcript segment" in reproc.json()["processing_note"]

    # Deleting a flagged recording with an open incident must be blocked (PS7 legal-hold/incident guard)
    deleted = client.delete(f"/api/v1/recordings/{rec['id']}", headers=headers)
    assert deleted.status_code == 409
    assert client.get(f"/api/v1/recordings/{rec['id']}", headers=headers).status_code == 200
