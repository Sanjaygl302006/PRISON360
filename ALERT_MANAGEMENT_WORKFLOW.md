# PRISON360 — Alert Management Workflow (`ALERT_MANAGEMENT_WORKFLOW.md`)

## 1. End-to-End Human Review Workflow
1. **Queue Ingestion (`GET /api/v1/alerts`)**:
   - Returns alerts sorted `CRITICAL` first, then `HIGH`, `MEDIUM`, `LOW`, and newest within each tier.
   - Supports filtering by `status`, `priority`, `category`, `prison_id`, `date_from`, `date_to`, `search`, plus `limit` / `offset` pagination.
   - Enforces `alerts:view` RBAC and prison-level isolation.
2. **Human Inspection (`/alerts`)**:
   - Displays summary cards, matched keywords, contextual explanation, transcript excerpt with on-demand translation, attached protected audio playback, and full review history.
3. **Officer Decision (`PATCH /api/v1/alerts/{id}`)**:
   - Requires `alerts:manage` (`AUDITOR` is strictly read-only).
   - Every transition appends `{timestamp, actor, previous_status, new_status, action, note}` to `alert.history` and records an `AuditLog` event (`ALERT_UPDATED` or `ALERT_ESCALATED`).
4. **Incident Escalation**:
   - Transitioning to `ESCALATED` requires `officer_remarks`, creates/links a single `Incident` (`alert_id`), and prevents duplicate incidents.
