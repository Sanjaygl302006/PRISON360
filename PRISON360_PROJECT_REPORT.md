# PRISON360 — Formal Project Report

**Project Title:** PRISON360 — AI-Powered Prison Voice Intelligence & Authorised Conversation Monitoring Platform  
**Submitted By:** `[Student Name(s) / USN]`  
**Institution:** `[Department & College Name]`  
**Project Guide:** `[Guide Name & Designation]`  
**Submission Date:** `[Month Year]`

---

## Abstract
PRISON360 is an enterprise-grade, human-in-the-loop voice intelligence and evidence management platform built with Next.js 15, FastAPI, SQLAlchemy 2.0, and `faster-whisper`. Designed strictly for legally authorised and consented prison communications, it transcribes multilingual Indian speech (Kannada, Hindi, Tamil, Telugu, Malayalam, English, and code-mixed speech) in native scripts, evaluates conversational context to suppress isolated-keyword false positives, streams prison-scoped WebSocket alerts, and preserves audio and documentary evidence with SHA-256 verification and append-only chain-of-custody logs.

## 1. Introduction & Problem Statement
Correctional facilities process high volumes of authorised telephone and booth recordings across regional Indian languages. Manual review is slow, while naive keyword spotting produces excessive false alarms on routine family conversations, reported speech, or fictional references. Furthermore, unverified transcripts and ad-hoc file storage lack the auditability and integrity checks required for case review.

## 2. Objectives
1. Provide offline-capable multilingual ASR (`faster-whisper`) preserving native scripts (`task="transcribe"`).
2. Implement contextual classification (`DIRECT_INDICATOR`, `REPORTED_SPEECH`, `HYPOTHETICAL`, `ROUTINE_CONTEXT`) so isolated keywords highlight without raising false alerts.
3. Enforce 9-role RBAC and prison-level data isolation across REST and WebSocket APIs.
4. Maintain SHA-256 integrity verification, legal-hold controls, append-only custody events, and audit logs.

## 3. Existing vs. Proposed System
- **Existing System:** Manual listening, isolated keyword matching, no native-script search, no WebSocket triage, and no append-only custody ledger.
- **Proposed System (PRISON360):** Modular FastAPI backend + Next.js 15 Operational Command Centre (`#064E32` / `#138A50` / `#F7F9F7`), real-time alert pop-ups, versioned manual transcript corrections, Unicode PDF incident reports, and protected vault storage.

## 4. System Architecture & Database Design
- See [PRISON360_SYSTEM_ARCHITECTURE.md](file:///c:/Users/Sanjay%20G%20L/Music/PRISON360/PRISON360_SYSTEM_ARCHITECTURE.md) and [PRISON360_ARCHITECTURE_DIAGRAMS.md](file:///c:/Users/Sanjay%20G%20L/Music/PRISON360/PRISON360_ARCHITECTURE_DIAGRAMS.md).
- Database models span `prisons`, `roles`, `users`, `prisoners`, `approved_contacts`, `audio_sources`, `recordings`, `live_sessions`, `transcript_segments`, `transcript_corrections`, `detection_categories`, `detection_rules`, `detections`, `alerts`, `incidents`, `evidence_items`, `evidence_custody_events`, `audit_logs`, and `system_settings`.

## 5. Testing & Results
- **Backend (`pytest`):** `50 passed, 1 failed` in `41.12s` (the single failure is a pre-existing `upstream/main` assertion in `test_phase2_multilingual.py`: `RULE_BASED_SCORE` vs `RULE_MATCH_CONFIRMED`).
- **Frontend:** `npx tsc --noEmit` (`0` errors) and `npm run build` (`22/22` pages built).
- **Docker Compose:** `docker-compose config -q` exited `0` when required secrets are provided.

## 6. Security, Limitations & Future Enhancements
- **Security:** `bcrypt`, HS256 JWT, `4401`/`4403` WebSocket enforcement, magic-byte upload validation, non-root Dockerfiles, and secret redaction.
- **Limitations:** External translation returns `503` offline; in-process WebSocket hub is single-worker; live PostgreSQL/TLS production deployment has not yet been executed.
- **Future Scope:** Phase 8 `PAUSED` live-session & chunk-dedup hardening, Whisper LoRA fine-tuning on IndicVoices, and offline neural translation.

## 7. Conclusion
PRISON360 demonstrates a secure, auditable, human-verified multilingual voice intelligence workflow and is verified as **Ready for Demonstration**.

## 8. References
- FastAPI, Next.js 15, SQLAlchemy 2.0, Faster-Whisper (`Systran/faster-whisper-small`), AI4Bharat IndicVoices.
