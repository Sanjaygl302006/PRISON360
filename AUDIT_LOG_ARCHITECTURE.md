# PRISON360 — Audit Log Architecture (`AUDIT_LOG_ARCHITECTURE.md`)

- **Endpoints**: `GET /api/v1/admin/audit-logs` (`action`, `actor`, `resource_type`, `search`, `date_from`, `date_to`, `limit`, `offset`) and `GET /api/v1/admin/audit-logs/export.csv` (`audit:view`).
- **Append-Only**: No HTTP `PATCH`, `PUT`, or `DELETE` endpoints exist for `audit_logs`.
- **Privacy**: Passwords, JWTs, secret keys, and full raw sensitive transcripts are never written to `audit_logs`.
