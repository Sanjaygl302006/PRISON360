"""Non-destructive audio preprocessing targeting 16 kHz mono WAV for ASR."""

from __future__ import annotations

import wave
from pathlib import Path
from typing import Dict, Any

import numpy as np


def inspect_audio_file(audio_path: Path) -> Dict[str, Any]:
    """Safely inspect audio metadata without modifying the source file."""
    if not audio_path.is_file():
        return {"ok": False, "error": f"File not found: {audio_path}"}
    if audio_path.suffix.lower() == ".wav":
        try:
            with wave.open(str(audio_path), "rb") as wf:
                sr = wf.getframerate()
                ch = wf.getnchannels()
                frames = wf.getnframes()
                return {
                    "ok": True,
                    "format": "wav",
                    "sample_rate": sr,
                    "channels": ch,
                    "duration_sec": round(frames / float(sr), 3) if sr > 0 else 0.0,
                    "size_bytes": audio_path.stat().st_size,
                }
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    try:
        import av

        with av.open(str(audio_path)) as container:
            stream = next((s for s in container.streams if s.type == "audio"), None)
            if not stream:
                return {"ok": False, "error": "No audio stream present"}
            dur = float(container.duration) / av.time_base if container.duration else 0.0
            return {
                "ok": True,
                "format": audio_path.suffix.lower().lstrip("."),
                "sample_rate": stream.rate,
                "channels": stream.channels,
                "duration_sec": round(dur, 3),
                "size_bytes": audio_path.stat().st_size,
            }
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def convert_to_mono_16k_wav(
    source_path: Path,
    dest_path: Path,
    target_sr: int = 16000,
    normalize_peak: bool = False,
) -> Dict[str, Any]:
    """Convert audio to mono 16 kHz PCM16 WAV into a SEPARATE destination path (never overwrites source)."""
    if source_path.resolve() == dest_path.resolve():
        raise ValueError("Destination must differ from source path to preserve original evidence.")
    import av

    resampler = av.audio.resampler.AudioResampler(format="s16", layout="mono", rate=target_sr)
    chunks: list[np.ndarray] = []
    with av.open(str(source_path)) as container:
        stream = next((s for s in container.streams if s.type == "audio"), None)
        if not stream:
            raise ValueError(f"No audio stream found in {source_path}")
        for frame in container.decode(stream):
            for out_frame in resampler.resample(frame):
                arr = out_frame.to_ndarray()
                chunks.append(arr.reshape(-1))

    if not chunks:
        raise ValueError(f"No decodable audio samples in {source_path}")

    pcm = np.concatenate(chunks).astype(np.float32)
    if normalize_peak:
        peak = float(np.max(np.abs(pcm)))
        if peak > 0:
            pcm = (pcm / peak) * 30000.0
    pcm_i16 = np.clip(pcm, -32768, 32767).astype(np.int16)

    dest_path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(dest_path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(target_sr)
        wf.writeframes(pcm_i16.tobytes())

    return {
        "source_path": str(source_path),
        "dest_path": str(dest_path),
        "sample_rate": target_sr,
        "channels": 1,
        "duration_sec": round(len(pcm_i16) / float(target_sr), 3),
    }

