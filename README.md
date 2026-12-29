# PRISON360 — AI-Powered Prison Voice Intelligence & Real-Time Threat Detection Platform

> **Listen. Understand. Detect. Verify.**  
> Built for **Code for the District – District Innovation Hackathon 2026 (Problem Statement 7 — Karnataka Prisons)**.

PRISON360 is a decision-support voice intelligence platform designed to help authorised prison personnel screen recorded conversations and consented/authorised live audio feeds across **Kannada (`ಕನ್ನಡ`), English, Hindi (`हिन्दी`), and mixed-language speech**.

> **Responsible AI & Legal Notice:**  
> All AI detections are **preliminary indicators** requiring human officer verification. PRISON360 never determines guilt, identity, or criminal intent automatically. Live browser capture only supports legally authorised or consented speakerphone demonstrations — it never performs covert cellular interception.

---

## Architecture Overview

```
d:\PRISON360\
├── problemstatement.pdf     # Original PS-7 problem statement (unmodified)
├── .env.example             # Full environment variable template
├── docker-compose.yml       # PostgreSQL + FastAPI + Next.js deployment stack
├── backend/                 # FastAPI + SQLAlchemy 2.0 + WebSockets + Local AI Adapters
│   ├── app/core/            # Config, DB engine (Postgres / SQLite fallback), RBAC JWT, Protected Storage
│   ├── app/models/          # Normalized SQLAlchemy ORM schema
│   ├── app/schemas/         # Pydantic v2 request/response contracts
│   ├── app/services/        # Language ID, Contextual Classifier, Faster-Whisper ASR adapter, Audio utils, Pipeline
│   ├── app/api/             # REST & WebSocket routers
│   ├── app/db_seed.py       # Idempotent roles, users, versioned rules & labelled demo fixtures
│   └── tests/               # Pytest suite (auth, RBAC, contextual AI, language ID, upload integrity)
└── frontend/                # Next.js 15 + TypeScript + Tailwind CSS + Recharts + Lucide
    └── src/app/             # All operational screens with matte charcoal editorial design system
```

---

## Quick Start (Local Development)

### 1. Start the Backend (FastAPI)

```powershell
cd d:\PRISON360\backend
python -m uvicorn app.main:app --reload --port 8000
```

- Uses zero-config SQLite fallback automatically if `DATABASE_URL` is not set to PostgreSQL.
- Interactive OpenAPI docs: `http://localhost:8000/docs`
- Protected audio evidence vault: `backend/data/evidence_vault/` (never exposed as static files)

### 2. Start the Frontend (Next.js)

```powershell
cd d:\PRISON360\frontend
npm install
npm run dev
```

- Open `http://localhost:3000`

### 3. Run Backend Tests

```powershell
cd d:\PRISON360\backend
python -m pytest -v
```

---

## Hackathon Evaluation Accounts (Development Seed Only)

| Role | Email | Password | Permissions |
| --- | --- | --- | --- |
| **Admin** | `admin@prison360.gov.in` | `ChangeMe@2026!` | Full platform governance, rules, users, audit logs |
| **Supervisor** | `supervisor@prison360.gov.in` | `Supervisor@2026!` | Alert triage, incident escalation/closure, reports, live monitor |
| **Officer** | `officer@prison360.gov.in` | `Officer@2026!` | Upload recordings, acknowledge alerts, submit remarks |
| **Auditor** | `auditor@prison360.gov.in` | `Auditor@2026!` | Read-only compliance, reports, and audit trail access |

> Change all default credentials immediately outside local demonstration environments.

---

## Key Capabilities & Honesty Policy

1. **Recorded Audio Analysis (`/recordings`)**: Drag-and-drop upload (`WAV`, `MP3`, `M4A`, `OGG`, `WebM`, `FLAC`), SHA-256 hashing, waveform extraction via stdlib `wave` / PyAV, protected authenticated audio playback, timestamp click-to-seek, and optional manual transcript analysis.
2. **Live Monitoring (`/live`)**: Real browser `MediaDevices.getUserMedia` capture, Web Audio API waveform & level meter, WebSocket streaming to `/api/v1/ws/live/{session_id}`, explicit 6-state indicator (`WAITING`, `CONNECTING`, `RECEIVING`, `PROCESSING`, `INTERRUPTED`, `STOPPED`), and real-time contextual alert testing.
3. **Multilingual Speech & Contextual Intelligence (`/intelligence`)**:
   - Segment-level language ID for `en`, `kn`, `hi`, `kn-en`, `hi-en`, `kn-hi-en`.
   - Distinguishes **Direct Indicators** vs **Reported Speech** vs **Hypothetical/Negated Speech** vs **Routine Context**.
   - Local-first `faster-whisper` ASR adapter (`TRANSCRIPTION_PENDING` reported honestly when model weights are unavailable offline).
4. **Alert & Incident Management (`/alerts`, `/incidents`)**: Real-time WebSocket alert updates, full state workflow (`NEW → ACKNOWLEDGED → UNDER_REVIEW → ESCALATED → RESOLVED / FALSE_POSITIVE`), and auto-registered pending-review incidents.
5. **Transcript Explorer (`/transcripts`) & Evidence Vault (`/evidence`)**: Cross-transcript search, filters, SHA-256 integrity verification, retention tracking, and audit logging.
6. **Reports & Administration (`/reports`, `/admin`)**: Real database-derived analytics, CSV export, zero fabricated accuracy metrics, versioned administrator-managed detection rules, audio source registry, RBAC roles, and immutable-style audit logs.

---

## Simulated Demo Data Disclosure

When `SEED_DEMO_DATA=true`, PRISON360 seeds **5 clearly labelled simulated demo records** (`is_demo_data=true`) demonstrating Kannada–English mixed threats, reported speech de-escalation, Hindi–English contraband discussion, medical distress, and hypothetical movie quote suppression. Simulated records never represent actual prison operational data.
