# PRISON360 — User & Role Management (`USER_AND_ROLE_MANAGEMENT.md`)

- **Nine Core Roles**: `SUPER_ADMIN`, `ADMIN`, `PRISON_ADMIN`, `RECORDS_OFFICER`, `MONITORING_OFFICER`, `CASE_OFFICER`, `SUPERVISOR`, `OFFICER`, `AUDITOR` (plus `ANNOTATOR` and `CONSTABLE`).
- **Safeguards**:
  - Only `SUPER_ADMIN` can create or modify `SUPER_ADMIN` accounts.
  - The last active `SUPER_ADMIN` cannot be deactivated or demoted (`409 Conflict`).
  - Administrators cannot deactivate their own account or modify their own role.
  - `POST /api/v1/admin/users/{id}/reset-password` enforces 8+ character passwords, stores bcrypt hashes, and records `USER_PASSWORD_RESET`.
