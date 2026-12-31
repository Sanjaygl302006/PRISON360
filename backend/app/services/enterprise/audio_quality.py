"""Feature 9: Audio Quality Intelligence (technical signal metrics only)."""

from __future__ import annotations

import math
import struct
import wave
from pathlib import Path
from typing import Any, Dict, List

from sqlalchemy.orm import Session

from app.core.storage import get_storage_backend
from app.models.entities import AudioQualityReport, Recording
from app.services.audio_utils import inspect_audio_metadata


def analyze_recording_audio_quality(db: Session, rec: Recording) -> AudioQualityReport:
    storage = get_storage_backend()
    audio_path = storage.get_path(rec.storage_key) if rec.storage_key else None

    issues: List[str] = []
    affected: List[Dict[str, Any]] = []
    rms_level = 0.0
    peak_level = 0.0
    clipping_ratio = 0.0
    silence_ratio = 0.0
    duration_sec = rec.duration_seconds or 0.0
    sample_rate = None
    channels = None
    limitations = "Technical signal metrics only; never infers identity, emotion, or intent."

    if not audio_path or not audio_path.exists():
        classification = "CORRUPT"
        issues.append("MISSING_AUDIO_FILE")
        suggested = "Verify protected storage availability or re-upload original audio."
    else:
        duration_sec, sample_rate, channels, peaks = inspect_audio_metadata(audio_path)
        if duration_sec <= 0.0:
            issues.append("CORRUPT_OR_UNREADABLE_AUDIO")

        # Exact PCM analysis for WAV; peak-based estimate for compressed formats
        if audio_path.suffix.lower() == ".wav":
            try:
                with wave.open(str(audio_path), "rb") as wf:
                    n_frames = wf.getnframes()
                    sampwidth = wf.getsampwidth()
                    if sampwidth == 2 and n_frames > 0:
                        raw = wf.readframes(min(n_frames, 48000 * 120))
                        cnt = len(raw) // 2
                        samples = struct.unpack(f"<{cnt}h", raw[: cnt * 2])
                        if samples:
                            sq_sum = sum((s / 32768.0) ** 2 for s in samples)
                            rms_level = round(math.sqrt(sq_sum / len(samples)), 4)
                            peak_level = round(max(abs(s) for s in samples) / 32768.0, 4)
                            clipped = sum(1 for s in samples if abs(s) >= 32440)
                            silent = sum(1 for s in samples if abs(s) <= 320)
                            clipping_ratio = round(clipped / len(samples), 4)
                            silence_ratio = round(silent / len(samples), 4)
            except Exception:
                limitations += " WAV PCM inspection fell back to header metadata."
        elif peaks:
            peak_level = round(max(peaks), 4)
            rms_level = round(sum(peaks) / len(peaks), 4)
            clipping_ratio = round(sum(1 for p in peaks if p >= 0.98) / len(peaks), 4)
            silence_ratio = round(sum(1 for p in peaks if p <= 0.02) / len(peaks), 4)

        if sample_rate is not None and sample_rate < 8000:
            issues.append("LOW_SAMPLE_RATE")
        if clipping_ratio > 0.05:
            issues.append("AUDIO_CLIPPING")
            affected.append({"start_sec": 0.0, "end_sec": duration_sec, "issue": "CLIPPING"})
        if silence_ratio > 0.85:
            issues.append("EXCESSIVE_SILENCE_OR_LOW_SIGNAL")
            affected.append({"start_sec": 0.0, "end_sec": duration_sec, "issue": "LOW_SIGNAL"})
        if rms_level < 0.01 and "EXCESSIVE_SILENCE_OR_LOW_SIGNAL" not in issues:
            issues.append("LOW_SIGNAL_LEVEL")

        if "CORRUPT_OR_UNREADABLE_AUDIO" in issues:
            classification = "CORRUPT"
            suggested = "Re-check file format or upload an uncorrupted recording."
        elif len(issues) >= 2 or "AUDIO_CLIPPING" in issues:
            classification = "POOR"
            suggested = "Review microphone gain/noise floor and consider manual transcript verification."
        elif len(issues) == 1:
            classification = "FAIR"
            suggested = "Minor signal issue detected; review affected segments carefully."
        else:
            classification = "GOOD"
            suggested = "Signal quality is suitable for standard ASR and human review."

    report = AudioQualityReport(
        recording_id=rec.id,
        prison_id=rec.prison_id,
        quality_classification=classification,
        duration_seconds=duration_sec,
        sample_rate_hz=sample_rate,
        channels=channels,
        rms_level=rms_level,
        peak_level=peak_level,
        clipping_ratio=clipping_ratio,
        silence_ratio=silence_ratio,
        issues=issues,
        affected_timestamps=affected,
        suggested_action=suggested,
        measurement_limitations=limitations,
    )
    db.add(report)
    db.flush()
    return report
