# PRISON360 — System Configuration Guide (`SYSTEM_CONFIGURATION_GUIDE.md`)

- **Endpoints**: `GET /api/v1/admin/settings`, `PATCH /api/v1/admin/settings/{key}`, `GET /api/v1/admin/config-versions`.
- **Secret Protection**: Keys containing `secret`, `password`, `token`, `api_key`, `jwt`, or `private_key` are redacted on `GET` and rejected (`400 Bad Request`) on `PATCH`.
- **Versioning**: Category, rule, and setting updates increment `DetectionConfigVersion` and log `SETTING_UPDATED` / `CATEGORY_UPDATED` / `RULE_UPDATED`.
