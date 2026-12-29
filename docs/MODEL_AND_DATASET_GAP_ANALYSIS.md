# PRISON360 — Model & Dataset Gap Analysis

**Audit Date:** 2026-12-29  
**Purpose:** Separate verified ML assets from genuine gaps so the team makes honest engineering decisions under a 5-hour deadline.

---

## 1. Current Dataset Inventory (Verified On Disk)

| Dataset | Location | Size / Count | Language | Task | License & Provenance | Usable for Prison Threat Detection? |
|---|---|---|---|---|---|---|
| **DravidianCodeMix 2020 (KN–EN Offensive)** | `ml/data/raw/dravidiancodemix/`, manifest `ml/data/manifests/dravidian_codemix_kn_en_offensive.json` | `7,772` rows (`train=6217`, `val=777`, `test=778`) | `kn-en` YouTube comments | 6-class offensive language | `CC-BY-4.0`, `doi:10.5281/zenodo.4750858` | **NO (narrow proxy only).** Good for YouTube insult/abuse cues; **zero** escape/bribery/extortion/contraband/violence/coercion labels. |
| **DravidianCodeMix 2020 (KN Sentiment, TA, ML)** | `ml/data/raw/dravidiancodemix/extracted/DravidianCodeMix/` | Unparsed raw CSVs/TSVs | `kn-en`, `ta-en`, `ml-en` | Sentiment / Offensive | `CC-BY-4.0`, same Zenodo record | **NO.** No Hindi, no prison domain, no audio. |
| **Prison Contextual Annotation Template** | `ml/data/templates/prison_contextual_annotation_template.csv` | **0 data rows** (header only) | Target: `kn`/`hi`/`en`/mixed | Contextual classification | Internal template | **EMPTY — awaiting real authorised/consented annotations.** |
| **Operational Evidence Recordings** | `backend/data/evidence_vault/recordings/` | `7` `.webm` test clips (`~100–178 KB` each) | `en`, `kn`, `hi` (manual tests) | Operational app testing | Local user test clips | **NOT a training dataset** (must never auto-feed ML training). |
| **ASR Audio Datasets** | `ml/data/raw/` | **0 audio files** | — | ASR / Diarization / LID | None | **MISSING.** |
| **Diarization Datasets** | — | **0 annotated RTTM/JSON** | — | Speaker diarization | None | **MISSING.** |
| **Hindi Text/Speech Datasets** | — | **0 files** | `hi` / `hi-en` | Any task | None | **MISSING.** |

---

## 2. Leakage & Validity Audit of DravidianCodeMix Split

Verified directly on `ml/data/manifests/dravidian_codemix_kn_en_offensive.json`:
- **Total rows:** `7,772` (`train: 6,217`, `val: 777`, `test: 778`)
- **Unique normalized texts per split:** `train: 5,860`, `val: 753`, `test: 765`
- **Cross-split exact text overlap (LEAKAGE):**
  - `train ∩ val`: **`35`** duplicate texts
  - `train ∩ test`: **`34`** duplicate texts (~`4.4%` of the test set)
  - `val ∩ test`: **`13`** duplicate texts
- **Root cause:** `ml/scripts/train_dravidian_codemix.py` preserved the raw author train/dev/test files without cross-split deduplication. `v2` and `v3` deduplicated `train` only, leaving `val`/`test` unchanged for apples-to-apples comparison.
- **Class imbalance ratio:** `28.74:1` (`Not_offensive`: `4,397` vs `Offensive_Targeted_Insult_Other`: `153`).
- **Implication for reporting:** Always report both (a) **domain scope** (YouTube offensive comments, **not** prison threats) and (b) **34 exact train∩test overlaps** until a clean post-deduplication split is run.
- **What `62.08%` / `71.85%` / `74.42%` / `82.97%` actually mean:**
  - `62.08%` (`v1`): 6-class YouTube offensive language accuracy (`0.4447` macro-F1).
  - `71.85%` (`v2`, **deployed**): 6-class YouTube offensive language accuracy (`0.4875` macro-F1); `82.97%` binary offensive vs not-offensive on Kannada rows only (`n=593`, `0.7668` macro-F1).
  - `74.42%` (`v3`, evaluated only): 6-class ensemble (`0.5018` macro-F1); `83.14%` binary (`0.7550` macro-F1).
  - **None** of these numbers measure escape planning, threats of violence, extortion, bribery, contraband, or English/Hindi performance.

---

## 3. Recommended Practical Model Architecture (5-Hour Deadline)

| Component | Recommended Choice (5-Hour Scope) | Reuse vs New | Hardware Needed | Est. Time | Key Limitations | Demo in 5h? |
|---|---|---|---|---|---|---|
| **A. Audio Preprocessing** | Existing PyAV 16 kHz mono resampler + gentle peak norm | **Reuse** `asr_adapter.py:113` & `audio_utils.py` | CPU only | 0 min | No SNR / noise reduction classifier | **YES** |
| **B. Multilingual ASR** | Existing cached `faster-whisper (small, int8)` — `transcribe` for `en`/`auto`, **`translate` (`X->en`) for `kn`/`hi`** | **Reuse** `asr_adapter.py` (restart `uvicorn`) | CPU (972 MB disk, ~1.5 GB RAM) | 10 min | Outputs English translation (not native KN/HI script) for `kn`/`hi`; ~5–12s per 30s chunk on CPU | **YES** |
| **C. Language Identification** | Preserve Whisper source language hint (`kn`/`hi`) **before** `identify_segment_language(text)` runs on translated output | **Patch** `pipeline.py` & `router.py` | CPU only | 25 min | Cannot auto-detect code-switch boundary inside a translated sentence | **YES** |
| **D. Speaker Diarization** | Lightweight `numpy`/`scipy` acoustic turn-change heuristic (anonymous `Speaker 1`/`Speaker 2`) **+ manual officer label edit** | **New** small `diarization_adapter.py` (zero downloads) | CPU only | 45 min | Heuristic only (no `pyannote`); fails on overlapping speech or similar voices — clearly labelled unverified | **YES (basic)** |
| **E. Contextual Classification** | Expanded DB-backed rule+discourse engine (`DIRECT_INDICATOR`, `REPORTED_SPEECH`, `HYPOTHETICAL`, `ROUTINE_CONTEXT`) + deployed `dcm-kn-en-charword-v2` (for `kn`/`kn-en` `ABUSE` only) | **Reuse & extend** `db_seed.py` + `contextual_classifier.py` | CPU only | 30 min | Deterministic rules miss novel slang/paraphrases; no trained prison transformer yet | **YES** |
| **F. Suspicious-Pattern Detection** | Neighbor-context window (prev + curr + next segment) + new `BRIBERY` & `EXTORTION_BLACKMAIL` categories | **Extend** `pipeline.py` & `db_seed.py` | CPU only | 20 min | Single-recording scope; no cross-call link analysis yet | **YES** |
| **G. Evidence & Human Review** | Existing SHA-256 vault, alerts, auto-incidents, officer remarks, CSV export, audit logs + `?t=` timestamp jump fix | **Reuse + small UI fixes** | CPU only | 30 min | SQLite (single-node); no Alembic migrations yet | **YES** |

---

## 4. Long-Term Post-Hackathon Roadmap (Beyond 5 Hours)
1. **Install CUDA PyTorch in `ml/.venv-ml`** over fast stable network so RTX 3050 6 GB accelerates `faster-whisper (medium/large-v3-turbo)` and `MuRIL`/`IndicBERT` LoRA fine-tuning.
2. **Collect & ethically annotate a consented scripted prison-domain dataset** using `ml/data/templates/prison_contextual_annotation_template.csv` (minimum 500–2,000 segments per category across `en`, `kn`, `hi`, `kn-en`, `hi-en`, `kn-hi-en`, including hard negatives: reported threats, movie dialogues, idioms).
3. **Evaluate AI4Bharat IndicWhisper / IndicConformer** (for native Kannada/Hindi script accuracy instead of `X->en` translation) with real WER/CER on held-out audio.
4. **Integrate `pyannote.audio` 3.1** (with authorised HF token) once CUDA PyTorch is available, benchmark DER on annotated multi-speaker calls, and keep speaker labels strictly anonymous.
5. **Migrate SQLite → PostgreSQL + Alembic** and expose an RBAC-protected ML Workspace UI (Datasets, Annotation Studio, Training Jobs, Model Registry).

