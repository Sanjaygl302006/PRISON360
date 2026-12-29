# PRISON360 — Database Backup & Restore (`DATABASE_BACKUP_AND_RESTORE.md`)

Database and evidence vault backups are separate recovery requirements and must be backed up together on a consistent schedule.

## 1. PostgreSQL Backup & Restore
```bash
# Backup
docker compose exec -T postgres pg_dump -U prison360 -Fc prison360 > prison360_$(date +%Y%m%d).dump

# Restore (on a clean target DB)
cat prison360_YYYYMMDD.dump | docker compose exec -T postgres pg_restore -U prison360 -d prison360 --clean --if-exists
```
## 2. Evidence Vault Backup
- Back up `/app/data/evidence_vault` (or `backend/data/evidence_vault` locally) with encrypted-at-rest archival storage.
- Never claim a backup is valid until a test restore + `GET /api/v1/evidence/{id}/verify` SHA-256 check has passed.
