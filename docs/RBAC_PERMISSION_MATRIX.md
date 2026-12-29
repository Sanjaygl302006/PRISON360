# PRISON360 — RBAC Permission Matrix & Security Design (Phase 3)

## Authentication & JWT
- Passwords hashed with `bcrypt` (12 rounds); `password_hash` is never returned in API responses.
- JWT signed with `HS256` (`SECRET_KEY`, `ACCESS_TOKEN_EXPIRE_MINUTES`).
- Login rate-limited (10 failures per 300s window per IP+email → `429`).
- One-time `/auth/setup` guarded by `_setup_lock` + DB count check.

## Role-Based Permission Matrix (9 Roles)

| Role | Recordings | Live | Alerts | Incidents | Prisoners | Evidence | Reports | Audit | Admin (`*`) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `SUPER_ADMIN` | All | All | All | All | All | All | All | All | Yes |
| `ADMIN` | All | All | All | All | All | All | All | All | Yes |
| `PRISON_ADMIN` | View/Upload | Monitor | View/Manage | View/Manage | View/Manage | View | View | View | Facility |
| `RECORDS_OFFICER` | **No** | **No** | **No** | **No** | View/Manage | **No** | **No** | **No** | No |
| `MONITORING_OFFICER` | View/Upload | Monitor | View/Manage | **No** | View | View | **No** | **No** | No |
| `CASE_OFFICER` | View | **No** | View | View/Manage | View | View | **No** | **No** | No |
| `SUPERVISOR` | View/Upload | Monitor | View/Manage | View/Manage | View | View | View | View | No |
| `OFFICER` | View/Upload | Monitor | View/Manage | View | View | View | View | **No** | No |
| `AUDITOR` (Read-Only) | View | **No** | View | View | View | View | View | View | No |
