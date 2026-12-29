# PRISON360 — Technical Viva Questions & Answers (63 Q&As)

## 1. Project Fundamentals (1–9)
1. **What is PRISON360?** An AI-powered prison voice intelligence and authorised conversation monitoring platform (Next.js 15 + FastAPI) with multilingual ASR, contextual threat screening, incident escalation, and an append-only evidence vault.
2. **Why was this project developed?** To assist prison officers in screening authorised multilingual calls without relying on slow manual listening or noisy keyword-only alerts.
3. **What problem does it address?** High false-positive rates from isolated keywords and lack of native-script transcription, auditability, and SHA-256 evidence integrity in traditional monitoring.
4. **What are its main modules?** Authentication/RBAC, Overview Dashboard, Recorded Audio, Live Monitoring, AI Intelligence, Alert Management, Case Management (Incidents), Evidence Vault, Transcript Explorer, Prisoner Management, Reports, Administration, and Audit Logs.
5. **Does PRISON360 support covert interception?** No. It strictly requires authorised, consented audio sources and blocks privileged legal communications (`403`).
6. **Does PRISON360 make automated disciplinary decisions?** No. AI detections are preliminary leads; human officers make every review decision.
7. **What languages are supported?** Kannada, Hindi, Tamil, Telugu, Malayalam, English, and code-mixed speech (e.g., Kanglish/Hinglish/Tanglish).
8. **What is the current release status?** `READY FOR DEMONSTRATION` (with staging/production blockers documented in `PRISON360_KNOWN_ISSUES.md`).
9. **What is the visual design system?** Forest green (`#064E32`), emerald (`#138A50`), light background (`#F7F9F7`), white cards, Inter/Manrope typography, and Lucide icons.

## 2. Frontend (10–18)
10. **Why Next.js?** Provides App Router file-based routing, fast client/server bundling, TypeScript support, and clean production optimization (`22/22` routes built).
11. **What is React?** A component-based UI library used to build interactive pages (`/recordings`, `/live`, `/alerts`, `/evidence`, `/transcripts`, `/admin`).
12. **Why TypeScript?** Static type checking (`npx tsc --noEmit`) catches API payload mismatches and UI bugs before runtime.
13. **How does frontend API integration work?** Via `apiFetch()` in `frontend/src/lib/api.ts`, which attaches the Bearer JWT token and handles JSON/error responses.
14. **How are real-time alerts delivered to the UI?** `AppShell.tsx` maintains a single reconnecting WebSocket client to `/api/v1/ws/alerts` and dispatches `prison360:alert` events.
15. **How are autoplay restrictions handled for alert sounds?** `AppShell.tsx` unlocks `AudioContext` on the first `pointerdown`/`keydown` gesture and provides a persistent Mute/Sound On toggle.
16. **How is the bilingual UI implemented?** `AppShell.tsx` persists an `EN | ಕನ್ನಡ` toggle in `localStorage` (`prison360_ui_lang`) for navigation labels.
17. **What accessibility features are included?** Skip-to-main-content link, `aria-current="page"`, `#138A50` `:focus-visible` outlines, `prefers-reduced-motion`, and text labels alongside color badges.
18. **Why shouldn't `npm run build` run concurrently with `next dev`?** Both write to `frontend/.next`, which can corrupt chunk manifests and cause `ChunkLoadError` / `500` responses.

## 3. Backend (19–27)
19. **Why FastAPI?** High-performance ASGI framework with Pydantic v2 validation, automatic OpenAPI docs, dependency injection (`Depends`), and native WebSocket support.
20. **What is a REST API?** Stateless HTTP endpoints (`/api/v1/recordings`, `/alerts`, `/incidents`, `/evidence`, `/transcripts`, `/admin`) using standard verbs and status codes.
21. **How does JWT authentication work?** `/auth/login` verifies the `bcrypt` hash and issues an HS256-signed token (`PyJWT`) with `sub`, `role`, and `exp` claims.
22. **What is RBAC?** Role-Based Access Control enforced server-side via `require_permissions(...)` across 9 core roles (`SUPER_ADMIN` through `AUDITOR`, plus `ANNOTATOR` and `CONSTABLE`).
23. **How is initial admin setup protected?** `/api/v1/auth/setup` is an atomic one-time endpoint that fails once an administrator exists.
24. **How are request correlation IDs handled?** Middleware assigns/propagates `X-Request-Id` on every HTTP response and `structlog` log entry.
25. **How are health and readiness checked?** `GET /api/v1/health` reports DB, ASR, and classifier status; `GET /api/v1/ready` returns `503` if DB or storage is unreachable.
26. **What happens if `APP_ENV=production` uses the default `SECRET_KEY`?** `main.py` logs an `insecure_default_secret_key` warning at startup.
27. **Why are `AUDITOR` accounts restricted?** Auditors have read-only oversight (`audit:view`, `alerts:view`, `evidence:view`) and receive `403` on mutating endpoints.

## 4. Database (28–36)
28. **Why PostgreSQL for production (and SQLite locally)?** PostgreSQL supports concurrent writes, row locking, and connection pooling; SQLite enables zero-config local development.
29. **What is SQLAlchemy 2.0?** Python ORM/Core toolkit providing typed `Mapped[...]` models, session management, and parameterized queries.
30. **What are foreign keys?** Referential integrity constraints linking `users.prison_id`, `transcript_segments.recording_id`, `alerts.detection_id`, `incidents.alert_id`, and `evidence_custody_events.evidence_id`.
31. **Why are Alembic migrations useful?** They version schema changes (`20261229_phase11`, `20261229_phase12`) safely without dropping existing data.
32. **How are previous transcripts preserved during reprocessing?** `POST /recordings/{id}/reprocess` archives prior segments into an `EvidenceNote` (`Reprocess Archive`) and blocks concurrent runs with `409 Conflict`.
33. **How are manual transcript corrections stored?** In `transcript_corrections` with `version_number` and `reason`, leaving `transcript_segments.text` untouched.
34. **Why are there two migration heads before Phase 11?** Merging `upstream/main` introduced `770b52415bb3` alongside `0001_initial`; `20261229_phase11` merged both into a single head.
35. **What is the limitation with pre-existing `prison360.db` and Alembic?** `prison360.db` was created via `create_all()` without an `alembic_version` stamp, whereas fresh DBs migrate cleanly via `alembic upgrade heads`.
36. **How are alerts deduplicated?** `pipeline.py` checks `(recording_id/live_session_id, category_code, status in ("NEW", "ACKNOWLEDGED"))` within `alert_dedup_window_seconds` (`15s`) while preserving every `Detection` row.

## 5. AI and Machine Learning (37–46)
37. **What is ASR?** Automatic Speech Recognition — converting spoken audio waveforms into text segments with timestamps.
38. **Why `faster-whisper`?** CTranslate2-backed Whisper implementation offering fast `int8` CPU execution, GPU support, and 100% offline operation.
39. **What is VAD?** Voice Activity Detection (Silero VAD in `faster-whisper`) that filters silence/noise before decoding to prevent hallucination loops.
40. **Why `task="transcribe"` instead of `task="translate"`?** To preserve original Kannada, Hindi, Tamil, Telugu, and Malayalam scripts instead of forcing English output.
41. **What is language identification (LID)?** Determining the spoken/written language via Whisper LID (`lid_confidence_floor=0.55`) and Unicode script breakdown (`language_id.py`).
42. **What is code-mixed speech?** Mixing multiple languages in one utterance (e.g., Kanglish/Tanglish), handled via `mixed` routing and `CODE_MIX_COOCCURRENCE_RULES`.
43. **What is contextual classification?** Evaluating current + neighboring segments for `DIRECT_INDICATOR`, `REPORTED_SPEECH`, `HYPOTHETICAL`, and `ROUTINE_CONTEXT`.
44. **What are false positives and false negatives?** False positive: alerting on innocent speech (e.g., "jail clinic"); false negative: missing a real threat.
45. **How does PRISON360 handle ASR failure?** Returns `FAILED` or `TRANSCRIPTION_PENDING` honestly — never fabricates transcripts.
46. **Do speaker labels (`Speaker 1`, `Speaker 2`) identify people?** No; `speaker_uncertainty` is always `True`.

## 6. Security (47–55)
47. **What is SHA-256?** A cryptographic hash function used to compute a 64-hex-character fingerprint of every uploaded recording and evidence file.
48. **Does a SHA-256 match prove legal authenticity?** No; it proves file integrity against the stored upload checksum, not independent chain-of-custody authenticity.
49. **What is chain of custody?** Append-only `evidence_custody_events` tracking intake, downloads, verifications, legal holds, and transfers.
50. **What is prison-level isolation?** `_assert_prison_scope` / `_assert_linked_prison_scope` ensure users only access records belonging to their assigned `prison_id`.
51. **How are unauthorized WebSocket connections handled?** Missing/invalid JWT closes with `4401`; missing permissions or wrong prison closes with `4403` and logs `WS_ALERTS_REJECTED`.
52. **How is path traversal prevented?** `LocalProtectedStorage._safe_resolve()` normalizes paths and verifies they stay inside the vault root.
53. **How are uploads validated?** By both allowed extension and binary magic-byte / UTF-8 content signatures (`validate_audio_signature`, `validate_evidence_signature`).
54. **How is the last `SUPER_ADMIN` protected?** `PATCH /admin/users/{id}` returns `409 Conflict` if an attempt would deactivate or demote the last active `SUPER_ADMIN`.
55. **How are secrets protected in `/admin/settings`?** Secret-like keys are redacted on `GET` (`{"redacted": true}`) and rejected (`400`) on `PATCH`.

## 7. Deployment (56–63)
56. **What is Docker?** Containerization packaging the FastAPI backend (`backend/Dockerfile`) and Next.js frontend (`frontend/Dockerfile`) reproducibly.
57. **Why run containers as non-root?** Limits blast radius if a process is compromised (`prison360` and `nextjs`, UID `10001`).
58. **Why use `.env` and environment variables?** Keeps `SECRET_KEY`, `POSTGRES_PASSWORD`, and API keys out of Git and Docker images.
59. **What is a reverse proxy?** Nginx (`deploy/nginx/prison360.conf`) sitting in front of Next.js and FastAPI to handle TLS, security headers, and routing.
60. **Why is HTTPS required?** Encrypts JWTs, audio uploads, and WebSocket (`wss://`) traffic in transit.
61. **Why is `pgdata` separate from `evidence_vault`?** Database dumps (`pg_dump`) and binary evidence files require independent backup/restore procedures.
62. **How are backups validated?** Only by executing a restore test (`pg_restore`) and verifying evidence SHA-256 checksums (`/verify`).
63. **What is needed to scale WebSockets across multiple workers?** Replacing the in-process `AlertBroadcastHub` with a shared broker such as Redis Pub/Sub.
