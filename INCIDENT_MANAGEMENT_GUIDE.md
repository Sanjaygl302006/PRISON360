# PRISON360 — Incident Management Guide (`INCIDENT_MANAGEMENT_GUIDE.md`)

## 1. Incident Lifecycle & APIs
- `GET /api/v1/incidents`: Supports `status`, `priority`, `search`, `limit`, and `offset` with prison-level isolation (`incidents:view`).
- `GET /api/v1/incidents/{id}`: Returns incident details, linked alert/recording/detection metadata, and review history.
- `PATCH /api/v1/incidents/{id}`: Requires `incidents:manage`; validates that any `assigned_to_id` officer belongs to the same prison scope and appends all status/assignment changes to `review_history` and `audit_logs` (`INCIDENT_UPDATED`).
- `GET /api/v1/incidents/{id}/report.pdf`: Exports a Unicode-shaped PDF incident report with officer remarks, timestamps, and audit logging.
