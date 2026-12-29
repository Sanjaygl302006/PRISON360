# PRISON360 — System Architecture (`PRISON360_SYSTEM_ARCHITECTURE.md`)

- **Frontend**: Next.js 15 (`App Router`, TypeScript, Tailwind CSS) with `#064E32` / `#138A50` / `#F7F9F7` design system, `AppShell` WebSocket alert listener, and EN/ಕನ್ನಡ UI switcher.
- **Backend**: FastAPI + Uvicorn ASGI, SQLAlchemy 2.0 ORM (`sqlite` local / `postgresql+psycopg2` production), Alembic migrations (`20261229_phase12` head), `PyJWT` HS256 auth, `bcrypt` password hashing, and `structlog` JSON logging with `X-Request-Id`.
- **AI / Speech Pipeline**: `faster-whisper` (`small`, CPU `int8` or CUDA) with `task="transcribe"` preserving native Kannada, Hindi, Tamil, Telugu, Malayalam, and English scripts, plus `ContextualRulesClassifier` (`DIRECT_INDICATOR`, `REPORTED_SPEECH`, `HYPOTHETICAL`, `ROUTINE_CONTEXT`) and window-based alert deduplication.
- **Storage**: `LocalProtectedStorage` (`backend/data/evidence_vault/`) outside public web roots with SHA-256 verification and append-only `evidence_custody_events`.
