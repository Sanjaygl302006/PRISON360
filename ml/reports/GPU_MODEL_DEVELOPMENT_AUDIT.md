# PRISON360 — Phase 1 Full ML Audit (GPU Model Development)

**Audit Date:** 2026-12-29  
**ML Environment:** `D:\PRISON360\ml\.venv-ml` (`Python 3.10.6`, `torch 2.6.0+cu124`, `transformers 4.57.6`, `peft 0.21.3`, `accelerate 1.15.0`)  
**GPU:** `NVIDIA GeForce RTX 3050 6GB Laptop GPU` (`6143.5 MB` VRAM, CC `8.6`, verified `GPU_VERIFIED`)  

---

## 1. Existing Datasets & Row Counts

| Dataset | Location | Rows | Domain | Licence | Prison-Threat Ground Truth? |
|---|---|---:|---|---|---|
| **DravidianCodeMix 2020 (KN–EN Offensive)** | `ml/data/manifests/dravidian_codemix_kn_en_offensive.json` | **`7,772`** | YouTube comments (offensive language) | `CC-BY-4.0` (`doi:10.5281/zenodo.4750858`) | **NO** — social-media offensive language only |
| DravidianCodeMix 2020 (KN Sentiment, TA, ML raw CSVs) | `ml/data/raw/dravidiancodemix/extracted/DravidianCodeMix/` | Unparsed | YouTube comments (`kn`/`ta`/`ml`) | `CC-BY-4.0` | **NO** |
| Prison Contextual Annotation Template | `ml/data/templates/prison_contextual_annotation_template.csv` | **`0`** (header only) | Target: prison contextual taxonomy | Internal | **EMPTY** |
| Operational Test Audio Clips | `backend/data/evidence_vault/recordings/` | `7` `.webm` clips | Local user tests | Internal | **NO** (must not auto-feed training) |

---

## 2. Dataset Language / Script Distribution (`DravidianCodeMix KN–EN`)

Measured directly on `ml/data/manifests/dravidian_codemix_kn_en_offensive.json` (`7,772` rows):
- **`latin_only`**: **`5,651`** (`72.7%` — mixes English, romanised Kannada, and `not-Kannada`)
- **`kn_script_only`**: **`1,179`** (`15.2%`)
- **`kn_script+latin_mixed`**: **`925`** (`11.9%`)
- **`other/emoji_only`**: **`17`** (`0.2%`)
- **Hindi / Devanagari rows**: **`0`** (`0.0%`)

---

## 3. Class Distribution & Imbalance (`28.74:1`)

| Class Label | Count | Share |
|---|---:|---:|
| `Not_offensive` | `4,397` | `56.6%` |
| `not-Kannada` | `1,898` | `24.4%` |
| `Offensive_Targeted_Insult_Individual` | `628` | `8.1%` |
| `Offensive_Targeted_Insult_Group` | `418` | `5.4%` |
| `Offensive_Untargetede` *(sic)* | `278` | `3.6%` |
| `Offensive_Targeted_Insult_Other` | `153` | `2.0%` |

*Imbalance ratio:* **`28.74:1`** (`Not_offensive` vs `Offensive_Targeted_Insult_Other`).

---

## 4. Duplicate & Near-Duplicate Leakage Audit

Measured after text normalization (`lowercase`, punctuation stripped, whitespace collapsed):
- **Total raw rows:** `7,772` → **Unique normalized texts:** **`7,199`** (**`573` exact/normalized duplicates**)
- **Cross-split normalized exact overlaps (LEAKAGE in existing split!):**
  - `train ∩ val`: **`39`**
  - `train ∩ test`: **`37`**
  - `val ∩ test`: **`16`**
- **Within-split duplicates:** `train`: `449` · `val`: `25` · `test`: `22`
- **Near-duplicate leakage (token Jaccard `[0.8, 1.0)`):** **`8` of `778`** test rows have a near-duplicate in `train`.
- **Empty/very short (`< 3` chars):** `0`.

**Action required before Phase 4 training:** Build a brand-new **clean, deduplicated, near-dup-safe, stratified split** (`ml/data/splits/dravidian_codemix_kn_en_clean_v2.json`) with **`0` cross-split exact or near-duplicate overlaps**, while keeping the original `v1` split untouched for auditability.

---

## 5. Existing Model Checkpoints & Registry (`ml/checkpoints/registry.json`)

| Model ID | Architecture | Dataset / Split | Test 6-Class Acc / Macro-F1 | Status | Key Note |
|---|---|---|---|---|---|
| `dcm-kn-en-tfidf-v1` | Word TF-IDF (1–2) + LogReg | Raw author split (leaky) | `62.08%` / `0.4447` | `EVALUATED` | Pickle only |
| `dcm-kn-en-charword-v2` | Word(1–2)+Char(3–5) TF-IDF + LinearSVC | Train deduped, val/test leaky | `71.85%` / `0.4875` (`82.97%` bin) | **`DEPLOYED`** | Exported pure NumPy/JSON (`ml_offensive_adapter.py`) |
| `dcm-kn-en-ensemble-v3` | Soft-voting TF-IDF ensemble | Train deduped, val/test leaky | `74.42%` / `0.5018` (`83.14%` bin) | `EVALUATED` | Pickle only (not exported) |

*Note on `backend/app/services/ml_offensive_adapter.py`:* Clean pure-NumPy/JSON mirror of `v2` (zero pickle deserialization, zero sklearn skew). Scoped strictly to `language_code in ("kn-en", "kn")`.

---

## 6. Cached Pretrained Models (`C:\Users\Admin\.cache\huggingface\hub`)

| Repo | Disk Size | Purpose |
|---|---:|---|
| `Systran/faster-whisper-tiny` | `156.4 MB` | ASR (superseded) |
| `Systran/faster-whisper-base` | `295.8 MB` | ASR (superseded) |
| `Systran/faster-whisper-small` | `972.4 MB` | **Active backend ASR (`en` transcribe / `kn,hi->en` translate)** |
| `valhalla/t5-small-qg-hl` | `0.0 MB` | Empty incomplete folder (unrelated) |

*Zero pretrained text-classification transformers (`MuRIL`, `IndicBERT`, `XLM-R`) are currently cached.*

---

## 7. Pretrained Multilingual Model Comparison & Selection

| Model | Params / Approx Weight Size | Licence | Target Languages & Code-Mix | RTX 3050 6 GB LoRA (`fp16`) | Verdict |
|---|---|---|---|---|---|
| **`google/muril-base-cased`** | ~237M (`~950 MB`) | **Apache-2.0** | **17 Indian languages + EN** (`kn`, `hi`, `en`) **+ transliterated/romanised training data** | Fits comfortably (`bs=8`, `seq=128`, ~`1.8–2.4 GB` VRAM) | **SELECTED (Primary)** |
| `xlm-roberta-base` | ~278M (`~1.12 GB`) | MIT | 100 languages (`kn`, `hi`, `en`), weaker on romanised Indic transliteration | Fits (`bs=4–8`, ~`2.4–3.0 GB` VRAM) | Runner-up |
| `ai4bharat/indic-bert` | ~33M (`~135 MB`) | MIT | 12 Indic languages, ALBERT sharing; weaker on Latin code-mix | Very small (~`1.0 GB` VRAM) | Backup if MuRIL blocked |

---

## 8. Problems Found in Existing Training Scripts

- **`ml/scripts/train_muril_lora.py`:**
  1. Uses deprecated `Trainer(..., tokenizer=tokenizer)` (`transformers 4.57.6` expects `processing_class=tokenizer`).
  2. No deduplication, near-duplicate check, or leakage assertion.
  3. No class-weighted loss (`28.74:1` imbalance causes minority-class collapse!).
  4. No VRAM monitoring (`memory_allocated`, `max_memory_allocated`, `memory_reserved`).
  5. No `gradient_checkpointing` toggle or `resume_from_checkpoint` support.
  6. No uncertainty/abstention threshold tuning on validation set.
  7. No per-script / per-language evaluation, false-positive/false-negative rates, or inference latency.
  8. Does not emit standalone `label_map.json`, `training_config.json`, or `model_card.md`.
- **`train_dravidian_codemix.py` / `v2` / `v3`:** Preserve leaky raw splits (`37` exact + `8` near-dup `train∩test` overlaps). Do not compute script-wise accuracy, FPR/FNR, or weighted F1.

---

## 9. Estimated GPU VRAM & Training Time (RTX 3050 6 GB)

- **`google/muril-base-cased` + LoRA (`r=8`, `alpha=16`, `fp16`, `seq_len=128`, `batch_size=8`, `grad_accum=2`):**
  - Base model weights in FP32/FP16: ~`0.95 GB`
  - Activations + AdamW LoRA optimizer states: ~`0.8 – 1.5 GB`
  - Estimated peak VRAM: **`1.8 – 2.6 GB`** (well inside `6143.5 MB`!)
  - Estimated training time on ~`5,700` clean rows (4 epochs): **`~2–5 minutes`** on RTX 3050 GPU.

---

## 10. Critical Domain Disclaimer & Honest Scope

**Because `DravidianCodeMix 2020` is a YouTube offensive-language dataset (0 prison-threat labels, 0 Hindi rows), fine-tuning `google/muril-base-cased` + LoRA on its clean leak-free split produces a genuine, scientifically valid GPU-trained `kn-en` multilingual baseline model — NOT a prison threat classifier.**

In parallel, we MUST separate:
1. **Public dataset (`DravidianCodeMix`, `CC-BY-4.0`)** → real GPU LoRA vs TF-IDF baseline benchmark (honestly labelled `OFFENSIVE_LANGUAGE_PROXY`).
2. **PRISON360 contextual taxonomy & annotation schema** (`ml/data/templates/prison_contextual_annotation_template.csv`) → ready for authorised prison-domain data collection (10 contextual classes).
3. **Synthetic development samples** → strictly separated for unit tests only, never mixed into evaluation metrics.

