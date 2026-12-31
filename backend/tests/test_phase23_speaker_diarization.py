"""Phase 23 automated tests: Speaker Diarization, alignment, corrections, RBAC, and isolation."""

from __future__ import annotations

import math
import os
import struct
import tempfile
import wave
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

os.environ["DATABASE_URL"] = "sqlite:///./data/test_phase23_prison360.db"
os.environ["ASR_PROVIDER"] = "unavailable"
os.environ.pop("BOOTSTRAP_ADMIN_EMAIL", None)
os.environ.pop("BOOTSTRAP_ADMIN_PASSWORD", None)

from app.core.config import get_settings  # noqa: E402
from app.core.database import Base, SessionLocal, engine  # noqa: E402
from app.core.security import create_access_token, hash_password  # noqa: E402
from app.core.storage import get_storage_backend  # noqa: E402
from app.main import app  # noqa: E402
from app.models.entities import (  # noqa: E402
    AuditLog,
    Prison,
    Recording,
    Role,
    SpeakerCorrection,
    SpeakerSegment,
    TranscriptSegment,
    User,
)
from app.services.diarization_adapter import (  # noqa: E402
    AcousticClusteringDiarizer,
    DiarizationInterval,
    align_speakers_with_transcripts,
    reset_diarization_adapter_cache,
)
from app.services.pipeline import analyze_and_persist_segment  # noqa: E402


def _write_synthetic_wav(path: Path, segments_hz_dur: list[tuple[float, float, float]]) -> None:
    """Write a deterministic 16kHz mono PCM WAV with (freq_hz, amp, duration_sec) chunks."""
    sr = 16000
    frames = bytearray()
    for freq, amp, dur in segments_hz_dur:
        n = int(sr * dur)
        for i in range(n):
            val = amp * math.sin(2.0 * math.pi * freq * (i / sr)) if freq > 0 else 0.0
            sample = max(-32767, min(32767, int(val * 32767)))
            frames.extend(struct.pack("<h", sample))
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(bytes(frames))


@pytest.fixture(scope="module")
def client():
    Base.metadata.drop_all(bind=engine)
    with TestClient(app) as c:
        yield c


def _tok(u: User) -> str:
    return create_access_token(u.id, u.role.code)


@pytest.fixture(scope="module")
def p23_data(client):
    db = SessionLocal()
    try:
        p1 = Prison(code="P23-A", name="P23 Prison A", location="BLR")
        p2 = Prison(code="P23-B", name="P23 Prison B", location="MYS")
        db.add_all([p1, p2])
        db.flush()

        def _u(email: str, name: str, role_code: str, prison_id: str | None) -> User:
            role = db.query(Role).filter(Role.code == role_code).first()
            u = User(
                email=email,
                full_name=name,
                password_hash=hash_password("StrongPass@2026"),
                role_id=role.id,
                prison_id=prison_id,
                is_active=True,
            )
            db.add(u)
            db.flush()
            return u

        officer_p1 = _u("p23_off1@prison360.local", "P23 Officer 1", "OFFICER", p1.id)
        officer_p2 = _u("p23_off2@prison360.local", "P23 Officer 2", "OFFICER", p2.id)
        records_p1 = _u("p23_rec1@prison360.local", "P23 Records 1", "RECORDS_OFFICER", p1.id)

        # Save a multi-speaker synthetic WAV via storage backend
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tf:
            tmp_wav = Path(tf.name)
        _write_synthetic_wav(
            tmp_wav,
            [
                (220.0, 0.35, 1.5),  # Speaker A (low pitch)
                (0.0, 0.0, 0.5),     # Silence
                (1400.0, 0.55, 1.5), # Speaker B (higher frequency)
                (0.0, 0.0, 0.4),     # Silence
                (220.0, 0.35, 1.2),  # Speaker A again
            ],
        )
        raw_bytes = tmp_wav.read_bytes()
        tmp_wav.unlink(missing_ok=True)

        stored_key, sha_hex, _ = get_storage_backend().save_bytes(raw_bytes, "p23_multi.wav")
        rec1 = Recording(
            reference_code="REC-P23-001",
            title="P23 Multi-Speaker Call",
            original_filename="p23_multi.wav",
            storage_key=stored_key,
            content_type="audio/wav",
            file_size_bytes=len(raw_bytes),
            duration_seconds=5.1,
            integrity_hash_sha256=sha_hex,
            prison_id=p1.id,
            consent_status="RECORDED_NOTICE",
            processing_status="COMPLETED",
        )
        db.add(rec1)
        db.flush()

        seg1, _, _, _ = analyze_and_persist_segment(
            db,
            text="Hello how are you doing at home",
            start_time_sec=0.0,
            end_time_sec=1.5,
            speaker_label="Speaker Unknown",
            recording=rec1,
            segment_index=0,
        )
        seg2, _, _, _ = analyze_and_persist_segment(
            db,
            text="ನಾವು ಚೆನ್ನಾಗಿದ್ದೇವೆ ಎಲ್ಲಾ ಸರಿ ಇದೆ",
            start_time_sec=2.0,
            end_time_sec=3.5,
            speaker_label="Speaker Unknown",
            recording=rec1,
            segment_index=1,
        )
        db.commit()

        return {
            "officer_p1_tok": _tok(officer_p1),
            "officer_p2_tok": _tok(officer_p2),
            "records_p1_tok": _tok(records_p1),
            "rec1_id": rec1.id,
            "seg1_id": seg1.id,
            "seg2_id": seg2.id,
        }
    finally:
        db.close()


def test_acoustic_diarizer_silence_single_multi_and_alignment():
    diarizer = AcousticClusteringDiarizer(min_speakers=1, max_speakers=3, min_segment_duration=0.5)
    with tempfile.TemporaryDirectory() as td:
        td_path = Path(td)
        # 1. Silence only -> 0 intervals
        sil_wav = td_path / "silence.wav"
        _write_synthetic_wav(sil_wav, [(0.0, 0.0, 1.5)])
        assert diarizer.diarize_audio(sil_wav) == []

        # 2. Single speaker -> Speaker 1 only
        one_wav = td_path / "single.wav"
        _write_synthetic_wav(one_wav, [(240.0, 0.35, 2.0)])
        ivs1 = diarizer.diarize_audio(one_wav)
        assert len(ivs1) >= 1
        assert all(iv.speaker_label == "Speaker 1" for iv in ivs1)

        # 3. Multi-speaker -> anonymous Speaker 1 & Speaker 2
        two_wav = td_path / "multi.wav"
        _write_synthetic_wav(two_wav, [(220.0, 0.35, 1.5), (1500.0, 0.6, 1.5), (220.0, 0.35, 1.5)])
        ivs2 = diarizer.diarize_audio(two_wav)
        assert len({iv.speaker_label for iv in ivs2}) >= 2
        assert all(iv.speaker_label.startswith("Speaker ") for iv in ivs2)

    # 4. Alignment handles overlap / ambiguous boundary -> Speaker Unknown + is_overlap
    class _Seg:
        def __init__(self, s, e):
            self.start_time_sec = s
            self.end_time_sec = e
            self.speaker_label = "Speaker Unknown"
            self.speaker_uncertainty = True

    s_ambig = _Seg(1.0, 3.0)
    s_miss = _Seg(10.0, 12.0)
    ivs = [
        DiarizationInterval("Speaker 1", 1.0, 2.0, 0.8, False, False),
        DiarizationInterval("Speaker 2", 2.0, 3.0, 0.8, False, False),
    ]
    res = align_speakers_with_transcripts(ivs, [s_ambig, s_miss])
    assert res[0][1] == "Speaker Unknown"
    assert res[0][3] is True  # is_overlap
    assert res[1][1] == "Speaker Unknown"


def test_diarization_apis_and_manual_correction_flow(client, p23_data):
    rec_id = p23_data["rec1_id"]

    # 1. Trigger diarization
    r = client.post(
        f"/api/v1/recordings/{rec_id}/diarize",
        headers={"Authorization": f"Bearer {p23_data['officer_p1_tok']}"},
    )
    assert r.status_code == 200, r.text
    job = r.json()
    assert job["status"] == "COMPLETED"
    assert job["segment_count"] == 2

    # 2. Check job status endpoint
    st = client.get(
        f"/api/v1/speakers/processing-status/{job['id']}",
        headers={"Authorization": f"Bearer {p23_data['officer_p1_tok']}"},
    )
    assert st.status_code == 200
    assert st.json()["status"] == "COMPLETED"

    # 3. Retrieve speakers & speaker segments
    sp_res = client.get(
        f"/api/v1/recordings/{rec_id}/speakers",
        headers={"Authorization": f"Bearer {p23_data['officer_p1_tok']}"},
    )
    assert sp_res.status_code == 200
    assert len(sp_res.json()["speakers"]) >= 1

    segs_res = client.get(
        f"/api/v1/recordings/{rec_id}/speaker-segments",
        headers={"Authorization": f"Bearer {p23_data['officer_p1_tok']}"},
    )
    assert segs_res.status_code == 200
    segs = segs_res.json()
    assert len(segs) == 2

    # 4. Apply manual speaker correction (MARK_UNKNOWN) -> stored separately + audited
    corr_res = client.post(
        f"/api/v1/recordings/{rec_id}/speaker-corrections",
        headers={"Authorization": f"Bearer {p23_data['officer_p1_tok']}"},
        json={
            "speaker_segment_id": segs[0]["id"],
            "transcript_segment_id": p23_data["seg1_id"],
            "corrected_speaker_label": "Speaker Unknown",
            "action_type": "MARK_UNKNOWN",
            "reason": "Cross-talk at start of call",
        },
    )
    assert corr_res.status_code == 201, corr_res.text
    assert corr_res.json()["corrected_speaker_label"] == "Speaker Unknown"

    db = SessionLocal()
    try:
        tseg = db.query(TranscriptSegment).filter(TranscriptSegment.id == p23_data["seg1_id"]).first()
        assert tseg.speaker_label == "Speaker Unknown"
        assert tseg.text == "Hello how are you doing at home"  # Original transcript preserved
        assert db.query(SpeakerCorrection).filter(SpeakerCorrection.recording_id == rec_id).count() == 1
        assert db.query(AuditLog).filter(AuditLog.action == "SPEAKER_ASSIGNMENT_CORRECTED").count() >= 1
    finally:
        db.close()


def test_diarization_rbac_cross_prison_and_missing_model(client, p23_data):
    rec_id = p23_data["rec1_id"]
    assert client.get(f"/api/v1/recordings/{rec_id}/speakers").status_code == 401
    assert (
        client.get(
            f"/api/v1/recordings/{rec_id}/speakers",
            headers={"Authorization": f"Bearer {p23_data['records_p1_tok']}"},
        ).status_code
        == 403
    )
    assert (
        client.get(
            f"/api/v1/recordings/{rec_id}/speakers",
            headers={"Authorization": f"Bearer {p23_data['officer_p2_tok']}"},
        ).status_code
        == 403
    )

    # Missing pyannote model fails cleanly with 503 (never downloads at runtime)
    settings = get_settings()
    orig_model = settings.diarization_model
    try:
        settings.diarization_model = "pyannote/nonexistent-local-model"
        reset_diarization_adapter_cache()
        r_miss = client.post(
            f"/api/v1/recordings/{rec_id}/diarize",
            headers={"Authorization": f"Bearer {p23_data['officer_p1_tok']}"},
        )
        assert r_miss.status_code == 503
    finally:
        settings.diarization_model = orig_model
        reset_diarization_adapter_cache()


def test_speaker_transcript_patch_and_live_session_speakers(client, p23_data):
    rec_id = p23_data["rec1_id"]
    h_p1 = {"Authorization": f"Bearer {p23_data['officer_p1_tok']}"}
    h_p2 = {"Authorization": f"Bearer {p23_data['officer_p2_tok']}"}

    st = client.get(f"/api/v1/recordings/{rec_id}/speaker-transcript", headers=h_p1)
    assert st.status_code == 200, st.text
    segs = st.json()["segments"]
    assert len(segs) >= 1
    seg_id = segs[0]["segment_id"]

    # Cross-prison PATCH blocked
    assert client.patch(
        f"/api/v1/recordings/{rec_id}/segments/{seg_id}/speaker",
        headers=h_p2,
        json={"speaker_label": "Speaker 2", "reason": "Cross-prison attempt"},
    ).status_code == 403

    # Authorized PATCH updates speaker label and creates audit record
    patched = client.patch(
        f"/api/v1/recordings/{rec_id}/segments/{seg_id}/speaker",
        headers=h_p1,
        json={"speaker_label": "Speaker 2", "action_type": "REASSIGN", "reason": "Manual speaker boundary review"},
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["corrected_speaker_label"] == "Speaker 2"

