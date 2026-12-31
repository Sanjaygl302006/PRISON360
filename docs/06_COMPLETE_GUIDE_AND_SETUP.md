# 06 — Complete Project Guide, Data Inventory, Key Vault, Local LLMs & Training
## Prison Voice & Video Intelligence Platform

---

## 1. Full Project Summary & Verified Status

This platform implements an end-to-end prison communication intelligence and digital evidence governance system aligned with **Code for the District – District Innovation Hackathon 2026 (PS 7)**.

- **Backend Automated Tests:** **`106 passed, 0 failed`** (`cd backend; python -m pytest -q --tb=short`).
- **Frontend TypeScript Check:** **`npx tsc --noEmit`** exits with code **`0`**.
- **Clean Repository Footprint:** `432.33 MB` total local disk size (actual tracked source + docs ≈ 5 MB; `.github/workflows/`, Codespaces, and Docker/paid CI pipelines are intentionally excluded).

---

## 2. All Data & Datasets Used (and Strict Isolation Rules)

| Data Category | Exact Location / Source | Tracked in Git? | Purpose & Policy |
| :--- | :--- | :--- | :--- |
| **Live App Database** | `backend/data/prison360.db` (SQLite WAL) | No (`.gitignore`) | Operational users, recordings metadata, transcripts, alerts, incidents, evidence ledger, audit logs |
| **Stored Audio/Video Vault** | `backend/data/evidence_vault/` | No (`.gitignore`) | Uploaded audio/video files + export packages (supports AES-256-GCM at-rest encryption) |
| **Custom Detection Keywords** | `backend/app/config/custom_detection_keywords.yaml` | **Yes** | Editable multilingual threat/contraband/escape keyword YAML rules loaded by `custom_keywords.py` |
| **Portable Offensive Model** | `backend/app/services/ml_offensive_adapter.py` | **Yes** | `DravidianCodeMix v2` TF-IDF + `LinearSVC` adapter |
| **Synthetic Evaluation Fixtures** | `backend/tests/test_ps7_increment3_detection_eval.py`, `test_detection_keywords_gemini.py` | **Yes** | Reproducible FP/FN detection benchmarks across English, Kannada, and Hindi (direct threats, reported speech, jokes, routine calls) |
| **Optional ML Training Datasets** | `ai4bharat/IndicVoices`, `ai4bharat/Kathbath`, `AI4Bharat/Svarah`, `AI4Bharat/IndicVoices-R`, `Lahaja` | No (External) | Public Indian speech datasets used **only** inside isolated `ml/` training scripts |

> **Strict Separation Rule:** Live operational evidence in `backend/data/evidence_vault/` is **never** imported automatically into `ml/` training pipelines or sent to external APIs.

---

## 3. Where & How to Connect Optional API Keys (AI Provider Key Vault)

The platform runs **100% offline by default** (`faster-whisper` + `ContextualRulesClassifier`). Never put API keys in `.env`, frontend source code, or Git.

If an administrator enables an optional translation or second-stage contextual provider for **synthetic/non-restricted testing**:

1. **Encryption Engine (`backend/app/core/encryption.py` & `services/ai_provider_vault.py`):**
   - Keys are encrypted using **`AES-256-GCM`** with associated data `b"PRISON360-AI-KEY"` and stored in the `system_settings` table under `key = 'ai_provider_vault'`.
   - API responses return **masked prefixes only** (e.g., `sk_r...SrfI`); raw secrets are never echoed back to the browser or written to logs.
2. **UI / API Configuration Path:**
   - Sign in as `ADMIN` or `SUPER_ADMIN` → open **Administration (`/admin`)** → **AI Provider Key Vault** (backed by `GET/POST /api/v1/admin/ai-providers` and `POST /api/v1/admin/ai-providers/{provider}/test`).
   - Toggle active provider for **Translation** (`sarvam` / etc.) or **Second-Stage Contextual AI** (`gemini`).
   - By default, `GEMINI_ENABLED=false` and external calls remain off unless explicitly enabled.

---

## 4. Connecting Local LLMs (Ollama + Gemma 4 / Gemma 3) Step by Step

Because **Ollama** runs completely on your own machine (`http://localhost:11434`), no prison transcripts or audio ever leave your computer.

### Current Codebase Status
- Out of the box, the backend reads optional external keys via `ai_provider_vault.py` and `gemini_analyzer.py`.
- Ollama is **not yet pre-wired** in `api/router.py`; follow these steps to run Gemma 4 locally via Ollama and wire it cleanly behind a backend feature flag:

### Step 1: Install Ollama & Pull a Gemma Model
```powershell
# 1. Install Ollama from https://ollama.com/download
# 2. Pull a local Gemma model (choose tag matching your GPU/RAM):
ollama pull gemma4:e4b
# Example lightweight alternative if needed:
# ollama pull gemma3:4b

# 3. Confirm Ollama server is listening locally:
Invoke-RestMethod -Uri "http://localhost:11434/api/tags"
```

### Step 2: Verify Local Contextual Inference
```powershell
$payload = @{
  model = "gemma4:e4b"
  messages = @(
    @{ role = "system"; content = "Return JSON with context_classification (DIRECT_INDICATOR | REPORTED_SPEECH | HYPOTHETICAL | ROUTINE_CONTEXT) and rationale. Never infer guilt." },
    @{ role = "user"; content = "Segment: In the cinema yesterday the villain said he would escape." }
  )
  stream = $false
} | ConvertTo-Json -Depth 5

Invoke-RestMethod -Method Post -Uri "http://localhost:11434/api/chat" -ContentType "application/json" -Body $payload
```

### Step 3: Clean Backend Integration Pattern
1. Add to local `.env` (never commit `.env`):
   ```env
   OLLAMA_ENABLED=false
   OLLAMA_BASE_URL=http://localhost:11434
   OLLAMA_MODEL=gemma4:e4b
   ```
2. Add an `ollama_analyzer.py` service mirroring `backend/app/services/gemini_analyzer.py` that posts to `${OLLAMA_BASE_URL}/api/chat` and merges only as a secondary hint alongside `ContextualRulesClassifier`.

---

## 5. Training & Fine-Tuning Speech Models Locally (`ml/`)

All training scripts live in `ml/` so your production/backend environment stays clean and untouched.

### Step 1: Create Isolated ML Virtualenv & External Storage
```powershell
cd ml
python -m venv .venv-ml
.\.venv-ml\Scripts\Activate.ps1
# Install PyTorch (CPU or CUDA matching your GPU) from https://pytorch.org/get-started/locally/
python -m pip install -r requirements\training.txt
python scripts\environment_check.py
```

Store large downloads/checkpoints outside the repo:
```powershell
$env:PRISON360_ML_DATA_ROOT  = "D:\ML_DATA"
$env:PRISON360_ML_MODEL_ROOT = "D:\ML_MODELS"
```

### Step 2: Run LoRA ASR Fine-Tuning
```powershell
$env:PYTHONPATH = "ml\src"
.\ml\.venv-ml\Scripts\python.exe ml\scripts\train_indicvoices_asr.py `
  --dataset ai4bharat/Kathbath `
  --languages kannada hindi tamil
```

### Step 3: Run ML Verification Tests
```powershell
cd ml
$env:PYTHONPATH = "src"
python -m pytest -v
```

---

## 6. Step-by-Step Installation & Running Guide (Production-Style Local Run)

### Prerequisites
- Python **3.11+** (verified on Python 3.13)
- Node.js **18+** & `npm`

### Step 1: Environment Setup
```powershell
Copy-Item .env.example .env
# Edit .env locally and set a strong random SECRET_KEY before starting
```

### Step 2: Backend Setup & Start
```powershell
cd backend
python -m pip install -r requirements.txt
python -m alembic upgrade head
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

### Step 3: Frontend Setup & Start (New Terminal)
```powershell
cd frontend
npm install
npm run dev
```

### Step 4: Verify Application & Run Tests
- Web UI: `http://localhost:3000`
- Swagger API Docs: `http://localhost:8000/docs`
- Full backend tests:
  ```powershell
  cd backend
  python -m pytest -q --tb=short
  ```
- Frontend type check:
  ```powershell
  cd frontend
  npx tsc --noEmit
  ```
