"""Phase 7 automated tests: recorded-audio upload, ASR workflow, reprocessing, RBAC, and integrity."""

from __future__ import annotations

import hashlib
import io
import os
import struct
import wave
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

os.environ["DATABASE_URL"] = "sqlite:///./data/test_phase7_prison360.db"
os.environ["ASR_PROVIDER"] = "unavailable"
os.environ.pop("BOOTSTRAP_ADMIN_EMAIL", None)
os.environ.pop("BOOTSTRAP_ADMIN_PASSWORD", None)

from app.core.config import get_settings  # noqa: E402
from app.core.database import Base, SessionLocal, engine  # noqa: E402
from app.core.security import create_access_token, hash_password  # noqa: E402
from app.core.storage import get_storage_backend  # noqa: E402
from app.main import app  # noqa: E402
from app.models.entities import AuditLog, Prison, Recording, Role, User  # noqa: E402
from app.services.asr_adapter import ASRResult, ASRSegment  # noqa: E402


def _make_wav_bytes(duration_sec: float = 0.5, sample_rate: int = 16000) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        n = int(duration_sec * sample_rate)
        wf.writeframes(struct.pack(f"<{n}h", *([0] * n)))
    return buf.getvalue()


@pytest.fixture(scope="module")
def client():
    Base.metadata.drop_all(bind=engine)
    with TestClient(app) as c:
        yield c


def _auth_header(user: User) -> dict[str, str]:
    token = create_access_token(user.id, user.role.code)
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture(scope="module")
def seeded_users(client):
    db = SessionLocal()
    try:
        p1 = db.query(Prison).filter(Prison.code == "P7-A").first()
        if not p1:
            p1 = Prison(code="P7-A", name="Phase 7 Prison A", location="Bengaluru")
            db.add(p1)
        p2 = db.query(Prison).filter(Prison.code == "P7-B").first()
        if not p2:
            p2 = Prison(code="P7-B", name="Phase 7 Prison B", location="Mysuru")
            db.add(p2)
        db.flush()

        def _ensure_user(email: str, name: str, role_code: str, prison_id: str | None) -> User:
            u = db.query(User).filter(User.email == email).first()
            if u:
                return u
            role = db.query(Role).filter(Role.code == role_code).first()
            assert role is not None
            u = User(
                email=email,
                full_name=name,
                password_hash=hash_password("Phase7Pass@2026"),
                role_id=role.id,
                prison_id=prison_id,
                is_active=True,
            )
            db.add(u)
            db.flush()
            return u

        officer_a = _ensure_user("p7_officer_a@prison360.local", "Officer A", "OFFICER", p1.id)
        officer_b = _ensure_user("p7_officer_b@prison360.local", "Officer B", "OFFICER", p2.id)
        records_a = _ensure_user("p7_records_a@prison360.local", "Records A", "RECORDS_OFFICER", p1.id)
        auditor_a = _ensure_user("p7_auditor_a@prison360.local", "Auditor A", "AUDITOR", p1.id)
        db.commit()
        return {
            "officer_a": _auth_header(officer_a),
            "officer_b": _auth_header(officer_b),
            "records_a": _auth_header(records_a),
            "auditor_a": _auth_header(auditor_a),
        }
    finally:
        db.close()


def test_upload_validation_and_limits(client, seeded_users, monkeypatch):
    headers = seeded_users["officer_a"]

    # 2. Unsupported file rejection
    r_ext = client.post(
        "/api/v1/recordings/upload",
        headers=headers,
        files={"file": ("malware.exe", b"MZ\x90\x00", "application/octet-stream")},
    )
    assert r_ext.status_code == 400

    # 4. Empty audio rejection
    r_empty = client.post(
        "/api/v1/recordings/upload",
        headers=headers,
        files={"file": ("empty.wav", b"", "audio/wav")},
    )
    assert r_empty.status_code == 400

    # 3. Corrupted audio signature rejection
    r_corrupt = client.post(
        "/api/v1/recordings/upload",
        headers=headers,
        files={"file": ("corrupt.wav", b"NOT_A_WAV_FILE_DATA_1234", "audio/wav")},
    )
    assert r_corrupt.status_code == 400

    # 5. File size limit enforcement
    settings = get_settings()
    monkeypatch.setattr(settings, "max_upload_size_mb", 0)
    r_limit = client.post(
        "/api/v1/recordings/upload",
        headers=headers,
        files={"file": ("clip.wav", _make_wav_bytes(), "audio/wav")},
    )
    assert r_limit.status_code == 413


def test_upload_integrity_verification_and_tamper_detection(client, seeded_users):
    headers = seeded_users["officer_a"]
    wav_bytes = _make_wav_bytes(0.5)
    expected_sha = hashlib.sha256(wav_bytes).hexdigest()

    # 1. Successful audio upload & 6. SHA-256 calculation
    up = client.post(
        "/api/v1/recordings/upload",
        headers=headers,
        files={"file": ("visit_call.wav", wav_bytes, "audio/wav")},
        data={"title": "Phase 7 Integrity Test", "run_asr": "false"},
    )
    assert up.status_code == 201
    rec = up.json()
    rec_id = rec["id"]
    assert rec["integrity_hash_sha256"] == expected_sha
    assert rec["processing_status"] == "TRANSCRIPTION_PENDING"

    # 7. Successful checksum verification via GET /verify
    ver_ok = client.get(f"/api/v1/recordings/{rec_id}/verify", headers=headers)
    assert ver_ok.status_code == 200
    vbody = ver_ok.json()
    assert vbody["verified"] is True
    assert vbody["current_sha256"] == expected_sha
    assert "does not independently prove authenticity" in vbody["note"]

    # Authorized audio download succeeds & writes audit log
    dl_ok = client.get(f"/api/v1/recordings/{rec_id}/audio", headers=headers)
    assert dl_ok.status_code == 200
    assert dl_ok.content == wav_bytes

    # 9. Unauthorized audio download (unauthenticated & RECORDS_OFFICER)
    assert client.get(f"/api/v1/recordings/{rec_id}/audio").status_code == 401
    assert client.get(f"/api/v1/recordings/{rec_id}/audio", headers=seeded_users["records_a"]).status_code == 403

    # 10. Cross-prison recording access denial
    assert client.get(f"/api/v1/recordings/{rec_id}", headers=seeded_users["officer_b"]).status_code == 403
    assert client.get(f"/api/v1/recordings/{rec_id}/audio", headers=seeded_users["officer_b"]).status_code == 403
    assert client.get(f"/api/v1/recordings/{rec_id}/verify", headers=seeded_users["officer_b"]).status_code == 403
    assert client.post(f"/api/v1/recordings/{rec_id}/reprocess", headers=seeded_users["officer_b"]).status_code == 403

    # 8. Modified audio detection (tamper stored file directly)
    db = SessionLocal()
    try:
        db_rec = db.query(Recording).filter(Recording.id == rec_id).first()
        assert db_rec and db_rec.storage_key
        stored_path = Path(get_storage_backend().get_path(db_rec.storage_key))
        stored_path.write_bytes(wav_bytes + b"\x01\x02")
    finally:
        db.close()

    ver_bad = client.get(f"/api/v1/recordings/{rec_id}/verify", headers=headers)
    assert ver_bad.status_code == 200
    assert ver_bad.json()["verified"] is False
    assert ver_bad.json()["current_sha256"] != expected_sha


def test_asr_failure_reprocessing_versioning_and_concurrency(client, seeded_users, monkeypatch):
    headers = seeded_users["officer_a"]
    wav_bytes = _make_wav_bytes(0.5)

    # 11 & 12. ASR processing failure produces FAILED and no fabricated transcript
    class FailingASR:
        def transcribe_file(self, audio_path: Path, language=None) -> ASRResult:
            return ASRResult(status="FAILED", engine="test-asr", note="Simulated ASR failure", segments=[])

    monkeypatch.setattr("app.api.router.get_asr_adapter", lambda: FailingASR())
    up = client.post(
        "/api/v1/recordings/upload",
        headers=headers,
        files={"file": ("asr_fail.wav", wav_bytes, "audio/wav")},
        data={"title": "ASR Failure Test", "run_asr": "true"},
    )
    assert up.status_code == 201
    rec = up.json()
    rec_id = rec["id"]
    assert rec["processing_status"] == "FAILED"
    assert rec["segments"] == []

    # 13. Reprocessing permission check: AUDITOR cannot reprocess (403)
    assert client.post(f"/api/v1/recordings/{rec_id}/reprocess", headers=seeded_users["auditor_a"]).status_code == 403

    # Reprocess v1 succeeds with Kannada segment
    class SuccessASR1:
        def transcribe_file(self, audio_path: Path, language=None) -> ASRResult:
            return ASRResult(
                status="COMPLETED",
                engine="faster-whisper-v1",
                note="Pass 1 complete",
                segments=[
                    ASRSegment(
                        start_time_sec=0.0,
                        end_time_sec=2.0,
                        text="ನಮಸ್ಕಾರ, ನಾಳೆ ಮನೆಗೆ ಬನ್ನಿ",
                        confidence=0.92,
                        detected_language="kn",
                        speaker_label="Speaker 1",
                        speaker_uncertainty=True,
                    )
                ],
            )

    monkeypatch.setattr("app.api.router.get_asr_adapter", lambda: SuccessASR1())
    rp1 = client.post(f"/api/v1/recordings/{rec_id}/reprocess?language=kn", headers=headers)
    assert rp1.status_code == 200
    assert rp1.json()["processing_status"] == "COMPLETED"
    assert len(rp1.json()["segments"]) == 1

    # 14. Reprocess v2 preserves v1 transcript in evidence_notes
    class SuccessASR2:
        def transcribe_file(self, audio_path: Path, language=None) -> ASRResult:
            return ASRResult(
                status="COMPLETED",
                engine="faster-whisper-v2",
                note="Pass 2 complete",
                segments=[
                    ASRSegment(
                        start_time_sec=0.0,
                        end_time_sec=2.5,
                        text="ನಮಸ್ಕಾರ, ಎಲ್ಲಾ ಚೆನ್ನಾಗಿದೆ",
                        confidence=0.95,
                        detected_language="kn",
                        speaker_label="Speaker 1",
                        speaker_uncertainty=True,
                    )
                ],
            )

    monkeypatch.setattr("app.api.router.get_asr_adapter", lambda: SuccessASR2())
    rp2 = client.post(f"/api/v1/recordings/{rec_id}/reprocess?language=kn", headers=headers)
    assert rp2.status_code == 200
    notes = rp2.json()["evidence_notes"]
    assert any("Reprocess Archive" in n["note"] and "ನಮಸ್ಕಾರ, ನಾಳೆ ಮನೆಗೆ ಬನ್ನಿ" in n["note"] for n in notes)

    # 15. Concurrent reprocessing protection (409 Conflict when already PROCESSING)
    db = SessionLocal()
    try:
        db_rec = db.query(Recording).filter(Recording.id == rec_id).first()
        db_rec.processing_status = "PROCESSING"
        db.commit()
    finally:
        db.close()

    rp_conflict = client.post(f"/api/v1/recordings/{rec_id}/reprocess", headers=headers)
    assert rp_conflict.status_code == 409

    # 16. Audit-log generation check
    db = SessionLocal()
    try:
        actions = {row.action for row in db.query(AuditLog).all()}
        assert "RECORDING_UPLOADED" in actions
        assert "EVIDENCE_AUDIO_ACCESSED" in actions
        assert "INTEGRITY_VERIFIED" in actions
        assert "RECORDING_ASR_REPROCESSED" in actions
    finally:
        db.close()
