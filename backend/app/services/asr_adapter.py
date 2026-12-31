"""Modular local-first multilingual Speech-to-Text (ASR) adapter.

Supports faster-whisper when installed and model weights are locally available.
If no ASR model is ready, returns an honest TRANSCRIPTION_PENDING status
instead of fabricating transcript output.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional

from app.core.config import get_settings
from app.core.logging import get_logger

logger = get_logger("prison360.asr")


@dataclass
class ASRSegment:
    start_time_sec: float
    end_time_sec: float
    text: str
    confidence: Optional[float] = None
    detected_language: Optional[str] = None
    speaker_label: str = "Speaker Unknown"
    speaker_uncertainty: bool = True
    text_mode: str = "ORIGINAL"  # ORIGINAL | ENGLISH_TRANSLATION | UNCERTAIN
    translated_text: Optional[str] = None


@dataclass
class ASRResult:
    status: str  # COMPLETED | TRANSCRIPTION_PENDING | FAILED
    engine: str
    note: str
    segments: List[ASRSegment] = field(default_factory=list)


def decode_to_16k_mono_wav(audio_path: Path) -> Optional[Path]:
    """Convert any audio clip to clean 16 kHz mono PCM16 WAV with gentle peak normalization for quiet mics."""
    import tempfile
    import wave
    import av
    import numpy as np

    resampler = av.audio.resampler.AudioResampler(format="s16", layout="mono", rate=16000)
    chunks = []
    with av.open(str(audio_path)) as container:
        stream = next((s for s in container.streams if s.type == "audio"), None)
        if not stream:
            return None
        for frame in container.decode(stream):
            for out_frame in resampler.resample(frame):
                chunks.append(out_frame.to_ndarray().reshape(-1))
    if not chunks:
        return None

    pcm = np.concatenate(chunks).astype(np.float32)
    # Gentle peak normalization ONLY when audio is noticeably quiet (laptop mics!)
    peak = float(np.max(np.abs(pcm)))
    if 80.0 < peak < 18000.0:
        gain = min(8.0, 22000.0 / peak)
        pcm = pcm * gain
    pcm_i16 = np.clip(pcm, -32768, 32767).astype(np.int16)

    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".wav")
    tmp_path = Path(tmp.name)
    tmp.close()
    with wave.open(str(tmp_path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(16000)
        wf.writeframes(pcm_i16.tobytes())
    return tmp_path


class BaseASRAdapter(ABC):
    """Interface allowing PRISON360 to benchmark/swap Sarvam AI, Whisper, IndicWhisper, or Bhashini adapters."""

    @abstractmethod
    def status_info(self) -> dict:
        raise NotImplementedError

    @abstractmethod
    def transcribe_file(self, audio_path: Path, language: Optional[str] = None) -> ASRResult:
        raise NotImplementedError


class FasterWhisperAdapter(BaseASRAdapter):
    """Local Faster-Whisper adapter (runs offline once weights are cached)."""

    SUPPORTED_ASR_LANGS = {"ta", "te", "kn", "hi", "ml", "en"}

    def __init__(
        self,
        model_size: str = "small",
        device: str = "cpu",
        compute_type: str = "int8",
        model_dir: Optional[str] = None,
        vad_threshold: float = 0.5,
        lid_confidence_floor: float = 0.55,
    ):
        self.model_size = model_size
        self.device = device
        self.compute_type = compute_type
        self.model_dir = model_dir
        self.vad_threshold = vad_threshold
        self.lid_confidence_floor = lid_confidence_floor
        self._model = None
        self._available = False
        self._init_error: Optional[str] = None
        try:
            import faster_whisper  # noqa: F401
            self._available = True
        except ImportError as exc:
            self._init_error = f"faster-whisper not installed: {exc}"

    def _is_weights_cached(self) -> bool:
        try:
            cache_dir = Path.home() / ".cache" / "huggingface" / "hub"
            if not cache_dir.exists():
                return False
            needle = f"faster-whisper-{self.model_size}".lower()
            return any(needle in p.name.lower() for p in cache_dir.iterdir() if p.is_dir())
        except Exception:
            return False

    def status_info(self) -> dict:
        cached = self._is_weights_cached()
        return {
            "provider": "faster_whisper",
            "package_installed": self._available,
            "weights_cached": cached,
            "model_loaded": self._model is not None,
            "model_size": self.model_size,
            "device": self.device,
            "compute_type": self.compute_type,
            "note": (
                f"Local Faster-Whisper ({self.model_size}) weights cached and ready for offline speech-to-text."
                if (self._available and cached)
                else (
                    f"faster-whisper is installed. Model '{self.model_size}' weights are not cached yet — first transcription with internet access downloads them once for offline use."
                    if self._available
                    else self._init_error
                )
            ),
        }

    def _resolve_local_model_path(self) -> str:
        if self.model_dir:
            base = Path(self.model_dir)
            for candidate in (base / f"whisper-{self.model_size}", base / f"faster-whisper-{self.model_size}", base):
                if candidate.is_dir() and (candidate / "model.bin").is_file():
                    return str(candidate)
        return self.model_size

    def _load_model(self):
        if self._model is not None:
            return self._model
        from faster_whisper import WhisperModel

        model_ref = self._resolve_local_model_path()
        logger.info("loading_whisper_model", model_size=model_ref, device=self.device)
        try:
            self._model = WhisperModel(
                model_ref,
                device=self.device,
                compute_type=self.compute_type,
            )
        except Exception as exc:
            if self.device != "cpu" or self.compute_type != "int8":
                logger.warning("whisper_gpu_fallback_to_cpu", error=str(exc), original_device=self.device)
                self.device = "cpu"
                self.compute_type = "int8"
                self._model = WhisperModel(model_ref, device="cpu", compute_type="int8")
            else:
                raise
        return self._model

    def _prepare_16k_mono_wav(self, audio_path: Path) -> Optional[Path]:
        return decode_to_16k_mono_wav(audio_path)

    def transcribe_file(self, audio_path: Path, language: Optional[str] = None) -> ASRResult:
        if not self._available:
            return ASRResult(
                status="TRANSCRIPTION_PENDING",
                engine="faster_whisper (unavailable)",
                note=self._init_error or "faster-whisper package is not installed.",
            )
        if not audio_path.exists():
            return ASRResult(
                status="FAILED",
                engine=f"faster-whisper ({self.model_size})",
                note="Audio file does not exist on disk.",
            )
        if audio_path.stat().st_size < 100:
            return ASRResult(
                status="FAILED",
                engine=f"faster-whisper ({self.model_size})",
                note="Audio file is empty or too small to contain speech.",
            )
        wav_path: Optional[Path] = None
        try:
            model = self._load_model()
            try:
                wav_path = self._prepare_16k_mono_wav(audio_path)
            except Exception as exc:
                return ASRResult(
                    status="FAILED",
                    engine=f"faster-whisper ({self.model_size})",
                    note=f"Audio decoding failed (corrupted or unsupported format): {str(exc)[:180]}",
                )
            if wav_path is None:
                return ASRResult(
                    status="FAILED",
                    engine=f"faster-whisper ({self.model_size})",
                    note="No decodable audio stream found in file (empty or unsupported container).",
                )
            # Check decoded duration safely before running inference
            import wave
            with wave.open(str(wav_path), "rb") as _wf:
                decoded_dur = _wf.getnframes() / float(_wf.getframerate() or 16000)
            if decoded_dur < 0.2:
                return ASRResult(
                    status="COMPLETED",
                    engine=f"faster-whisper ({self.model_size})",
                    note=f"Audio duration ({decoded_dur:.2f}s) is too short to transcribe speech.",
                    segments=[],
                )
            target_path = wav_path

            # Native-language transcription ONLY (no automatic English translation).
            # Kannada/Hindi keep source-language decoding directly via task="transcribe".
            use_translate = False
            task_mode = "transcribe"
            is_indic = language in ("kn", "hi")

            kwargs = {
                "beam_size": 5,
                "temperature": 0.0,
                "repetition_penalty": 1.25,
                "no_repeat_ngram_size": 3,
                "vad_filter": True,
                "vad_parameters": {"threshold": self.vad_threshold, "min_silence_duration_ms": 400},
                "condition_on_previous_text": False,
                "no_speech_threshold": 0.65 if is_indic else 0.6,
                "compression_ratio_threshold": 2.2 if is_indic else 2.0,
                "task": task_mode,
            }
            if language and language not in ("auto", "und", "mixed"):
                kwargs["language"] = language
                # Guide decoder toward the target Unicode script (prevents script drift)
                if language == "kn":
                    kwargs["initial_prompt"] = "ಇದು ಕನ್ನಡ ಭಾಷೆಯ ಸಂಭಾಷಣೆ. ನಮಸ್ಕಾರ, ನಾಳೆ ಮನೆಗೆ ಬನ್ನಿ."
                elif language == "hi":
                    kwargs["initial_prompt"] = "यह हिंदी भाषा की बातचीत है। नमस्ते, कल आइए।"
                elif language == "ta":
                    kwargs["initial_prompt"] = "இது தமிழ் மொழி உரையாடல். வணக்கம், நாளை வாருங்கள்."
                elif language == "te":
                    kwargs["initial_prompt"] = "ఇది తెలుగు భాష సంభాషణ. నమస్కారం, రేపు రండి."
                elif language == "ml":
                    kwargs["initial_prompt"] = "ഇത് മലയാളം സംഭാഷണമാണ്. നമസ്കാരം."
            segments_iter, info = model.transcribe(str(target_path), **kwargs)
            raw_lang = getattr(info, "language", None)
            raw_prob = float(getattr(info, "language_probability", 1.0) or 1.0)
            detected_lang = (
                raw_lang
                if (raw_lang in self.SUPPORTED_ASR_LANGS and raw_prob >= self.lid_confidence_floor)
                else "mixed"
            )
            segments: List[ASRSegment] = []
            max_nsp = 0.65 if is_indic else 0.6
            min_logprob = -1.2
            max_cr = 2.2 if is_indic else 2.0
            for seg in segments_iter:
                txt = (seg.text or "").strip()
                if not txt or len(txt) < 2:
                    continue
                # Hard anti-hallucination guards against Whisper silence/noise loops
                if getattr(seg, "no_speech_prob", 0.0) > max_nsp:
                    continue
                if getattr(seg, "avg_logprob", 0.0) < min_logprob:
                    continue
                if getattr(seg, "compression_ratio", 0.0) > max_cr:
                    continue
                words = [w.strip(".,!?;:\"'").lower() for w in txt.split() if w.strip(".,!?;:\"'")]
                if len(words) >= 4 and len(set(words)) <= max(1, len(words) // 3):
                    continue
                # Reject repeated phrase loops like "Ok, Ok, Ok, Ok"
                if any(
                    len(words) >= i + 3 and words[i] == words[i + 1] == words[i + 2]
                    for i in range(max(0, len(words) - 2))
                ):
                    continue
                conf = None
                if getattr(seg, "avg_logprob", None) is not None:
                    import math
                    conf = round(max(0.05, min(0.99, math.exp(seg.avg_logprob))), 2)
                src_lang = language if (language and language not in ("auto", "und")) else getattr(info, "language", "und")
                segments.append(
                    ASRSegment(
                        start_time_sec=round(float(seg.start), 2),
                        end_time_sec=round(float(seg.end), 2),
                        text=txt,
                        confidence=conf,
                        detected_language=detected_lang,
                        speaker_label="Speaker 1",
                        speaker_uncertainty=True,
                        text_mode="ORIGINAL",
                        translated_text=None,
                    )
                )

            # Retry once with vad_filter=False if VAD stripped quiet speech on audio >= 0.5s
            if not segments and decoded_dur >= 0.5 and kwargs.get("vad_filter", True):
                retry_kwargs = dict(kwargs)
                retry_kwargs["vad_filter"] = False
                retry_kwargs.pop("vad_parameters", None)
                retry_iter, retry_info = model.transcribe(str(target_path), **retry_kwargs)
                for seg in retry_iter:
                    txt = (seg.text or "").strip()
                    if not txt or len(txt) < 2:
                        continue
                    if getattr(seg, "no_speech_prob", 0.0) > max_nsp or getattr(seg, "avg_logprob", 0.0) < min_logprob:
                        continue
                    segments.append(
                        ASRSegment(
                            start_time_sec=round(float(seg.start), 2),
                            end_time_sec=round(float(seg.end), 2),
                            text=txt,
                            confidence=0.65,
                            detected_language=getattr(retry_info, "language", detected_lang) or detected_lang,
                            speaker_label="Speaker 1",
                            speaker_uncertainty=True,
                            text_mode="ORIGINAL",
                            translated_text=None,
                        )
                    )
            # Assign lightweight anonymous speaker-turn heuristic (always speaker_uncertainty=True)
            if segments and wav_path is not None:
                from app.services.diarization_adapter import get_diarization_adapter
                get_diarization_adapter().assign_turns(wav_path, segments)

            engine_label = f"faster-whisper ({self.model_size})"
            mode_note = f" Native transcription only (no translation). Source language: {language or getattr(info, 'language', 'und')}."
            long_note = " Warning: long recording (>30 min) processed synchronously." if decoded_dur > 1800 else ""
            return ASRResult(
                status="COMPLETED",
                engine=f"faster-whisper ({self.model_size})",
                note=f"Transcribed {len(segments)} segment(s). Primary detected language: {detected_lang}.",
                segments=segments,
            )
        except Exception as exc:
            logger.warning("asr_transcription_deferred", error=str(exc), audio_path=str(audio_path))
            return ASRResult(
                status="TRANSCRIPTION_PENDING",
                engine=f"faster-whisper ({self.model_size})",
                note=(
                    "Local ASR model could not run in this environment (weights not cached offline or codec error). "
                    f"Detail: {str(exc)[:220]}. Audio is safely stored and ready for manual transcript submission or local model retry."
                ),
            )
        finally:
            if wav_path and wav_path.exists():
                try:
                    wav_path.unlink()
                except Exception:
                    pass


class UnavailableASRAdapter(BaseASRAdapter):
    """Explicit placeholder adapter when ASR is disabled via config."""

    def status_info(self) -> dict:
        return {
            "provider": "unavailable",
            "package_installed": False,
            "model_loaded": False,
            "note": "ASR provider disabled by configuration (ASR_PROVIDER=unavailable).",
        }

    def transcribe_file(self, audio_path: Path, language: Optional[str] = None) -> ASRResult:
        return ASRResult(
            status="TRANSCRIPTION_PENDING",
            engine="none",
            note="ASR is currently disabled by configuration. Upload saved; transcription pending.",
        )


_adapter_singleton: Optional[BaseASRAdapter] = None


def reset_asr_adapter_cache() -> None:
    """Clear the cached ASR adapter singleton (used after config changes or in tests)."""
    global _adapter_singleton
    _adapter_singleton = None


def get_asr_adapter() -> BaseASRAdapter:
    global _adapter_singleton
    if _adapter_singleton is None:
        settings = get_settings()
        provider = (settings.asr_provider or "faster_whisper").strip().lower()

        if provider == "unavailable":
            _adapter_singleton = UnavailableASRAdapter()
        else:
            _adapter_singleton = FasterWhisperAdapter(
                model_size=settings.whisper_asr_model or settings.whisper_model_size,
                device=settings.whisper_device,
                compute_type=settings.whisper_compute_type,
                model_dir=settings.model_dir,
                vad_threshold=settings.vad_threshold,
                lid_confidence_floor=settings.lid_confidence_floor,
            )
    return _adapter_singleton

