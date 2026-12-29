# PRISON360 — ML Capability Matrix

**Audit Date:** 2026-12-29  
**Classification Key:** `WORKING` (executed & verified) · `PARTIALLY WORKING` (exists with real limits) · `NOT IMPLEMENTED` · `BLOCKED` (dependency/hardware/config) · `UNVERIFIED`

---

## 1. System & Pipeline Capability Matrix

| Capability | Status | Exact File Path(s) & Function(s) | Verified Evidence / Limitation |
|---|---|---|---|
| Audio Upload & Validation | **WORKING** | `backend/app/api/router.py:477` (`upload_recording`) | Saves to protected local vault, computes SHA-256, validates size & format. |
| Audio Metadata & Waveform | **WORKING** | `backend/app/services/audio_utils.py:11` (`inspect_audio_metadata`) | WAV stdlib + PyAV decode; computes exact duration from decoded samples even for WebM. |
| Audio Preprocessing (16 kHz mono) | **WORKING** | `backend/app/services/asr_adapter.py:113` (`_prepare_16k_mono_wav`) | PyAV resampler + gentle peak norm for quiet mics (`80 < peak < 18000`). No SNR/noise estimator. |
| Evidence Integrity (SHA-256) | **WORKING** | `backend/app/core/storage.py`, `router.py:792` (`verify_integrity`) | Real SHA-256 verification against stored file bytes. |
| Auth, Setup Lock & RBAC | **WORKING** | `backend/app/core/security.py`, `router.py:254-350` | One-time setup, JWT + bcrypt, 9 roles, permission checks, prison-level isolation. |
| Database Migrations (Alembic) | **NOT IMPLEMENTED** | `backend/app/main.py` (`create_all`) | `alembic` listed in `requirements.txt` but no `alembic/` folder exists. |
| English ASR (`en`) | **WORKING** | `backend/app/services/asr_adapter.py:150` (`FasterWhisperAdapter.transcribe_file`) | `faster-whisper (small, int8, CPU)` cached (`972.4 MB`). `beam_size=5`, VAD on. |
| Kannada ASR (`kn` native script) | **BLOCKED** | `backend/app/services/asr_adapter.py:168` | `whisper-small` loops `'ನಾರೆ ನಾರೆ...'` (`cr=11.71`) on native script. Workaround: `kn->en` translation. |
| Kannada → English Speech Translation | **WORKING** | `backend/app/services/asr_adapter.py:168` (`use_translate = language in ("kn", "hi")`) | Verified on `REC-20261229-E2281` & `REC-20261229-61184` (captured escape/ganja/knife meaning). **Needs uvicorn restart.** |
| Hindi ASR (`hi` native script) | **PARTIALLY WORKING** | `backend/app/services/asr_adapter.py:168` | Native script misspelled `'जेल से'` → `'जयल सि'`. Switched to `hi->en` translation (`REC-20261229-C3DCD`). |
| Code-Mixed Speech (`kn-en`, `hi-en`, `kn-hi-en`) | **PARTIALLY WORKING** | `backend/app/services/asr_adapter.py` | Only reliable via `task="translate"` to English; **not** verified for 3-way `kn-hi-en` mixed native script. |
| Segment-Level Timestamps | **WORKING** | `backend/app/services/asr_adapter.py:217` (`start_time_sec`, `end_time_sec`) | Stored in `transcript_segments` and synced with HTML5 audio player. |
| Word-Level Timestamps | **NOT IMPLEMENTED** | `backend/app/services/asr_adapter.py` | `word_timestamps=True` not enabled or stored. |
| Long Recording Processing (>15 min) | **UNVERIFIED** | `backend/app/services/asr_adapter.py:113` | Decodes entire file to one WAV in-process synchronously; no background queue/chunking. |
| Poor Audio vs Unclear Speech Detection | **NOT IMPLEMENTED** | `backend/app/services/audio_utils.py` | No SNR, clipping, or intelligibility metric computed. |
| Language Identification (Text) | **PARTIALLY WORKING** | `backend/app/services/language_id.py:58` (`identify_segment_language`) | Script ratio + small romanised lexicon. **Bug:** overwrites `kn`/`hi` source tag with `en` after Whisper translation! |
| Speaker Diarization (Multi-Speaker) | **NOT IMPLEMENTED** | `asr_adapter.py:224`, `router.py:1285` | Hardcoded `"Speaker 1"`. No `pyannote`/`speechbrain`/clustering installed. |
| Speaker Overlap Detection | **NOT IMPLEMENTED** | — | Zero implementation. |
| Real-World Speaker Identity | **NOT IMPLEMENTED (BY DESIGN)** | Ethical guardrail | Deliberately prohibited from voice acoustics; only authorised calling-system metadata may link prisoner. |
| Live Monitoring (HTTP Chunk Whisper) | **WORKING** | `frontend/src/app/live/page.tsx`, `router.py:1227` | Self-contained 15s/30s/60s WebM chunks; works in Brave/Chrome/Edge/Firefox. Near-real-time (CPU latency). |
| Live Audio WebSocket (`/ws/live/{id}`) | **PARTIALLY WORKING** | `backend/app/api/router.py:1363` | Only counts bytes/chunks; **does not run ASR or alerts**. Unused by current frontend. |
| Alert WebSocket (`/ws/alerts`) | **WORKING** | `backend/app/api/router.py:1341`, `live_hub.py` | Token-authenticated broadcast of `alert.created`. |
| Contextual Rule Engine | **WORKING** | `backend/app/services/contextual_classifier.py:107` | 86 DB-configured rules + `REPORTED_SPEECH` / `HYPOTHETICAL` / `DIRECT_INDICATOR` markers. |
| DravidianCodeMix Offensive Adapter | **WORKING** | `backend/app/services/ml_offensive_adapter.py:22` | Pure NumPy/JSON (`dcm-kn-en-charword-v2`), zero pickle skew. **YouTube offensive language ONLY — not prison threats.** |
| Auto-Incident Registration | **WORKING** | `backend/app/services/pipeline.py:114` | Creates `PENDING_REVIEW` incident with metadata, transcript excerpt, timestamps, review history. |
| GPU PyTorch Execution | **BLOCKED** | Global Python & `ml/.venv-ml` | RTX 3050 6 GB present (`Driver 617.71`), but global has `torch 2.2.2+cpu` and `.venv-ml` has no `torch`. |
| MuRIL LoRA GPU Training Script | **BLOCKED** | `ml/scripts/train_muril_lora.py` | Written & syntax-valid, **never executed** (no CUDA PyTorch, no `transformers`/`peft`/`datasets` in `.venv-ml`, no prison dataset). |
| ML Model Registry | **WORKING** | `ml/src/prison360_ml/checkpoints/registry.py`, `ml/checkpoints/registry.json` | 3 real entries (`v1 EVALUATED`, `v2 DEPLOYED`, `v3 EVALUATED`). Not exposed in frontend UI. |
| ML Workspace Frontend UI | **NOT IMPLEMENTED** | `frontend/src/app/` | No routes for Datasets / Annotation Studio / Training Jobs / Model Registry. |
| Automated Backend Tests | **WORKING** | `backend/tests/test_api.py`, `test_prisoners.py` | **5/5 passed** (`7.96s`). |
| Automated ML Tests | **PARTIALLY WORKING** | `ml/tests/test_ml_platform.py` | **5/5 passed** with `PYTHONPATH=ml/src`; **fails collection** without it. |
| Frontend TypeScript Check | **WORKING** | `frontend/` (`npx tsc --noEmit`) | **0 errors**. |

---

## 2. Contextual Detection Category Matrix

| Category | DB Rule Count | Dataset / Label Availability | Model Availability | Evaluation Availability | Main Limitations |
|---|---|---|---|---|---|
| **Threat-related (`THREAT`)** | 15 (`en`, `kn`, `kn-en`, `hi`, `hi-en`) | None (prison domain) | Rule-based only | None | Keyword+discourse rules; misses paraphrased threats & ASR misspellings. |
| **Violence-related (`VIOLENCE`)** | 13 (`en`, `kn`, `hi`) | None (prison domain) | Rule-based only | None | No semantic/context ML model; relies on explicit weapon/attack terms. |
| **Escape planning (`ESCAPE`)** | 19 (`en`, `kn`, `kn-en`, `hi`, `hi-en`) | None (prison domain) | Rule-based only | None | Covers `escape from`, `run away from jail`, `ಗೋಡೆ ಹಾರಿ`, `भागूंगा`, etc. Misses coded slang. |
| **Coercion / Intimidation (`INTIMIDATION`)** | 5 (`en`, `hi-en`) | None (prison domain) | Rule-based only | None | Very sparse Kannada/Hindi coverage (no native `kn` or `hi` rules). |
| **Contraband / Prohibited (`PROHIBITED_ACTIVITY`)** | 13 (`en`, `kn-en`, `hi-en`) | None (prison domain) | Rule-based only | None | Covers `sim card`, `smuggle`, `ganja`/`ghanja`. Very sparse native `kn`/`hi` rules. |
| **Emergency / Distress (`EMERGENCY_DISTRESS`)** | 7 (`en`, `kn`, `hi`) | None (prison domain) | Rule-based only | None | Basic phrases only; no acoustic distress detection. |
| **Abusive / Offensive (`ABUSE`)** | 12 (`en`, `kn`) | DravidianCodeMix (`kn-en` YouTube, 7,772 rows) | Rule-based + `dcm-kn-en-charword-v2` (kn/kn-en only) | YouTube test set (`82.97%` binary acc, `0.7668` F1; see leakage note) | Social-media insults != prison hostility; not trained on Hindi or English abuse. |
| **Extortion / Blackmail** | **0 (missing category)** | None | Not implemented | None | Partially proxied by `pay us money` under `INTIMIDATION`. |
| **Bribery** | **0 (missing category)** | None | Not implemented | None | No category or rules exist. |
| **Coordinated Suspicious Activity** | **0 (missing logic)** | None | Not implemented | None | Classifier operates per-segment (+1 neighbor text string); no multi-turn / multi-call pattern graph. |
| **Routine Conversation (`ROUTINE`)** | Default fallback | None (prison domain) | Rule fallback + `HYPOTHETICAL` suppression | None | Suppresses movie/joke phrases if marker present; false-positive risk on benign uses of words like `shoot`, `weed`, `run away`. |
| **Ambiguous / Human Review** | Handled via `REPORTED_SPEECH` | None | Rule de-escalation | None | All detections require human officer verification by design. |

---

## 3. Existing Experiment & Model Audit (`ml/reports/*.json`)

| Model ID | Architecture | Dataset | Split & Leakage Finding | 6-Class Test Acc / Macro-F1 | Binary KN-Only Test Acc / Macro-F1 | Status |
|---|---|---|---|---|---|---|
| `dcm-kn-en-tfidf-v1` | Word TF-IDF (1–2) + LogReg | DravidianCodeMix KN-EN YouTube (7,772 rows, CC-BY-4.0) | **34 exact text overlaps train∩test** (35 train∩val, 13 val∩test) | `62.08%` / `0.4447` | Not computed | `EVALUATED` |
| `dcm-kn-en-charword-v2` | Word(1–2)+Char(3–5) TF-IDF + LinearSVC(C=0.5) | Same (train deduped `-376`, val/test untouched) | **Same 34 exact train∩test overlaps remain** | `71.85%` / `0.4875` | `82.97%` / `0.7668` (n=593) | **`DEPLOYED`** (NumPy portable adapter) |
| `dcm-kn-en-ensemble-v3` | Soft-voting (Calibrated SVC + LogReg + Calibrated Ridge) | Same (train deduped to 5,841) | **Same 34 exact train∩test overlaps remain** | `74.42%` / `0.5018` | `83.14%` / `0.7550` (n=593) | `EVALUATED` (pickle only; no NumPy export) |

**Critical Audit Note:**  
None of the DravidianCodeMix metrics measure **prison threat detection**. They measure **YouTube comment offensive-language classification** (and have ~4.4% exact duplicate text overlap between train and test because splitting followed the raw author files before deduplication). **Never present `62%`, `71.85%`, `74.42%`, or `83%` as prison threat-detection accuracy.**

