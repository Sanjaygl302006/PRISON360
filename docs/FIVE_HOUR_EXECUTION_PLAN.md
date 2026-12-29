# PRISON360 — Emergency 5-Hour Execution Plan

**Start State:** Working end-to-end backend + Next.js frontend + CPU `faster-whisper (small)` + rule engine + `dcm-kn-en-charword-v2` adapter.  
**Hard Constraints:** 5-hour deadline · RTX 3050 6 GB with NO CUDA PyTorch installed · zero prison-labelled training data · do NOT waste time downloading multi-GB wheels or training from scratch.

**Core Strategy:** Make the existing **end-to-end audio → multilingual ASR (`en` transcribe, `kn`/`hi` translate) → preserved language tagging → multi-speaker/anonymous label honesty → stronger contextual rules (incl. bribery, extortion, Hindi/Kannada) → evidence/review UI** rock-solid and judge-testable.

---

## Priority Overview

| Priority | Time Budget | Goal |
|---|---|---|
| **P0** | 0:00 – 1:15 | Restart & verify live Kannada/Hindi/English end-to-end flow; fix language overwrite bug & transcript timestamp jump. |
| **P1** | 1:15 – 2:30 | Strengthen multilingual contextual intelligence (bribery, extortion, native KN/HI rules, word-level timestamps) + honest UI labels. |
| **P2** | 2:30 – 3:45 | Lightweight speaker-turn separation (energy/acoustic clustering — anonymous `Speaker 1`/`Speaker 2` only, zero heavy downloads) OR transparent dual-channel/manual turn tagging. |
| **P3** | 3:45 – 4:30 | Fix remaining UI polish defects (`reports` dark Recharts colors, missing `EmptyState`s, `/intelligence/status` honesty) + ML venv editable install check. |
| **P4** | 4:30 – 5:00 | Optional: clean deduplicated DravidianCodeMix re-eval (removes 34-row leakage), full judge rehearsal script & smoke tests. |

---

## Detailed Task Breakdown

### P0 — Essential Working Demonstration (75 min)

| # | Task | Exact Files | Outcome | Est. | Verification | Failure Risk |
|---|---|---|---|---|---|---|
| **P0.1** | Restart backend `uvicorn` & reprocess `REC-20261229-E2281` (`kn`), `REC-20261229-C3DCD` (`hi`) | Runtime (no edit) | Confirms `task="translate"` runs live in app and flags escape/ganja alerts | 10 min | Open `/recordings`, click `Re-run ASR` on `E2281` & `C3DCD`; verify alerts appear in `/alerts` | Low |
| **P0.2** | **Fix source-language overwrite bug** when Whisper runs `kn->en` or `hi->en` translation | `backend/app/services/pipeline.py`, `backend/app/api/router.py` | Pass `forced_source_language` from `seg.detected_language` when engine used `translate`, so Kannada/Hindi segments stay labelled `Kannada (ಕನ್ನಡ)` / `Hindi (हिन्दी)` + mark `"Translated to English"` clearly in segment/engine note | 25 min | Reprocess `E2281`; verify `transcript_segments.language_code == "kn"` and `/reports` shows `kn`/`hi` breakdown instead of all `en` | Low |
| **P0.3** | **Fix Transcript Explorer → Audio Timestamp Jump** | `frontend/src/app/transcripts/page.tsx:107`, `frontend/src/app/recordings/page.tsx:86` | Link becomes `/recordings?id=${id}&t=${start_time_sec}`; `recordings/page.tsx` auto-seeks player on load | 15 min | Click `Open Audio` in `/transcripts`; verify player seeks to exact timestamp | Low |
| **P0.4** | **Run Live Monitoring smoke test** in Brave (`en`, `kn`, `hi` consented test phrases) | Manual E2E test | Verify audio capture, duration, chunk transcription, alert broadcast, save to `/recordings` | 25 min | 3 live tests saved with segments + alerts visible in `/alerts` and `/incidents` | Medium (CPU latency ~5–12s per chunk) |

### P1 — Core Multilingual Contextual Intelligence (75 min)

| # | Task | Exact Files | Outcome | Est. | Verification | Failure Risk |
|---|---|---|---|---|---|---|
| **P1.1** | Add missing **`EXTORTION_BLACKMAIL`** and **`BRIBERY`** categories + KN/HI/EN/code-mixed rules (`INTIMIDATION`, `PROHIBITED_ACTIVITY`, `THREAT`, `VIOLENCE`, `ESCAPE`, `EMERGENCY_DISTRESS`) | `backend/app/db_seed.py`, sync script into active SQLite (no wipe) | Covers all 10 requested threat/context domains with bilingual & romanised cues while keeping `HYPOTHETICAL` and `REPORTED_SPEECH` suppression intact | 30 min | Test 12 scripted sentences (direct, reported, hypothetical, routine, bribery, extortion) via `/api/v1/intelligence/evaluate-text` | Low |
| **P1.2** | Enable **segment-level context window** (pass previous + next segment text into `classify_segment`) | `backend/app/api/router.py`, `backend/app/services/pipeline.py` | Better multi-sentence context (e.g., `"I heard him say"` in seg 0 suppresses threat in seg 1) | 20 min | Add pytest case verifying reported-speech across adjacent segments | Low |
| **P1.3** | Surface **word-level timestamps** (optional `word_timestamps=True` on `faster-whisper`) or verify latency trade-off first | `backend/app/services/asr_adapter.py` | Precise jump-to-word evidence highlighting if CPU overhead is <25% | 25 min | Benchmark on `E2281` before keeping enabled | Medium (may slow CPU decode slightly) |

### P2 — Anonymous Speaker-Turn Separation (75 min)

| # | Task | Exact Files | Outcome | Est. | Verification | Failure Risk |
|---|---|---|---|---|---|---|
| **P2.1** | **Lightweight offline acoustic turn-change heuristic** using already-installed `numpy`/`scipy` (no `pyannote` download!) — computes MFCC/spectral-centroid + RMS pause energy between Whisper segments to assign anonymous `Speaker 1` / `Speaker 2` labels | New `backend/app/services/diarization_adapter.py`, wired in `asr_adapter.py` | **Clearly labelled** as *"Acoustic heuristic (anonymous Speaker 1/2 — unverified, preliminary)"*. Never claims real-world identity or pyannote accuracy. | 45 min | Test on a 2-speaker consented WAV; verify `Speaker 1` & `Speaker 2` alternate on turn changes and `pytest` passes | High (simple spectral clustering confuses similar voices/noise — keep optional & honest!) |
| **P2.2** | **Add Speaker Timeline strip** on `/recordings` showing color-coded `Speaker 1` / `Speaker 2` segments synced to audio playback | `frontend/src/app/recordings/page.tsx` | Judges visually inspect who spoke when (anonymous labels) alongside flagged timestamps | 30 min | Load 2-speaker recording; click speaker bar to seek playback | Low |

*(Fallback if P2.1 is noisy: keep clean `diarization_adapter.py` interface + allow officers to edit anonymous `Speaker 1`/`Speaker 2` label per segment in `/recordings`, which is honest and 100% reliable.)*

### P3 — UI Polish, Reporting & Environment Hygiene (45 min)

| # | Task | Exact Files | Outcome | Est. | Verification | Failure Risk |
|---|---|---|---|---|---|---|
| **P3.1** | Fix leftover dark Recharts colors in Reports (`#262B36`, `#0F1115` → olive/sand palette) | `frontend/src/app/reports/page.tsx:116-142` | Clean readable white/olive/yellow charts matching rest of app | 10 min | Open `/reports` visually | Low |
| **P3.2** | Add polished `EmptyState`s to `/evidence` and `/incidents` | `frontend/src/app/evidence/page.tsx`, `frontend/src/app/incidents/page.tsx` | Professional empty states when DB has 0 rows | 10 min | `npx tsc --noEmit` | Low |
| **P3.3** | Update `/api/v1/intelligence/status` & `/intelligence` page to show **actual** active ASR mode (`small`, `en transcribe / kn,hi->en translate`), `dcm-kn-en-charword-v2` load status, and `diarization` status honestly | `backend/app/api/router.py:227`, `frontend/src/app/intelligence/page.tsx` | Judges see truthful AI transparency card (no stale model description) | 15 min | Open `/intelligence`; confirm live model badges match disk state | Low |
| **P3.4** | Document/fix `ml/.venv-ml` editable package (`pip install --no-deps -e ml`) or pytest config (`pythonpath = ["src"]` in `ml/pyproject.toml`) | `ml/pyproject.toml` | Running `pytest` inside `ml/` works without manually setting `PYTHONPATH` | 10 min | `& ml\.venv-ml\Scripts\python.exe -m pytest ml\tests -q` passes 5/5 directly | Low |

### P4 — Optional Final Polish & Rehearsal (30 min)

| # | Task | Exact Files | Outcome | Est. | Verification | Failure Risk |
|---|---|---|---|---|---|---|
| **P4.1** | Deduplicate DravidianCodeMix **before** splitting in a clean v4 report (removes the 34 exact train∩test overlaps) | `ml/scripts/train_dravidian_v4_clean.py` (new, leaves v1–v3 untouched) | Leak-free benchmark numbers for presentation slide | 15 min | Report JSON shows `train∩test == 0` | Low |
| **P4.2** | End-to-end hackathon demo run-through + clean `git status` check + prepare 3 consented test audio clips (`en`, `kn`, `hi`) | Manual rehearsal | Confident live demo with backup recorded clips | 15 min | All 3 clips upload → transcribe/translate → flag → alert → incident → officer review → CSV export | Low |

---

## Explicitly Out of Scope for the Next 5 Hours
- Downloading PyTorch `cu124` (~2.5 GB) over slow connection.
- Fine-tuning `MuRIL`/`IndicBERT` without a real human-annotated prison dataset.
- Downloading gated `pyannote.audio` weights.
- Building full ML Workspace frontend pages (Datasets / Annotation Studio / Training Jobs).
- Running Alembic migration rewrite (defer until post-hackathon PostgreSQL deployment).

