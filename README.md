# Prison Voice & Video Intelligence Platform

> **Code for the District – District Innovation Hackathon 2026 | Problem Statement PS 7**  
> **AI-Powered Prison Voice Intelligence & Real-Time Threat Detection Web Application**  
> **Security · Reform · Rehabilitation**

A local-first, privacy-focused prison communication intelligence, authorized CCTV/video monitoring, contextual threat detection, and digital evidence governance platform built for prison authorities.

> **Local-Only / Zero-Paid-GitHub Policy:** This repository intentionally contains **no** GitHub Actions (`.github/workflows/`), **no** GitHub Codespaces (`.devcontainer/`), **no** CI/CD pipelines, and **no** Docker/paid-cloud build files. Everything runs locally on your own machine.

---

## Table of Contents

1. [Key Capabilities](#1-key-capabilities)
2. [Models, Algorithms & Data Used](#2-models-algorithms--data-used)
3. [Repository Structure](#3-repository-structure)
4. [Quick Start — Local Installation & Run](#4-quick-start--local-installation--run)
5. [Connecting Local LLMs (Ollama & Gemma 4)](#5-connecting-local-llms-ollama--gemma-4)
6. [Training & Fine-Tuning Models Locally](#6-training--fine-tuning-models-locally)
7. [Verification & Testing](#7-verification--testing)
8. [Documentation Index](#8-documentation-index)
9. [Security, Privacy & Responsible AI Notice](#9-security-privacy--responsible-ai-notice)

---

## 1. Key Capabilities

- **Recorded Audio & Video Intelligence (`/recordings`):** Upload `.wav`, `.mp3`, `.m4a`, `.ogg`, `.flac`, `.webm`, `.mp4`, `.mov`, `.mkv`, and `.avi` files with magic-byte validation, PyAV/OpenCV metadata extraction, SHA-256 integrity hashing, legal-hold/open-incident deletion guards (`409 Conflict`), and optional AES-256-GCM at-rest encryption.
- **Authorized Live Monitoring & Video Capture (`/live`, `/cameras`):** Consented browser microphone/camera capture (`getUserMedia` + `MediaRecorder`), authorized camera registry with encrypted/redacted stream URIs, 1/4/9-camera grid views, chunked live transcription, and real-time WebSocket alerts.
- **Multilingual Speech Recognition:** Local offline `faster-whisper` (`small` default, CPU/GPU) offloaded via `asyncio.to_thread` with segment-level language ID (`en`, `kn`, `hi`, `ta`, `te`, `ml`), code-mixed detection (`kn-en`, `hi-en`, `ta-en`, `te-en`, `ml-en`, `kn-hi`, `kn-hi-en`), and separate `MACHINE_TRANSLATION` fields that preserve verbatim original transcripts.
- **Contextual Threat Detection (`/intelligence`):** Distinguishes `DIRECT_INDICATOR`, `REPORTED_SPEECH`, `HYPOTHETICAL`, and `ROUTINE_CONTEXT`. Combines `CODE_MIX_COOCCURRENCE_RULES`, multilingual keyword packs (`en`, `kn`, `hi`, `ta`, `te`, `mr`, `ml`), validated custom YAML keywords (`backend/app/config/custom_detection_keywords.yaml`), and optional backend-only second-stage AI analysis.
- **Video Safety & Synchronized Audio–Video (`/video-intelligence`, `/unified-intelligence`):** OpenCV frame-difference motion/HSV analysis for candidate visual safety events and temporal overlap correlation (`UnifiedEvent`) — no facial recognition or voiceprint biometrics.
- **Alerts, Incidents & Evidence Governance (`/alerts`, `/incidents`, `/evidence`, `/evidence/approvals`):** SLA-based smart escalation, PDF/CSV reports, append-only SHA-256 hash-chained `EvidenceLedgerEvent` ledger with `Ed25519` checkpoints, and Two-Person Evidence Approval with strict separation of duties.
- **Zero-Trust Security & Administration (`/admin`, `/admin/recovery`, `/state-command`, `/system-health`, `/assistant`, `/offline`):** 9-role RBAC with prison-level isolation, `bcrypt` passwords, `HS256` JWTs with session revocation, RFC 6238 TOTP MFA (`Fernet`-encrypted), AES-256-GCM AI Provider Key Vault, Backup & DR Centre, Multi-Prison State Command Centre, System Health Monitoring, Offline-First shell (`sw.js`), and a permission-filtered AI Assistant.

---

## 2. Models, Algorithms & Data Used

### Runtime Models & Algorithms (Production / Local)

| Component | Model / Algorithm | Purpose |
| :--- | :--- | :--- |
| **Speech-to-Text (ASR)** | `faster-whisper` (Transformer Encoder–Decoder, CTranslate2 INT8) | Offline multilingual transcription with VAD & peak normalization |
| **Optional Cloud ASR** | Sarvam AI (`sarvam_asr_adapter.py`) | Optional native-script `transcribe` mode with local fallback (key in encrypted vault) |
| **Speaker Diarization** | `acoustic-agglomerative-v1` (6 log-band energies + spectral centroid + ZCR + log-RMS + `AgglomerativeClustering` + `silhouette_score`) | Anonymous recording-scoped speaker turns (`Speaker 1..N` / `Speaker Unknown`, zero biometrics) |
| **Language ID** | `lid-codemix-v2` (Unicode script distribution + romanized lexical cues) | Segment-level & code-mixed language detection (`en`, `kn`, `hi`, `ta`, `te`, `ml`) |
| **Offensive Classifier** | `DravidianCodeMix v2` (Word `1–2` + Char-wb `3–5` sublinear L2 TF-IDF + `LinearSVC`) | Portable NumPy/JSON code-mixed offensive language scoring |
| **Contextual Rules** | `ContextualRulesClassifier` + `CODE_MIX_COOCCURRENCE_RULES` + custom YAML keywords | Context classification, negation/joke/reported-speech suppression |
| **Semantic Search** | `local-multilingual-dense-v1` (Unicode n-gram hashing + cross-lingual concept anchors) | Offline multilingual hybrid search & SHA-256 deduplication |
| **Video Analysis** | `opencv-motion-safety-v1` (`320×180` grayscale `absdiff` motion ratio + HSV analysis) | Candidate visual safety events & timestamp A/V correlation |
| **Audio Quality** | DSP metrics (RMS energy, clipping ratio) | Technical signal quality reporting only |
| **Annotation Quality** | Cohen's Kappa (`κ`) & percent agreement | Blind Pass 2 inter-annotator agreement tracking |
| **Security & Crypto** | `bcrypt` (rounds=12), `HS256` JWT, `AES-256-GCM`, `Fernet`, RFC 6238 TOTP, `SHA-256` hash chain, `Ed25519` | Passwords, sessions, at-rest encryption, key vault, MFA, tamper-evident ledger |

### Datasets (Training / Research Only)

- **Operational data isolation:** Live prison recordings in `backend/data/evidence_vault/` and `backend/data/prison360.db` are **never** used automatically for training.
- **Public Indian speech datasets referenced for optional `ml/` training:**
  - `ai4bharat/IndicVoices` (22 Indian languages)
  - `ai4bharat/Kathbath` (12 Indian languages, labelled speech)
  - `AI4Bharat/Svarah` (Indian-accented English)
  - `AI4Bharat/IndicVoices-R` (multilingual Indian speech)
  - `Lahaja` (Hindi accents)
- **Synthetic evaluation fixtures:** In-repo synthetic test data for English, Kannada, and Hindi detection evaluation (`backend/tests/`).

---

## 3. Repository Structure

```text
./
├── .env.example                 # Environment variable template (placeholders only)
├── .gitignore                   # Blocks .env, DBs, media, venvs, node_modules, .next, weights
├── README.md                    # This guide
├── backend/
│   ├── alembic/                 # 19 SQLAlchemy migrations (SQLite & PostgreSQL)
│   ├── app/
│   │   ├── api/                 # REST & WebSocket routers (router, visits, prisoners, annotations, integration)
│   │   ├── config/              # Custom YAML keywords (custom_detection_keywords.yaml)
│   │   ├── core/                # Config, WAL SQLite/PG DB, AES-256-GCM encryption, JWT/RBAC, storage
│   │   ├── models/              # ORM models (entities.py, annotations.py)
│   │   ├── schemas/             # Pydantic v2 schemas
│   │   └── services/            # ASR, diarization, LID, NLP, enterprise, video, ledger, approvals, backup, health
│   ├── requirements.txt
│   └── tests/                   # 41 pytest test files (106 passing tests)
├── docs/                        # 6 core docs (PRD, TRD, Database Schema, Workflows, 10-Phase Plan, Complete Guide)
├── frontend/
│   ├── public/                  # Manifest, safe shell service worker (sw.js)
│   └── src/
│       ├── app/                 # 31 Next.js App Router pages
│       ├── components/          # AppShell, Badges, EmptyState, UI primitives
│       ├── lib/                 # API client, Auth context, formatting helpers
│       └── types/               # Shared TypeScript interfaces
└── ml/                          # Optional isolated ML training workspace (see ml/README.md)
```

---

## 4. Quick Start — Local Installation & Run

### Prerequisites
- **Python 3.11+** (tested on Python 3.13)
- **Node.js 18+** & `npm`
- **Git**

### Step 1: Configure Environment
```powershell
Copy-Item .env.example .env
# Edit .env locally and set a strong random SECRET_KEY. Never commit .env!
```

### Step 2: Start Backend (FastAPI)
```powershell
cd backend
python -m pip install -r requirements.txt
python -m alembic upgrade head
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

### Step 3: Start Frontend (Next.js)
```powershell
cd frontend
npm install
npm run dev
```

### Local URLs
- **Web App:** `http://localhost:3000`
- **Interactive API Docs (Swagger):** `http://localhost:8000/docs`
- **Health Endpoint:** `http://localhost:8000/api/v1/health`

*(Linux/macOS: replace `Copy-Item` with `cp` and use `python3` if needed.)*

---

## 5. Connecting Local LLMs (Ollama & Gemma 4)

This platform keeps core transcription (`faster-whisper`) and rule-based threat detection **100% offline**.  
For optional **second-stage contextual review** without sending sensitive data to paid cloud APIs, you can run a local LLM via **Ollama** (including **Gemma** models such as Gemma 4 / Gemma 3 when available in your Ollama registry).

> **Current Codebase Status:** Out of the box, the backend includes the encrypted **AI Provider Key Vault** (`backend/app/services/ai_provider_vault.py`) and optional backend-only **Google Gemini** analyzer (`backend/app/services/gemini_analyzer.py`, `GEMINI_ENABLED=false` by default). An Ollama connector is **not** pre-wired in `router.py` yet; below is the clean local setup to run Ollama + Gemma alongside the platform and integrate it through the backend service layer.

### A. Install & Start Ollama Locally
1. Install Ollama from [https://ollama.com/download](https://ollama.com/download).
2. Pull a Gemma model (check exact available tags with `ollama list` or on [ollama.com/library](https://ollama.com/library)):
   ```powershell
   ollama pull gemma4:e4b
   # Or smaller/alternate local tag depending on your RAM/VRAM:
   # ollama pull gemma3:4b
   ```
3. Verify the local OpenAI-compatible endpoint is running:
   ```powershell
   Invoke-RestMethod -Uri "http://localhost:11434/api/tags"
   ```

### B. Test Local Contextual Inference (Zero Data Leaves Your Machine)
```powershell
$body = @{
  model = "gemma4:e4b"
  messages = @(
    @{ role = "system"; content = "Classify context only as DIRECT_INDICATOR, REPORTED_SPEECH, HYPOTHETICAL, or ROUTINE_CONTEXT. Never infer guilt." },
    @{ role = "user"; content = "Text: In the movie the hero joked about escaping." }
  )
  stream = $false
} | ConvertTo-Json -Depth 5

Invoke-RestMethod -Method Post -Uri "http://localhost:11434/api/chat" -ContentType "application/json" -Body $body
```

### C. Recommended Backend Integration Pattern
- Add `OLLAMA_ENABLED=false`, `OLLAMA_BASE_URL=http://localhost:11434`, and `OLLAMA_MODEL=gemma4:e4b` to your local `.env` (never hardcode URLs or credentials).
- Call `http://localhost:11434/api/chat` (or `/v1/chat/completions`) **only from a backend service** (mirroring `gemini_analyzer.py`), never directly from browser JS.
- Always treat LLM output as an advisory review hint alongside `ContextualRulesClassifier`; human officer review remains mandatory.

---

## 6. Training & Fine-Tuning Models Locally

All ML training lives in the isolated `ml/` workspace so it **never** modifies your backend Python environment or touches live operational recordings.

### Step 1: Create Isolated ML Environment
```powershell
cd ml
python -m venv .venv-ml
.\.venv-ml\Scripts\Activate.ps1
# Install PyTorch matching your CPU or CUDA GPU from https://pytorch.org/get-started/locally/
python -m pip install -r requirements\training.txt
python scripts\environment_check.py
```

### Step 2: Optional External Data/Model Storage
Keep large datasets and checkpoints outside the Git repository:
```powershell
$env:PRISON360_ML_DATA_ROOT  = "D:\PRISON360_ML_DATA"
$env:PRISON360_ML_MODEL_ROOT = "D:\PRISON360_ML_MODELS"
```

### Step 3: Run LoRA ASR Fine-Tuning (Consented/Public Datasets Only)
```powershell
$env:PYTHONPATH = "ml\src"
.\ml\.venv-ml\Scripts\python.exe ml\scripts\train_indicvoices_asr.py `
  --dataset ai4bharat/Kathbath `
  --languages kannada hindi tamil
```

### Step 4: Run ML Workspace Tests
```powershell
cd ml
$env:PYTHONPATH = "src"
python -m pytest -v
```

*(Never commit `ml/.venv-ml/`, checkpoints, `*.pt`, `*.bin`, `*.onnx`, `*.pkl`, or raw datasets — all are ignored by `.gitignore`.)*

---

## 7. Verification & Testing

### Backend Automated Test Suite
```powershell
cd backend
python -m pytest -q --tb=short
```
Latest verified run:
- **`106 passed, 0 failed`** (`110.95s`, exit code `0`).

### Frontend Type Check
```powershell
cd frontend
npx tsc --noEmit
```
Latest verified run: **exit code `0`** (zero TypeScript errors).

---

## 8. Documentation Index (6 Core Documents)

All detailed documentation lives in 6 clean, consolidated files under `docs/`:

1. **[01 — Product Requirements Document (PRD)](docs/01_PRD.md)** — PS 7 objectives, 11 RBAC personas, Modules 1–5, privacy constraints, and acceptance criteria.
2. **[02 — Technical Requirements Document (TRD)](docs/02_TRD.md)** — Stack, routers, all AI/ML/DSP/CV algorithms, and security/cryptography design.
3. **[03 — Database & Data Schema](docs/03_DATABASE_SCHEMA.md)** — All 75 ORM tables, 19 Alembic migrations, ER diagram, and isolation/encryption fields.
4. **[04 — System, AI & Security Workflows](docs/04_WORKFLOW.md)** — End-to-end Mermaid workflows, trust boundaries, live A/V capture, dual approvals, and blind annotations.
5. **[05 — Consolidated 10-Phase Implementation Plan](docs/05_IMPLEMENTATION_PHASES.md)** — All implemented increments organized into 10 clean phases mapped to code & tests.
6. **[06 — Complete Project Guide, Key Vault, Local LLMs & Training](docs/06_COMPLETE_GUIDE_AND_SETUP.md)** — Full explanation of datasets, AES-GCM Key Vault, connecting Ollama + Gemma 4, local LoRA training, and step-by-step setup.

---

## 9. Security, Privacy & Responsible AI Notice

- **Human Review Required:** AI alerts, visual events, and LLM suggestions are decision-support indicators only. They never determine guilt, identity, or disciplinary action.
- **No Biometrics / No Covert Capture:** Facial recognition, voiceprint identification, and covert monitoring are strictly excluded.
- **No Secrets in Git:** Never commit `.env`, API keys, passwords, `prison360.db`, or recorded audio/video files.
- **No Paid GitHub Automation:** No GitHub Actions, Codespaces, or paid CI/CD pipelines are enabled in this repository.
#   s e n t i n e l v o i c e - a i  
 