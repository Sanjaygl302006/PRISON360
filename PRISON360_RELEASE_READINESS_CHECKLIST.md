# PRISON360 — Release Readiness Checklist (`PRISON360_RELEASE_READINESS_CHECKLIST.md`)

| Module | Status | Notes |
| --- | --- | --- |
| Authentication & RBAC (9+ roles) | Passed | `bcrypt`, HS256 JWT, `test_security_hardening.py` |
| Recorded Audio & SHA-256 Integrity | Passed | `test_phase7_recordings.py`, `faster-whisper` `small` cached |
| Live Monitoring (`/live`, `/ws/live`) | Partial | Base workflow works; Phase 8 `PAUSED`/chunk-dedup hardening deferred |
| WebSocket Alerts (`/ws/alerts`) | Passed | `test_phase9_realtime_alerts.py` (prison-scoped, `4401`/`4403`, sanitized) |
| Alert Review & Incident Escalation | Passed | `test_phase10_alerts.py`, `test_phase11_incidents_evidence.py` |
| Evidence Vault & Chain of Custody | Passed | Append-only `evidence_custody_events`, legal-hold enforcement |
| Transcripts, Corrections & Translation | Passed | `test_phase12_transcripts.py` (external translate returns `503` offline) |
| Administration & Audit Logs | Passed | `test_phase14_admin_audit.py` (last `SUPER_ADMIN` guard, secret redaction) |
| Frontend TypeScript & Prod Build | Passed | `tsc --noEmit` (`0` errors), `npm run build` (`22/22` pages) |
| Docker & Reverse Proxy Config | Partial | `docker-compose config -q` passed; live container & TLS drill not run |
