# PRISON360 – Phase 21 Implementation Audit

## 1. Existing Architecture & Reusable Modules

PRISON360 is an existing FastAPI + SQLAlchemy 2 + Next.js 15 (App Router, TypeScript, Tailwind CSS) application:

- **Backend (`backend/app/`):**
  - `main.py`: FastAPI entry point, CORS/security headers, WebSocket & REST router mounting.
  - `api/router.py`: Core REST + WebSocket routes (`/api/v1/auth/*`, `/recordings/*`, `/intelligence/*`, `/detections`, `/alerts/*`, `/incidents/*`, `/evidence/*`, `/transcripts/*`, `/reports/*`, `/admin/*`).
  - `models/entities.py`: SQLAlchemy 2 models including `DetectionCategory`, `DetectionConfigVersion`, `DetectionRule`, `Detection`, `Alert`, `Incident`, `Recording`, `LiveSession`, `TranscriptSegment`, `TranscriptCorrection`, and `AuditLog`.
  - `schemas/api.py`: Pydantic v2 schemas (`DetectionOut`, `AlertOut`, `IncidentOut`, `TranscriptSegmentOut`, `TranscriptCorrectionOut`, etc.).
  - `services/contextual_classifier.py`: `ContextualRulesClassifier` implementing `DIRECT_INDICATOR`, `REPORTED_SPEECH`, `HYPOTHETICAL`, and `ROUTINE_CONTEXT` classification with `ClassificationOutput`.
  - `services/pipeline.py`: `analyze_and_persist_segment` orchestrating language ID, contextual classification, `TranscriptSegment`, `Detection`, deduplicated `Alert`, and auto-`Incident` creation.
  - `services/language_id.py`: Script/lexical language identification (`kn`, `hi`, `ta`, `te`, `ml`, `en`, `kn-en`, `und`).
  - `services/audit.py`: `record_audit_event` for audit logging.
- **Frontend (`frontend/src/`):**
  - `app/alerts/page.tsx`: Alert management list (sorted CRITICAL-first, then newest), transcript excerpt + translation, keywords, audio playback, officer remarks, review actions (`Confirm`, `False alarm`, `Escalate`, `Resolve`), and review history.
  - `app/intelligence/page.tsx`, `app/incidents/page.tsx`, `app/transcripts/page.tsx`: Intelligence status/sandbox, incident management, and transcript search/correction UIs.

---

## 2. Existing Alert-Generation & Classification Workflow

1. **Audio / Text Input** (`POST /recordings/upload`, `POST /recordings/{id}/reprocess`, `POST /live/sessions/{id}/transcribe-chunk`, `POST /live/sessions/{id}/segment`).
2. **Language Identification & Preservation** (`pipeline.py`): `identify_segment_language` preserves source script (`kn`, `hi`, `ta`, `te`, `ml`, `en`) without overwriting it on English translations.
3. **Contextual Classification** (`contextual_classifier.py`):
   - Reads active `DetectionCategory`, `DetectionRule`, and latest `DetectionConfigVersion` from DB.
   - Evaluates `REPORTED_SPEECH_MARKERS`, `HYPOTHETICAL_MARKERS`, `DIRECT_ACTION_MARKERS`, `UNUSUAL_TALK_MARKERS`, concept pairs, and DB rules.
   - Enforces single-keyword safeguard (`KEYWORD_HIGHLIGHT_ONLY` — a single isolated generic keyword does not raise an alert).
   - Suppresses `HYPOTHETICAL` and lowers `REPORTED_SPEECH` (`SUPPRESSED_BY_CONTEXT`).
4. **Persistence** (`pipeline.py`):
   - Writes `TranscriptSegment`, `Detection` (with `confidence`, `evidence_strength`, `explanation`, `matched_signals`, `model_name`, `config_version`), deduplicated `Alert`, and optional `Incident`.

---

## 3. Gaps Identified for Phase 21

1. **Structured Rule & Model Provenance on `Detection`:**
   - `Detection` currently stores `matched_signals` (list of strings), `model_name`, `config_version`, `confidence`, `evidence_strength`, and `explanation`, but does **not** persist:
     - Structured matched rule identifiers (`matched_rule_ids`: rule ID, phrase, category, rule type, weight, language).
     - `model_version`, `language_id_version`, and `explanation_details` (structured JSON separating `model_confidence`, `rule_match_strength`, `context_cue`, `suppression_reason`, `human_review_outcome`, and `why_generated_or_suppressed`).
   - Historical detections need `config_version` + `explanation_details` preserved immutably so later rule edits never reinterpret past alerts.
2. **Dedicated Detection Explanation API:**
   - No `GET /api/v1/intelligence/detections/{detection_id}/explanation` endpoint exists yet to return full structured explanation, evidence references (recording, live session, segment, original vs. manual corrections, rule version, model version), review history, and audit references with RBAC + prison-level isolation + audit logging.
3. **Frontend Alert Explanation Panel & Review Integration:**
   - `frontend/src/app/alerts/page.tsx` shows basic `matched_signals` and `explanation`, but lacks a dedicated structured **AI Explanation & Evidence Traceability** panel showing:
     - Why the alert was generated / suppressed, context classification badge, relevant neighboring transcript excerpt, matched rule IDs & weights, language & LID info, model vs. rule strength vs. human review outcome (clearly separated), evidence references, and a "Request Additional Review" (`UNDER_REVIEW`) action alongside `Confirm`, `False alarm`, `Escalate`, and `Resolve`.

---

## 4. Required Modifications & Migration Strategy

1. **Database (`backend/app/models/entities.py` + Alembic migration):**
   - Add nullable/defaulted columns on `detections`:
     - `matched_rule_ids` (`JSON`, default `list`)
     - `model_version` (`String(80)`, default `"1.0.0"`)
     - `language_id_version` (`String(40)`, default `"lid-script-v1"`)
     - `explanation_details` (`JSON`, default `dict`)
   - Create Alembic migration `20261230_phase21_explainable_ai.py` supporting both SQLite and PostgreSQL with clean `upgrade()` and `downgrade()`, preserving all existing rows.
   - Ensure `core/database.py` or startup keeps SQLite dev DBs compatible if needed.
2. **Classifier & Pipeline (`contextual_classifier.py`, `pipeline.py`):**
   - Populate `matched_rules` (with rule ID, phrase, category, rule_type, weight), `model_version`, `language_id_version`, and structured `explanation_details` (separating `model_confidence`, `rule_match_strength`, and `context_cue`) without fabricating values when unavailable.
   - Add clear, human-readable contextual explanations for `DIRECT_INDICATOR`, `REPORTED_SPEECH`, `HYPOTHETICAL`, and `ROUTINE_CONTEXT`.
3. **API & Schemas (`schemas/api.py`, `api/router.py`):**
   - Add `DetectionExplanationOut` and related Pydantic v2 schemas.
   - Implement `GET /api/v1/intelligence/detections/{detection_id}/explanation` with:
     - `require_permissions("alerts:view")` (or `"intelligence:view"` / `"alerts:view"` — respecting least privilege so `RECORDS_OFFICER` and `CONSTABLE` are blocked).
     - `_assert_linked_prison_scope` for strict cross-prison isolation.
     - Safe transcript excerpt truncation and `TranscriptCorrection` separation (never overwriting original `TranscriptSegment.text`).
     - `record_audit_event(..., action="DETECTION_EXPLANATION_VIEWED")` on access.
4. **Frontend (`frontend/src/types/index.ts`, `frontend/src/app/alerts/page.tsx`):**
   - Fetch `/intelligence/detections/${selected.detection_id}/explanation` when an alert is selected (with loading, empty, and error states).
   - Render the structured Explanation Panel using the existing forest-green/emerald design system, clearly distinguishing AI-generated findings, rule-based findings, and human-confirmed outcomes.
   - Add "Request Additional Review" (`UNDER_REVIEW`) button in the review workflow.

---

## 5. Security & Testing Strategy

- **Security:**
  - Enforce JWT auth, RBAC (`alerts:view` for read, `alerts:manage` for review actions), prison-level isolation via `_assert_linked_prison_scope`, and audit logging on every explanation read and review action.
  - Never expose stack traces or raw filesystem paths.
- **Testing:**
  - Backend `pytest`: `backend/tests/test_phase21_explainable_ai.py` covering explanation generation, all 4 context classes, missing transcript/model metadata, invalid detection IDs, unauthorized/cross-prison access, historical rule-version preservation, and human review history.
  - Regression: run full backend `pytest` and frontend `npx tsc --noEmit`.
