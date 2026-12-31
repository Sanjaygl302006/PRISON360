# 01 — Product Requirements Document (PRD)
## Prison Voice & Video Intelligence Platform (Code for the District 2026 – PS 7)

---

## 1. Problem Background & Objective

Prison officers traditionally screen recorded prisoner–visitor/outsider conversations manually. Listening to long calls in multiple regional languages is slow and makes it easy to miss urgent threats, escape planning, contraband coordination, or distress indicators.

**Objective:** Deliver a secure, centralized, browser-based AI decision-support web application that screens **recorded audio, recorded video, and legally authorized live audio/video streams**, transcribes multilingual speech (especially Kannada, English, Hindi, Tamil, Telugu, Malayalam, and code-mixed speech), detects context-sensitive security indicators with exact timestamps, generates real-time alerts for authorized human officers, manages cases and tamper-evident evidence, and exports auditable reports.

> **Mandatory Responsible AI Rule:** AI alerts and visual indicators assist human officers only. They never determine guilt, infer personal identity from voice/face, replace legal procedures, or trigger automated punishment.

---

## 2. Target Users & RBAC Personas (11 Roles)

Implemented in `backend/app/db_seed.py` (`ROLE_DEFINITIONS`) with prison-level isolation:

| Role Code | Scope & Responsibility |
| :--- | :--- |
| `SUPER_ADMIN` | Full multi-prison command, system configuration, recovery, and security governance (`*`) |
| `ADMIN` | Administrative control, user/role setup, policies, and audits (`*`) |
| `PRISON_ADMIN` | Manage assigned prison, officers, prisoners, approved contacts, calling rules, and audio/camera sources |
| `MONITORING_OFFICER` | Live monitoring of authorized audio/video feeds and initial alert triage |
| `RECORDS_OFFICER` | Upload recorded audio/video, verify checksums, submit/correct transcripts |
| `CASE_OFFICER` | Investigate escalated alerts, manage incidents/cases, evidence custody, and reports |
| `SUPERVISOR` | Oversee alerts, incidents, two-person evidence approvals, and annotation adjudication |
| `OFFICER` | General operational dashboard, transcripts, recordings, alerts, and reports |
| `ANNOTATOR` | Blind Pass 2 human annotation workspace (`annotations:view`, `annotations:annotate`) |
| `AUDITOR` | Read-only access across audit logs, compliance reports, and verification runs |
| `CONSTABLE` | View and update own assigned prisoner visit escorts and live shift notifications |

---

## 3. Core Functional Modules (PS 7 Modules 1–5 + Governance)

### Module 1 — Recorded Audio & Video Analysis (`/recordings`, `/video-intelligence`)
- Upload `.wav`, `.mp3`, `.m4a`, `.ogg`, `.flac`, `.webm`, `.mp4`, `.mov`, `.mkv`, `.avi` with magic-byte validation and SHA-256 checksums.
- Automatic multilingual speech-to-text transcription with timestamps.
- Separate original-script transcript + optional `MACHINE_TRANSLATION` view (never overwrites original evidence).
- Video metadata inspection, candidate visual safety detection, and synchronized A/V `UnifiedEvent` timeline (`/unified-intelligence`).
- Full-text and semantic transcript search (`/transcripts`) + legal-hold/open-incident deletion blocking (`409 Conflict`).

### Module 2 — Authorized Live Call & Camera Monitoring (`/live`, `/cameras`)
- Connect to explicitly consented/authorized live audio streams and registered camera feeds (`getUserMedia` + `MediaRecorder` / approved camera registry).
- Near-real-time chunked speech transcription (`POST /live/sessions/{id}/transcribe-chunk`), live segment timestamps, and automatic full-session archival on stop.
- Immediate WebSocket alerts (`ws/alerts`, `ws/notifications`) scoped to officer role and prison.

### Module 3 — AI-Based Conversation Intelligence (`/intelligence`, `/intelligence/nlp`)
- Segment-level Language ID (`en`, `kn`, `hi`, `ta`, `te`, `ml`, plus code-mixed tags `kn-en`, `hi-en`, etc.).
- Contextual classification distinguishing:
  - `DIRECT_INDICATOR`
  - `REPORTED_SPEECH`
  - `HYPOTHETICAL` / Jokes / Movies
  - `ROUTINE_CONTEXT`
- Detection of 11 seeded categories (covering all 7 required PS 7 categories plus operational extensions):
  `THREAT`, `VIOLENCE`, `ESCAPE`, `EMERGENCY_DISTRESS`, `INTIMIDATION`, `PROHIBITED_ACTIVITY`, `EXTORTION_BLACKMAIL`, `BRIBERY`, `COORDINATED_ACTIVITY`, `ABUSE`, `ROUTINE`.
- Configurable YAML custom keywords (`custom_detection_keywords.yaml`) and measurable false-positive / false-negative evaluation (`/intelligence/accuracy-eval`).

### Module 4 — Alert, Escalation & Case Management (`/alerts`, `/incidents`, `/evidence`)
- Real-time priority alerts linked to recording/session IDs and exact timestamps.
- Officer acknowledgement, remarks, assignment, SLA escalation rules, and incident creation.
- Evidence Vault with append-only hash-chained ledger (`SHA-256` + `Ed25519` checkpoints) and Two-Person Evidence Approval (`/evidence/approvals`).

### Module 5 — Centralized Monitoring Dashboard, Visits & Administration (`/`, `/reports`, `/admin`)
- Centralized command overview: authorized sources, active live sessions, pending human reviews, open cases, category-wise incident breakdown, and system health.
- Printable PDF/CSV operational & incident reports.
- Prisoner registry (`/prisoners`), external/unknown participant records (`/participants`), visit scheduling & constable allotment (`/visits`, `/constable`), human annotation studio (`/annotations`), backup/DR (`/admin/recovery`), multi-prison state command (`/state-command`), and offline-first sync (`/offline`).

---

## 4. Non-Functional, Privacy & Security Requirements

1. **Legally Authorized Capture Only:** No covert listening, no secret recording, and mandatory consent metadata (`CONSENTED_LIVE_CAPTURE`, `RECORDED_NOTICE`, etc.).
2. **Zero Biometric Identification:** Speaker diarization uses anonymous labels (`Speaker 1`, `Speaker Unknown`) per recording; video analysis uses frame motion/HSV indicators — never voiceprint or facial recognition.
3. **At-Rest Encryption & Secrets Hygiene:** AES-256-GCM encryption for stored audio, transcripts, and AI Provider Key Vault entries; no API keys or secrets in frontend code or Git.
4. **Immutable Audit Trail:** Every login, view, correction, export, approval, and config change writes to `audit_logs` and/or `evidence_ledger_events`.
5. **Local-First & Zero Paid GitHub Dependencies:** Offline local transcription and detection by default; zero GitHub Actions, Codespaces, or external cloud dependencies required to run.

---

## 5. Acceptance Criteria

- All 10 expected PS 7 screens (`/login`, `/`, `/recordings`, `/live`, `/alerts`, audio playback + waveform, `/transcripts`, `/incidents`, `/reports`, `/admin`) load and connect to live FastAPI endpoints.
- Backend automated test suite passes (`106 passed, 0 failed` across 41 test files).
- Frontend TypeScript check passes (`npx tsc --noEmit`, exit code `0`).
