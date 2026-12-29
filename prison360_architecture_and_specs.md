# PRISON360 — Product, Technical, Workflow, UI/UX, Schema & Implementation Specification

---

## 1. Product Requirements Document (PRD)

### 1.1 Problem Statement
Prison monitoring teams handle high volumes of authorised inmate phone and visitor-booth conversations across multiple regional languages (Kannada, Hindi, Tamil, Telugu, Malayalam, English, and code-mixed speech). Manual listening is slow, non-searchable, and prone to missed threats, while naive keyword-only filters generate excessive false alarms on innocent sentences (e.g., `"jail"`, `"help"`, movie quotes, or reported speech).

### 1.2 Target Users & Roles
| Role | Primary Responsibilities |
| :--- | :--- |
| **Monitoring Officer** (`MONITORING_OFFICER`) | Monitor live consented audio streams, review flagged segments, verify alerts. |
| **Reviewing Officer** (`OFFICER`) | Inspect uploaded recordings, review transcripts, confirm/dismiss alerts, add remarks. |
| **Case Officer** (`CASE_OFFICER`) | Investigate escalated incidents, review linked evidence, export Unicode PDF reports. |
| **Senior Officer / Supervisor** (`SUPERVISOR`) | Oversee alert queues, escalate/close cases, review analytics and audit trails. |
| **Records Officer** (`RECORDS_OFFICER`) | Manage prisoner registry and approved contacts (no alert/transcript access). |
| **Prison / System Admin** (`ADMIN`, `PRISON_ADMIN`, `SUPER_ADMIN`) | Configure users, authorised audio sources, and versioned detection rules. |
| **Compliance Auditor** (`AUDITOR`) | Read-only audit of logs, transcripts, reports, and incident outcomes. |

### 1.3 Core User Journeys
1. **Live Voice Monitoring:** Officer confirms stream consent → starts live session → speaks/streams audio chunks → ASR transcribes in native script (`task="transcribe"`) → contextual AI classifies → real-time **Suspected People** & **Suspected Audio** update → `CRITICAL`/`HIGH` alert pops up with sound across all pages.
2. **Recorded Audio Analysis:** Officer uploads WAV/MP3/M4A/OGG/WEBM/FLAC → sees 4-step progress (`1. Uploading → 2. Transcribing → 3. Analysing → 4. Done`) → inspects transcript, matching keyword pills, `"Why flagged?"`, SHA-256 integrity, and 5-language translation (`en`, `kn`, `hi`, `ta`, `te`).
3. **Alert Triage & Case Escalation:** Officer opens `/alerts` (sorted Critical-first) → plays attached audio at timestamp → translates excerpt if needed → records remarks and clicks **Confirm**, **False alarm**, **Escalate**, or **Resolve**.
4. **Incident PDF Reporting:** Case officer opens `/incidents` → clicks **Download PDF** → downloads Unicode-shaped A4 PDF containing metadata, transcript (`Speaker 1`, `Speaker 2`), timestamps, `"Why flagged?"`, and officer decision; download is recorded in `AuditLog`.
5. **Accuracy Evaluation:** Supervisor opens `/reports` → views operational metrics and the labelled English/Kannada benchmark (`"Small test set, not real-world accuracy"`) with TP, FP, FN, TN, Precision, Recall, and Wrong Results.

### 1.4 Features & Acceptance Criteria
- **Transcription:** Native scripts preserved via `task="transcribe"`; translation kept separate (`POST /api/v1/translate`).
- **Context-Based Detection:** Single generic keywords only highlight (`should_alert=False`); alerts require multi-signal or actionability context across current + previous segments (`neighbor_context`); `REPORTED_SPEECH` and `HYPOTHETICAL` kept separate.
- **Alerts:** Single `/ws/alerts` listener in `AppShell`, deduplicated, auto-reconnecting, `CRITICAL`/`HIGH` audio chime with Mute toggle, Critical-first sorting, `alerts:view` RBAC enforced.
- **Human-in-the-Loop:** Every alert/incident is a preliminary AI suggestion; voices are labeled `Speaker 1`, `Speaker 2` (never real identities); only real database data is displayed.

### 1.5 Success Metrics
- **Alert Precision / Recall:** Measured via `evaluate_labelled_testset` on `labelled_test_clips.json` (currently `85.7%` precision / `100%` recall on the 16-item EN/KN test set).
- **Operational Latency:** Alert acknowledgement time (`avg_acknowledgement_time_sec`) and false-positive rate (`measured_false_positive_rate_pct`) tracked from real officer reviews.
- **Verification:** `100%` of incident PDF downloads and status transitions recorded in `audit_logs`.

---

## 2. Technical Requirements Document (TRD)

### 2.1 Architecture & Stack
| Layer | Technology | Rationale |
| :--- | :--- | :--- |
| **Frontend** | Next.js (App Router), React, TypeScript, Tailwind CSS, Lucide Icons, Recharts | Type-safe SPA/SSR routing, accessible form/UI components, responsive layout. |
| **Backend API** | FastAPI, Uvicorn, Pydantic v2 | Async REST + WebSocket support, automatic schema validation, OpenAPI docs. |
| **ORM & Database** | SQLAlchemy 2.0, SQLite (local), PostgreSQL (production) | Zero-setup local SQLite with seamless upgrade path to PostgreSQL. |
| **ASR Engine** | `faster-whisper` (`small` default; `WHISPER_ASR_MODEL`, `MODEL_DIR`, `VAD_THRESHOLD`, `LID_CONFIDENCE_FLOOR`) | Local offline CTranslate2 inference, Silero VAD, native script prompts. |
| **Detection Engine** | `ContextualRulesClassifier` + `PortableOffensiveClassifier` (NumPy/JSON) | Transparent rule scoring + context guards; zero pickle deserialization risk. |
| **PDF Rendering** | Headless Microsoft Edge (`--headless=new --print-to-pdf`) + `Nirmala UI` | HarfBuzz/Skia complex-script shaping for Kannada and Hindi Unicode text. |
| **ML Training** | PyTorch `2.6.0+cu124`, `transformers`, `datasets`, `peft`, `accelerate` | LoRA fine-tuning of `openai/whisper-small` within 6 GB VRAM (RTX 3050). |

### 2.2 API Design (Key Endpoints)
- **Auth:** `GET /api/v1/auth/setup-status`, `POST /api/v1/auth/setup`, `POST /api/v1/auth/login`, `GET /api/v1/auth/me`
- **Recordings:** `POST /api/v1/recordings/upload`, `GET /api/v1/recordings`, `GET /api/v1/recordings/{id}`, `GET /api/v1/recordings/{id}/audio`, `POST /api/v1/recordings/{id}/reprocess`, `GET /api/v1/recordings/{id}/verify`
- **Live Monitoring:** `POST /api/v1/live/sessions`, `POST /api/v1/live/sessions/{id}/transcribe-chunk`, `POST /api/v1/live/sessions/{id}/segment`, `WS /api/v1/ws/live/{session_id}`
- **Intelligence & Translation:** `POST /api/v1/intelligence/evaluate`, `POST /api/v1/translate`
- **Alerts & Incidents:** `GET /api/v1/alerts`, `PATCH /api/v1/alerts/{id}`, `WS /api/v1/ws/alerts`, `GET /api/v1/incidents`, `PATCH /api/v1/incidents/{id}`, `GET /api/v1/incidents/{id}/report.pdf`
- **Reports & Admin:** `GET /api/v1/reports/analytics`, `GET /api/v1/reports/export.csv`, `GET /api/v1/admin/*`, `GET /api/v1/audit-logs`

### 2.3 Authentication, Security & Performance
- **Auth:** JWT (`HS256`, `access_token_expire_minutes=480`) + `bcrypt` password hashing.
- **RBAC:** Enforced server-side via `require_permissions(...)` on REST routes and DB permission checks on `WS /api/v1/ws/alerts` (`4401` unauthenticated, `4403` unauthorized).
- **Evidence Integrity:** SHA-256 hash computed on upload and re-verified on demand; protected audio streaming requires valid token.
- **Performance:** Whisper `small` with `int8` quantization on CPU/CUDA; Silero VAD skips silence; LoRA fine-tuning uses `fp16`, `batch_size=2`, `grad_accum=8`, and `gradient_checkpointing=True`.

### 2.4 Deployment
- **Backend:** `uvicorn app.main:app --host 0.0.0.0 --port 8000` (with `.env` for `SECRET_KEY`, `DATABASE_URL`, `WHISPER_ASR_MODEL`, `MODEL_DIR`).
- **Frontend:** `npm run build && npm run start` (Next.js on port `3000`, `NEXT_PUBLIC_API_BASE_URL` / `NEXT_PUBLIC_WS_BASE_URL`).

---

## 3. Workflow & Application Flow

```mermaid
flowchart LR
    UI["Next.js UI (Browser)"] -->|"JWT Bearer / WS Token"| API["FastAPI Router (Trust Boundary 1: Auth + RBAC)"]
    API -->|"Temp Audio File"| ASR["FasterWhisperAdapter (task=transcribe, VAD)"]
    ASR -->|"Segments (Speaker 1/2)"| LID["identify_segment_language"]
    LID -->|"Text + Lang + neighbor_context"| CLF["ContextualRulesClassifier (Trust Boundary 2: Rule/Context Guard)"]
    CLF -->|"Persist Segment, Detection, Alert, Incident"| DB[("SQLite / PostgreSQL")]
    CLF -->|"alert.created"| HUB["AlertBroadcastHub (/ws/alerts)"]
    HUB -->|"Pop-up + Sound (CRITICAL/HIGH)"| UI
    API -->|"Read + AuditLog"| DB
```

### Trust Boundaries & Failure Points
1. **Browser → FastAPI (`Trust Boundary 1`):** Untrusted uploads, form inputs, and WebSocket tokens. *Failure points:* invalid/expired JWT (`401`/`4401`), missing role permission (`403`/`4403`), oversized/unsupported audio (`400`/`413`).
2. **FastAPI → Local ASR / File Storage (`Trust Boundary 2`):** Corrupted audio codecs or missing Whisper weights. *Mitigation:* `FasterWhisperAdapter` catches exceptions and returns `TRANSCRIPTION_PENDING` without crashing or fabricating transcripts; temp files are unlinked in `finally`.
3. **Classifier → Alert Escalation (`Trust Boundary 3`):** Single-word false positives. *Mitigation:* single generic keywords only highlight; `HYPOTHETICAL` and `REPORTED_SPEECH` suppress escalation; human officer decision is final.
4. **External Translation (`POST /api/v1/translate`) & Headless Edge PDF:** Network outage (`503` returned cleanly) or missing Edge binary (`500`/`RuntimeError` if not installed).

---

## 4. UI/UX Design (Brief)
- **Navigation & Layout:** Fixed collapsible left sidebar (`Operations`, `Intelligence`, `Governance`) + sticky top breadcrumb bar with `EN | ಕನ್ನಡ` language switch, Sound Mute toggle, user initials, and `Human Verification Required` badge (`AppShell.tsx`).
- **Pages (12 Routes + Login):** Overview (`/`), Live Monitoring (`/live`), Recorded Audio (`/recordings`), AI Intelligence (`/intelligence`), AI Alerts (`/alerts`), Case Management (`/incidents`), Transcript Explorer (`/transcripts`), Prisoner Management (`/prisoners`), Evidence Vault (`/evidence`), Reports (`/reports`), Administration (`/admin`), Audit Logs (`/audit-logs`), Login (`/login`).
- **Colour Palette & Typography:**
  - Primary: Forest Green (`#064E32`), Secondary/Active: Emerald (`#138A50`), Background: `#F7F9F7`, Card: `#FFFFFF`, Borders: `#E2E8E3`, Text Primary: `#17231D`, Text Secondary: `#68756D`.
  - Font: `Inter` (body) & `Manrope` (headings) + monospace for IDs/timestamps.
- **Components & States:** Rounded KPI cards (`rounded-xl`), Forest Green section headers, colour+text `PriorityBadge` (`CRITICAL`, `HIGH`, `MEDIUM`, `LOW`, `INFO`), `StatusBadge`, `ContextBadge`, loading skeletons, empty states, inline error banners, and 4-step upload progress.

---

## 5. Database / Backend Schema (`backend/app/models/entities.py`)

| Table | Primary Key | Key Columns & Types | Foreign Keys & Relationships | Unique / Indexes |
| :--- | :--- | :--- | :--- | :--- |
| `roles` | `id` `String(36)` | `code` `String(40)`, `name` `String(80)`, `permissions` `JSON`, `is_system` `Boolean` | `users` (1:N) | `code` (unique, idx) |
| `prisons` | `id` `String(36)` | `code` `String(40)`, `name` `String(160)`, `location` `String(200)`, `permissions_config` `JSON`, `is_active` `Boolean` | Referenced by `users`, `prisoners`, `audio_sources`, `recordings`, `live_sessions` | `code` (unique, idx) |
| `users` | `id` `String(36)` | `email` `String(160)`, `full_name` `String(120)`, `badge_number`, `facility`, `password_hash` `String(255)`, `is_active` `Boolean`, `last_login_at` | `prison_id → prisons.id`, `role_id → roles.id` | `email` (unique, idx), `prison_id` (idx) |
| `prisoners` | `id` `String(36)` | `prisoner_code` `String(40)`, `official_ref` `String(80)`, `full_name` `String(160)`, `block_ward`, `admission_date`, `record_status` `String(30)`, `calling_allowed` `Boolean` | `prison_id → prisons.id`, `created_by_id → users.id`; `contacts` & `history_events` (1:N cascade) | `prisoner_code` (unique, idx), `official_ref` (idx), `full_name` (idx), `prison_id` (idx), `record_status` (idx) |
| `approved_contacts` | `id` `String(36)` | `contact_code` `String(40)`, `contact_name`, `relationship_type`, `is_legal_privileged` `Boolean`, `approval_status`, `calling_permission_status` | `prisoner_id → prisoners.id`, `authorising_officer_id → users.id` | `contact_code` (unique, idx), `prisoner_id` (idx), `approval_status` (idx) |
| `prisoner_history_events` | `id` `String(36)` | `actor_email`, `actor_role`, `event_type`, `summary`, `previous_values` `JSON`, `new_values` `JSON`, `created_at` | `prisoner_id → prisoners.id`, `actor_id → users.id` | `prisoner_id` (idx), `created_at` (idx) |
| `audio_sources` | `id` `String(36)` | `code` `String(50)`, `name`, `source_type`, `facility_zone`, `adapter_type`, `authorisation_ref`, `is_authorised`, `is_active`, `health_status` | `prison_id → prisons.id` | `code` (unique, idx), `prison_id` (idx) |
| `recordings` | `id` `String(36)` | `reference_code` `String(40)`, `title`, `original_filename`, `storage_key`, `file_size_bytes`, `duration_seconds`, `integrity_hash_sha256` `String(64)`, `processing_status`, `asr_engine_used`, `detected_languages` `JSON`, `waveform_peaks` `JSON` | `prison_id → prisons.id`, `prisoner_id → prisoners.id`, `contact_id → approved_contacts.id`, `source_id → audio_sources.id`, `uploaded_by_id → users.id`; `segments`, `detections`, `evidence_notes` (1:N cascade) | `reference_code` (unique, idx), `prison_id` (idx), `prisoner_id` (idx) |
| `live_sessions` | `id` `String(36)` | `session_code` `String(40)`, `status`, `consent_confirmed`, `duration_seconds`, `chunks_received`, `bytes_received`, `started_at`, `ended_at` | `source_id → audio_sources.id`, `prison_id → prisons.id`, `prisoner_id → prisoners.id`, `contact_id → approved_contacts.id`, `operator_id → users.id` | `session_code` (unique, idx), `prison_id` (idx), `prisoner_id` (idx) |
| `transcript_segments` | `id` `String(36)` | `segment_index`, `start_time_sec`, `end_time_sec`, `speaker_label`, `language_code`, `language_label`, `text` `Text`, `asr_confidence`, `is_flagged` | `recording_id → recordings.id`, `live_session_id → live_sessions.id` | `recording_id` (idx), `live_session_id` (idx) |
| `detection_categories` | `id` `String(36)` | `code` `String(50)`, `name`, `default_priority`, `auto_incident_enabled`, `is_enabled`, `sort_order` | Referenced by `detection_rules.category_code` | `code` (unique, idx) |
| `detection_config_versions` | `id` `String(36)` | `version_number` `Integer`, `summary` | `created_by_id → users.id` | `version_number` (unique) |
| `detection_rules` | `id` `String(36)` | `category_code`, `language_code`, `phrase` `String(200)`, `rule_type`, `weight` `Float`, `requires_context`, `is_enabled`, `version` | `category_code → detection_categories.code` | — |
| `detections` | `id` `String(36)` | `category_code`, `category_name`, `priority`, `context_classification`, `transcript_excerpt`, `start_time_sec`, `end_time_sec`, `language_code`, `confidence`, `explanation`, `matched_signals` `JSON`, `model_name`, `config_version`, `review_status` | `recording_id → recordings.id`, `live_session_id → live_sessions.id`, `segment_id → transcript_segments.id` | `recording_id` (idx), `live_session_id` (idx), `category_code` (idx) |
| `alerts` | `id` `String(36)` | `alert_code` `String(40)`, `category_code`, `priority`, `status`, `summary`, `excerpt`, `timestamp_sec`, `officer_remarks`, `history` `JSON`, `acknowledged_at`, `resolved_at` | `detection_id → detections.id`, `recording_id → recordings.id`, `live_session_id → live_sessions.id`, `assigned_to_id → users.id` | `alert_code` (unique, idx), `priority` (idx), `status` (idx) |
| `incidents` | `id` `String(36)` | `reference_code` `String(40)`, `category_code`, `priority`, `status`, `title`, `transcript_excerpt`, `start_time_sec`, `end_time_sec`, `detection_metadata` `JSON`, `officer_remarks`, `review_history` `JSON`, `is_auto_generated` | `alert_id → alerts.id`, `detection_id → detections.id`, `recording_id → recordings.id`, `live_session_id → live_sessions.id`, `assigned_to_id → users.id` | `reference_code` (unique, idx), `status` (idx) |
| `evidence_notes` | `id` `String(36)` | `author_name`, `note` `Text`, `created_at` | `recording_id → recordings.id`, `author_id → users.id` | `recording_id` (idx) |
| `audit_logs` | `id` `String(36)` | `actor_email`, `actor_role`, `action` `String(80)`, `resource_type`, `resource_id`, `details` `JSON`, `ip_address`, `created_at` | `actor_id → users.id` | `action` (idx), `created_at` (idx) |
| `system_settings` | `key` `String(80)` | `value` `JSON`, `description`, `updated_at` | Standalone config table | `key` (PK) |

**Data Ownership:** All operational records (`recordings`, `live_sessions`, `transcript_segments`, `detections`, `alerts`, `incidents`, `evidence_notes`, `audit_logs`) are owned by the backend FastAPI service and scoped by `prison_id` and RBAC permissions; `ml/` training scripts never read operational `evidence_vault` files.

---

## 6. Implementation Plan (Ordered, Testable Milestones)

| Milestone | Scope | Verification Test |
| :--- | :--- | :--- |
| **M1: Transcription & Native Scripts** | `FasterWhisperAdapter` (`task="transcribe"`, `small` default, `VAD_THRESHOLD`, `LID_CONFIDENCE_FLOOR`, KN/HI/TA/TE/ML prompts), separate `POST /api/v1/translate`. | `test_asr_uses_transcribe_task_and_native_script_prompts`, `test_asr_low_confidence_routes_to_mixed` (`pytest`). |
| **M2: Context-Based Alerts** | `ContextualRulesClassifier` with 150-term lexicon, single-keyword highlight guard, `neighbor_context` multi-segment detection, `"Why flagged?"` explanation, `REPORTED_SPEECH`/`HYPOTHETICAL` separation. | `test_single_keyword_does_not_alert_and_escape_plan_does` (`pytest`). |
| **M3: Review Screen** | Unified `/alerts` review panel with audio, timestamp, transcript, 5-language translation, keyword pills, category, remarks, and **Confirm / False alarm / Escalate / Resolve**. | `tsc --noEmit` + `PATCH /api/v1/alerts/{id}` (`pytest`). |
| **M4: Real-Time Alerts & RBAC** | Global `/ws/alerts` listener in `AppShell`, deduplication, reconnect, `CRITICAL`/`HIGH` sound + Mute, Critical-first sorting, `alerts:view` enforcement on REST & WS. | `pytest` + `tsc --noEmit`. |
| **M5: Accuracy Report** | `labelled_test_clips.json` + `evaluate_labelled_testset` + `/reports` UI (`"Small test set, not real-world accuracy"`) with TP/FP/FN/TN/Precision/Recall/Wrong Results. | `test_accuracy_eval_does_not_persist_alerts` (`pytest`). |
| **M6: Unicode PDF Incident Report** | `pdf_report.py` (headless Edge + `Nirmala UI`), `GET /api/v1/incidents/{id}/report.pdf`, `incidents:view` RBAC, `INCIDENT_PDF_DOWNLOADED` audit log, `/incidents` Download PDF button. | `test_incident_pdf_html_and_rendering` (`pytest`) + `tsc --noEmit`. |
| **M7: UI/UX & Ease of Use** | Forest Green (`#064E32`) & Emerald (`#138A50`) Command Centre, `EN | ಕನ್ನಡ` switch, 4-step upload progress, accessible form `id`/`name`/`htmlFor` attributes. | `tsc --noEmit` (0 errors). |
