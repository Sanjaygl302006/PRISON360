# PRISON360 — Database Architecture (Phase 4)

## Engine & Session Management (`backend/app/core/database.py`)
- **Production:** PostgreSQL via `DATABASE_URL` with `pool_pre_ping=True`.
- **Development:** SQLite fallback with `PRAGMA foreign_keys=ON` and `PRAGMA journal_mode=WAL` enabled on every connection.
- **Sessions:** `SessionLocal(autocommit=False, autoflush=False)` yielded by `get_db()` with guaranteed `db.close()` in `finally`.

## Entity-Relationship Diagram

```mermaid
erDiagram
    prisons ||--o{ users : "has"
    roles ||--o{ users : "assigned"
    prisons ||--o{ prisoners : "houses"
    prisons ||--o{ audio_sources : "owns"
    prisons ||--o{ recordings : "scopes"
    prisons ||--o{ live_sessions : "scopes"
    prisoners ||--o{ approved_contacts : "has"
    prisoners ||--o{ prisoner_history_events : "logs"
    recordings ||--o{ transcript_segments : "contains"
    recordings ||--o{ detections : "produces"
    recordings ||--o{ evidence_notes : "has"
    live_sessions ||--o{ transcript_segments : "streams"
    detections ||--o{ alerts : "triggers"
    alerts ||--o| incidents : "escalates_to"
    detection_categories ||--o{ detection_rules : "defines"
    users ||--o{ audit_logs : "performs"
```

## Phase 4 Indexes Added
- `recordings.created_at`, `detections.created_at`
- `alerts.detection_id`, `alerts.recording_id`, `alerts.live_session_id`, `alerts.created_at`
- `incidents.alert_id`, `incidents.detection_id`, `incidents.recording_id`, `incidents.live_session_id`, `incidents.created_at`
