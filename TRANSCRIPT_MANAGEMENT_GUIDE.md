# PRISON360 — Transcript Management Guide (`TRANSCRIPT_MANAGEMENT_GUIDE.md`)

- **Endpoints**: `GET /api/v1/transcripts/search`, `GET/POST /api/v1/transcripts/segments/{segment_id}/corrections`, `POST /api/v1/translate`.
- **Original Preservation**: AI-generated `transcript_segments.text` is immutable; manual edits are stored in `transcript_corrections` with version numbers.
- **Speaker Labels**: Uses anonymous `Speaker 1`, `Speaker 2`, `Speaker Unknown` with `speaker_uncertainty=True` and never identifies real individuals.
