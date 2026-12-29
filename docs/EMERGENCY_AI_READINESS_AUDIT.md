# PRISON360 — Emergency 5-Hour AI Readiness Audit

**Audit Date:** 2026-12-29  
**Root Directory:** `D:\PRISON360`  
**Mode:** REPORT ONLY (zero application source files, models, datasets, or configurations modified)  
**Target Deadline:** 5 hours  

---

## 1. Executive Verdict

**PARTIALLY WORKING — Demo-ready for a single-speaker English + translated Kannada/Hindi end-to-end pipeline within 5 hours; NOT ready for multi-speaker diarization, native Kannada script ASR, GPU training, or prison-specific ML threat classification.**

The core operational web application (FastAPI + SQLite + Next.js) is genuinely built, database-driven, authenticated, and wired end-to-end across 14 frontend routes and 57+ backend API/WebSocket endpoints. However, its AI layer relies heavily on **CPU-only `faster-whisper (small)`** and **deterministic rule-based contextual classification**, with only **one** small out-of-domain ML model (YouTube offensive language) integrated into the backend.

---

## 2. Verified Hardware & Environment Readiness

### Hardware (verified via `nvidia-smi`, `os.cpu_count()`, `shutil.disk_usage`)
| Component | Verified Value | Notes |
|---|---|---|
| **GPU** | `NVIDIA GeForce RTX 3050 ...` (WDDM) | `6144 MiB` VRAM total, `0 MiB` in use |
| **Driver / CUDA UMD** | Driver `617.71` / CUDA UMD `13.4` | Hardware supports CUDA, **no PyTorch CUDA installed** |
| **CPU Logical Cores** | `12` | WMI/CIM blocked in sandbox; exact model string unverified in this turn |
| **System RAM** | Unverified via CIM (expected 16 GB) | `Get-CimInstance` returned `Access to a CIM resource was not available` |
| **Disk `C:\`** | `268.4 GB` total / **`59.8 GB` free** | HuggingFace cache lives here (`~1.42 GB` used) |
| **Disk `D:\`** | `241.1 GB` total / **`71.8 GB` free** | Repo and ML workspace live here |

### Python Environments Comparison (verified via direct imports)
| Package | Global Python `3.10.6` (Backend) | Isolated `ml/.venv-ml` `3.10.6` (ML) | Status / Impact |
|---|---|---|---|
| `torch` | `2.2.2+cpu` (`cuda_is_available: False`) | **MISSING** | **BLOCKED** for GPU training/inference |
| `torchaudio` | `2.2.2+cpu` | **MISSING** | **BLOCKED** |
| `transformers` | `4.56.1` | **MISSING** | Available globally, missing in ML venv |
| `peft` / `datasets` / `accelerate` | `datasets` **MISSING** | **MISSING** | **BLOCKED** for LoRA training |
| `faster_whisper` | `1.2.1` | **MISSING** | **WORKING** (CPU `int8`) |
| `pyannote.audio` / `speechbrain` / `resemblyzer` | **MISSING** | **MISSING** | **NOT IMPLEMENTED** (diarization) |
| `webrtcvad` / `silero_vad` | **MISSING** | **MISSING** | `faster-whisper` bundles Silero VAD internally |
| `av` (PyAV) | `17.1.0` | `17.1.0` | **WORKING** (audio decoding/resampling) |
| `soundfile` / `librosa` | **MISSING** | **MISSING** | Not installed in either env |
| `scipy` | `1.15.3` | `1.15.3` | Installed |
| `sklearn` | `1.4.2` | `1.7.2` | **Version skew** (mitigated via pure NumPy adapter) |
| `numpy` | `1.26.4` | `2.2.6` | Installed |
| `pandas` | `2.2.3` | `2.3.3` | Installed |
| `langdetect` / `fasttext` / `lingua` | **MISSING** | **MISSING** | Custom Unicode+lexical ID used instead |
| `fastapi` / `sqlalchemy` / `pydantic` | `0.162.5` / `2.0.59` / `2.14.4` | `pydantic 2.14.4` | **WORKING** |
| `websockets` | `12.0` | N/A | Installed |
| `pytest` | `8.3.0` | `9.2.0` | **WORKING** (5/5 backend, 5/5 ML) |

### Cached Local Models (`C:\Users\Admin\.cache\huggingface\hub`)
- `models--Systran--faster-whisper-tiny`: `156.4 MB`
- `models--Systran--faster-whisper-base`: `295.8 MB`
- `models--Systran--faster-whisper-small`: **`972.4 MB`** (active backend default via `backend/app/core/config.py:49`)
- `models--valhalla--t5-small-qg-hl`: `0.0 MB` (empty/incomplete leftover, unrelated)

### Reality Check: What Fits on RTX 3050 6 GB VRAM + 16 GB RAM
- **Feasible on CPU today (0 installs):** `faster-whisper (small, int8)`, TF-IDF/LinearSVC/LogReg/Ensemble classifiers, NumPy/SciPy inference.
- **Feasible on GPU once CUDA PyTorch is installed:** `faster-whisper (small/medium)` fp16/int8, `MuRIL`/`IndicBERT` LoRA (`r=8`, `fp16`, `batch_size=4`, `grad_accum=4`), compact diarization embedding models.
- **NOT feasible in 5 hours on this machine:** Training Whisper or IndicWhisper from scratch, installing `torch cu124` (~2.5 GB) over previously slow/timed-out connection (`45 kB/s`), downloading `pyannote` gated models + HF token setup.

---

## 3. Active Database & Evidence State (`backend/data/prison360.db`)

Verified row counts (no fabricated demo seed data remains):
- `users`: `1` | `roles`: `9` | `prisons`: `1` | `prisoners`: `0` | `approved_contacts`: `0` | `audio_sources`: `0`
- `recordings`: `6` (plus `7` `.webm` files in `backend/data/evidence_vault/recordings/`)
- `transcript_segments`: `54` | `detections`: `54` | `alerts`: `10` | `incidents`: `10`
- `live_sessions`: `20` | `audit_logs`: `143`
- `detection_categories`: `8` | `detection_rules`: **`86`** (updated with 8 missing `ESCAPE`/`PROHIBITED_ACTIVITY` phrases during the prior fix) | `detection_config_versions`: `1` | `system_settings`: `4`
- **Database migrations:** `backend/alembic/` does **NOT** exist (`alembic>=1.13.0` is listed in `backend/requirements.txt` but unused). Schema is created via `Base.metadata.create_all` in `backend/app/main.py`.

---

## 4. End-to-End Pipeline Audit

### Audio Upload & Recorded Analysis
- **Path:** `frontend/src/app/recordings/page.tsx` → `POST /api/v1/recordings/upload` (`backend/app/api/router.py:477`) → `backend/app/core/storage.py` (protected local vault + SHA-256) → `backend/app/services/audio_utils.py:inspect_audio_metadata` (WAV stdlib / PyAV decode + peak extraction + decoded duration fallback) → `backend/app/services/asr_adapter.py:FasterWhisperAdapter.transcribe_file` → `backend/app/services/pipeline.py:analyze_and_persist_segment` → SQLite.
- **Status:** **WORKING** (verified on real `.webm` audio and 5/5 backend tests).
- **Audio playback & seeking:** `recordings/page.tsx` supports HTML5 playback, waveform click-seek, flagged chip jump (`seekTo(d.start_time_sec, d.end_time_sec)`), and segment click-seek.
- **Gap:** `frontend/src/app/transcripts/page.tsx:107` links to `/recordings?id=...` **without** `&t=...` timestamp query param, and `recordings/page.tsx` doesn't read `?t=` on load.

### Live Audio / WebSocket Pipeline
- **HTTP Chunk Path (ACTIVE):** `frontend/src/app/live/page.tsx` records self-contained WebM chunks (15s/30s/60s) via `MediaRecorder` → `POST /api/v1/live/sessions/{id}/transcribe-chunk` (`router.py:1227`) → `FasterWhisperAdapter` → `analyze_and_persist_segment` → DB commit + `alert_hub.broadcast`. Works in **Brave, Chrome, Edge, and Firefox** without cloud Web Speech API.
- **WebSocket Audio Path (`/ws/live/{session_id}`, `router.py:1363`):** **PARTIALLY WORKING / DISCONNECTED.** Accepts authenticated binary chunks and updates `chunks_received`/`bytes_received` ONLY — it **never runs ASR, transcription, or detection**, and `live/page.tsx` no longer uses it.
- **Alert WebSocket (`/ws/alerts`, `router.py:1341`):** Implemented with token auth; broadcasts `alert.created`.
- **Latency caveat:** CPU `faster-whisper (small)` takes several seconds per 30s chunk; it is **near-real-time chunked monitoring**, NOT sub-second streaming ASR.

### Multilingual Speech Recognition (`backend/app/services/asr_adapter.py`)
- **English (`en`):** **WORKING** via `task="transcribe"`, `beam_size=5`, `vad_filter=True`, anti-hallucination filters (`max_nsp=0.55`, `min_logprob=-1.0`, `max_cr=2.1`).
- **Kannada (`kn`) & Hindi (`hi`):** **PARTIALLY WORKING (via translation workaround).** Empirically verified on the user's real recordings:
  - Native `task="transcribe"` with `initial_prompt` collapsed `whisper-small` into repetition loops (`'ನಾರೆ ನಾರೆ...'`, `'ಸಾರು ಸಾರು...'`, `cr=11.71`) or phonetic script drift (`'कल जयल सि भागूंगा'`).
  - Current `asr_adapter.py:168` switches `language in ("kn", "hi")` to **`task="translate"`** (audio → English text), `vad_filter=False`, no prompt, `min_logprob=-1.35`, `max_nsp=0.65`, `max_cr=2.2`, preserving source `detected_language` as `kn`/`hi`.
  - **Consequence:** Accurate enough for **threat/escape/contraband keyword+context flagging** on `kn`/`hi`, **but does NOT output native Kannada/Devanagari script** when `language` is explicitly set to `kn` or `hi`.
- **Code-switching (`kn-en`, `hi-en`, `kn-hi-en`):** **PARTIALLY WORKING** in `task="translate"` (translates mixed speech to English); **NOT reliable** for mixed-script native transcription.
- **Timestamps:** Segment-level `start_time_sec` / `end_time_sec` **WORKING**; word-level timestamps (`word_timestamps=True`) **NOT IMPLEMENTED**.
- **Long recordings:** Decodes full file via PyAV to 16 kHz mono temp WAV; no chunked streaming queue (could hit HTTP timeout on very long files >15–30 min on CPU).
- **Audio quality / noise handling:** Peak normalization (`80 < peak < 18000` → gain up to `8x`) implemented; **no** SNR estimator or explicit poor-audio vs unclear-speech classifier.

### Language Identification (`backend/app/services/language_id.py`)
- **Status:** **PARTIALLY WORKING.** Deterministic Unicode script ratios (`Kannada`, `Devanagari`, `Tamil`, `Latin`) + small romanised cue lexicons (44 KN, 40 HI, 38 EN words).
- **Subtle Bug Found:** Because `asr_adapter.py` now outputs **English translated text** for `kn`/`hi`, `pipeline.py:34` runs `identify_segment_language(text)` on the *English* text — which **overwrites** `seg_data.detected_language` (`kn`/`hi`) with `"en"` (`English`)! This mislabels translated Kannada/Hindi segments as English in the DB and Transcript Explorer.

### Speaker Diarization
- **Status:** **NOT IMPLEMENTED.** Zero diarization code, zero `pyannote`/`speechbrain`/`resemblyzer` dependencies, zero speaker-change detection. `asr_adapter.py:224` and `router.py:1285` hardcode `speaker_label="Speaker 1"`. (Ethical rule upheld: system explicitly does **not** claim real-world speaker identity from voice.)

### Contextual Intelligence & Alert Engine (`backend/app/services/contextual_classifier.py`)
- **Status:** **PARTIALLY WORKING (rule-based + narrow out-of-domain ML fallback).**
- Distinguishes `DIRECT_INDICATOR`, `REPORTED_SPEECH`, `HYPOTHETICAL`, and `ROUTINE_CONTEXT` using DB-backed `detection_rules` (86 rules across 7 active categories + `ROUTINE`) plus hardcoded discourse markers.
- Integrates `backend/app/services/ml_offensive_adapter.py` (`dcm-kn-en-charword-v2`, pure NumPy/JSON, zero pickle skew) **only** when `language_code in ("kn-en", "kn")`, no rules match, no hypothetical/reported markers exist, and margin `>= 0.35`. Maps to `ABUSE` only (`should_create_incident=False`).
- **Missing Categories in DB/Rules:** `EXTORTION/BLACKMAIL` and `BRIBERY` have **no dedicated category** (only partial `pay us money` under `INTIMIDATION`). `COORDINATED_ACTIVITY` has no cross-segment reasoning.
- **Note on `/api/v1/intelligence/status` (`router.py:232`):** Hardcodes `"model_name": "contextual-rules-v1"` and does not surface whether `dcm-kn-en-charword-v2` is loaded.

### Automated Tests (verified in this audit)
- **Backend `pytest -q`:** **5/5 passed** (`7.96s` in previous step).
- **ML `pytest` (`ml/.venv-ml`):**
  - Without `PYTHONPATH`: **FAILED collection** (`ModuleNotFoundError: No module named 'prison360_ml'` — editable install missing in `.venv-ml`).
  - With `$env:PYTHONPATH = "d:\PRISON360\ml\src"`: **5/5 passed** (`5.59s`).
- **Frontend `npx tsc --noEmit`:** **0 errors**.

---

## 5. Complete Website & Route Audit

All 14 Next.js routes under `frontend/src/app/` are connected to real FastAPI endpoints (no hardcoded demo arrays found in pages):

| Route | Lines | `apiFetch` calls | Status | Verified Findings / Issues |
|---|---|---|---|---|
| `/` (Overview) | 277 | 3 | **WORKING** | Live DB metrics, `/health`, alerts, recordings, sources, audit logs. |
| `/login` | 218 | 3 | **WORKING** | One-time `/auth/setup-status` & `/auth/setup` + `/auth/login`. |
| `/live` | 584 | 7 | **WORKING** | Uses HTTP chunk Whisper (`transcribe-chunk`). Does not use `/ws/live/{id}`. Needs backend restart to pick up `translate` fix. |
| `/recordings` | 650 | 7 | **WORKING** | Upload, XHR progress, waveform, playback, reprocess with language hint, delete, verify SHA-256, manual text line. Missing `?t=` URL deep-link seek. |
| `/intelligence` | 175 | 3 | **PARTIALLY WORKING** | Sandbox works. Status card doesn't display deployed `dcm-kn-en-charword-v2` model or `kn->en` translation mode. |
| `/alerts` | 261 | 3 | **WORKING** | Filters, WS live updates, inline playback, status transitions, remarks, history. |
| `/incidents` | 153 | 3 | **PARTIALLY WORKING** | Works when populated; missing polished `EmptyState` when list is empty. |
| `/transcripts` | 121 | 2 | **PARTIALLY WORKING** | Real search/filters, but `Open Audio` link drops `&t=${start_time_sec}`. |
| `/prisoners` | 362 | 5 | **WORKING** | Multi-prison creation, prisoner registration, search/filters. (Currently 0 prisoners in DB.) |
| `/prisoners/[id]` | 414 | 6 | **WORKING** | Full profile, contacts, calling permissions, legal-privilege block. |
| `/evidence` | 110 | 3 | **PARTIALLY WORKING** | SHA-256 verify works; missing `EmptyState` when `recordings.length === 0`. |
| `/reports` | 161 | 2 | **PARTIALLY WORKING** | Real DB analytics + CSV export, **but Recharts still has leftover dark hex colors** (`#262B36` grid, `#0F1115` tooltip). |
| `/admin` | 523 | 16 | **WORKING** | Users, roles, categories, rules CRUD, audio sources, settings, config versions. |
| `/audit-logs` | 122 | 2 | **WORKING** | Real persisted append-only audit log filters. |

*Theme check:* `tailwind.config.ts` remaps `obsidian` and `amberx` to olive green (`#4A5D3F`) / soft yellow (`#FAF3D6`), so `bg-obsidian` buttons actually render olive green. Only `reports/page.tsx` lines `116, 119, 137, 140` contain raw dark hex colors.  
*Missing UI:* No dedicated **ML Workspace** frontend routes (datasets/training/registry UI) exist in `frontend/src/app/`.

