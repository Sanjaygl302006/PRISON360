# PRISON360 — GPU-Powered Multilingual Model Report

**Date:** 2026-12-29  
**ML Environment:** `D:\PRISON360\ml\.venv-ml` (`Python 3.10.6`, `torch 2.6.0+cu124`, `transformers 4.57.6`, `peft 0.21.3`)  
**GPU:** `NVIDIA GeForce RTX 3050 6GB Laptop GPU` (`6143.5 MB` VRAM, CC `8.6`)  
**Production Backend Status:** **UNCHANGED** (all new models registered as `EVALUATED`, NOT auto-deployed; existing rule engine + `dcm-kn-en-charword-v2` fallback preserved).

---

## 1. What Was Inspected (Phase 1)

Full audit documented in [GPU_MODEL_DEVELOPMENT_AUDIT.md](file:///d:/PRISON360/ml/reports/GPU_MODEL_DEVELOPMENT_AUDIT.md):
- `ml/scripts/train_muril_lora.py`, `train_dravidian_codemix.py`, `train_dravidian_v2.py`, `train_dravidian_v3.py`
- `backend/app/services/ml_offensive_adapter.py`
- `ml/src/prison360_ml/datasets/*`, `checkpoints/registry.py`, `evaluation/metrics.py`
- `ml/data/manifests/dravidian_codemix_kn_en_offensive.json`, `ml/reports/*.json`, `ml/checkpoints/registry.json`
- Hugging Face cache (`Systran/faster-whisper-{tiny,base,small}` cached; zero text transformers cached prior to this run)

---

## 2. Model Selected & Why (Phase 2)

Selected **`google/muril-base-cased`** (`Apache-2.0`, `~237M` params, `909.3 MB` download):
- Pretrained on **17 Indian languages + English** (`kn`, `hi`, `en`) **plus transliterated/romanised Latin text** — uniquely suited for Indian code-mixing.
- Fits comfortably in **RTX 3050 6 GB VRAM** (`1.44 GB` peak VRAM with LoRA `r=16`, `4.57 GB` peak VRAM with full FP16 fine-tuning + gradient checkpointing).
- Out-of-scope alternative `xlm-roberta-base` (~1.12 GB, weaker Indic transliteration) and `ai4bharat/indic-bert` (~33M ALBERT, weaker Latin code-mix) were **not** downloaded.

---

## 3. Dataset Quality, Leakage Fixes & Domain Limitations (Phase 3)

Script: [prepare_clean_split.py](file:///d:/PRISON360/ml/scripts/prepare_clean_split.py) → `ml/data/splits/dravidian_codemix_kn_en_clean_v2.json` (original `v1` split left untouched).

| Cleaning Metric | Value |
|---|---:|
| Raw DravidianCodeMix KN–EN rows (`CC-BY-4.0`) | `7,772` |
| Exact/normalized duplicates removed | `221` |
| **Conflicting-label identical-text rows dropped** | **`400`** |
| Near-duplicate edges (`token Jaccard >= 0.80`) clustered together | `65` |
| Final clean leak-free dataset | **`7,151`** (`train: 5,356` · `val: 898` · `test: 897`) |
| Cross-split exact normalized overlaps (`tr∩va`, `tr∩te`, `va∩te`) | **`0`, `0`, `0`** *(down from `39`, `37`, `16`)* |
| Hindi / Devanagari rows | **`0`** |
| Prison-threat ground-truth labels | **`0`** *(YouTube offensive-language proxy ONLY)* |

**Taxonomy prepared for future real prison-domain collection:** [prison360_contextual_taxonomy_v1.json](file:///d:/PRISON360/ml/data/taxonomy/prison360_contextual_taxonomy_v1.json) (10 contextual classes, explicitly separating public datasets, authorised annotations, synthetic tests, and real-world evaluation).

---

## 4. Actual GPU Training Results (Phase 4)

1. **Smoke test (`--smoke-test`, 128 train / 64 val / 64 test, 1 epoch, LoRA `r=8`):**
   - `STATUS: PASSED` · `4.23s` · `train_loss=1.7907` · `peak_allocated_vram_mb = 1,275.9 MB` (`1,302.0 MB` reserved)
   - Checkpoint: `ml/checkpoints/muril_lora_smoke/`
2. **LoRA `r=16` (`exp-muril-lora-dcm-clean-v2`, 6 epochs, `0.25%` trainable params = `594,438 / 238,155,276`):**
   - `train_seconds = 291.04s` · `final_train_loss = 1.3971` · `peak_allocated_vram_mb = 1,437.2 MB` · `inference = 1.825 ms/sample`
   - **Finding:** Severe majority-class collapse (`tp=0, fn=183, FNR=1.00`).
3. **Full FP16 fine-tuning (`exp-muril-full-dcm-clean-v3`, 5 epochs, all `238M` params, `gradient_checkpointing`, `lr=3e-5`):**
   - `train_seconds = 576.49s` · `final_train_loss = 1.3431` · `peak_allocated_vram_mb = 4,568.9 MB` · `inference = 1.618 ms/sample`
   - Saved standalone artifacts: `ml/checkpoints/muril_full_dcm_clean_v3/` (weights, tokenizer, `label_map.json`, `training_config.json`, `model_card.md`).

---

## 5. Head-to-Head Evaluation on Untouched Clean Test Set (`n=897`, Phase 5)

| Model | Device | Train Time | Inf. (ms/row) | 6-Class Acc | Macro-F1 | Weighted-F1 | Binary KN Acc | Binary KN F1 | FPR | FNR | TP / FN |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| **`tfidf_word12_charwb35_linsvc`** | CPU | **`0.98s`** | **`0.145`** | **`0.6990`** | **`0.4301`** | **`0.6883`** | **`0.8250`** | **`0.7526`** | **`0.0739`** | `0.4590` | `99 / 84` |
| `muril_lora_r16` (`v2`) | RTX 3050 | `291.04s` | `1.825` | `0.6934` | `0.2577` | `0.6147` | `0.7374` | `0.4244` | `0.0000` | `1.0000` | `0 / 183` |
| `muril_full_fp16` (`v3`) | RTX 3050 | `576.49s` | `1.618` | `0.6812` | `0.3336` | `0.6539` | `0.7934` | `0.7313` | `0.1362` | **`0.4044`** | **`109 / 74`** |

### Per-Class F1 Breakdown (`clean_v2` test set)
| Class | `tfidf` | `muril_full_v3` |
|---|---:|---:|
| `Not_offensive` | `0.7957` | `0.7657` |
| `not-Kannada` | `0.7026` | **`0.7879`** |
| `Offensive_Targeted_Insult_Individual` | `0.5963` | `0.4479` |
| `Offensive_Targeted_Insult_Group` | `0.2947` | `0.0000` |
| `Offensive_Targeted_Insult_Other` | `0.0690` | `0.0000` |
| `Offensive_Untargetede` | `0.1224` | `0.0000` |

### Uncertainty / Abstention (Validation-Selected Threshold)
- **`muril_full_v3` (`t=0.35`, selected on `val`):** Abstained on `124 / 897` uncertain rows (`86.18%` coverage) → `kept_accuracy` rose **`0.6812 → 0.7451` (+6.39%)**, `kept_macro_f1` rose **`0.3336 → 0.3649`**.
- **`muril_lora_v2` (`t=0.50`):** `71.13%` coverage (`259` abstained), `kept_accuracy = 0.7853` *(misleading due to majority-class collapse).*

---

## 6. Script / Code-Mixing Performance (`n=897`)

| Script Group | Support | `tfidf` Acc / Macro-F1 / W-F1 | `muril_full_v3` Acc / Macro-F1 / W-F1 |
|---|---:|---|---|
| `kn_script+latin_mixed` | `124` | `0.7177` / `0.3170` / `0.7272` | **`0.7742`** / `0.2702` / `0.7263` |
| `kn_script_only` | `145` | `0.8276` / `0.2328` / `0.7770` | `0.8207` / `0.2041` / **`0.7774`** |
| `latin_only` | `626` | **`0.6645`** / **`0.4289`** / **`0.6553`** | `0.6310` / `0.3036` / `0.6047` |
| `other` (emoji/punct) | `2` | Insufficient samples | Insufficient samples |

**Key scientific takeaway:** `muril_full_v3` **beats TF-IDF by `+5.65%` accuracy on mixed Kannada-script + Latin comments**, **`+8.53%` F1 on `not-Kannada`**, and achieves the **lowest false-negative rate (`40.44%` vs `45.90%`)**, while **TF-IDF wins overall 6-class macro-F1 (`0.4301` vs `0.3336`)** because 3 rare minority classes (`153–418` rows) stayed under-represented for a 238M-parameter transformer.

---

## 7. Known Weaknesses & Honest Integration Verdict

**Ready for production replacement? NO.**
1. **Domain gap:** Zero prison-threat, escape, bribery, extortion, contraband, or Hindi training rows exist yet.
2. **85%+ accuracy NOT achieved** on the untouched leak-free test set (best 6-class acc is `69.90%`; best binary KN acc is `82.50%`).
3. **Minority-class collapse:** `muril_full_v3` achieved `0.0` F1 on `Group`, `Other`, and `Untargetede` — requires focal loss / oversampling / more annotated data per class.
4. **Correct registry state:** Both `muril-lora-dcm-clean-v2` and `muril-full-dcm-clean-v3` are registered as **`EVALUATED`**, **NOT** deployed. The existing rule-based engine + `dcm-kn-en-charword-v2` portable adapter remain active.

### Next Actionable Steps
1. Annotate **500+ segments per class** across `en`, `kn`, `hi`, `kn-en`, `hi-en` using [prison_contextual_annotation_template.csv](file:///d:/PRISON360/ml/data/templates/prison_contextual_annotation_template.csv) and [prison360_contextual_taxonomy_v1.json](file:///d:/PRISON360/ml/data/taxonomy/prison360_contextual_taxonomy_v1.json) (include hard negatives: jokes, movie quotes, news reports, reported speech).
2. Fine-tune **`google/muril-base-cased`** on the RTX 3050 using `train_muril_full_v3.py` with that real prison-domain dataset + focal loss / balanced batch sampling.
3. Plug the approved model in via [muril_lora_adapter.py](file:///d:/PRISON360/ml/src/prison360_ml/inference/muril_lora_adapter.py) (with `UNCERTAIN_NEEDS_REVIEW` abstention) only after human approval in `ml/checkpoints/registry.json`.

