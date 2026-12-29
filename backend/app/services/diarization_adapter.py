"""Lightweight, honest acoustic speaker-turn heuristic adapter.

NOTE:
- Neural speaker diarization (e.g., pyannote.audio) is NOT installed in this environment.
- This adapter uses ONLY already-installed numpy + PyAV to detect clear acoustic
  shifts (spectral centroid + RMS energy + inter-segment pause >= 0.6s) across
  Whisper segment windows.
- All labels are strictly anonymous ('Speaker 1', 'Speaker 2', ...) and marked
  speaker_uncertainty=True. NEVER maps acoustic characteristics to real-world identity.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path
from typing import List

import numpy as np


class BaseDiarizationAdapter(ABC):
    @abstractmethod
    def status_info(self) -> dict:
        raise NotImplementedError

    @abstractmethod
    def assign_turns(self, wav_16k_path: Path, segments: list) -> None:
        """Annotate segments in-place with anonymous speaker_label and speaker_uncertainty."""
        raise NotImplementedError


class EnergySpectralTurnHeuristic(BaseDiarizationAdapter):
    """Zero-download anonymous speaker-turn segmentation heuristic."""

    PAUSE_THRESHOLD_SEC = 0.6
    CENTROID_SHIFT_HZ = 260.0
    RMS_RATIO_THRESHOLD = 1.7

    def status_info(self) -> dict:
        return {
            "provider": "acoustic_turn_heuristic",
            "neural_diarization_available": False,
            "anonymous_labels_only": True,
            "note": (
                "Lightweight acoustic pause + spectral-centroid heuristic (anonymous 'Speaker 1' / 'Speaker 2' only). "
                "Neural diarization (pyannote.audio) is not installed. All speaker assignments are uncertain and "
                "must never be treated as verified real-world identity."
            ),
        }

    def assign_turns(self, wav_16k_path: Path, segments: list) -> None:
        if not segments:
            return
        if len(segments) == 1:
            segments[0].speaker_label = "Speaker 1"
            segments[0].speaker_uncertainty = True
            return

        try:
            import wave

            with wave.open(str(wav_16k_path), "rb") as wf:
                sr = wf.getframerate()
                if wf.getnchannels() != 1 or wf.getsampwidth() != 2 or sr <= 0:
                    for seg in segments:
                        seg.speaker_label = "Speaker Unknown"
                        seg.speaker_uncertainty = True
                    return
                raw = wf.readframes(wf.getnframes())
            pcm = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
        except Exception:
            for seg in segments:
                seg.speaker_label = "Speaker Unknown"
                seg.speaker_uncertainty = True
            return

        def _features(start_s: float, end_s: float):
            a = max(0, int(start_s * sr))
            b = min(len(pcm), max(a + 160, int(end_s * sr)))
            clip = pcm[a:b]
            if clip.size < 160:
                return 0.0, 0.0
            rms = float(np.sqrt(np.mean(clip * clip)) + 1e-8)
            win = np.hanning(clip.size)
            spec = np.abs(np.fft.rfft(clip * win))
            freqs = np.fft.rfftfreq(clip.size, d=1.0 / sr)
            denom = float(np.sum(spec)) + 1e-8
            centroid = float(np.sum(freqs * spec) / denom)
            return rms, centroid

        feats = [_features(s.start_time_sec, s.end_time_sec) for s in segments]
        current_spk = 1
        segments[0].speaker_label = f"Speaker {current_spk}"
        segments[0].speaker_uncertainty = True

        for i in range(1, len(segments)):
            prev_s = segments[i - 1]
            curr_s = segments[i]
            pause = max(0.0, float(curr_s.start_time_sec) - float(prev_s.end_time_sec))
            rms_prev, cen_prev = feats[i - 1]
            rms_curr, cen_curr = feats[i]

            if rms_prev < 0.002 or rms_curr < 0.002:
                curr_s.speaker_label = "Speaker Unknown"
                curr_s.speaker_uncertainty = True
                continue

            centroid_delta = abs(cen_curr - cen_prev)
            rms_ratio = max(rms_curr / rms_prev, rms_prev / rms_curr)
            if pause >= self.PAUSE_THRESHOLD_SEC and (
                centroid_delta >= self.CENTROID_SHIFT_HZ or rms_ratio >= self.RMS_RATIO_THRESHOLD
            ):
                current_spk = 2 if current_spk == 1 else 1

            curr_s.speaker_label = f"Speaker {current_spk}"
            curr_s.speaker_uncertainty = True


_diarizer_singleton: BaseDiarizationAdapter | None = None


def get_diarization_adapter() -> BaseDiarizationAdapter:
    global _diarizer_singleton
    if _diarizer_singleton is None:
        _diarizer_singleton = EnergySpectralTurnHeuristic()
    return _diarizer_singleton

