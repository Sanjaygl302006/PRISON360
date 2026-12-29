# PRISON360 — Monitoring & Maintenance (`MONITORING_AND_MAINTENANCE.md`)

- **Health Endpoint**: `GET /api/v1/health` (DB status, ASR package/weights status, classifier status).
- **Readiness Endpoint**: `GET /api/v1/ready` (`200` when DB and storage are reachable, `503` otherwise).
- **Correlation IDs**: Every HTTP response includes `X-Request-Id` for tracing without logging sensitive transcripts, JWTs, or passwords.
- **Audit Monitoring**: Review `GET /api/v1/admin/audit-logs` for `LOGIN_FAILED`, `WS_ALERTS_REJECTED`, `INTEGRITY_VERIFIED`, and `SETTING_UPDATED`.
