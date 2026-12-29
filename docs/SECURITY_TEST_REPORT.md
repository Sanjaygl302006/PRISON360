# PRISON360 — Phase 2 & Phase 3 Changelog & Security Test Report

## Summary of Changes
- `backend/app/main.py`: Added `X-Request-ID`, `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy` middleware and global unhandled exception handler.
- `backend/app/core/config.py` & `backend/app/schemas/api.py`: Added `TranslateRequest`, fixed Pydantic `protected_namespaces` warnings.
- `backend/app/core/storage.py`: Added `validate_audio_signature()` magic-byte validation for WAV, MP3, OGG, FLAC, WebM, and M4A.
- `backend/app/api/router.py`: Added `GET /api/v1/ready`, login rate limiting, `limit`/`offset` pagination, `recordings:view` / `incidents:view` / `alerts:view` / `live:monitor` RBAC, prison-level scope enforcement, `/ws/live/{session_id}` `4403` RBAC/prison checks, and self-demotion/deactivation guards.
- `backend/tests/test_prisoners.py` & `backend/tests/test_security_hardening.py`: Fixed SQLite test isolation and added automated security/hardening tests.
