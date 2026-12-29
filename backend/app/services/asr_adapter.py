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


@dataclass
class ASRResult:
    status: str  # COMPLETED | TRANSCRIPTION_PENDING | FAILED
    engine: str
    note: str
    segments: List[ASRSegment] = field(default_factory=list)


class BaseASRAdapter(ABC):
    """Interface allowing PRISON360 to benchmark/swap Whisper, IndicWhisper, or Bhashini adapters."""

    @abstractmethod
    def status_info(self) -> dict:
        raise NotImplementedError

    @abstractmethod
    def transcribe_file(self, audio_path: Path) -> ASRResult:
        raise NotImplementedError


class FasterWhisperAdapter(BaseASRAdapter):
    """Local Faster-Whisper adapter (runs offline once weights are cached)."""

    def __init__(self, model_size: str = "base", device: str = "cpu", compute_type: str = "int8"):
        self.model_size = model_size
        self.device = device
        self.compute_type = compute_type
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

    def _load_model(self):
        if self._model is not None:
            return self._model
        from faster_whisper import WhisperModel

        logger.info("loading_whisper_model", model_size=self.model_size, device=self.device)
        # Allow local cache first; falls back to download only if network permits
        self._model = WhisperModel(
            self.model_size,
            device=self.device,
            compute_type=self.compute_type,
        )
        return self._model

    def transcribe_file(self, audio_path: Path) -> ASRResult:
        if not self._available:
            return ASRResult(
                status="TRANSCRIPTION_PENDING",
                engine="faster_whisper (unavailable)",
                note=self._init_error or "faster-whisper package is not installed.",
            )
        try:
            model = self._load_model()
            segments_iter, info = model.transcribe(
                str(audio_path),
                beam_size=5,
                vad_filter=True,
                task="transcribe",
            )
            segments: List[ASRSegment] = []
            for seg in segments_iter:
                txt = (seg.text or "").strip()
                if not txt:
                    continue
                conf = None
                if getattr(seg, "avg_logprob", None) is not None:
                    # Convert log-probability heuristically to [0, 1] display confidence
                    import math
                    conf = round(max(0.05, min(0.99, math.exp(seg.avg_logprob))), 2)
                segments.append(
                    ASRSegment(
                        start_time_sec=round(float(seg.start), 2),
                        end_time_sec=round(float(seg.end), 2),
                        text=txt,
                        confidence=conf,
                        detected_language=getattr(info, "language", None),
                        speaker_label="Speaker Unknown",
                    )
                )
            return ASRResult(
                status="COMPLETED",
                engine=f"faster-whisper ({self.model_size})",
                note=f"Transcribed {len(segments)} segment(s). Primary detected language: {getattr(info, 'language', 'und')}.",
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


class UnavailableASRAdapter(BaseASRAdapter):
    """Explicit placeholder adapter when ASR is disabled via config."""

    def status_info(self) -> dict:
        return {
            "provider": "unavailable",
            "package_installed": False,
            "model_loaded": False,
            "note": "ASR provider disabled by configuration (ASR_PROVIDER=unavailable).",
        }

    def transcribe_file(self, audio_path: Path) -> ASRResult:
        return ASRResult(
            status="TRANSCRIPTION_PENDING",
            engine="none",
            note="ASR is currently disabled by configuration. Upload saved; transcription pending.",
        )


_adapter_singleton: Optional[BaseASRAdapter] = None


def get_asr_adapter() -> BaseASRAdapter:
    global _adapter_singleton
    if _adapter_singleton is None:
        settings = get_settings()
        if settings.asr_provider == "unavailable":
            _adapter_singleton = UnavailableASRAdapter()
        else:
            _adapter_singleton = FasterWhisperAdapter(
                model_size=settings.whisper_model_size,
                device=settings.whisper_device,
                compute_type=settings.whisper_compute_type,
            )
    return _adapter_singleton

