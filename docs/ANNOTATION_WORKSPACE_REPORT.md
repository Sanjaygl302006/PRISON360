# PRISON360 — Human Annotation Workspace Report

**Date:** 2026-12-29  
**Existing Models & Detection Logic:** **UNMODIFIED** (zero changes to `asr_adapter.py`, `contextual_classifier.py`, `ml_offensive_adapter.py`, checkpoints, or model registry)

---

## 1. What Works & Was Verified

### Backend (`backend/app/models/annotations.py`, `backend/app/api/annotations_router.py`)
- **Isolated ORM tables** (`annotation_samples`, `annotation_entries`) with unique constraint `(sample_ref_id, annotator_user_id)` — auto-created cleanly without wiping existing tables.
- **RBAC (`backend/app/db_seed.py`):**
  - Added dedicated **`ANNOTATOR`** role (`dashboard:view`, `annotations:view`, `annotations:annotate` — cannot adjudicate, cannot import raw datasets, cannot view recordings/prisoners).
  - Merged `annotations:view`, `annotations:annotate`, `annotations:adjudicate` additively onto `SUPERVISOR`, and `annotations:view` (read-only) onto `AUDITOR`. `ADMIN` / `SUPER_ADMIN` hold `["*"]`.
- **Server-side Blind Pass 2:**
  - `GET /api/v1/annotations/samples` never returns peer labels, context types, evidence spans, confidence, or adjudication outcome until **both** independent passes are `SUBMITTED` (or caller holds `annotations:adjudicate` / `*`).
- **Security & Provenance Gates:**
  - Unauthenticated access blocked (`401`).
  - Privileged legal communications (`is_legal_privileged=True`) blocked (`403`) on import and never served.
  - PII patterns (emails, 10-digit Indian phones, 12-digit Aadhaar-like IDs) blocked inside ID fields (`422`).
  - Unconsented statuses (`PENDING`, `DENIED`, `UNKNOWN`) rejected (`422`).
  - `PUBLIC_DATASET` requires `license` + `provenance_ref`.
  - `evidence_span` validated as an exact case-insensitive substring of `original_text` or `translated_text` (`422`).
  - Self-adjudication blocked for non-`*` roles (`403`).
  - Raw dataset files are never exposed via public URLs.
- **Workflow & Audit:**
  - Autosave (`DRAFT`) and locked submit (`SUBMITTED`); reverting a submitted pass to draft returns `409`.
  - Automatic agreement (`AGREED`) / disagreement (`DISAGREEMENT`) detection on 2 independent submitted passes.
  - `GET /api/v1/annotations/quality` computes live DB metrics (strictly separating **Real** vs **Synthetic** counts), paired count, % agreement, and **Cohen's Kappa (`κ`)**.
  - Immutable audit events logged for every save, submit, import, disagreement detection, and adjudication (`ANNOTATION_SAMPLE_CREATED`, `ANNOTATION_DRAFT_SAVED`, `ANNOTATION_SUBMITTED`, `ANNOTATION_DISAGREEMENT_DETECTED`, `ANNOTATION_ADJUDICATED`, `ANNOTATION_SYNTHETIC_FIXTURES_LOADED`).

### Frontend (`frontend/src/app/annotations/page.tsx`, `frontend/src/components/AppShell.tsx`)
- Added **`Annotation Studio`** (`/annotations`) under `Intelligence` nav group (gated by `annotations:view`).
- **One conversation at a time** with verbatim `original_text` (`kn`/`hi`/`en`/`kn-en`), separate `translated_text`, `context_before` / `context_after`, provenance & consent badges, and visible **`SYNTHETIC`** amber badge on `SYNTHETIC_DEVELOPMENT_ONLY` samples.
- **Evidence-span selection:** highlight text in original or translated text + button / `Alt+E`.
- **Keyboard shortcuts:** `1–9, 0` primary category · `J / K` next/prev · `Alt+E` selection → evidence span · `Ctrl+Enter` submit & lock.
- **Debounced autosave (`800ms`)** with live status (`Unsaved`, `Saving…`, `Autosaved`, `Error`) and explicit Save Draft / Submit Pass controls.
- **Disagreements & Adjudication tab** showing side-by-side anonymous Annotator A vs B passes + adjudicator form.
- **Quality Overview tab** displaying real DB counts (Real vs Synthetic separated), paired count, `% agreement`, and `κ`.
- Explicit admin button to load the 30 marked `SYNTHETIC_DEVELOPMENT_ONLY` examples when empty (never auto-seeded).

### Automated Tests & Builds
- **Backend `pytest -v`:** **`11/11` passed in `14.17s`** (including [test_annotations.py](file:///d:/PRISON360/backend/tests/test_annotations.py) verifying `401`, RBAC `403`, legal privilege `403`, PII/consent `422`, evidence span `422`, autosave draft, submit lock `409`, blind Pass 2 server-side hiding, disagreement trigger, independent adjudication, Cohen's Kappa quality overview, and audit log persistence).
- **Frontend `npm run build`:** **`0` errors, `17/17` pages built** (including `/annotations` at `8.65 kB` / `118 kB` First Load JS).

---

## 2. What Remains Incomplete (Honest Scope)
- **Audio playback inside `/annotations`:** The annotation workspace currently annotates text segments (`original_text` + `translated_text` + context window) — linking optional protected `/recordings/{id}/audio` playback inside the sample card is not yet wired.
- **Bulk CSV/JSONL upload UI inside `/annotations`:** Currently only the explicit 30-row synthetic fixture loader is exposed as a UI button; authorised real CSV/JSONL bulk imports use `ml/scripts/import_contextual_dataset.py` (or `POST /api/v1/annotations/samples` one by one).
- **Export validated/adjudicated dataset directly from UI back to `ml/data/annotations/`:** Not yet exposed as a download button in `/annotations` (use `ml/scripts/` CLI for training exports).
- **No real authorised prison-domain samples exist in the DB yet** (workspace starts cleanly empty until authorised samples or marked synthetic dev examples are loaded).
- **Automated browser E2E click-through test (Playwright/Cypress):** Not added in this turn; UI verified via clean TypeScript/Next.js production build + full backend `TestClient` suite.

