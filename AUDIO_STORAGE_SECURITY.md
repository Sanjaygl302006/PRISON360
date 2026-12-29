# PRISON360 — Audio Storage & Access Security (`AUDIO_STORAGE_SECURITY.md`)

## 1. Protected Vault Storage

- Audio binaries are stored in `LocalProtectedStorage` (`backend/data/evidence_vault/`), completely outside `frontend/public/` and Next.js static routes.
- Client-supplied filenames are sanitized (`sanitize_filename`) and replaced with server-generated UUID filenames (`<uuid>.<ext>`).
- `_safe_resolve()` normalizes paths and blocks directory traversal (`..`) outside the vault root.

## 2. RBAC & Prison-Level Isolation

- **Upload / Reprocess**: Requires `recordings:upload`.
- **View / Stream / Verify**: Requires `recordings:view` (for example, `RECORDS_OFFICER` without `recordings:view` receives `403 Forbidden`).
- **Prison Scope**: `_assert_prison_scope(current_user, rec.prison_id)` enforces facility-level isolation on list, detail, audio streaming, verification, reprocessing, and deletion endpoints. Cross-prison requests return `403 Forbidden`.
- **Admin/Uploader Deletion**: `DELETE /api/v1/recordings/{id}` is restricted to `*` admins or the original `uploaded_by_id`.

## 3. Audit Trail & Privacy Safeguards

- Every upload (`RECORDING_UPLOADED`), audio stream (`EVIDENCE_AUDIO_ACCESSED`), integrity check (`INTEGRITY_VERIFIED`), reprocess (`RECORDING_ASR_REPROCESSED`), and deletion (`RECORDING_DELETED`) is recorded in `audit_logs`.
- Speaker diarization uses generic labels (`Speaker 1`, `Speaker 2`, `Speaker Unknown`) with `speaker_uncertainty=True` and never asserts real-world biometric identity.
- Operational evidence vault files are isolated from ML training scripts.
