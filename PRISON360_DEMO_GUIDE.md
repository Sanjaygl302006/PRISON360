# PRISON360 — Demonstration Guide (`PRISON360_DEMO_GUIDE.md`)

> **Notice:** All data used in this demonstration is **100% synthetic**. Never use real prisoner communications or personal data.

1. **Sign In**: Open `/login` and sign in as an authorized administrator.
2. **Overview (`/`)**: Inspect real-time KPI counts, System Health (`/health`), and Recent Operational Activity.
3. **Upload Synthetic Audio (`/recordings`)**: Upload a synthetic WAV clip (see `PRISON360_DEMO_TEST_DATA.md`), view `COMPLETED` status, native-script transcript, matched keywords, and SHA-256 verification (`GET /verify`).
4. **Live Monitoring (`/live`)**: Confirm consent, connect authorized source, inspect live transcript & alerts, and stop session.
5. **Alert Review & Escalation (`/alerts`)**: Review `CRITICAL`-first alert, inspect "Why flagged?", add officer remarks, and click **Escalate** to link an incident.
6. **Incidents & Evidence (`/incidents`, `/evidence`)**: Assign officer, download Unicode PDF report (`/incidents/{id}/report.pdf`), upload supporting evidence PDF, verify SHA-256, and inspect append-only Chain of Custody.
7. **Transcripts, Reports & Audit Logs (`/transcripts`, `/reports`, `/audit-logs`)**: Search transcripts, translate to Kannada/Hindi/Tamil/Telugu/English, inspect accuracy analytics, and export CSV audit logs.
