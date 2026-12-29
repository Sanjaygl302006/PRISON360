# PRISON360 — Administration Guide (`ADMINISTRATION_GUIDE.md`)

- **`/admin` Console**: Manages officers/users, roles, authorised audio sources, detection categories/rules, configuration versions, and system settings.
- **Authorization**: Mutating endpoints require `*` (`ADMIN` / `SUPER_ADMIN`). Read-only oversight (`AUDITOR`) can inspect users, settings (redacted), and audit logs (`audit:view`).
