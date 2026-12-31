"""Deterministic Phase 2 verification tests for multilingual preservation,
contextual intelligence, duplicate alert guards, invalid/empty audio handling,
and honest anonymous speaker-turn heuristic.
"""

from __future__ import annotations

import tempfile
import wave
from pathlib import Path

import numpy as np

from app.core.database import Base, SessionLocal, engine, ensure_additive_columns
from app.db_seed import seed_database
from app.models.entities import Alert, Detection, Recording, TranscriptSegment
from app.services.asr_adapter import FasterWhisperAdapter
from app.services.diarization_adapter import EnergySpectralTurnHeuristic
from app.services.pipeline import analyze_and_persist_segment


def _get_seeded_db():
    Base.metadata.create_all(bind=engine)
    ensure_additive_columns()
    db = SessionLocal()
    seed_database(db)
    return db


def test_source_language_preservation_for_translated_kn_and_hi():
    db = _get_seeded_db()
    rec = Recording(
        reference_code="REC-TEST-LANG-1",
        title="Test Translated KN",
        original_filename="test_kn.webm",
        processing_status="COMPLETED",
    )
    db.add(rec)
    db.flush()

    try:
        seg_kn, det_kn, alert_kn, _ = analyze_and_persist_segment(
            db=db,
            text="We are going to escape from jail tomorrow night",
            start_time_sec=0.0,
            end_time_sec=4.0,
            speaker_label="Speaker 1",
            speaker_uncertainty=True,
            recording=rec,
            source_language_code="kn",
            text_mode="ENGLISH_TRANSLATION",
            translated_text="We are going to escape from jail tomorrow night",
        )
        assert seg_kn.language_code == "kn"
        assert seg_kn.source_language_code == "kn"
        assert seg_kn.text_mode == "ENGLISH_TRANSLATION"
        assert seg_kn.translated_text is not None
        assert det_kn.language_code == "kn"
        assert det_kn.category_code == "ESCAPE"
        assert det_kn.evidence_strength == "RULE_MATCH_CONFIRMED"
        assert alert_kn is not None
        assert "kn" in (rec.detected_languages or [])

        seg_hi, det_hi, _, _ = analyze_and_persist_segment(
            db=db,
            text="I will run away from jail tomorrow",
            start_time_sec=4.0,
            end_time_sec=8.0,
            recording=rec,
            source_language_code="hi",
            text_mode="ENGLISH_TRANSLATION",
            translated_text="I will run away from jail tomorrow",
        )
        assert seg_hi.language_code == "hi"
        assert seg_hi.text_mode == "ENGLISH_TRANSLATION"
        assert det_hi.category_code == "ESCAPE"
    finally:
        db.rollback()
        db.close()


def test_contextual_cases_routine_hypothetical_reported_bribery_extortion():
    db = _get_seeded_db()
    try:
        # 1. Ordinary routine money discussion must NOT trigger bribery
        _, d_routine, a_routine, _ = analyze_and_persist_segment(
            db=db,
            text="Please send some money to my mother for groceries next week.",
            start_time_sec=0.0,
            end_time_sec=3.0,
            source_language_code="en",
        )
        assert d_routine.category_code == "ROUTINE"
        assert d_routine.confidence is None
        assert d_routine.evidence_strength == "NO_INDICATOR"
        assert a_routine is None

        # 2. Fictional / movie escape discussion must be suppressed
        _, d_hyp, a_hyp, _ = analyze_and_persist_segment(
            db=db,
            text="In the movie they planned an escape from jail and broke out.",
            start_time_sec=3.0,
            end_time_sec=6.0,
            source_language_code="en",
        )
        assert d_hyp.context_classification == "HYPOTHETICAL"
        assert d_hyp.evidence_strength == "SUPPRESSED_BY_CONTEXT"
        assert a_hyp is None

        # 3. Reported threat / news report via neighbor context must de-escalate
        _, d_rep, a_rep, _ = analyze_and_persist_segment(
            db=db,
            text="I will hurt him badly tonight.",
            start_time_sec=6.0,
            end_time_sec=9.0,
            neighbor_context="I read in the news report that he said",
            source_language_code="en",
        )
        assert d_rep.context_classification == "REPORTED_SPEECH"
        assert d_rep.evidence_strength == "SUPPRESSED_BY_CONTEXT"
        assert a_rep is None

        # 4. Direct bribery cue
        _, d_bribe, a_bribe, _ = analyze_and_persist_segment(
            db=db,
            text="We can bribe the guard tomorrow at the gate.",
            start_time_sec=9.0,
            end_time_sec=12.0,
            source_language_code="en",
        )
        assert d_bribe.category_code == "BRIBERY"
        assert a_bribe is not None

        # 5. Direct extortion cue
        _, d_ext, a_ext, _ = analyze_and_persist_segment(
            db=db,
            text="Tell him to pay protection money or we leak the video.",
            start_time_sec=12.0,
            end_time_sec=15.0,
            source_language_code="en",
        )
        assert d_ext.category_code == "EXTORTION_BLACKMAIL"
        assert a_ext is not None

        # 6. Hindi bribery & Kannada extortion native scripts
        _, d_hi_b, _, _ = analyze_and_persist_segment(
            db=db,
            text="कल रिश्वत देकर काम कराना है",
            start_time_sec=15.0,
            end_time_sec=18.0,
            source_language_code="hi",
        )
        assert d_hi_b.category_code == "BRIBERY"
    finally:
        db.rollback()
        db.close()


def test_duplicate_alert_guard():
    db = _get_seeded_db()
    rec = Recording(
        reference_code="REC-TEST-DUP-1",
        title="Dup Test",
        original_filename="dup.wav",
        processing_status="COMPLETED",
    )
    db.add(rec)
    db.flush()
    try:
        _, _, a1, _ = analyze_and_persist_segment(
            db=db,
            text="I will escape from jail tomorrow",
            start_time_sec=1.0,
            end_time_sec=4.0,
            recording=rec,
            source_language_code="en",
        )
        _, _, a2, _ = analyze_and_persist_segment(
            db=db,
            text="I will escape from jail tomorrow",
            start_time_sec=1.0,
            end_time_sec=4.0,
            recording=rec,
            source_language_code="en",
        )
        assert a1 is not None
        assert a2 is None
        cnt = db.query(Alert).filter(Alert.recording_id == rec.id).count()
        assert cnt == 1
    finally:
        db.rollback()
        db.close()


def test_empty_and_corrupt_audio_fail_honestly():
    adapter = FasterWhisperAdapter(model_size="small")
    with tempfile.NamedTemporaryFile(delete=False, suffix=".wav") as empty_f:
        empty_path = Path(empty_f.name)
    with tempfile.NamedTemporaryFile(delete=False, suffix=".wav") as corrupt_f:
        corrupt_f.write(b"NOT_A_VALID_AUDIO_FILE_" * 20)
        corrupt_path = Path(corrupt_f.name)
    try:
        res_empty = adapter.transcribe_file(empty_path, language="en")
        assert res_empty.status == "FAILED"
        assert res_empty.segments == []

        res_corrupt = adapter.transcribe_file(corrupt_path, language="en")
        assert res_corrupt.status == "FAILED"
        assert res_corrupt.segments == []
    finally:
        empty_path.unlink(missing_ok=True)
        corrupt_path.unlink(missing_ok=True)


def test_diarization_heuristic_marks_uncertainty():
    sr = 16000
    t = np.linspace(0, 1.0, sr, endpoint=False)
    tone_low = (np.sin(2 * np.pi * 220 * t) * 12000).astype(np.int16)
    silence = np.zeros(sr, dtype=np.int16)
    tone_high = (np.sin(2 * np.pi * 880 * t) * 12000).astype(np.int16)
    pcm = np.concatenate([tone_low, silence, tone_high])

    with tempfile.NamedTemporaryFile(delete=False, suffix=".wav") as tmp:
        wav_path = Path(tmp.name)
    try:
        with wave.open(str(wav_path), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(sr)
            wf.writeframes(pcm.tobytes())

        class _Seg:
            def __init__(self, s, e):
                self.start_time_sec = s
                self.end_time_sec = e
                self.speaker_label = "Speaker Unknown"
                self.speaker_uncertainty = False

        segs = [_Seg(0.0, 1.0), _Seg(2.0, 3.0)]
        EnergySpectralTurnHeuristic().assign_turns(wav_path, segs)
        assert segs[0].speaker_label == "Speaker 1"
        assert segs[1].speaker_label == "Speaker 2"
        assert all(s.speaker_uncertainty is True for s in segs)
    finally:
        wav_path.unlink(missing_ok=True)

