# PRISON360 — API Reference (`PRISON360_API_REFERENCE.md`)

- **Health**: `GET /api/v1/health`, `GET /api/v1/ready`
- **Auth**: `GET /api/v1/auth/setup-status`, `POST /api/v1/auth/setup`, `POST /api/v1/auth/login`, `GET /api/v1/auth/me`
- **Recordings**: `GET /api/v1/recordings`, `POST /api/v1/recordings/upload`, `GET /api/v1/recordings/{id}`, `GET /api/v1/recordings/{id}/audio`, `POST /api/v1/recordings/{id}/reprocess`, `GET /api/v1/recordings/{id}/verify`, `POST /api/v1/recordings/{id}/verify-integrity`, `DELETE /api/v1/recordings/{id}`
- **Live & WebSockets**: `GET/POST /api/v1/live/sessions`, `POST /api/v1/live/sessions/{id}/stop`, `POST /api/v1/live/sessions/{id}/transcribe-chunk`, `POST /api/v1/live/sessions/{id}/segment`, `WS /api/v1/ws/live/{session_id}`, `WS /api/v1/ws/alerts`
- **Alerts & Incidents**: `GET /api/v1/alerts`, `PATCH /api/v1/alerts/{id}`, `GET /api/v1/incidents`, `GET /api/v1/incidents/{id}`, `PATCH /api/v1/incidents/{id}`, `GET /api/v1/incidents/{id}/report.pdf`
- **Evidence Vault**: `GET /api/v1/evidence`, `POST /api/v1/evidence/upload`, `GET /api/v1/evidence/{id}`, `GET /api/v1/evidence/{id}/download`, `GET /api/v1/evidence/{id}/verify`, `POST /api/v1/evidence/{id}/custody`
- **Transcripts & Translation**: `GET /api/v1/transcripts/search`, `GET/POST /api/v1/transcripts/segments/{id}/corrections`, `POST /api/v1/translate`
- **Administration & Audit**: `GET/POST /api/v1/admin/users`, `PATCH /api/v1/admin/users/{id}`, `POST /api/v1/admin/users/{id}/reset-password`, `GET/PATCH /api/v1/admin/settings`, `GET /api/v1/admin/audit-logs`, `GET /api/v1/admin/audit-logs/export.csv`
