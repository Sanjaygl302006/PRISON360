# PRISON360 – Phase 21: Advanced Explainable AI Alert Engine

## 1. Architecture & Data Flow

Phase 21 extends the existing PRISON360 intelligence pipeline (`contextual_classifier.py` -> `pipeline.py` -> `Detection` / `Alert` -> `/alerts` UI) without replacing existing workflows or rerunning ASR:

1. **Contextual Classification (`backend/app/services/contextual_classifier.py`):**
   - Evaluates `DIRECT_INDICATOR`, `REPORTED_SPEECH`, `HYPOTHETICAL`, and `ROUTINE_CONTEXT`.
   - Captures structured rule provenance (`matched_rules`: `rule_id`, `phrase`, `category_code`, `rule_type`, `weight`, `language_code`, `version`, `source`).
   - Strictly separates `rule_match_strength` from `confidence` (`model_confidence`, set only when an ML classifier is used) and never fabricates missing scores.
   - Generates structured `explanation_details` (`why_summary`, `context_reason`, `context_cue`, `suppressed`).
2. **Persistence & Traceability (`backend/app/models/entities.py`, `backend/app/services/pipeline.py`):**
   - Stores `matched_rule_ids`, `model_version`, `language_id_version`, and `explanation_details` alongside `config_version` on `Detection`.
   - Historical detections preserve their original `config_version` and `explanation_details` even after administrators create new `DetectionConfigVersion` releases.
   - Original `TranscriptSegment.text` is never overwritten when `TranscriptCorrection` records exist.
3. **API (`backend/app/api/router.py`, `backend/app/schemas/api.py`):**
   - `GET /api/v1/intelligence/detections/{detection_id}/explanation` returns `DetectionExplanationOut` with metadata, explanation, evidence references, matched rules, model info, human review history, and audit references.
4. **Frontend (`frontend/src/app/alerts/page.tsx`):**
   - Adds the **Explainable AI Analysis & Evidence Traceability** panel showing Rule Match Strength, Model Confidence, and Human Review Outcome as distinct cards, plus context reasoning, matched rule weights/versions, and a **Request Review** (`UNDER_REVIEW`) action.

---

## 2. Database Migration

- Migration: `backend/alembic/versions/20261230_phase21_explainable_ai.py` (`revises = 20261229_phase12`).
- Adds `matched_rule_ids`, `model_version`, `language_id_version`, and `explanation_details` to `detections` safely for both SQLite and PostgreSQL.
- `backend/app/core/database.py` (`ensure_additive_columns`) also ensures existing local SQLite databases receive these columns non-destructively.

---

## 3. Security & Privacy Model

- **Authentication & RBAC:** `GET /api/v1/intelligence/detections/{detection_id}/explanation` requires `alerts:view` (`RECORDS_OFFICER`, `ANNOTATOR`, `CONSTABLE`, and unauthenticated callers are denied with `401`/`403`).
- **Prison-Level Isolation:** Enforces `_assert_linked_prison_scope` so officers in Prison B cannot inspect Prison A detection explanations (`403`).
- **Audit Logging:** Records `DETECTION_EXPLANATION_VIEWED` in `audit_logs` on every authorized read.
- **Human-in-the-Loop:** AI outputs remain preliminary indicators; human decisions (`UNDER_REVIEW`, `CONFIRMED`, `FALSE_POSITIVE`, `ESCALATED`, `RESOLVED`) are tracked separately.
