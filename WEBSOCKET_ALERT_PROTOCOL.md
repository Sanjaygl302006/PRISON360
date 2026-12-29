# PRISON360 — WebSocket Alert Protocol (`WEBSOCKET_ALERT_PROTOCOL.md`)

## 1. Endpoint & Authentication
- **Endpoint**: `WS /api/v1/ws/alerts?token=<JWT>`
- **Authentication**: Validates JWT access token before `accept()`. Missing or invalid tokens close immediately with **`4401`**.
- **Authorization**: Requires active user with `alerts:view` or `*` permission. Unauthorized users close with **`4403`** and generate a `WS_ALERTS_REJECTED` audit log.
- **Prison Isolation**: `AlertBroadcastHub._is_authorized()` filters every broadcast so facility-scoped officers only receive events matching their `prison_id`.

## 2. Heartbeat & Reconnection
- Clients send `{"type": "ping"}` every 25 seconds; the server replies with `{"type": "pong", "timestamp": "..."}`.
- On disconnect, `AppShell.tsx` transitions status to `RECONNECTING` with exponential backoff (`2s` up to `15s`) and re-fetches unread `NEW` alerts upon reconnect.
- Duplicate events are suppressed on the client via `seenEventIdsRef` and `seenAlertsRef`.
