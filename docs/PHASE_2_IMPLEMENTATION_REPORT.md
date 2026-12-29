# PRISON360 — Phase 2 Implementation & Verification Report

**Date:** 2026-12-29  
**Root Directory:** `D:\PRISON360`  
**Constraint Compliance:** No large model downloads · No CUDA/PyTorch installs · No destructive DB wipes · No fake accuracy claims · No source recording modifications · Auth/RBAC preserved · Mandatory human verification preserved.

---

## 1. Files Modified / Created

### Backend
- `backend/app/models/entities.py` — Added `speaker_uncertainty`, `source_language_code`, `text_mode`, `translated_text` to `TranscriptSegment`; added `surrounding_context`, `english_translation`, `evidence_strength` to `Detection`.
- `backend/app/schemas/api.py` — Exposed all new fields on `TranscriptSegmentOut` and `DetectionOut`.
- `backend/app/core/database.py` — Added `ensure_additive_columns()` for safe non-destructive schema upgrades on existing SQLite/SQL databases.
- `backend/app/main.py` — Invokes `ensure_additive_columns()` during startup lifespan.
- `backend/app/services/diarization_adapter.py` *(NEW)* — Zero-download `EnergySpectralTurnHeuristic` (anonymous `Speaker 1`/`Speaker 2` only, always `speaker_uncertainty=True`).
- `backend/app/services/asr_adapter.py` — Added empty/missing/corrupt audio guards, decoded duration validation (`< 0.2s`), `text_mode` (`ORIGINAL` vs `ENGLISH_TRANSLATION`), `translated_text`, `speaker_uncertainty`, long-recording warning (`>30 min`), and wired `diarization_adapter`.
- `backend/app/services/pipeline.py` — Fixed source-language overwrite bug; preserves `kn`/`hi` source tag when `text_mode == "ENGLISH_TRANSLATION"`; stores `surrounding_context` & `evidence_strength`; added duplicate-alert guard on identical `(recording/session, timestamp, category, excerpt)`.
- `backend/app/services/contextual_classifier.py` — Added news-report/media markers to `REPORTED_SPEECH_MARKERS`; set `confidence=None` and `evidence_strength="NO_INDICATOR"` for routine segments; explicitly defines `RULE_BASED_SCORE`, `AUXILIARY_ML_SCORE`, `SUPPRESSED_BY_CONTEXT`, and `NO_INDICATOR` (never presents rule scores as calibrated probabilities).
- `backend/app/db_seed.py` — Added `EXTORTION_BLACKMAIL`, `BRIBERY`, and `COORDINATED_ACTIVITY` categories (`8 -> 11`) plus EN/KN/HI phrases and `will hurt him` / `hurt him` (`86 -> 106` rules synced into active SQLite).
- `backend/app/api/router.py` — Upgraded `/intelligence/status` to report active `whisper-small` multilingual strategy, `dcm-kn-en-charword-v2` portable adapter status, and diarization heuristic status. Passed previous + following neighbor context on upload, reprocess, and live chunk endpoints. Protected human-reviewed alerts (`status != "NEW"`), reviewed incidents (`status != "PENDING_REVIEW"`), and existing transcripts during reprocessing.
- `backend/tests/test_api.py` — Updated reprocess assertion to verify existing transcripts are preserved when ASR is disabled.
- `backend/tests/test_phase2_multilingual.py` *(NEW)* — 5 deterministic unit/integration tests covering source-language preservation, contextual categories (routine money, movie escape, news-reported threat, bribery, extortion, Hindi native bribery), duplicate-alert guard, empty/corrupt audio handling, and anonymous speaker-turn heuristic uncertainty.

### Frontend
- `frontend/src/types/index.ts` — Added new Phase 2 fields to `TranscriptSegment` and `Detection`.
- `frontend/src/app/transcripts/page.tsx` — Fixed `Open Audio` link to `/recordings?id=${r.recording_id}&t=${r.start_time_sec}`; added `English Translation` badge.
- `frontend/src/app/recordings/page.tsx` — Reads `?t=` query param on load to auto-seek playback; displays `(unverified)` speaker marker, `EN Translation` badge, and `surrounding_context` preview on detections.
- `frontend/src/app/live/page.tsx` — Displays `(unverified)` speaker marker and `EN Translation` badge for consistency.
- `frontend/src/app/intelligence/page.tsx` — Displays `dcm-kn-en-charword-v2` load status & domain scope, `multilingual_strategy`, and speaker diarization heuristic status card.
- `frontend/src/app/reports/page.tsx` — Replaced leftover dark Recharts colors (`#262B36`, `#0F1115`) with white/sand/olive palette (`#E2DCC5`, `#FFFFFF`, `#4A5D3F`, `#7C8D5B`).
- `frontend/src/app/evidence/page.tsx` & `frontend/src/app/incidents/page.tsx` — Added polished `EmptyState` components for empty databases.

### ML Configuration
- `ml/pyproject.toml` — Added `[tool.pytest.ini_options] pythonpath = ["src"]` so `pytest` runs cleanly inside `ml/.venv-ml` without manual `PYTHONPATH`.

---

## 2. Key Bugs Fixed

1. **Source-language overwrite bug (`pipeline.py`):** Whisper's `kn->en` / `hi->en` translated English output is no longer re-classified as `en` — segments retain their true `kn` / `hi` source language code and explicitly mark `text_mode = "ENGLISH_TRANSLATION"`.
2. **Reprocess transcript/alert destruction (`router.py`):** Failed or empty ASR runs no longer wipe existing original transcripts, and human-reviewed alerts/incidents (`status != "NEW"` / `"PENDING_REVIEW"`) are preserved during reprocessing.
3. **Duplicate alerts (`pipeline.py`):** Repeated analysis of identical `(recording/session, timestamp_sec, category_code, excerpt)` skips creating duplicate alerts.
4. **Routine confidence fabrication (`contextual_classifier.py`):** Routine segments now return `confidence=None` and `evidence_strength="NO_INDICATOR"` instead of a hardcoded `0.88`.
5. **Missing threat/context coverage (`db_seed.py`):** Added `EXTORTION_BLACKMAIL`, `BRIBERY`, `COORDINATED_ACTIVITY` + `hurt him` / `will hurt him` (`11` categories, `106` rules).
6. **Transcript deep-link seek (`transcripts/page.tsx`, `recordings/page.tsx`):** Clicking `Open Audio` now jumps directly to the matching timestamp via `?id=...&t=...`.
7. **Reports dark chart styling (`reports/page.tsx`):** Fixed Recharts grid & tooltip colors to match the white/olive/sand theme.
8. **Empty/corrupt audio crashes (`asr_adapter.py`):** Cleanly returns `status="FAILED"` with descriptive error messages and zero fabricated segments.
9. **ML pytest import failure (`ml/pyproject.toml`):** Fixed collection error without altering package installs.

---

## 3. Languages Tested & Actual ASR Results

Executed directly against `FasterWhisperAdapter(model_size="small", device="cpu", compute_type="int8")` on real local recordings in `backend/data/evidence_vault/recordings/`:

| Recording | Language Hint | Engine / Mode | Actual Output | Speaker Label (Heuristic) |
|---|---|---|---|---|
| `REC-20261229-DAC88` (`facdd09f...webm`) | `en` | `faster-whisper (small)` / `ORIGINAL` | `[0.00-2.00]` `'I will escape from jail, keep the weapons ready.'`<br>`[2.00-4.00]` `"i'll kill him tomorrow if he talks to police"`<br>`[5.00-8.00]` `'bring a sim card and hide phone inside packet'` | `Speaker 1 (unverified)` (`conf=0.67`) |
| `REC-20261229-E2281` (`65090e77...webm`) | `kn` | `faster-whisper (small, kn->en)` / `ENGLISH_TRANSLATION` | `[0.00-4.00]` `'We are going to escape from Ghanja packet tomorrow'`<br>`[5.00-10.00]` `'We will go back to the police station and escape from here at night'` | `Speaker 1` → `Speaker 2 (unverified)` (`conf=0.36`) |
| `REC-20261229-C3DCD` (`410ff535...webm`) | `hi` | `faster-whisper (small, hi->en)` / `ENGLISH_TRANSLATION` | `[0.00-10.00]` `'I, Narendra Dharam Sharda Khmodi will run away from jail tomorrow and go to the village'` | `Speaker 1 (unverified)` (`conf=0.42`) |

*Honesty note:* Code-mixed audio recordings (`kn-en` and `hi-en` separate dedicated test WAVs) were **not** present on disk as separate verified audio fixtures, so code-mixed audio ASR accuracy is **not claimed as tested** — only `kn-en` text classification/language-ID rules and the 3 real `.webm` clips above were executed.

---

## 4. Verification Results

| Check | Command | Result |
|---|---|---|
| Additive DB migration & seed | `ensure_additive_columns()` + rule sync | **OK** (`11` categories, `106` rules, existing records preserved) |
| Backend test suite | `pytest -v` (`backend/`) | **10 passed, 0 failed** (`16.08s`, 5 warnings) |
| ML platform test suite | `ml/.venv-ml/Scripts/python.exe -m pytest -v` | **5 passed, 0 failed** (`4.19s`, no manual `PYTHONPATH` needed) |
| Frontend TypeScript check | `npx tsc --noEmit` (`frontend/`) | **0 errors** |
| Frontend production build | `npm run build` (`frontend/`) | **0 errors, 16/16 pages built** (first parallel attempt hit a transient Windows static-worker race on `/reports`; clean retry succeeded `16/16`) |

---

## 5. Known Limitations

- **Native Kannada / Hindi script:** `whisper-small` outputs **English translation** (`ENGLISH_TRANSLATION`) for `kn`/`hi` instead of native Kannada/Devanagari script to avoid repetition loops (`'ನಾರೆ ನಾರೆ...'`).
- **Speaker diarization:** Uses a lightweight energy/pause/spectral-centroid heuristic only (`EnergySpectralTurnHeuristic`). Neural diarization (`pyannote.audio`) is **not** installed. Note on `KN (E2281)`: the heuristic split a single-speaker recording into `Speaker 1` / `Speaker 2` after a 1s pause — proving why `speaker_uncertainty=True` and the `(unverified)` UI label are essential!
- **WebSocket `/ws/live/{id}`:** Still byte-counting only; actual live monitoring runs via HTTP-chunked `POST /api/v1/live/sessions/{id}/transcribe-chunk` (works in Brave, Chrome, Edge, Firefox).
- **No GPU acceleration / no prison-domain ML transformer:** Runs on CPU `int8`. `dcm-kn-en-charword-v2` is strictly a YouTube offensive-language auxiliary fallback for `kn`/`kn-en`.
- **Database migrations:** Still uses `Base.metadata.create_all` + `ensure_additive_columns()` rather than Alembic versioned migrations.

---

## 6. Launch & Demo Commands

### Start Backend (PowerShell)
```powershell
cd D:\PRISON360\backend
uvicorn app.main:app --reload --port 8000
```

### Start Frontend (PowerShell)
```powershell
cd D:\PRISON360\frontend
npm run dev
```

### Step-by-Step Hackathon Demo Procedure
1. Open `http://localhost:3000/intelligence` to show judges the transparent AI status cards (`faster-whisper small`, `kn/hi->en` strategy, `dcm-kn-en-charword-v2` scope, and honest diarization heuristic disclaimer).
2. Open `http://localhost:3000/recordings`, select **`REC-20261229-E2281`**, pick **Kannada (`kn`)**, click **Re-run ASR** → shows preserved `Kannada (ಕನ್ನಡ)` tag + `EN Translation` badge + escape/contraband flags + context window + unverified speaker marker.
3. Click **`REC-20261229-DAC88`** (`en`) or **`REC-20261229-C3DCD`** (`hi`) to demonstrate English native transcription and Hindi translation.
4. Open **`/transcripts`**, filter by language (`kn` / `hi` / `en`), click **Open Audio** → jumps straight to `/recordings?id=...&t=...` and seeks audio playback.
5. Open **`/alerts`** and **`/incidents`** → review preliminary alerts, add officer remarks, escalate/resolve/mark false positive (all audited in **`/audit-logs`**).
6. Open **`/evidence`** → click **Verify** to run real SHA-256 integrity verification against the stored file.
7. Open **`/reports`** → show clean live database-driven charts and export incidents CSV.

