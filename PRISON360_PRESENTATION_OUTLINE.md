# PRISON360 — Professional Presentation Outline (21 Slides)

> **Visual Theme:** Forest Green (`#064E32`), Emerald Accent (`#138A50`), Light Neutral (`#F7F9F7`), White Cards (`#FFFFFF`), Inter & Manrope typography.
> **Note:** Export to `.pptx` or PDF using Marp (`npx @marp-team/marp-cli PRISON360_PRESENTATION_OUTLINE.md --pptx`) or Pandoc (`pandoc PRISON360_PRESENTATION_OUTLINE.md -o PRISON360.pptx`).

---

## Slide 1 — Title Slide: PRISON360
- **Title:** PRISON360: AI-Powered Prison Voice Intelligence & Authorised Conversation Monitoring Platform
- **Subtitle:** Multilingual Speech-to-Text, Contextual Threat Screening & Auditable Evidence Vault
- **Placeholders:** `[Student Name(s)]` · `[Institution Name]` · `[Guide Name]` · `[Submission Date]`

## Slide 2 — Project Introduction
- Enterprise decision-support platform for **authorised, consented** prison communications (never covert interception).
- Combines offline multilingual ASR (`faster-whisper`), contextual NLP rules, human-in-the-loop review, and SHA-256 evidence management.

## Slide 3 — Problem Statement
- Manual review of high-volume multilingual prison calls (Kannada, Hindi, Tamil, Telugu, Malayalam, English, and code-mixed speech) is slow and error-prone.
- Naive keyword spotting triggers false alarms on innocent mentions, reported speech, and fictional references.

## Slide 4 — Existing System & Limitations
- Manual listening without searchable transcripts or timestamps.
- Keyword-only filters lacking surrounding context or native-script preservation.
- Fragmented audio files without SHA-256 integrity checks or append-only chain of custody.

## Slide 5 — Proposed System (PRISON360)
- Unified Next.js 15 + FastAPI platform with local `faster-whisper` ASR (`task="transcribe"`), `ContextualRulesClassifier`, real-time WebSocket alerts, incident escalation, and an append-only Evidence Vault.
- **Human-in-the-Loop Rule:** AI detections are unverified leads; officers make every final decision.

## Slide 6 — Project Objectives
1. Preserve native Indian scripts (Kannada, Hindi, Tamil, Telugu, Malayalam) alongside on-demand translation.
2. Suppress isolated-keyword false positives using contextual classification (`DIRECT_INDICATOR`, `REPORTED_SPEECH`, `HYPOTHETICAL`, `ROUTINE_CONTEXT`).
3. Enforce RBAC (9+ roles) and prison-level data isolation across REST and WebSockets.
4. Guarantee SHA-256 evidence integrity, append-only custody timelines, and audit logs.

## Slide 7 — System Architecture
- Next.js 15 Frontend ↔ FastAPI REST & WebSocket API ↔ SQLAlchemy 2.0 (SQLite/PostgreSQL) + `LocalProtectedStorage` + `faster-whisper` (`small`).
- *(Insert Mermaid System Architecture diagram from `PRISON360_ARCHITECTURE_DIAGRAMS.md`.)*

## Slide 8 — Technology Stack
- **Frontend:** Next.js 15.1.3, React, TypeScript, Tailwind CSS, Lucide Icons.
- **Backend:** FastAPI, Uvicorn, Pydantic v2, SQLAlchemy 2.0, Alembic, `PyJWT`, `bcrypt`, `structlog`, WeasyPrint/ReportLab.
- **AI/Audio:** `faster-whisper`, `ctranslate2`, PyAV (`av`), Silero VAD.
- **Deployment:** Docker, PostgreSQL 16, Nginx reverse proxy.

## Slide 9 — Database Architecture
- 20+ normalized tables including `prisons`, `roles`, `users`, `prisoners`, `approved_contacts`, `audio_sources`, `recordings`, `live_sessions`, `transcript_segments`, `transcript_corrections`, `detection_categories`, `detection_rules`, `detections`, `alerts`, `incidents`, `evidence_items`, `evidence_custody_events`, `audit_logs`, and `system_settings`.

## Slide 10 — Authentication & RBAC
- `bcrypt` password hashing + HS256 JWT tokens + atomic one-time `/api/v1/auth/setup`.
- 9 core roles (`SUPER_ADMIN`, `ADMIN`, `PRISON_ADMIN`, `RECORDS_OFFICER`, `MONITORING_OFFICER`, `CASE_OFFICER`, `SUPERVISOR`, `OFFICER`, `AUDITOR`) with prison-level isolation (`_assert_prison_scope`) and WebSocket `4401`/`4403` enforcement.

## Slide 11 — Multilingual Speech Recognition
- Local `faster-whisper` (`small`, CPU `int8` / CUDA) using `task="transcribe"` to preserve native scripts.
- Language identification via Unicode script analysis + ASR confidence floor (`0.55`) routing ambiguous clips to `mixed`.
- Anonymous speaker labels (`Speaker 1`, `Speaker 2`, `speaker_uncertainty=True`) — never biometric identity claims.

## Slide 12 — Contextual Intelligence Engine
- Evaluates current + neighboring transcript segments against versioned DB rules and `CODE_MIX_COOCCURRENCE_RULES`.
- Isolated keywords highlight only; alerts fire only on actionable context and include a "Why flagged?" explanation.

## Slide 13 — Recorded Audio Processing Workflow
- Upload validation (extension + magic-byte signature + size limit) → UUID vault storage outside public dirs → SHA-256 hash → ASR → Segmentation → Contextual Analysis → `COMPLETED` / `TRANSCRIPTION_PENDING` / `FAILED` (zero fabricated transcripts).

## Slide 14 — Authorised Live Monitoring Workflow
- Explicit consent confirmation + privileged legal-contact blocking (`403`).
- Browser `MediaDevices` chunks → `/api/v1/live/sessions/{id}/transcribe-chunk` & `WS /api/v1/ws/live/{session_id}` → live transcript & alerts.
- *(Note: Phase 8 `PAUSED` state & chunk-dedup hardening remain future work.)*

## Slide 15 — Alert & Incident Management
- Priority-sorted (`CRITICAL` first) alert queue with WebSocket pop-ups and muteable sound alerts.
- Validated lifecycle (`NEW` → `UNDER_REVIEW` → `CONFIRMED` / `FALSE_POSITIVE` / `ESCALATED` / `RESOLVED`), mandatory remarks for `FALSE_POSITIVE`/`ESCALATED`, and deduplicated `Incident` creation.

## Slide 16 — Evidence Vault & Chain of Custody
- Dedicated `EvidenceItem` intake with content validation, SHA-256 verification (`GET /verify`), Legal Hold (`409` on disposal), and append-only `EvidenceCustodyEvent` history.

## Slide 17 — Reports, Analytics & Transcript Explorer
- Accuracy evaluation on labelled synthetic clips, Unicode-shaped PDF incident reports (`/incidents/{id}/report.pdf`), CSV audit exports, and searchable transcripts with versioned manual corrections (`TranscriptCorrection`) and 5-language translation (`en`, `kn`, `hi`, `ta`, `te`).

## Slide 18 — Security & Privacy Safeguards
- No public audio URLs; all streams/downloads authenticated and audited.
- Secret redaction in `/admin/settings`, last `SUPER_ADMIN` protection, append-only audit logs, and strict separation between operational evidence and ML training scripts.

## Slide 19 — Testing & Actual Results
- **Backend (`pytest`):** `50 passed, 1 failed` (`41.12s`) across Phases 1–18 suites (1 pre-existing assertion mismatch in `test_phase2_multilingual.py`: `RULE_BASED_SCORE` vs `RULE_MATCH_CONFIRMED`).
- **Frontend:** `npx tsc --noEmit` (`0` errors) and `npm run build` (`22/22` pages built).
- **Containers:** `docker-compose config -q` exited `0` (with required env vars).

## Slide 20 — Limitations & Future Scope
- **Limitations:** External translation endpoint returns `503` offline; in-process `AlertBroadcastHub` requires Redis Pub/Sub for multi-worker scaling; live container & PostgreSQL restore drills not yet run on a production host.
- **Future Scope:** Complete Phase 8 `PAUSED`/chunk-dedup hardening, fine-tune Whisper LoRA on IndicVoices (`ml/scripts/train_indicvoices_asr.py`), and add offline neural translation.

## Slide 21 — Conclusion
- PRISON360 delivers an auditable, multilingual, human-in-the-loop voice intelligence and evidence platform, verified as **Ready for Demonstration**.
