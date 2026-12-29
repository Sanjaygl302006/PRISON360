# PRISON360 — Evidence Integrity Guide (`EVIDENCE_INTEGRITY_GUIDE.md`)

## 1. SHA-256 Checksum Calculation

- Immediately upon upload (`POST /api/v1/recordings/upload`), `LocalProtectedStorage.save_bytes()` writes the validated audio bytes to the protected vault and records the lowercase hex SHA-256 digest in `recordings.integrity_hash_sha256`.
- Original audio files are never overwritten during reprocessing or verification.

## 2. On-Demand Verification

- Authorized officers (`recordings:view` within the recording's prison scope) can verify integrity via:
  - `GET /api/v1/recordings/{recording_id}/verify`
  - `POST /api/v1/recordings/{recording_id}/verify-integrity`
- The backend reads the stored file in 64 KiB chunks (`compute_sha256()`), compares `current_sha256` against `expected_sha256`, logs `INTEGRITY_VERIFIED` with both digests in `audit_logs`, and returns:
  - `verified` (`true` / `false`)
  - `expected_sha256`
  - `current_sha256`
  - `checked_at`
  - `note`: *"A checksum match establishes file integrity against the recorded checksum; it does not independently prove authenticity or chain of custody."*

## 3. Tamper Detection & Limitations

- Any post-upload modification to the stored binary changes `current_sha256`, causing `verified: false` on the next verification request.
- A matching SHA-256 confirms byte-level integrity relative to the stored hash at upload time; legal authenticity and chain of custody still depend on physical/procedural controls and signed audit logs.
