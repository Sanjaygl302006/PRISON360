# PRISON360 — Chain of Custody Policy (`CHAIN_OF_CUSTODY_POLICY.md`)

## 1. Append-Only Custody Events
- `evidence_custody_events` records every `UPLOADED_AND_STORED`, `ACCESSED_VIEWED`, `CHECKSUM_VERIFIED`, `TRANSFERRED`, `EXPORTED`, `LEGAL_HOLD_APPLIED`, `LEGAL_HOLD_RELEASED`, `RELEASED`, and `DISPOSED` event with `actor_id`, `actor_name`, `purpose`, `source_or_destination`, `checksum_sha256`, and `created_at`.
- No API endpoint permits editing or deleting historical custody events.
- Evidence under `legal_hold=True` cannot be released or disposed (`409 Conflict`).
- **Limitation**: SHA-256 verification establishes file integrity against the stored checksum at upload; it does not independently prove legal authenticity without external procedural controls.
