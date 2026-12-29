# PRISON360 — Database Relationships, Ownership & Deletion Policies

| Relationship | Foreign Key | Ownership Scope | Deletion / Cascade Policy |
| :--- | :--- | :--- | :--- |
| `Prison → Users` | `users.prison_id → prisons.id` | Facility-scoped (NULL for global admins) | Retain user/audit history |
| `Prison → Prisoners` | `prisoners.prison_id → prisons.id` | Strict `prison_id` isolation | Cascade to `approved_contacts` & `prisoner_history_events` |
| `Prison → Recordings` | `recordings.prison_id → prisons.id` | Stamped from `current_user.prison_id` on upload | Cascade to `transcript_segments`, `detections`, `evidence_notes` |
| `Recording → EvidenceNotes` | `evidence_notes.recording_id → recordings.id` | Checked via `_assert_prison_scope` | Cascade with recording |
| `Detection → Alert → Incident` | `alerts.detection_id`, `incidents.alert_id` | Checked via `_assert_linked_prison_scope` | Cleaned up on explicit recording deletion by admin/uploader |
| `User → AuditLog` | `audit_logs.actor_id → users.id` | Append-only | Preserved even if user is deactivated |
