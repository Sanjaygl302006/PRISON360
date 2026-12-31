# 02 — Technical Requirements Document (TRD)
## Prison Voice & Video Intelligence Platform

---

## 1. Technology Stack Summary

| Layer | Technology | Details |
| :--- | :--- | :--- |
| **Backend API** | FastAPI (Python 3.11+ / 3.13) | Async REST + WebSockets (`uvicorn`), Pydantic v2 validation, structured JSON logging |
| **Frontend Web** | Next.js (App Router, TypeScript, Tailwind CSS) | 31 routes, offline shell service worker (`sw.js`), Web Audio/MediaRecorder capture |
| **ORM & Migrations** | SQLAlchemy 2.0 + Alembic | 75 ORM models across `entities.py` & `annotations.py`; 19 Alembic migrations |
| **Database** | SQLite (WAL + 15s busy timeout) / PostgreSQL | Zero-config SQLite locally; PostgreSQL supported via `DATABASE_URL` |
| **Speech Recognition** | `faster-whisper` (CTranslate2 INT8) + `PyAV` | Local offline ASR offloaded via `asyncio.to_thread`; optional Sarvam AI adapter |
| **Diarization & Audio DSP** | `scikit-learn` + `NumPy` + `PyAV` | Agglomerative clustering + spectral centroid/ZCR/RMS (anonymous, no biometrics) |
| **NLP & ML Classification** | `ContextualRulesClassifier` + NumPy `LinearSVC` (`DravidianCodeMix v2`) + optional Gemini | Context gating, code-mix rules, YAML custom keywords, TF-IDF SVM, AES-GCM vault |
| **Video Intelligence** | `OpenCV` (`cv2`) + `PyAV` | Metadata extraction, `absdiff` motion ratio, HSV analysis, A/V timestamp correlation |
| **Security & Crypto** | `cryptography` (`AESGCM`, `Fernet`, `Ed25519`), `bcrypt`, `PyJWT` | At-rest encryption, password hashing, session-backed JWT, RFC 6238 TOTP MFA |
| **Reporting** | `ReportLab` / CSV generator | Downloadable incident & audit PDF/CSV exports |

---

## 2. Backend & API Architecture

Routes are mounted in `backend/app/main.py` across 5 modular routers:

1. **`api_router` (`backend/app/api/router.py`, prefix `/api/v1`):**
   - Authentication, MFA, sessions, user/role administration
   - Recordings upload/streaming/integrity/reprocess/detections/delete guard
   - Live monitoring sessions, chunk transcription (`asyncio.to_thread`), WebSockets (`ws/alerts`, `ws/notifications`)
   - Intelligence status, keyword evaluation, YAML custom keyword CRUD, optional Gemini evaluation, explainable AI, semantic search, NLP analytics
   - Alerts, escalation rules, SLA summary, incidents, PDF/CSV exports
   - Evidence vault, tamper-evident hash ledger, signed checkpoints, Two-Person Evidence Approval requests & policies
   - Cameras, Video Intelligence, Unified Audio–Video timeline
   - Multi-Prison State Command, System Health, AI Assistant (`/assistant/query`), Backup & DR, Enterprise features, External Participants, AI Provider Key Vault (`/admin/ai-providers`)
2. **`prisoners_router` (`backend/app/api/prisoners_router.py`, `/api/v1`):** Prisoner CRUD, history events, approved contacts, calling authorization.
3. **`visits_router` & `visits_ws_router` (`backend/app/api/visits_router.py`, `/api/v1`):** Visitors, constables, duty shifts, rooms, visit scheduling/allotment, live visit WebSocket updates.
4. **`annotations_router` (`backend/app/api/annotations_router.py`, `/api/v1/annotations`):** Blind Pass 2 human annotation queue, agreement/disagreement checks, adjudication, Cohen's Kappa quality API.
5. **`integration_router` (`backend/app/api/integration_router.py`, `/api/integration`):** Controlled external integration hooks.

---

## 3. Algorithms, Models & Pipelines

### 3.1 Speech & Audio Processing
- **Transcription (`asr_adapter.py`):** Decodes uploaded or live chunk audio to **16 kHz mono PCM16 WAV** via `PyAV` with gentle peak amplitude normalization (`80.0 < peak < 18000.0`). Runs `faster-whisper` (`small` default, CPU INT8) inside `await asyncio.to_thread(...)` so the FastAPI event loop stays responsive. Falls back cleanly to `TRANSCRIPTION_PENDING` if model weights are not cached locally.
- **Speaker Diarization (`diarization_adapter.py`):** Extracts **6 log-band energies + spectral centroid + zero-crossing rate (ZCR) + log-RMS**, clusters via **`AgglomerativeClustering`** with cluster count chosen by **`silhouette_score`**, and falls back to pause (`>= 0.6s`) + centroid (`>= 260 Hz`) + RMS ratio (`>= 1.7`) turn detection. Labels are strictly anonymous and recording-scoped (`Speaker 1`, `Speaker Unknown`).
- **Audio Quality (`enterprise/audio_quality.py`):** Computes RMS energy and clipping ratio (`|sample| >= 32440` / peak `>= 0.98`) to flag low-signal or clipped audio.

### 3.2 Multilingual Language ID & Threat Detection
- **Segment-Level LID (`language_id.py`, `lid-codemix-v2`):** Computes Unicode script proportions (Kannada, Devanagari, Tamil, Telugu, Malayalam, Latin) plus romanized lexical cues (`ROMANISED_KANNADA_CUES`, `ROMANISED_HINDI_CUES`, `COMMON_ENGLISH_CUES`). Distinguishes single isolated loanwords (`phone`) from multi-word English code-mixing (`कल visit के time आना है` → `hi-en`).
- **Contextual Classifier (`contextual_classifier.py`):** Evaluates:
  - Direct vs. reported speech (`"he told me..."`) vs. hypothetical/movie/joke framing vs. routine conversation.
  - Multilingual keyword rules (`en`, `kn`, `hi`, `ta`, `te`, `mr`, `ml` + English inflections).
  - `CODE_MIX_COOCCURRENCE_RULES` for cross-language intent combinations.
  - Validated YAML custom keywords (`backend/app/config/custom_detection_keywords.yaml` loaded by `custom_keywords.py`).
  - Portable `DravidianCodeMix v2` model (`ml_offensive_adapter.py`): NumPy mirror of **Word `(1,2)` + Char-wb `(3,5)` sublinear L2 TF-IDF + `LinearSVC`**.
- **Optional Second-Stage Contextual Analyzer (`gemini_analyzer.py`):** Off by default; uses an admin-configured key in the encrypted AI Provider Key Vault on synthetic/non-restricted text only.
- **Offline Semantic Search (`semantic_search.py`, `local-multilingual-dense-v1`):** Unicode n-gram hashing + cross-lingual concept anchor vectors + SHA-256 content deduplication.

### 3.3 Video & Synchronized A/V Analysis (`video_intelligence.py`)
- Extracts duration, resolution, FPS, and audio track presence via `PyAV`/`cv2`.
- Samples frames at `320×180`, computes grayscale `cv2.absdiff` (`> 35`, motion ratio `>= 0.28`) for candidate altercation motion and HSV thresholds for smoke/fire indicators (`opencv-motion-safety-v1`).
- Correlates independent audio `Detection` and `VisualEvent` timestamps into `UnifiedEvent` rows for unified officer review.

---

## 4. Security, Cryptography & Storage Architecture

- **Password Hashing:** `bcrypt` (`rounds=12`).
- **Tokens & Zero-Trust Sessions:** `HS256` JWTs containing session ID (`sid`) validated against active `UserSession` records, refresh token family rotation, and login brute-force lockout (`login_max_attempts=5`).
- **MFA:** RFC 6238 TOTP secrets encrypted with **`Fernet`** (key derived via `SHA-256` from `SECRET_KEY`) + single-use hashed recovery codes (`zero_trust.py`).
- **At-Rest Encryption (`encryption.py`, `ai_provider_vault.py`):** **`AES-256-GCM`** with per-item random 96-bit nonces and authenticated associated data (`b"audio"`, `b"transcript"`, `b"PRISON360-AI-KEY"`).
- **Tamper-Evident Ledger (`evidence_ledger.py`):** Canonical JSON serialization + **SHA-256 hash chain** across `EvidenceLedgerEvent` rows, periodically sealed with **`Ed25519`** digital signature checkpoints (`EvidenceLedgerCheckpoint`).
- **Concurrency Safety (`database.py`):** SQLite configured with `PRAGMA foreign_keys=ON`, `PRAGMA journal_mode=WAL`, `PRAGMA busy_timeout=15000`, and `connect_args={"timeout": 15.0}` to prevent concurrent chunk/stop write locks.
- **Operational Data Isolation:** Local DB (`backend/data/prison360.db`), uploaded audio/video (`backend/data/evidence_vault/`), `.env`, and model weights are excluded from Git by `.gitignore`. Zero GitHub Actions, Codespaces, or paid CI/CD runners are used.
