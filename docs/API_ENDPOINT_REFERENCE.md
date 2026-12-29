# PRISON360 — API Endpoint Reference (Phase 2)

All REST routes are prefixed with `/api/v1`.

## Health & Readiness
- `GET /health` — Service, DB, ASR, and classifier status.
- `GET /ready` — Readiness probe (`SELECT 1` + storage accessibility; `200` or `503`).

## Authentication
- `GET /auth/setup-status` — Returns `{"setup_required": bool}`.
- `POST /auth/setup` — Atomic one-time initial admin creation (`403` once any user exists).
- `POST /auth/login` — Rate-limited login returning JWT `TokenResponse` (`401` invalid, `403` deactivated, `429` rate-limited).
- `GET /auth/me` — Returns authenticated `UserSummary`.

## Recordings & Transcripts
- `GET /recordings` (`recordings:view`, prison-scoped, `limit`/`offset` pagination)
- `POST /recordings/upload` (`recordings:upload`, validates extension, size, and magic-byte signature)
- `GET /recordings/{id}` (`recordings:view`, prison-scoped)
- `GET /recordings/{id}/audio` (`recordings:view`, prison-scoped, audit-logged)
- `POST /recordings/{id}/reprocess` (`recordings:upload`, prison-scoped)
- `DELETE /recordings/{id}` (`recordings:upload`, admin or uploader)
- `POST /recordings/{id}/verify-integrity` (`recordings:view`, prison-scoped)
- `GET /transcripts/search`

## Live Monitoring & WebSockets
- `POST /live/sessions`, `POST /live/sessions/{id}/stop`, `POST /live/sessions/{id}/transcribe-chunk`, `POST /live/sessions/{id}/segment`
- `WS /ws/alerts?token=...` (requires `alerts:view`; `4401` unauthenticated, `4403` unauthorized)
- `WS /ws/live/{session_id}?token=...` (requires `live:monitor` + prison scope; `4401`/`4403`/`404`)

## Intelligence, Alerts, Incidents & Reports
- `POST /intelligence/evaluate`, `POST /translate` (`TranslateRequest`: `en|kn|hi|ta|te`)
- `GET /alerts` (`alerts:view`, prison-scoped, Critical-first, `limit`/`offset`), `PATCH /alerts/{id}` (`alerts:manage`)
- `GET /incidents` (`incidents:view`, prison-scoped, `limit`/`offset`), `GET /incidents/{id}`, `PATCH /incidents/{id}` (`incidents:manage`), `GET /incidents/{id}/report.pdf` (`incidents:view`, audit-logged)
- `GET /reports/analytics`, `GET /reports/export.csv` (`reports:view`)
- `GET /admin/*`, `GET /audit-logs` (`audit:view`)
