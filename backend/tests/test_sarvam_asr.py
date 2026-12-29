"""Unit tests for the Sarvam AI Speech-to-Text adapter and hybrid fallback routing."""

from __future__ import annotations

import struct
import tempfile
import wave
from pathlib import Path
from unittest.mock import MagicMock, patch

from app.core.config import get_settings
from app.services.asr_adapter import ASRResult, BaseASRAdapter, FasterWhisperAdapter, get_asr_adapter, reset_asr_adapter_cache
from app.services.sarvam_asr_adapter import (
    HybridASRAdapter,
    SarvamASRAdapter,
    _group_words_into_segments,
    _map_language_hint,
    _split_wav_chunks,
)


def _write_temp_wav(duration_sec: float = 1.0, sr: int = 16000) -> Path:
    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".wav")
    path = Path(tmp.name)
    tmp.close()
    n = int(duration_sec * sr)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(struct.pack(f"<{n}h", *([500] * n)))
    return path


def test_language_hint_and_mode_guard():
    assert _map_language_hint("kn") == "kn-IN"
    assert _map_language_hint("hi") == "hi-IN"
    assert _map_language_hint("en") == "en-IN"
    assert _map_language_hint("auto") == "unknown"
    assert _map_language_hint(None) == "unknown"

    # Translate mode must be blocked in favor of native transcribe
    adapter = SarvamASRAdapter(api_key="test-secret-key", mode="translate")
    assert adapter.mode == "transcribe"
    info = adapter.status_info()
    assert info["api_key_configured"] is True
    assert "test-secret-key" not in str(info)


def test_missing_api_key_is_honest():
    wav = _write_temp_wav(0.8)
    try:
        adapter = SarvamASRAdapter(api_key="")
        assert adapter.status_info()["api_key_configured"] is False
        res = adapter.transcribe_file(wav, language="kn")
        assert res.status == "TRANSCRIPTION_PENDING"
        assert res.segments == []
    finally:
        wav.unlink(missing_ok=True)


def test_split_wav_chunks_long_audio():
    wav = _write_temp_wav(60.0)
    chunks = []
    try:
        chunks, dur = _split_wav_chunks(wav, max_chunk_sec=28.0)
        assert abs(dur - 60.0) < 0.1
        assert len(chunks) == 3
        assert chunks[0][1] == 0.0
        assert abs(chunks[1][1] - 28.0) < 0.05
        assert abs(chunks[2][1] - 56.0) < 0.05
        assert abs(chunks[2][2] - 60.0) < 0.05
    finally:
        for p, _, _ in chunks:
            if p != wav:
                p.unlink(missing_ok=True)
        wav.unlink(missing_ok=True)


def test_word_grouping_native_kannada():
    words = [
        {"text": "ನಮಸ್ಕಾರ", "start": 0.1, "end": 0.5},
        {"text": "ಅಣ್ಣ.", "start": 0.55, "end": 0.9},
        {"text": "ನಾಳೆ", "start": 2.4, "end": 2.7},
        {"text": "ಬನ್ನಿ", "start": 2.75, "end": 3.1},
    ]
    segs = _group_words_into_segments(
        words=words,
        transcript_fallback="ನಮಸ್ಕಾರ ಅಣ್ಣ. ನಾಳೆ ಬನ್ನಿ",
        offset_sec=10.0,
        chunk_dur=4.0,
        src_lang="kn",
        lang_prob=0.96,
    )
    assert len(segs) == 2
    assert segs[0].text == "ನಮಸ್ಕಾರ ಅಣ್ಣ."
    assert segs[0].start_time_sec == 10.1
    assert segs[0].end_time_sec == 10.9
    assert segs[0].detected_language == "kn"
    assert segs[0].text_mode == "ORIGINAL"
    assert segs[0].translated_text is None
    assert segs[1].text == "ನಾಳೆ ಬನ್ನಿ"
    assert segs[1].start_time_sec == 12.4


def test_sarvam_transcribe_success_and_error_redaction():
    wav = _write_temp_wav(1.2)
    secret = "sk_super_secret_sarvam_key_999"
    adapter = SarvamASRAdapter(api_key=secret, model="saaras:v4", mode="codemix")
    try:
        fake_resp = MagicMock()
        fake_resp.status_code = 200
        fake_resp.json.return_value = {
            "request_id": "req-1",
            "transcript": "ನಾಳೆ gate ಬಳಿ ಬನ್ನಿ",
            "language_code": "kn-IN",
            "language_probability": 0.94,
            "words": [
                {"text": "ನಾಳೆ", "start": 0.0, "end": 0.35},
                {"text": "gate", "start": 0.36, "end": 0.6},
                {"text": "ಬಳಿ", "start": 0.62, "end": 0.85},
                {"text": "ಬನ್ನಿ", "start": 0.86, "end": 1.15},
            ],
        }
        with patch("app.services.sarvam_asr_adapter.httpx.Client") as mock_client_cls:
            mock_client = MagicMock()
            mock_client.__enter__.return_value = mock_client
            mock_client.post.return_value = fake_resp
            mock_client_cls.return_value = mock_client

            res = adapter.transcribe_file(wav, language="auto")
            assert res.status == "COMPLETED"
            assert res.engine == "sarvam (saaras:v4)"
            assert len(res.segments) == 1
            assert res.segments[0].text == "ನಾಳೆ gate ಬಳಿ ಬನ್ನಿ"
            assert res.segments[0].detected_language == "kn"
            assert res.segments[0].text_mode == "ORIGINAL"
            assert res.segments[0].translated_text is None
            call_kwargs = mock_client.post.call_args.kwargs
            assert call_kwargs["headers"]["api-subscription-key"] == secret
            assert call_kwargs["data"]["language_code"] == "unknown"
            assert call_kwargs["data"]["mode"] == "codemix"

        # 500 error echoing key must redact the secret
        err_resp = MagicMock()
        err_resp.status_code = 500
        err_resp.text = f"boom echoing {secret}"
        with patch("app.services.sarvam_asr_adapter.httpx.Client") as mock_client_cls:
            mock_client = MagicMock()
            mock_client.__enter__.return_value = mock_client
            mock_client.post.return_value = err_resp
            mock_client_cls.return_value = mock_client

            res_err = adapter.transcribe_file(wav, language="kn")
            assert res_err.status == "FAILED"
            assert secret not in res_err.note
    finally:
        wav.unlink(missing_ok=True)


class _DummyFallback(BaseASRAdapter):
    def status_info(self) -> dict:
        return {"provider": "faster_whisper", "model_size": "small", "weights_cached": True}

    def transcribe_file(self, audio_path: Path, language: str | None = None) -> ASRResult:
        return ASRResult(status="COMPLETED", engine="faster-whisper (small)", note="Local ok", segments=[])


def test_hybrid_fallback_is_explicit():
    wav = _write_temp_wav(0.6)
    try:
        primary = SarvamASRAdapter(api_key="sk_test")
        hybrid = HybridASRAdapter(primary=primary, fallback=_DummyFallback())
        with patch.object(primary, "transcribe_file", return_value=ASRResult(status="FAILED", engine="sarvam", note="timeout")):
            res = hybrid.transcribe_file(wav, language="kn")
            assert res.status == "COMPLETED"
            assert "[fallback]" in res.engine
            assert "Sarvam unavailable" in res.note
    finally:
        wav.unlink(missing_ok=True)


def test_adapter_routing_auto():
    settings = get_settings()
    orig_provider = settings.asr_provider
    orig_key = settings.sarvam_api_key
    orig_fb = settings.sarvam_fallback_to_local
    try:
        settings.asr_provider = "auto"
        settings.sarvam_api_key = None
        reset_asr_adapter_cache()
        assert isinstance(get_asr_adapter(), FasterWhisperAdapter)

        settings.sarvam_api_key = "sk_demo"
        settings.sarvam_fallback_to_local = True
        reset_asr_adapter_cache()
        assert isinstance(get_asr_adapter(), HybridASRAdapter)

        settings.sarvam_fallback_to_local = False
        reset_asr_adapter_cache()
        assert isinstance(get_asr_adapter(), SarvamASRAdapter)
    finally:
        settings.asr_provider = orig_provider
        settings.sarvam_api_key = orig_key
        settings.sarvam_fallback_to_local = orig_fb
        reset_asr_adapter_cache()

