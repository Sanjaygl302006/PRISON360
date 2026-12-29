# PRISON360 — Multilingual Contextual Dataset Readiness Report

**Date:** 2026-12-29  
**Backend / Checkpoints Status:** **UNMODIFIED** (no model trained, deployed, or overwritten)  
**Overall Training Readiness Verdict:** **`NOT_READY_INSUFFICIENT_REAL_DATA`**

---

## 1. Existing Dataset, Checkpoint & Code Inventory

| Asset | Path | Current State | Reusable? |
|---|---|---|---|
| **DravidianCodeMix 2020 (KN–EN Offensive)** | `ml/data/manifests/dravidian_codemix_kn_en_offensive.json`, `ml/data/splits/dravidian_codemix_kn_en_clean_v2.json` | `7,772` raw → **`7,151` clean leak-free rows** (`CC-BY-4.0`, `doi:10.5281/zenodo.4750858`), `0` cross-split overlaps, `400` conflicting-label rows dropped | **Proxy only** (YouTube offensive language — **0** prison-threat labels, **0** Hindi rows) |
| **Taxonomy v1** | `ml/data/taxonomy/prison360_contextual_taxonomy_v1.json` | 10 contextual classes | Superseded by **`v2`** (`prison360_contextual_taxonomy_v2.json`) |
| **Legacy Annotation Schema** | `ml/src/prison360_ml/datasets/schemas.py` | Preserved for backward compatibility (5 legacy tests pass) | Reused alongside new **`contextual_schema.py`** (18 fields) |
| **Checkpoints (`registry.json`)** | `ml/checkpoints/{dravidian_kn_en_tfidf_v1, dravidian_kn_en_charword_v2, dravidian_kn_en_ensemble_v3, muril_lora_dcm_clean_v2, muril_full_dcm_clean_v3}` | All preserved untouched with `label_map.json` / `portable_meta.json` | **No** prison-domain classifier trained yet |
| **Missing (before this turn)** | — | Structured 18-field schema, PII/consent rejection, double-annotation IAA (Cohen's Kappa), disagreement/adjudication workflow, CSV/JSONL import-export CLI, per-class/per-language readiness gate | **Now built & tested** |

---

## 2. New Dataset Foundation Built (`ml/`)

- **Schema:** [contextual_schema.py](file:///d:/PRISON360/ml/src/prison360_ml/datasets/contextual_schema.py) — strict Pydantic v2 model covering all 18 required fields (`sample_id`, `conversation_id`, `segment_id`, `language`, `original_text`, `translated_text`, `context_before`, `context_after`, `primary_label`, `secondary_labels`, `context_type`, `annotator_id`, `annotation_status`, `confidence`, `evidence_span`, `source_type`, `consent_status`, `dataset_version`), plus optional `license`, `provenance_ref`, `adjudicator_id`, `adjudication_note`. Enforces:
  - Anonymous IDs (blocks emails, 10-digit Indian phones, 12-digit Aadhaar-like IDs).
  - Rejects `consent_status` in `{PENDING, DENIED, UNKNOWN}`.
  - Requires `license` + `provenance_ref` on `PUBLIC_DATASET`.
  - Validates `evidence_span` exists in `original_text` or `translated_text`.
  - Prohibits self-adjudication (`adjudicator_id != annotator_id`).
- **Taxonomy (v2):** [prison360_contextual_taxonomy_v2.json](file:///d:/PRISON360/ml/data/taxonomy/prison360_contextual_taxonomy_v2.json) — 10 content-describing labels (never infers intent, guilt, identity, or dangerousness).
- **Quality & IAA engine:** [annotation_quality.py](file:///d:/PRISON360/ml/src/prison360_ml/datasets/annotation_quality.py) — independent two-pass pairing, disagreement detection, **Cohen's Kappa**, human adjudication, normalized exact + token-Jaccard near-duplicate detection, conversation-grouped leakage-free splitting, and readiness checker (strictly **excludes** `SYNTHETIC_DEVELOPMENT_ONLY`).
- **CLI scripts (`ml/scripts/`):**
  - `import_contextual_dataset.py` (CSV/JSONL import + validation + rejection log + versioning)
  - `export_annotation_pack.py` (blind Pass 2 label-stripped export)
  - `audit_annotation_quality.py` (distributions, duplicates, IAA, readiness JSON)
  - `build_contextual_splits.py` (reproducible conversation-grouped splits; refuses synthetic unless `--allow-synthetic-dev`)
- **Clearly marked synthetic fixtures (`SYNTHETIC_DEVELOPMENT_ONLY`, `NOT_APPLICABLE_SYNTHETIC`):**
  - [synthetic_contextual_examples_dev_only.jsonl](file:///d:/PRISON360/ml/data/templates/synthetic_contextual_examples_dev_only.jsonl) — `30` rows (`10` labels × `en`, `kn`, `kn-en`)
  - [synthetic_pass2_examples_dev_only.jsonl](file:///d:/PRISON360/ml/data/templates/synthetic_pass2_examples_dev_only.jsonl) — `10` rows (`anon_syn_02`, `2` deliberate disagreements)
- **Guide:** [CONTEXTUAL_DATASET_GUIDE.md](file:///d:/PRISON360/docs/CONTEXTUAL_DATASET_GUIDE.md)
- **Automated Tests:** [test_contextual_dataset.py](file:///d:/PRISON360/ml/tests/test_contextual_dataset.py) — **10/10 ML tests passed in `4.38s`** (`5` new + `5` legacy).

---

## 3. Pipeline Verification Output (on Marked Synthetic Dev Fixtures ONLY)

Saved JSON: `ml/reports/synthetic_dev_quality_audit.json`
- **Source separation verified:** `total_input_records: 30` → **`real_labelled_records: 0`** (`synthetic_dev_records_excluded: 30`)
- **Duplicates:** `0` exact duplicate groups, `0` near-duplicate pairs
- **Independent double-annotation test (`10` paired rows):**
  - Primary label agreement: **`80.0%`** (**Cohen's Kappa `κ = 0.7778`**)
  - Context-type agreement: **`100.0%`** (`κ = 1.0`)
  - Disagreements detected: **`2`** (`SYN-CONV-07/S01`: `ESCAPE_DISCUSSION` vs `COORDINATED_ACTIVITY`; `SYN-CONV-29/S01`: `UNCERTAIN_INSUFFICIENT_CONTEXT` vs `POTENTIAL_THREAT`)

> **Disclaimer:** These synthetic fixtures validate software tooling ONLY. They are **NOT** real-world prison conversations, **NOT** training data, and **NOT** model accuracy results.

---

## 4. Per-Category & Per-Language Training Readiness

### By Category (Minimum: `50` real/class prototype · `200` real/class reliable)
| Category Code | Real Labelled Count | Prototype Target | Reliable Target | Status |
|---|---:|---:|---:|---|
| `ROUTINE_CONVERSATION` | `0` | `50` | `200` | `INSUFFICIENT_DATA` |
| `POTENTIAL_THREAT` | `0` | `50` | `200` | `INSUFFICIENT_DATA` |
| `ESCAPE_DISCUSSION` | `0` | `50` | `200` | `INSUFFICIENT_DATA` |
| `EXTORTION_BLACKMAIL` | `0` | `50` | `200` | `INSUFFICIENT_DATA` |
| `BRIBERY_CORRUPTION` | `0` | `50` | `200` | `INSUFFICIENT_DATA` |
| `COORDINATED_ACTIVITY` | `0` | `50` | `200` | `INSUFFICIENT_DATA` |
| `CONTRABAND_DISCUSSION` | `0` | `50` | `200` | `INSUFFICIENT_DATA` |
| `HYPOTHETICAL_DISCUSSION` | `0` | `50` | `200` | `INSUFFICIENT_DATA` |
| `FICTION_NEWS_MEDIA_QUOTATION` | `0` | `50` | `200` | `INSUFFICIENT_DATA` |
| `UNCERTAIN_INSUFFICIENT_CONTEXT` | `0` | `50` | `200` | `INSUFFICIENT_DATA` |

### By Target Language (Minimum: `150` real/language prototype)
| Language | Real Labelled Count | Prototype Target | Status |
|---|---:|---:|---|
| **`kn` (Kannada)** | `0` | `150` | `INSUFFICIENT_DATA` |
| **`en` (English)** | `0` | `150` | `INSUFFICIENT_DATA` |
| **`kn-en` (Kannada–English)** | `0` | `150` | `INSUFFICIENT_DATA` |

*(No language support is claimed based solely on pretrained model documentation — real labelled verification is still required for `kn`, `en`, and `kn-en`.)*

---

## 5. Recommended Next Action (Do NOT Train Yet)
1. Collect at least **`500+` authorised/consented, anonymised conversation segments** (`>= 50` per class, `>= 150` per language across `kn`, `en`, `kn-en`), prioritising hard negatives (jokes, movie quotes, news reports, ambiguous idioms like `'ನೋಡಿಕೊಳ್ಳುತ್ತೇನೆ'`).
2. Import via `import_contextual_dataset.py` (enforces consent/provenance/PII checks).
3. Export a blind pack via `export_annotation_pack.py --blind` for a second independent annotator, then run `audit_annotation_quality.py` targeting **`κ >= 0.70`** after adjudicating disagreements.
4. Generate leak-free conversation-grouped splits via `build_contextual_splits.py`.
5. Only when `overall_status == "TRAINING_READY"`, train **`google/muril-base-cased`** and compare against the TF-IDF baseline on the untouched test split.

