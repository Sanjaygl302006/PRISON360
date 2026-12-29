# PRISON360 — Contextual Dataset Engineering & Annotation Guide

## 1. Core Principles
- **Describe content, never people:** Labels categorize conversation content (`ROUTINE_CONVERSATION`, `POTENTIAL_THREAT`, `ESCAPE_DISCUSSION`, etc.) — never intent, guilt, identity, or dangerousness.
- **Anonymous IDs only:** `sample_id`, `conversation_id`, `segment_id`, `annotator_id`, and `adjudicator_id` must never contain emails, phone numbers, Aadhaar-like numbers, or real names.
- **Consent & provenance gates:** Records with `consent_status` in `{PENDING, DENIED, UNKNOWN}` are rejected on import. `PUBLIC_DATASET` rows require both `license` and `provenance_ref`.
- **Strict source separation:** `SYNTHETIC_DEVELOPMENT_ONLY` fixtures are **excluded** from real training-readiness counts and split manifests unless `--allow-synthetic-dev` is explicitly passed.

## 2. Files
- **Taxonomy (v2):** `ml/data/taxonomy/prison360_contextual_taxonomy_v2.json`
- **Schema:** `ml/src/prison360_ml/datasets/contextual_schema.py`
- **Quality & IAA:** `ml/src/prison360_ml/datasets/annotation_quality.py`
- **Marked synthetic fixtures (30 rows + 10-row Pass 2):**
  - `ml/data/templates/synthetic_contextual_examples_dev_only.jsonl`
  - `ml/data/templates/synthetic_pass2_examples_dev_only.jsonl`

## 3. CLI Workflow (`D:\PRISON360\ml\.venv-ml\Scripts\python.exe`)

```powershell
cd D:\PRISON360\ml

# 1. Import & validate CSV or JSONL (rejects invalid/unconsented/PII rows)
.\.venv-ml\Scripts\python.exe scripts\import_contextual_dataset.py `
  --input data\templates\synthetic_contextual_examples_dev_only.jsonl `
  --output data\annotations\validated_pass1.jsonl `
  --version 2.0.0 `
  --rejections reports\import_rejections.json

# 2. Export blind pack for independent second annotator (strips labels)
.\.venv-ml\Scripts\python.exe scripts\export_annotation_pack.py `
  --input data\annotations\validated_pass1.jsonl `
  --output data\exports\pass2_blind.csv `
  --blind

# 3. Audit quality, Cohen's Kappa, disagreements, duplicates & readiness
.\.venv-ml\Scripts\python.exe scripts\audit_annotation_quality.py `
  --pass1 data\annotations\validated_pass1.jsonl `
  --pass2 data\templates\synthetic_pass2_examples_dev_only.jsonl `
  --output-json reports\annotation_quality_audit.json

# 4. Build reproducible conversation-grouped splits (real data only by default)
.\.venv-ml\Scripts\python.exe scripts\build_contextual_splits.py `
  --input data\annotations\validated_pass1.jsonl `
  --output data\splits\contextual_v2_split.json `
  --seed 42
```

## 4. Training Readiness Thresholds
- **Per-class prototype minimum:** `50` real non-synthetic adjudicated examples (`200` for reliable evaluation).
- **Per-language prototype minimum (`kn`, `en`, `kn-en`):** `150` real non-synthetic examples each.
- Current real prison-domain count: **`0`** (`NOT_READY_INSUFFICIENT_REAL_DATA`).

