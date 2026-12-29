# PRISON360 — Backend Architecture (Phase 2)

## Layered Architecture (`backend/app/`)
- **Entrypoint & Middleware (`main.py`):** FastAPI lifespan (`Base.metadata.create_all`, `seed_database`), CORS middleware, `X-Request-ID` + security-headers middleware (`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`), and global unhandled-exception handler.
- **API Routers (`api/router.py`, `api/prisoners_router.py`):** REST endpoints (`/api/v1/*`) and WebSocket endpoints (`/api/v1/ws/alerts`, `/api/v1/ws/live/{session_id}`).
- **Core (`core/config.py`, `core/database.py`, `core/security.py`, `core/storage.py`, `core/logging.py`):** Pydantic `Settings`, SQLAlchemy 2.0 engine (SQLite WAL + FK pragmas / PostgreSQL), JWT + bcrypt + RBAC dependencies, protected local storage with magic-byte signature & SHA-256 verification, and structured logging.
- **Models & Schemas (`models/entities.py`, `schemas/api.py`):** 19 SQLAlchemy ORM tables and Pydantic v2 request/response models.
- **Services (`services/`):** `asr_adapter.py`, `language_id.py`, `contextual_classifier.py`, `pipeline.py`, `accuracy_eval.py`, `pdf_report.py`, `audio_utils.py`, `audit.py`, `live_hub.py`, `ml_offensive_adapter.py`.
