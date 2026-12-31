"""Add Phase 28 Backup and Disaster Recovery Centre tables.

Revision ID: 20261230_phase28
Revises: 20261230_phase27
Create Date: 2026-12-30
"""

from alembic import op
import sqlalchemy as sa

revision = "20261230_phase28"
down_revision = "20261230_phase27"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    existing = set(insp.get_table_names())

    if "backup_schedules" not in existing:
        op.create_table(
            "backup_schedules",
            sa.Column("id", sa.String(length=36), primary_key=True),
            sa.Column("name", sa.String(length=120), nullable=False, unique=True),
            sa.Column("frequency", sa.String(length=30), nullable=False, server_default="DAILY"),
            sa.Column("backup_type", sa.String(length=30), nullable=False, server_default="FULL"),
            sa.Column("categories", sa.JSON(), nullable=True),
            sa.Column("retention_days", sa.Integer(), nullable=False, server_default="30"),
            sa.Column("storage_destination", sa.String(length=40), nullable=False, server_default="LOCAL"),
            sa.Column("verification_enabled", sa.Boolean(), nullable=False, server_default=sa.text("true")),
            sa.Column("notify_on_failure", sa.Boolean(), nullable=False, server_default=sa.text("true")),
            sa.Column("is_enabled", sa.Boolean(), nullable=False, server_default=sa.text("true")),
            sa.Column("next_run_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("last_run_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("updated_by_id", sa.String(length=36), sa.ForeignKey("users.id"), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        )

    if "backup_jobs" not in existing:
        op.create_table(
            "backup_jobs",
            sa.Column("id", sa.String(length=36), primary_key=True),
            sa.Column("backup_name", sa.String(length=120), nullable=False, unique=True),
            sa.Column("backup_type", sa.String(length=30), nullable=False, server_default="FULL"),
            sa.Column("trigger_mode", sa.String(length=30), nullable=False, server_default="MANUAL"),
            sa.Column("schedule_id", sa.String(length=36), sa.ForeignKey("backup_schedules.id"), nullable=True),
            sa.Column("status", sa.String(length=30), nullable=False, server_default="RUNNING"),
            sa.Column("created_by_id", sa.String(length=36), sa.ForeignKey("users.id"), nullable=True),
            sa.Column("created_by_name", sa.String(length=120), nullable=True),
            sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("last_error_summary", sa.Text(), nullable=True),
            sa.Column("metadata_json", sa.JSON(), nullable=True),
        )

    if "backup_artifacts" not in existing:
        op.create_table(
            "backup_artifacts",
            sa.Column("id", sa.String(length=36), primary_key=True),
            sa.Column("backup_job_id", sa.String(length=36), sa.ForeignKey("backup_jobs.id"), nullable=False),
            sa.Column("storage_destination", sa.String(length=40), nullable=False, server_default="LOCAL"),
            sa.Column("storage_reference", sa.String(length=255), nullable=False),
            sa.Column("file_size_bytes", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("sha256_checksum", sa.String(length=64), nullable=False),
            sa.Column("encryption_algorithm", sa.String(length=40), nullable=False, server_default="NONE"),
            sa.Column("is_encrypted", sa.Boolean(), nullable=False, server_default=sa.text("false")),
            sa.Column("key_id", sa.String(length=64), nullable=True),
            sa.Column("manifest_json", sa.JSON(), nullable=True),
            sa.Column("verification_status", sa.String(length=30), nullable=False, server_default="PENDING"),
            sa.Column("retention_expires_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        )

    if "backup_verifications" not in existing:
        op.create_table(
            "backup_verifications",
            sa.Column("id", sa.String(length=36), primary_key=True),
            sa.Column(
                "backup_artifact_id", sa.String(length=36), sa.ForeignKey("backup_artifacts.id"), nullable=False
            ),
            sa.Column("verification_result", sa.String(length=30), nullable=False),
            sa.Column("verification_details", sa.JSON(), nullable=True),
            sa.Column("verified_by_id", sa.String(length=36), sa.ForeignKey("users.id"), nullable=True),
            sa.Column("verified_by_name", sa.String(length=120), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        )

    if "restore_jobs" not in existing:
        op.create_table(
            "restore_jobs",
            sa.Column("id", sa.String(length=36), primary_key=True),
            sa.Column("restore_code", sa.String(length=40), nullable=False, unique=True),
            sa.Column(
                "backup_artifact_id", sa.String(length=36), sa.ForeignKey("backup_artifacts.id"), nullable=False
            ),
            sa.Column("restore_target", sa.String(length=120), nullable=False),
            sa.Column("target_path_label", sa.String(length=255), nullable=True),
            sa.Column("recovery_reason", sa.Text(), nullable=False),
            sa.Column("expected_scope", sa.String(length=160), nullable=True),
            sa.Column("requested_by_id", sa.String(length=36), sa.ForeignKey("users.id"), nullable=False),
            sa.Column("requested_by_name", sa.String(length=120), nullable=True),
            sa.Column("approved_by_id", sa.String(length=36), sa.ForeignKey("users.id"), nullable=True),
            sa.Column("approved_by_name", sa.String(length=120), nullable=True),
            sa.Column("approval_remarks", sa.Text(), nullable=True),
            sa.Column("status", sa.String(length=30), nullable=False, server_default="PENDING_APPROVAL"),
            sa.Column("pre_restore_snapshot_id", sa.String(length=36), nullable=True),
            sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("duration_seconds", sa.Float(), nullable=False, server_default="0"),
            sa.Column("recovery_result", sa.JSON(), nullable=True),
            sa.Column("error_summary", sa.Text(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        )

    if "recovery_events" not in existing:
        op.create_table(
            "recovery_events",
            sa.Column("id", sa.String(length=36), primary_key=True),
            sa.Column("event_type", sa.String(length=60), nullable=False),
            sa.Column("severity", sa.String(length=20), nullable=False, server_default="INFO"),
            sa.Column("description", sa.Text(), nullable=False),
            sa.Column("related_job_id", sa.String(length=36), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        )


def downgrade() -> None:
    op.drop_table("recovery_events")
    op.drop_table("restore_jobs")
    op.drop_table("backup_verifications")
    op.drop_table("backup_artifacts")
    op.drop_table("backup_jobs")
    op.drop_table("backup_schedules")
