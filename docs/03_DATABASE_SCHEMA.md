# 03 — Database & Data Schema
## Prison Voice & Video Intelligence Platform

---

## 1. Database Engine & Migrations

- **Local Development:** SQLite (`backend/data/prison360.db`) with `WAL` journal mode, `PRAGMA foreign_keys=ON`, and `15,000 ms` busy timeout (`backend/app/core/database.py`).
- **Production:** PostgreSQL configured via `DATABASE_URL`.
- **Total ORM Tables:** **75** (`73` in `backend/app/models/entities.py` + `2` in `backend/app/models/annotations.py`).
- **Migration Chain (19 Alembic revisions in `backend/alembic/versions/`):**
  `0001` → `770b52415bb3` → `phase11_evidence_vault` → `phase12_transcript_corrections` → `phase21_explainable_ai` → `phase22_semantic_search` → `phase23_speaker_diarization` → `phase24_multilingual` → `phase25_evidence_ledger` → `phase26_zero_trust_security` → `phase27_two_person_approval` → `phase28_backup_dr` → `phase29_advanced_nlp` → `phase29_state_command` → `phase30_smart_escalation` → `phase36_50_enterprise` → `ps7_inc8_external_participants` → `video_cctv_intelligence` → **`20261230_unified_intelligence` (HEAD)**.

---

## 2. Core Entity-Relationship Diagram

```mermaid
erDiagram
    PRISONS ||--o{ USERS : assigns
    ROLES ||--o{ USERS : grants
    PRISONS ||--o{ PRISONERS : houses
    PRISONS ||--o{ AUDIO_SOURCES : contains
    PRISONS ||--o{ CAMERA_FEEDS : contains
    PRISONS ||--o{ RECORDINGS : isolates
    PRISONS ||--o{ LIVE_SESSIONS : isolates

    PRISONERS ||--o{ APPROVED_CONTACTS : has
    AUDIO_SOURCES ||--o{ RECORDINGS : captures
    AUDIO_SOURCES ||--o{ LIVE_SESSIONS : streams

    RECORDINGS ||--o{ TRANSCRIPT_SEGMENTS : contains
    LIVE_SESSIONS ||--o{ TRANSCRIPT_SEGMENTS : streams
    TRANSCRIPT_SEGMENTS ||--o{ TRANSCRIPT_CORRECTIONS : reviewed_by
    TRANSCRIPT_SEGMENTS ||--o| TRANSCRIPT_EMBEDDINGS : indexed_by
    TRANSCRIPT_SEGMENTS ||--o{ DETECTIONS : triggers
    TRANSCRIPT_SEGMENTS ||--o| TRANSCRIPT_NLP_ANALYSES : analyzed_by

    DETECTION_CATEGORIES ||--o{ DETECTION_RULES : organizes
    DETECTION_CATEGORIES ||--o{ DETECTIONS : classifies
    DETECTIONS ||--o{ ALERTS : raises
    ALERTS }o--o| INCIDENTS : escalates_to

    INCIDENTS ||--o{ EVIDENCE_ITEMS : links
    RECORDINGS ||--o{ EVIDENCE_ITEMS : preserved_as
    EVIDENCE_ITEMS ||--o{ EVIDENCE_LEDGER_EVENTS : chained_in
    EVIDENCE_ITEMS ||--o{ EVIDENCE_APPROVAL_REQUESTS : gated_by
    EVIDENCE_APPROVAL_REQUESTS ||--o{ EVIDENCE_APPROVAL_HISTORY : audits

    CAMERA_FEEDS ||--o{ VISUAL_EVENTS : emits
    RECORDINGS ||--o{ VISUAL_EVENTS : frames_analyzed
    RECORDINGS ||--o{ UNIFIED_EVENTS : correlates
```

---

## 3. Complete Table Inventory by Domain (75 Tables)

### A. Identity, RBAC & Multi-Prison Scope (3 tables)
- `roles`: `id`, `code` (`SUPER_ADMIN`, `ADMIN`, `PRISON_ADMIN`, `RECORDS_OFFICER`, `MONITORING_OFFICER`, `CASE_OFFICER`, `SUPERVISOR`, `ANNOTATOR`, `OFFICER`, `AUDITOR`, `CONSTABLE`), `permissions` (JSON list).
- `prisons`: `id`, `code`, `name`, `location`, `district`, `state`, `operational_status`.
- `users`: `id`, `email` (unique), `full_name`, `password_hash` (`bcrypt`), `role_id` (FK), `prison_id` (nullable FK for global scope), `is_active`, `locked_until`.

### B. Zero-Trust Security, MFA & Sessions (6 tables)
- `user_mfa_settings`: `Fernet`-encrypted TOTP secret, enrollment timestamp, last verified time step.
- `recovery_codes`: single-use cryptographic hashes linked to user.
- `user_sessions`: active session `id` (`sid` in JWT), expiry, revocation state.
- `refresh_token_families`: token rotation family + reuse detection.
- `security_events`, `authentication_attempts`, `reauthentication_records`: login lockouts, step-up checks, and security alerts.

*(Note: 7 security tables including `reauthentication_records`.)*

### C. Prisoners, Visits & Participants (9 tables)
- `prisoners`: custody code, block/cell, prison FK, legal-hold/monitoring metadata.
- `approved_contacts`: approved family/legal visitor contact details and calling permissions.
- `prisoner_history_events`: prisoner record status updates.
- `external_participants`: non-biometric unknown/external participant call metadata (PS7 Increment 8).
- `visitors`, `constables`, `duty_shifts`, `rooms`, `assignments`, `assignment_history`: visit slot allotment and constable escort scheduling.

### D. Audio, Live Sessions, Transcripts & Speakers (9 tables)
- `audio_sources`: registered booth/telephony/authorized live sources per prison.
- `recordings`: `reference_code`, `title`, `original_filename`, `storage_key`, `integrity_hash_sha256`, `duration_seconds`, `processing_status`, `legal_hold`, `detected_languages`, optional video metadata, prison FK.
- `live_sessions`: `session_code`, `status` (`ACTIVE`/`STOPPED`), consent status, prison FK.
- `transcript_segments`: `text` (nullable/AES-GCM encrypted if enabled), `start_time_sec`, `end_time_sec`, `speaker_label`, `speaker_uncertainty`, `language_code`, `source_language_code`, `is_code_mixed`, `text_mode` (`ORIGINAL` / `MACHINE_TRANSLATION`), `translated_text`, `language_model_version`.
- `transcript_corrections`: human-edited transcript corrections with reason & user FK (`transcripts:correct` RBAC permission).
- `transcript_embeddings`, `embedding_jobs`: semantic search vectors (`sqlalchemy`) and indexing jobs.
- `speaker_segments`, `speaker_corrections`, `diarization_jobs`: anonymous acoustic speaker turns (`Speaker 1..N` / `Speaker Unknown`) and manual relabels.

### E. AI Detection, NLP, Alerts & Incidents (8 tables)
- `detection_categories`, `detection_config_versions`, `detection_rules`: 11 seeded categories, keyword/weight rules, version history.
- `detections`: matched segment/recording, `category_code`, `context_classification`, `confidence`, `evidence_strength`, `matched_keywords`, `surrounding_context`, `explanation_json`.
- `alerts`: priority, status (`NEW`, `ACKNOWLEDGED`, `ESCALATED`, `CLOSED`), `escalation_level`, `sla_deadline_at`, `sla_breached`, officer remarks.
- `alert_escalation_rules`: facility/category SLA escalation configuration.
- `incidents`: case reference, assigned case officer, status, resolution notes, links to alerts/recordings.
- `evidence_notes`: investigator notes attached to incidents/evidence.

### F. Video, CCTV & Unified A/V Intelligence (3 tables)
- `camera_feeds`: authorized camera name, prison FK, facility zone, encrypted/redacted stream URI, operational status.
- `visual_events`: `camera_id`/`recording_id`, `event_type` (`PHYSICAL_ALTERCATION`, `SMOKE_FIRE`, etc.), `timestamp_sec`, `confidence`, `model_name`, encrypted/stored thumbnail ref, review status.
- `unified_events`: synchronized temporal correlation of `Detection` + `VisualEvent` by recording/time window.

### G. Evidence Vault, Hash Ledger & Two-Person Approvals (10 tables)
- `evidence_items`: sealed evidence records with SHA-256 hash, retention expiry, legal hold.
- `evidence_custody_events`, `evidence_custody_transfers`: chain-of-custody transfers and audit logs.
- `evidence_ledger_events`, `evidence_signing_keys`, `evidence_ledger_checkpoints`, `evidence_verification_runs`: append-only SHA-256 chain + `Ed25519` signed checkpoints + integrity audit runs.
- `evidence_approval_policies`, `evidence_approval_requests`, `evidence_approval_history`, `evidence_export_packages`: configurable dual-authorization state machine (`PENDING` → `APPROVED`/`REJECTED`/`EXPIRED`/`CANCELLED` → `EXECUTING` → `COMPLETED`/`FAILED`) with separation of duties (`requester_id != approver_id`).

### H. Backup, DR, Governance, Settings & Audit (15 tables)
- `backup_schedules`, `backup_jobs`, `backup_artifacts`, `backup_verifications`, `restore_jobs`, `recovery_events`: scheduled/manual encrypted DR lifecycle (secrets excluded from backup archives).
- `system_settings`: JSON policies (`alert_policy`, `privacy_guardrails`, `retention_policy`, `supported_languages`, and encrypted `ai_provider_vault`).
- `audit_logs`, `notifications`: immutable append-only user action logs and in-app officer notifications.
- `transcript_nlp_analyses`, `conversation_graph_nodes`, `conversation_graph_edges`, `transcript_correction_reviews`, `audio_quality_reports`, `officer_tasks`, `officer_task_history`, `generated_case_summaries`, `model_evaluation_runs`, `offline_sync_jobs`, `offline_sync_conflicts`, `security_incidents`, `data_quality_issues`, `data_quality_repairs`, `training_scenarios`, `training_sessions`.

### I. Human Annotation Studio (2 tables in `annotations.py`)
- `annotation_samples`: quarantined research/synthetic samples (rejects PII and `is_legal_privileged=True`).
- `annotation_entries`: independent Pass 1 / Pass 2 labels with unique constraint `(sample_ref_id, annotator_user_id)` and blind server-side peer hiding until both passes lock.
