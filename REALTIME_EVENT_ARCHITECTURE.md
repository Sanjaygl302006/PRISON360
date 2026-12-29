# PRISON360 — Real-Time Event Architecture (`REALTIME_EVENT_ARCHITECTURE.md`)

## 1. Centralized Event Publisher (`AlertBroadcastHub`)

All real-time notifications are dispatched through `AlertBroadcastHub` in `backend/app/services/live_hub.py`.

### Supported Event Types
- `ALERT_CREATED` (`alert.created`)
- `ALERT_UPDATED` (`alert.updated`)
- `ALERT_CONFIRMED` (`alert.confirmed`)
- `ALERT_FALSE_POSITIVE` (`alert.false_positive`)
- `ALERT_ESCALATED` (`alert.escalated`)
- `ALERT_RESOLVED` (`alert.resolved`)
- `SESSION_STARTED` / `SESSION_STOPPED` / `TRANSCRIPTION_COMPLETED` / `PROCESSING_FAILED` (extensible via `broadcast()`)

### Event Envelope
```json
{
  "event_id": "uuid",
  "event_type": "ALERT_CREATED",
  "event": "alert.created",
  "timestamp": "2026-12-29T16:40:00+00:00",
  "prison_id": "<prison-uuid>",
  "severity": "CRITICAL",
  "reference_id": "<alert-uuid>",
  "data": { ... }
}
```
Raw transcript excerpts are sanitized before WebSocket broadcast so sensitive text is only retrieved via authenticated REST endpoints.

## 2. Persistence vs. Delivery
- WebSockets act strictly as a real-time notification transport, never as the source of truth.
- All alerts are persisted in the `alerts` table; upon reconnect, the frontend re-fetches `/api/v1/alerts?status=NEW` to recover any missed alerts.
- Multi-worker production deployments should back `AlertBroadcastHub` with a shared pub/sub broker (such as Redis Pub/Sub).
