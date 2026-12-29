# PRISON360 — Security & Privacy Report (`PRISON360_SECURITY_AND_PRIVACY_REPORT.md`)

- **Authentication**: `bcrypt` password hashing, HS256 JWT tokens, atomic one-time `/auth/setup`, and login rate-limiting.
- **RBAC & Isolation**: Server-side `require_permissions(...)` and prison-level scoping (`_assert_prison_scope`, `_assert_linked_prison_scope`) enforced on recordings, live sessions, alerts, incidents, evidence, transcripts, and admin users. `AUDITOR` is strictly read-only.
- **WebSocket Security**: `/ws/alerts` and `/ws/live/{session_id}` validate JWT before `accept()`, close with `4401`/`4403`, filter broadcasts by `prison_id` and `alerts:view`, and sanitize raw transcript excerpts from alert broadcasts.
- **Evidence & Privacy**: Files stored outside public web roots with UUID filenames, path-traversal checks, magic-byte signature validation, and append-only custody events. AI speaker labels (`Speaker 1`, `Speaker 2`) never establish real identity; AI alerts require human officer verification.
- **Disclaimer**: No external penetration test or formal security certification was performed.
