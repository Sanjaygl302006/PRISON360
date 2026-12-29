# PRISON360 – Phase 23 Implementation Audit (Speaker Diarization)

## 1. Existing Pipeline & Reusable Components

- **Audio Inspection & Storage (`backend/app/services/audio_utils.py`, `backend/app/core/storage.py`):**
  - `inspect_audio_metadata` extracts `duration_seconds`, `sample_rate`, `channels`, and 72 `waveform_peaks` using stdlib `wave` or `av` (PyAV) without external `ffmpeg`.
  - Original audio is stored outside public frontend directories with SHA-256 verification.
- **ASR (`backend/app/services/asr_adapter.py`):**
  - `FasterWhisperAdapter` transcribes multilingual audio (`kn`, `hi`, `ta`, `te`, `ml`, `en`) locally with `task="transcribe"` and `vad_filter=True`, producing timestamped segments (`start`, `end`, `text`, `language_code`, `asr_confidence`).
- **Existing Diarization (`backend/app/services/diarization_adapter.py`):**
  - `EnergySpectralTurnHeuristic` provides a lightweight acoustic pause + spectral-centroid heuristic, assigning anonymous `Speaker 1` / `Speaker 2` / `Speaker Unknown` labels with `speaker_uncertainty=True`.
- **Database Models (`backend/app/models/entities.py`):**
  - `TranscriptSegment` stores `speaker_label`, `speaker_uncertainty`, `start_time_sec`, `end_time_sec`, `language_code`, `asr_confidence`, `text`.
- **Frontend (`frontend/src/app/recordings/page.tsx`):**
  - Renders `waveform_peaks`, `<audio>` playback with `seekTo(start, end)`, and transcript segments.

---

## 2. Environment & Model Evaluation

- Installed: `numpy 2.4.6`, `scipy 1.18.1`, `scikit-learn 1.10.0`, `av 15.1.0`, `torch 2.13.0+cpu`, `faster_whisper 1.2.1`.
- Not installed: `pyannote.audio`, `speechbrain`, `resemblyzer`.
- **Selected Architecture:**
  - **Pluggable Diarization Engine:**
    1. `PyannoteDiarizationAdapter` (optional, when `pyannote.audio` + local model/HF cache is configured via `DIARIZATION_MODEL` — never auto-downloads at startup).
    2. `AcousticClusteringDiarizer` (`acoustic-agglomerative-v1`, default): uses `numpy` + `scipy` + `sklearn` agglomerative clustering over frame-level acoustic features (MFCC-like log-mel filterbank energies, spectral centroid, zero-crossing rate, RMS energy) + energy-based VAD to detect variable numbers of speakers (`Speaker 1`, `Speaker 2`, `Speaker 3`, ...), handle silence/noise (`Speaker Unknown`), detect potential boundary overlap, and preserve speaker consistency within a single recording without ever performing cross-recording voice biometrics.

---

## 3. Proposed Changes & Migration Strategy

1. **Configuration (`backend/app/core/config.py`, `.env.example`):**
   - Add `DIARIZATION_ENABLED`, `DIARIZATION_MODEL`, `DIARIZATION_DEVICE`, `DIARIZATION_BATCH_SIZE`, `DIARIZATION_MIN_SPEAKERS`, `DIARIZATION_MAX_SPEAKERS`, `DIARIZATION_MIN_SEGMENT_DURATION`.
2. **Database & Migration (`backend/app/models/entities.py`, `backend/alembic/versions/20261230_phase23_speaker_diarization.py`):**
   - `speaker_segments` table (`id`, `recording_id`, `transcript_segment_id`, `speaker_label`, `start_time_sec`, `end_time_sec`, `language_code`, `transcription_confidence`, `diarization_confidence`, `is_overlap`, `is_uncertain`, `processing_status`, `model_version`, `created_at`).
   - `speaker_corrections` table (`id`, `recording_id`, `speaker_segment_id`, `transcript_segment_id`, `original_speaker_label`, `corrected_speaker_label`, `action_type`, `reason`, `officer_id`, `officer_name`, `created_at`) — separate from original model output.
   - `diarization_jobs` table (`id`, `recording_id`, `model_name`, `status`, `speaker_count`, `segment_count`, `error_message`, `requested_by_id`, `created_at`, `completed_at`).
3. **Diarization & Alignment Service (`backend/app/services/diarization_adapter.py`):**
   - Implement `AcousticClusteringDiarizer`, `PyannoteDiarizationAdapter` (graceful error when uncached/uninstalled), interval-overlap alignment between diarization intervals and `TranscriptSegment`s (marking uncertain/ambiguous boundaries as `Speaker Unknown` / `is_uncertain=True`), and `diarize_recording(...)`.
4. **APIs (`backend/app/api/router.py`, `backend/app/schemas/api.py`):**
   - `GET /api/v1/recordings/{id}/speakers`
   - `GET /api/v1/recordings/{id}/speaker-segments`
   - `POST /api/v1/recordings/{id}/diarize`
   - `GET /api/v1/speakers/processing-status/{job_id}`
   - `POST /api/v1/recordings/{id}/speaker-corrections`
   - Enforce JWT, RBAC (`recordings:view` / `recordings:upload`), prison isolation, and audit logging.
5. **Frontend (`frontend/src/app/recordings/page.tsx`):**
   - Add an interactive **Speaker Timeline & Attribution** panel with speaker-colored tracks, uncertain/overlap badges, click-to-seek audio, and an inline **Correct Speaker / Mark Unknown** officer workflow.
