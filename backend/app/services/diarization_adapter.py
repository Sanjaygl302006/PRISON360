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
from dataclasses import dataclass
from datetime import datetime, timezone
import os
from pathlib import Path
import tempfile
from typing import Dict, List, Optional, Tuple

import numpy as np


class DiarizationDisabledError(RuntimeError):
    """Raised when DIARIZATION_ENABLED is false."""


class DiarizationModelUnavailableError(RuntimeError):
    """Raised when the configured diarization model cannot be loaded locally."""


@dataclass
class DiarizationInterval:
    speaker_label: str
    start_time_sec: float
    end_time_sec: float
    diarization_confidence: Optional[float] = None
    is_overlap: bool = False
    is_uncertain: bool = True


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


def reset_diarization_adapter_cache() -> None:
    global _diarizer_singleton
    _diarizer_singleton = None


def _load_pcm_16k_mono(audio_path: Path) -> Tuple[np.ndarray, int]:
    """Read 16kHz mono PCM from WAV or decode via PyAV using a secure temp WAV that is always cleaned up."""
    import wave

    if audio_path.suffix.lower() == ".wav":
        try:
            with wave.open(str(audio_path), "rb") as wf:
                sr = wf.getframerate()
                if wf.getnchannels() == 1 and wf.getsampwidth() == 2 and sr > 0:
                    raw = wf.readframes(wf.getnframes())
                    pcm = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
                    return pcm, sr
        except Exception:
            pass

    import av

    tmp_fd, tmp_name = tempfile.mkstemp(prefix="p360_diar_", suffix=".wav")
    os.close(tmp_fd)
    tmp_path = Path(tmp_name)
    try:
        chunks: List[np.ndarray] = []
        resampler = av.audio.resampler.AudioResampler(format="s16", layout="mono", rate=16000)
        with av.open(str(audio_path)) as container:
            stream = next((s for s in container.streams if s.type == "audio"), None)
            if stream is None:
                return np.zeros(0, dtype=np.float32), 16000
            for frame in container.decode(stream):
                for out_f in resampler.resample(frame):
                    arr = out_f.to_ndarray().reshape(-1).astype(np.float32) / 32768.0
                    if arr.size:
                        chunks.append(arr)
        if not chunks:
            return np.zeros(0, dtype=np.float32), 16000
        return np.concatenate(chunks), 16000
    finally:
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)


class AcousticClusteringDiarizer(BaseDiarizationAdapter):
    """Offline CPU anonymous speaker diarizer using VAD + acoustic feature clustering."""

    MODEL_VERSION = "acoustic-agglomerative-v1"

    def __init__(
        self,
        min_speakers: int = 1,
        max_speakers: int = 4,
        min_segment_duration: float = 0.5,
    ) -> None:
        self.min_speakers = max(1, min_speakers)
        self.max_speakers = max(self.min_speakers, max_speakers)
        self.min_segment_duration = max(0.2, float(min_segment_duration))

    def status_info(self) -> dict:
        return {
            "provider": "acoustic_agglomerative",
            "model_version": self.MODEL_VERSION,
            "neural_diarization_available": False,
            "anonymous_labels_only": True,
            "note": (
                "Offline CPU acoustic-clustering diarizer (anonymous Speaker 1..N / Speaker Unknown). "
                "Never performs cross-recording voice biometrics or identity inference."
            ),
        }

    def diarize_audio(self, audio_path: Path) -> List[DiarizationInterval]:
        pcm, sr = _load_pcm_16k_mono(audio_path)
        if pcm.size < int(sr * 0.2):
            return []

        win_sec = max(0.4, self.min_segment_duration)
        win_samples = max(160, int(win_sec * sr))
        hop_samples = win_samples

        windows: List[Tuple[float, float, np.ndarray, float]] = []
        for start_idx in range(0, pcm.size, hop_samples):
            end_idx = min(pcm.size, start_idx + win_samples)
            clip = pcm[start_idx:end_idx]
            if clip.size < max(160, win_samples // 3):
                continue
            rms = float(np.sqrt(np.mean(clip * clip)) + 1e-8)
            start_s = round(start_idx / float(sr), 2)
            end_s = round(end_idx / float(sr), 2)
            if rms < 0.004:
                continue  # Silence / background floor
            win = np.hanning(clip.size)
            spec = np.abs(np.fft.rfft(clip * win))
            freqs = np.fft.rfftfreq(clip.size, d=1.0 / sr)
            denom = float(np.sum(spec)) + 1e-8
            centroid = float(np.sum(freqs * spec) / denom)
            zcr = float(np.mean(np.abs(np.diff(np.signbit(clip).astype(np.int8)))))
            # 6 log-band energies + normalized centroid + zcr + log-rms
            n_bins = max(6, spec.size)
            bands = [
                float(np.log1p(np.mean(b)))
                for b in np.array_split(spec[:n_bins], 6)
                if b.size > 0
            ]
            while len(bands) < 6:
                bands.append(0.0)
            feat = np.array(bands + [centroid / 4000.0, zcr * 5.0, float(np.log1p(rms * 50.0))], dtype=np.float32)
            windows.append((start_s, end_s, feat, rms))

        if not windows:
            return []
        if len(windows) == 1:
            s, e, _, _ = windows[0]
            return [DiarizationInterval("Speaker 1", s, e, diarization_confidence=None, is_overlap=False, is_uncertain=True)]

        X = np.vstack([w[2] for w in windows])
        X_std = np.std(X, axis=0)
        X_norm = (X - np.mean(X, axis=0)) / np.where(X_std > 1e-6, X_std, 1.0)

        from sklearn.cluster import AgglomerativeClustering
        from sklearn.metrics import silhouette_score

        max_k = min(self.max_speakers, len(windows))
        best_k = self.min_speakers
        best_labels = np.zeros(len(windows), dtype=int)
        best_score = -1.0

        if max_k > 1 and len(windows) >= 3:
            for k in range(max(2, self.min_speakers), max_k + 1):
                if k >= len(windows):
                    continue
                labels_k = AgglomerativeClustering(n_clusters=k).fit_predict(X_norm)
                if len(set(labels_k)) < 2:
                    continue
                sil = float(silhouette_score(X_norm, labels_k))
                if sil > best_score and sil >= 0.22:
                    best_score = sil
                    best_k = k
                    best_labels = labels_k

        # Order cluster IDs deterministically by first appearance ("Speaker 1", "Speaker 2", ...)
        remap: Dict[int, str] = {}
        raw_intervals: List[DiarizationInterval] = []
        conf = round(max(0.35, min(0.92, 0.5 + best_score * 0.45)), 2) if best_score >= 0.22 else None

        for idx, (s, e, _feat, _rms) in enumerate(windows):
            cid = int(best_labels[idx])
            if cid not in remap:
                remap[cid] = f"Speaker {len(remap) + 1}"
            label = remap[cid]
            uncertain = best_k == 1 or (best_score < 0.28)
            raw_intervals.append(
                DiarizationInterval(
                    speaker_label=label,
                    start_time_sec=s,
                    end_time_sec=e,
                    diarization_confidence=conf,
                    is_overlap=False,
                    is_uncertain=uncertain,
                )
            )

        # Merge adjacent intervals for the same speaker
        merged: List[DiarizationInterval] = []
        for iv in raw_intervals:
            if merged and merged[-1].speaker_label == iv.speaker_label and iv.start_time_sec - merged[-1].end_time_sec <= 0.35:
                merged[-1].end_time_sec = iv.end_time_sec
                merged[-1].is_uncertain = merged[-1].is_uncertain or iv.is_uncertain
            else:
                merged.append(iv)
        return merged

    def assign_turns(self, wav_16k_path: Path, segments: list) -> None:
        intervals = self.diarize_audio(wav_16k_path)
        align_speakers_with_transcripts(intervals, segments)


class PyannoteDiarizationAdapter(BaseDiarizationAdapter):
    """Optional local-only pyannote.audio wrapper (never auto-downloads at startup)."""

    def __init__(self, model_name: str, device: str = "cpu") -> None:
        self.model_name = model_name
        self.device = device
        try:
            from pyannote.audio import Pipeline  # type: ignore

            self._pipeline = Pipeline.from_pretrained(model_name, local_files_only=True)
        except Exception as exc:
            raise DiarizationModelUnavailableError(
                f"Diarization model '{model_name}' is not installed or not cached locally: {exc}"
            ) from exc

    def status_info(self) -> dict:
        return {
            "provider": "pyannote",
            "model_version": self.model_name,
            "neural_diarization_available": True,
            "anonymous_labels_only": True,
        }

    def diarize_audio(self, audio_path: Path) -> List[DiarizationInterval]:
        diarization = self._pipeline(str(audio_path))
        remap: Dict[str, str] = {}
        out: List[DiarizationInterval] = []
        for turn, _, raw_spk in diarization.itertracks(yield_label=True):
            if raw_spk not in remap:
                remap[raw_spk] = f"Speaker {len(remap) + 1}"
            out.append(
                DiarizationInterval(
                    speaker_label=remap[raw_spk],
                    start_time_sec=round(float(turn.start), 2),
                    end_time_sec=round(float(turn.end), 2),
                    diarization_confidence=None,
                    is_overlap=False,
                    is_uncertain=False,
                )
            )
        return out

    def assign_turns(self, wav_16k_path: Path, segments: list) -> None:
        intervals = self.diarize_audio(wav_16k_path)
        align_speakers_with_transcripts(intervals, segments)


def align_speakers_with_transcripts(
    intervals: List[DiarizationInterval],
    segments: list,
    tolerance_sec: float = 0.25,
) -> List[Tuple[object, str, Optional[float], bool, bool]]:
    """Align diarization intervals to transcript segments without forcing uncertain matches."""
    aligned: List[Tuple[object, str, Optional[float], bool, bool]] = []
    for seg in segments:
        s0 = float(seg.start_time_sec)
        s1 = max(s0 + 0.05, float(seg.end_time_sec))
        dur = s1 - s0
        overlaps: Dict[str, float] = {}
        confs: List[float] = []
        for iv in intervals:
            ov = min(s1 + tolerance_sec, iv.end_time_sec) - max(s0 - tolerance_sec, iv.start_time_sec)
            if ov > 0:
                overlaps[iv.speaker_label] = overlaps.get(iv.speaker_label, 0.0) + ov
                if iv.diarization_confidence is not None:
                    confs.append(iv.diarization_confidence)

        if not overlaps:
            seg.speaker_label = "Speaker Unknown"
            seg.speaker_uncertainty = True
            aligned.append((seg, "Speaker Unknown", None, False, True))
            continue

        ranked = sorted(overlaps.items(), key=lambda kv: kv[1], reverse=True)
        top_spk, top_ov = ranked[0]
        is_overlap = len(ranked) > 1 and ranked[1][1] >= 0.25 * dur
        ambiguous = len(ranked) > 1 and ranked[1][1] >= 0.75 * top_ov
        if ambiguous or top_ov < 0.15 * dur:
            seg.speaker_label = "Speaker Unknown"
            seg.speaker_uncertainty = True
            aligned.append((seg, "Speaker Unknown", None, is_overlap, True))
        else:
            avg_conf = round(sum(confs) / len(confs), 2) if confs else None
            uncertain = is_overlap or (avg_conf is None)
            seg.speaker_label = top_spk
            seg.speaker_uncertainty = uncertain
            aligned.append((seg, top_spk, avg_conf, is_overlap, uncertain))
    return aligned


def get_diarization_adapter() -> BaseDiarizationAdapter:
    global _diarizer_singleton
    if _diarizer_singleton is None:
        from app.core.config import get_settings

        settings = get_settings()
        if not settings.diarization_enabled:
            raise DiarizationDisabledError("Speaker diarization is disabled (DIARIZATION_ENABLED=false).")
        model_name = (settings.diarization_model or "acoustic-agglomerative-v1").strip()
        if model_name in ("acoustic-agglomerative-v1", "heuristic"):
            _diarizer_singleton = AcousticClusteringDiarizer(
                min_speakers=settings.diarization_min_speakers,
                max_speakers=settings.diarization_max_speakers,
                min_segment_duration=settings.diarization_min_segment_duration,
            )
        else:
            _diarizer_singleton = PyannoteDiarizationAdapter(
                model_name=model_name,
                device=settings.diarization_device,
            )
    return _diarizer_singleton


def diarize_recording(
    db,
    recording,
    audio_path: Path,
    requested_by_id: Optional[str] = None,
):
    """Run speaker diarization for a recording, persist SpeakerSegments, and align TranscriptSegments."""
    from app.core.config import get_settings
    from app.models.entities import DiarizationJob, SpeakerCorrection, SpeakerSegment, TranscriptSegment

    settings = get_settings()
    job = DiarizationJob(
        recording_id=recording.id,
        model_name=settings.diarization_model,
        status="PROCESSING",
        requested_by_id=requested_by_id,
    )
    db.add(job)
    db.flush()

    try:
        adapter = get_diarization_adapter()
        if hasattr(adapter, "diarize_audio"):
            intervals = adapter.diarize_audio(audio_path)
        else:
            intervals = []

        segs = (
            db.query(TranscriptSegment)
            .filter(TranscriptSegment.recording_id == recording.id)
            .order_by(TranscriptSegment.segment_index.asc())
            .all()
        )
        # Preserve manually corrected transcript segments
        corrected_seg_ids = {
            c.transcript_segment_id
            for c in db.query(SpeakerCorrection).filter(SpeakerCorrection.recording_id == recording.id).all()
            if c.transcript_segment_id
        }
        alignable = [s for s in segs if s.id not in corrected_seg_ids]
        aligned = align_speakers_with_transcripts(intervals, alignable)

        # Replace previous auto-generated speaker segments (corrections table remains intact)
        db.query(SpeakerSegment).filter(SpeakerSegment.recording_id == recording.id).delete()

        created_rows: List[SpeakerSegment] = []
        model_ver = adapter.status_info().get("model_version", settings.diarization_model)
        if aligned:
            for seg, spk, dconf, overlap, uncertain in aligned:
                row = SpeakerSegment(
                    recording_id=recording.id,
                    transcript_segment_id=seg.id,
                    speaker_label=spk,
                    start_time_sec=seg.start_time_sec,
                    end_time_sec=seg.end_time_sec,
                    language_code=seg.language_code,
                    transcription_confidence=seg.asr_confidence,
                    diarization_confidence=dconf,
                    is_overlap=overlap,
                    is_uncertain=uncertain,
                    processing_status="COMPLETED",
                    model_version=model_ver,
                )
                db.add(row)
                created_rows.append(row)
        else:
            for iv in intervals:
                row = SpeakerSegment(
                    recording_id=recording.id,
                    transcript_segment_id=None,
                    speaker_label=iv.speaker_label,
                    start_time_sec=iv.start_time_sec,
                    end_time_sec=iv.end_time_sec,
                    language_code="und",
                    transcription_confidence=None,
                    diarization_confidence=iv.diarization_confidence,
                    is_overlap=iv.is_overlap,
                    is_uncertain=iv.is_uncertain,
                    processing_status="COMPLETED",
                    model_version=model_ver,
                )
                db.add(row)
                created_rows.append(row)

        unique_speakers = {r.speaker_label for r in created_rows if r.speaker_label != "Speaker Unknown"}
        job.speaker_count = len(unique_speakers)
        job.segment_count = len(created_rows)
        job.status = "COMPLETED"
        job.completed_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(job)
        return job, created_rows
    except Exception as exc:
        job.status = "FAILED"
        job.error_message = str(exc)
        job.completed_at = datetime.now(timezone.utc)
        db.commit()
        raise

