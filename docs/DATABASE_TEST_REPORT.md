# PRISON360 — Phase 4 Database Test Report

Automated suite in `backend/tests/test_database_integrity.py`:
- `test_all_19_tables_and_session_cleanup`: Verifies all 19 tables exist and `get_db()` closes sessions cleanly.
- `test_foreign_key_unique_and_rollback_constraints`: Verifies `IntegrityError` on invalid FK and duplicate unique codes with clean `db.rollback()`.
- `test_cross_prison_alert_incident_evidence_and_csv_isolation`: Verifies cross-prison `403` on `PATCH /alerts/{id}`, `GET /incidents/{id}`, `PATCH /incidents/{id}`, `GET /incidents/{id}/report.pdf`, `POST /recordings/{id}/evidence-notes`, and prison-scoped `GET /reports/export.csv`.
- `test_alembic_upgrade_on_temp_db`: Verifies `alembic upgrade head` on an isolated temporary SQLite database.
