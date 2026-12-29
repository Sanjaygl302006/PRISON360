# PRISON360 — Alert Status Transitions (`ALERT_STATUS_TRANSITIONS.md`)

| Current Status | Allowed Next Statuses | Notes |
| --- | --- | --- |
| `NEW` | `UNDER_REVIEW`, `ACKNOWLEDGED`, `CONFIRMED`, `FALSE_POSITIVE`, `ESCALATED`, `RESOLVED` | Remarks required for `FALSE_POSITIVE` / `ESCALATED` |
| `ACKNOWLEDGED` | `UNDER_REVIEW`, `CONFIRMED`, `FALSE_POSITIVE`, `ESCALATED`, `RESOLVED` | Legacy alias supported |
| `UNDER_REVIEW` | `CONFIRMED`, `FALSE_POSITIVE`, `ESCALATED`, `RESOLVED` | Officer actively inspecting |
| `CONFIRMED` | `ESCALATED`, `RESOLVED` | Human-verified detection |
| `ESCALATED` | `RESOLVED` | Linked to `Incident` |
| `FALSE_POSITIVE` | *(terminal)* | Cannot regress |
| `RESOLVED` | *(terminal)* | Cannot regress |

Invalid transitions return `400 Bad Request`.
