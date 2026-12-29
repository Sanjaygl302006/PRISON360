# PRISON360 — Phase 11 Incident & Evidence Test Report (`INCIDENT_EVIDENCE_TEST_REPORT.md`)

## 1. Automated Test Execution
### Phase 11 Suite (`backend/tests/test_phase11_incidents_evidence.py`)
Command:
```powershell
cd backend; python -m pytest tests/test_phase11_incidents_evidence.py -q
```
Result: **2 passed, 1 warning in 10.99s**

Covered test cases:
1. `test_incident_assignment_and_cross_prison_guard`:
   - `PATCH /api/v1/incidents/{id}` assigns an active officer within the same prison (`200`) and blocks cross-prison assignment (`403`).
   - `GET /api/v1/incidents?search=...` filters by reference code / title / excerpt.
2. `test_evidence_upload_custody_legal_hold_and_tamper_detection`:
   - Rejects unsupported `.exe` and mismatched `.pdf` signatures (`400`).
   - Blocks `AUDITOR` uploads (`403`).
   - Stores valid PDF evidence in protected vault with SHA-256 checksum, `legal_hold=True`, and `UPLOADED_AND_STORED` custody event.
   - Blocks cross-prison and `RECORDS_OFFICER` downloads (`403`).
   - Authorized download (`ACCESSED_VIEWED`) and checksum verification (`CHECKSUM_VERIFIED`) append to `evidence_custody_events` and `audit_logs`.
   - Blocks disposal while `legal_hold=True` (`409 Conflict`).
   - Detects post-upload file modification (`verified: False`).

## 2. Frontend Verification
- `cd frontend; npx tsc --noEmit`: **exited with code 0** (0 TypeScript errors).
- `npm run build`: Not re-run in Phase 11 to avoid overwriting `.next` while `next dev` is running.
