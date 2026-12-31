"""PS 7 Increment 1 tests: Recovering recordings stuck at TRANSCRIPTION_PENDING."""

from __future__ import annotations

import io
import os
import wave

import pytest
from fastapi.testclient import TestClient

os.environ["DATABASE_URL"] = "sqlite:///./data/test_ps7_inc1_prison360.db"
os.environ["ASR_PROVIDER"] = "unavailable"
os.environ.pop("BOOTSTRAP_ADMIN_EMAIL", None)
os.environ.pop("BOOTSTRAP_ADMIN_PASSWORD", None)

from app.core.database import Base, SessionLocal, engine  # noqa: E402
from app.core.security import create_access_token, hash_password  # noqa: E402
from app.main import app  # noqa: E402
from app.models.entities import Prison, Role, User  # noqa: E402
from app.services.asr_adapter import ASRResult, ASRSegment  # noqa: E402


def _wav_bytes() -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(16000)
        wf.writeframes(b"\x01\x00" * 8000)
    return buf.getvalue()


@pytest.fixture(scope="module")
def client():
    Base.metadata.drop_all(bind=engine)
    with TestClient(app) as c:
        yield c
    Base.metadata.drop_all(bind=engine)


def test_reprocess_pending_recovers_stuck_recordings(client, monkeypatch):
    db = SessionLocal()
    try:
        r_admin = db.query(Role).filter(Role.code == "ADMIN").first()
        if not r_admin:
            r_admin = Role(code="ADMIN", name="ADMIN", permissions=["*"])
            db.add(r_admin)
            db.flush()
        p_a = Prison(code="KA-BLR-INC1", name="Bengaluru Central INC1", location="Bengaluru")
        db.add(p_a)
        db.flush()
        admin = User(
            email="admin.inc1@prison360.gov.in",
            full_name="Admin INC1",
            password_hash=hash_password("StrongPass@2026"),
            role_id=r_admin.id,
            is_active=True,
        )
        db.add(admin)
        db.commit()
        headers = {"Authorization": f"Bearer {create_access_token(admin.id, r_admin.code)}"}
        prison_id = p_a.id
    finally:
        db.close()

    # 1. Upload with run_asr=false -> TRANSCRIPTION_PENDING
    up = client.post(
        "/api/v1/recordings/upload",
        headers=headers,
        data={"prison_id": prison_id, "run_asr": "false"},
        files={"file": ("stuck_clip.wav", _wav_bytes(), "audio/wav")},
    )
    assert up.status_code in (200, 201), up.text
    rec = up.json()
    assert rec["processing_status"] == "TRANSCRIPTION_PENDING"

    # 2. Mock ASR becoming ready and call batch reprocess-pending
    class ReadyMockASR:
        def transcribe_file(self, audio_path, language=None):
            return ASRResult(
                status="COMPLETED",
                engine="faster-whisper (small)",
                note="Transcribed 1 segment(s).",
                segments=[
                    ASRSegment(
                        start_time_sec=0.0,
                        end_time_sec=2.5,
                        text="I will break out tonight at the gate.",
                        confidence=0.91,
                        detected_language="en",
                        speaker_label="Speaker 1",
                    )
                ],
            )

    import app.api.router as router_mod
    monkeypatch.setattr(router_mod, "get_asr_adapter", lambda: ReadyMockASR())

    batch = client.post("/api/v1/recordings/reprocess-pending", headers=headers)
    assert batch.status_code == 200, batch.text
    assert batch.json()["processed_count"] >= 1
    assert any(item["id"] == rec["id"] and item["status"] == "COMPLETED" for item in batch.json()["items"])

    detail = client.get(f"/api/v1/recordings/{rec['id']}", headers=headers).json()
    assert detail["processing_status"] == "COMPLETED"
    assert len(detail["segments"]) == 1
    assert len(detail["detections"]) == 1
    assert detail["detections"][0]["start_time_sec"] == 0.0
    alerts_res = client.get("/api/v1/alerts", headers=headers)
    assert alerts_res.status_code == 200
    assert any(a["recording_id"] == rec["id"] for a in alerts_res.json())
