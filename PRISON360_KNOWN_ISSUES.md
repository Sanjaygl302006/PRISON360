# PRISON360 — Known Issues & Limitations (`PRISON360_KNOWN_ISSUES.md`)

1. **`test_phase2_multilingual.py::test_source_language_preservation_for_translated_kn_and_hi`**: Pre-existing test from `upstream/main` asserts `evidence_strength == "RULE_BASED_SCORE"`, whereas `ContextualRulesClassifier` returns `"RULE_MATCH_CONFIRMED"`.
2. **Pre-Existing Local SQLite DB (`prison360.db`)**: Created originally via `Base.metadata.create_all()` without an `alembic_version` stamp; `alembic upgrade heads` passes cleanly on fresh/PostgreSQL databases (verified in `test_database_integrity.py`).
3. **External Translation Dependency**: `POST /api/v1/translate` uses an external HTTPS endpoint and returns `503 Service Unavailable` in air-gapped offline environments.
4. **In-Memory WebSocket Hub**: `AlertBroadcastHub` is in-process; multi-worker production deployments require a shared pub/sub broker (e.g., Redis Pub/Sub).
5. **Phase 8 Live Monitoring**: Full Phase 8 hardening (`PAUSED` state, duplicate chunk hash guard) was deferred when the user proceeded directly to Phases 9–18.
6. **Production Environment**: Multi-container `docker-compose up`, PostgreSQL restore drills, and TLS certificate installation have not been executed on a live production host.
