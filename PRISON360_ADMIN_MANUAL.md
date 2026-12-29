# PRISON360 — Administrator Manual (`PRISON360_ADMIN_MANUAL.md`)

- **User & Role Management (`/admin`)**: Create officers, assign roles (`SUPER_ADMIN`, `ADMIN`, `PRISON_ADMIN`, `RECORDS_OFFICER`, `MONITORING_OFFICER`, `CASE_OFFICER`, `SUPERVISOR`, `OFFICER`, `AUDITOR`), activate/deactivate accounts, and reset passwords (`8+` chars). The last active `SUPER_ADMIN` cannot be deactivated or demoted.
- **Detection & System Settings**: Manage categories, multilingual rules, and non-secret settings (secret keys are redacted and must live in `.env`).
- **Audit Logs (`/audit-logs`)**: Filter append-only audit trails by action, actor, resource, or date range and export CSV (`audit:view`).
