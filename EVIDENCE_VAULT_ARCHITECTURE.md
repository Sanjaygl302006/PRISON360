# PRISON360 — Evidence Vault Architecture (`EVIDENCE_VAULT_ARCHITECTURE.md`)

## 1. Storage & Validation
- Evidence files are stored via `LocalProtectedStorage` under `backend/data/evidence_vault/evidence/` with server-generated UUID filenames (`<uuid>.<ext>`), outside public frontend directories.
- `POST /api/v1/evidence/upload` validates file extensions (`ALLOWED_EVIDENCE_EXTENSIONS`: `.wav`, `.mp3`, `.m4a`, `.ogg`, `.webm`, `.flac`, `.pdf`, `.txt`, `.json`, `.csv`, `.png`, `.jpg`, `.jpeg`) and binary/content signatures (`validate_evidence_signature()`).
- Original files are never overwritten; SHA-256 checksums are recorded at intake and re-verified on demand via `GET /api/v1/evidence/{id}/verify`.

## 2. Database Schema & Migration
- Alembic migration `20261229_phase11_evidence_vault.py` merges the two prior heads (`0001_initial`, `770b52415bb3`) and creates `evidence_items` and `evidence_custody_events`.
