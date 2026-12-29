# PRISON360 — Phase 12 Transcript Test Report (`TRANSCRIPT_TEST_REPORT.md`)

## 1. Automated Test Execution
Command:
```powershell
cd backend; python -m pytest tests/test_phase12_transcripts.py tests/test_database_integrity.py -q
```
Result: **7 passed, 102 warnings in 4.47s**

Covered test cases:
1. `test_transcript_search_rbac_pagination_and_isolation`:
   - `RECORDS_OFFICER` denied (`403 Forbidden`).
   - Prison A officer retrieves Prison A Kannada segment (`Speaker 1`), while Prison B officer receives `[]` for the same query.
   - `limit`/`offset` pagination verified.
2. `test_manual_correction_preserves_original_and_versions`:
   - `AUDITOR` and cross-prison officers blocked from creating corrections (`403`).
   - Sequential v1 and v2 corrections saved with `reason` and `TRANSCRIPT_CORRECTED` audit log, while `transcript_segments.text` remains untouched.
   - `GET /api/v1/transcripts/segments/{id}/corrections` returns ordered version history `[1, 2]`.
3. `test_translation_targets_and_unavailable_503`:
   - Unsupported target language rejected (`422`).
   - Mocked translation verified across `en`, `kn`, `hi`, `ta`, `te` with `source_language` and `text_mode="TRANSLATION"`.
   - Service failure returns `503 Service Unavailable` without falling back to original text.
4. `test_database_integrity.py`: All 4 tests passed, including `alembic upgrade heads` with `20261229_phase12`.

## 2. Frontend Verification
- `cd frontend; npx tsc --noEmit`: **exited with code 0** (0 errors).
- `npm run build`: Not re-run in Phase 12 to avoid overwriting `.next` while `next dev` is running.
