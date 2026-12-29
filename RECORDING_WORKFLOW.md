# PRISON360 — Recorded Audio Workflow (`RECORDING_WORKFLOW.md`)

## 1. End-to-End Upload-to-Analysis Lifecycle

1. **Audio Received (`POST /api/v1/recordings/upload`)**: Requires `recordings:upload` permission (`ADMIN`, `PRISON_ADMIN`, `MONITORING_OFFICER`, `SUPERVISOR`, `OFFICER`).
2. **File Validation**:
   - Checks extension against `ALLOWED_AUDIO_EXTENSIONS` (`.wav`, `.mp3`, `.m4a`, `.ogg`, `.webm`, `.flac`).
   - Rejects empty (`0` bytes) files with `400 Bad Request`.
   - Enforces `max_upload_size_mb` (`413 Payload Too Large`).
   - Validates binary file signatures via `validate_audio_signature()` (`400 Bad Request` on mismatch).
3. **Secure Storage & SHA-256 Calculation**:
   - `LocalProtectedStorage.save_bytes()` generates a server-side UUID filename under `backend/data/evidence_vault/recordings/` (outside public frontend directories) and computes the SHA-256 digest.
   - `inspect_audio_metadata()` extracts duration, sample rate, channels, and waveform peaks.
4. **ASR Transcription & Language Identification**:
   - When `run_asr=true` (and no `manual_transcript`), `FasterWhisperAdapter.transcribe_file()` decodes audio to 16 kHz mono PCM16 WAV, runs `task="transcribe"` (preserving native Kannada, Hindi, Tamil, Telugu, Malayalam, and English scripts), and assigns anonymous speaker labels (`Speaker 1`, `Speaker 2`, `speaker_uncertainty=True`).
   - On failure or unavailable model, status is set to `FAILED` or `TRANSCRIPTION_PENDING`; **no fabricated transcripts are ever created**.
5. **Segmentation & Contextual Evaluation (`analyze_and_persist_segment`)**:
   - Identifies segment language, evaluates contextual rules (`DIRECT_INDICATOR`, `REPORTED_SPEECH`, `HYPOTHETICAL`, `ROUTINE_CONTEXT`) with neighbor context, and generates `Detection` / `Alert` / `Incident` records only when justified.
6. **Audit Logging & Live Notification**:
   - Records `RECORDING_UPLOADED` in `audit_logs` and broadcasts newly created alerts over `/api/v1/ws/alerts`.

## 2. Supported Processing States

- `PENDING` / `UPLOADING` (client upload progress)
- `PROCESSING` (active ASR / reprocessing lock)
- `COMPLETED`
- `TRANSCRIPTION_PENDING`
- `FAILED`

## 3. Reprocessing (`POST /api/v1/recordings/{id}/reprocess`)

- Rejects concurrent reprocessing with `409 Conflict` if `processing_status == "PROCESSING"`.
- Preserves previous transcript segments and engine metadata as a timestamped `EvidenceNote` (`Reprocess Archive`) before replacing unreviewed segments.
- Preserves human-reviewed alerts and incidents.
- Records `RECORDING_ASR_REPROCESSED` in `audit_logs`.
