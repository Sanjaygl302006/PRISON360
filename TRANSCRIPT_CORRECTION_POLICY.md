# PRISON360 — Transcript Correction Policy (`TRANSCRIPT_CORRECTION_POLICY.md`)

1. Original ASR output in `transcript_segments.text` is never overwritten.
2. Corrections require `recordings:view` and non-`AUDITOR` role (`AUDITOR` is read-only).
3. Every correction requires `corrected_text` and a written `reason`, increments `version_number`, records `editor_id`/`editor_name`/`created_at`, and writes `TRANSCRIPT_CORRECTED` to `audit_logs`.
