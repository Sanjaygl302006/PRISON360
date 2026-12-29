# PRISON360 — Transcript Search Reference (`TRANSCRIPT_SEARCH_REFERENCE.md`)

- **Endpoint**: `GET /api/v1/transcripts/search`
- **Permissions**: Requires `recordings:view` and enforces prison-level isolation.
- **Filters**: `q`, `language`, `category`, `recording_id`, `incident_id`, `status`, `date_from`, `date_to`, `flagged_only`, `limit`, `offset`.
- **UI (`/transcripts`)**: Highlights matched terms, displays timestamps, speaker labels, confidence, original vs. corrected text, and links to `/recordings?id=...&t=...`.
