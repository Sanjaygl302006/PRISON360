# PRISON360 — Notification Configuration (`NOTIFICATION_CONFIGURATION.md`)

## 1. Backend Settings (`backend/app/core/config.py`)
- `alert_dedup_window_seconds` (default `15.0`): Suppresses duplicate `NEW` / `ACKNOWLEDGED` alerts for the same recording/session and category within the configured time window while preserving all `Detection` rows.
- `auto_incident_min_confidence` (default `0.55`) & `auto_incident_min_priority` (default `MEDIUM`): Controls preliminary incident registration.

## 2. Frontend User Controls (`AppShell.tsx`)
- **Sound Alerts**: Short Web Audio tone for `CRITICAL` and `HIGH` alerts only, unlocked on first user gesture to respect browser autoplay policies.
- **Mute Preference**: Persisted in `localStorage` (`prison360_alert_muted`) with a header Mute/Sound On toggle and visual pop-up + unread badge fallback when muted.
