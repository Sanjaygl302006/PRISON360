# PRISON360 — Database Migration Guide (Alembic)

## Configuration
- `backend/alembic.ini`
- `backend/alembic/env.py` (reads `get_settings().database_url` and `Base.metadata`)
- `backend/alembic/versions/0001_initial_schema_and_indexes.py`

## Safe Upgrade (Non-Destructive)
```powershell
cd backend
alembic upgrade head
```
- Uses `Base.metadata.create_all(bind=bind, checkfirst=True)` and `CREATE INDEX IF NOT EXISTS ...` so existing tables and operational records are never dropped or overwritten.
- `alembic downgrade` only drops the Phase 4 secondary indexes, never operational tables.
