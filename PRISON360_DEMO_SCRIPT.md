# PRISON360 — Live Demonstration Script (10–15 Minutes)

> **Important:** Use **100% synthetic test data** from [PRISON360_DEMO_TEST_DATA.md](file:///c:/Users/Sanjay%20G%20L/Music/PRISON360/PRISON360_DEMO_TEST_DATA.md). Never use real prisoner data.

| Step | Time | Screen / Action | What to Explain | Expected Result | Fallback if Issue Occurs |
| --- | --- | --- | --- | --- | --- |
| 1 | 0:00 | `/login` → Sign in | `bcrypt` + HS256 JWT + RBAC | Redirects to `/` | Check backend `uvicorn` on `:8000` |
| 2 | 1:00 | `/` Overview | Real DB KPIs, `/health`, recent activity | Real counts & ASR status shown | Refresh or inspect `/api/v1/health` |
| 3 | 2:00 | `/recordings` → Upload WAV | Signature check, UUID vault, SHA-256 | Status `COMPLETED`, native-script segments | Use "Manual Transcript" input if mic/clip fails |
| 4 | 4:00 | `/recordings` → Language & Context | Native script preserved, "Why flagged?" | Escape plan alerts; normal/jail-clinic does not | Highlight `ContextualRulesClassifier` logic |
| 5 | 5:30 | `/live` → Confirm consent & Connect | Authorised source + consent gate | Live waveform & chunk transcription | Demonstrate `/intelligence` text evaluator |
| 6 | 7:00 | `/alerts` → Review `CRITICAL` alert | Human-in-the-loop, remarks required | Add remarks → **Escalate** creates 1 Incident | Verify WebSocket status pill in header |
| 7 | 8:30 | `/incidents` → Download PDF | Escalated case + Unicode PDF export | PDF downloads with `Speaker 1` & remarks | Check `reportlab`/WeasyPrint logs |
| 8 | 10:00 | `/evidence` → Upload & Verify | SHA-256 verification + Legal Hold | `CHECKSUM_VERIFIED` in append-only custody list | Explain `409` when disposing held evidence |
| 9 | 11:30 | `/transcripts` → Search, Correct, Translate | Immutable AI text + versioned correction | v1 correction saved; 5-language translation | Note `503` behavior if offline |
| 10 | 13:00 | `/admin` & `/audit-logs` | Last `SUPER_ADMIN` guard, secret redaction, CSV | Filter audit events & export CSV | Highlight read-only append-only design |
