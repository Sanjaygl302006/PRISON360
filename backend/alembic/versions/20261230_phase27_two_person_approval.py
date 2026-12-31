"""Add Phase 27 Two-Person Evidence Approval tables.

Revision ID: 20261230_phase27
Revises: 20261230_phase26
Create Date: 2026-12-30
"""

from alembic import op
import sqlalchemy as sa

revision = "20261230_phase27"
down_revision = "20261230_phase26"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    existing = set(insp.get_table_names())

    if "evidence_approval_policies" not in existing:
        op.create_table(
            "evidence_approval_policies",
            sa.Column("id", sa.String(length=36), primary_key=True),
            sa.Column("action_type", sa.String(length=60), nullable=False, unique=True),
            sa.Column("display_name", sa.String(length=120), nullable=False),
            sa.Column("description", sa.Text(), nullable=True),
            sa.Column("requires_dual_approval", sa.Boolean(), nullable=False, server_default=sa.text("true")),
            sa.Column("risk_level", sa.String(length=20), nullable=False, server_default="HIGH"),
            sa.Column("eligible_approver_roles", sa.JSON(), nullable=True),
            sa.Column("default_expiry_hours", sa.Integer(), nullable=False, server_default="24"),
            sa.Column("require_same_prison_or_superadmin", sa.Boolean(), nullable=False, server_default=sa.text("true")),
            sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
            sa.Column("updated_by_id", sa.String(length=36), sa.ForeignKey("users.id"), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        )
        op.create_index("ix_evidence_approval_policies_action_type", "evidence_approval_policies", ["action_type"])

    if "evidence_approval_requests" not in existing:
        op.create_table(
            "evidence_approval_requests",
            sa.Column("id", sa.String(length=36), primary_key=True),
            sa.Column("request_code", sa.String(length=40), nullable=False, unique=True),
            sa.Column("evidence_id", sa.String(length=36), sa.ForeignKey("evidence_items.id"), nullable=False),
            sa.Column("prison_id", sa.String(length=36), sa.ForeignKey("prisons.id"), nullable=True),
            sa.Column("action_type", sa.String(length=60), nullable=False),
            sa.Column("risk_classification", sa.String(length=20), nullable=False, server_default="HIGH"),
            sa.Column("status", sa.String(length=30), nullable=False, server_default="PENDING"),
            sa.Column("requester_id", sa.String(length=36), sa.ForeignKey("users.id"), nullable=False),
            sa.Column("requester_name", sa.String(length=120), nullable=True),
            sa.Column("requester_role", sa.String(length=40), nullable=True),
            sa.Column("assigned_approver_id", sa.String(length=36), sa.ForeignKey("users.id"), nullable=True),
            sa.Column("approver_id", sa.String(length=36), sa.ForeignKey("users.id"), nullable=True),
            sa.Column("approver_name", sa.String(length=120), nullable=True),
            sa.Column("approver_role", sa.String(length=40), nullable=True),
            sa.Column("reason", sa.Text(), nullable=False),
            sa.Column("decision_remarks", sa.Text(), nullable=True),
            sa.Column("request_payload", sa.JSON(), nullable=True),
            sa.Column("payload_hash", sa.String(length=64), nullable=False),
            sa.Column("evidence_checksum_at_request", sa.String(length=64), nullable=True),
            sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("executed_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("execution_result", sa.JSON(), nullable=True),
            sa.Column("execution_error", sa.Text(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        )
        for col in [
            "request_code",
            "evidence_id",
            "prison_id",
            "action_type",
            "risk_classification",
            "status",
            "requester_id",
            "assigned_approver_id",
            "approver_id",
            "payload_hash",
            "expires_at",
            "created_at",
        ]:
            op.create_index(f"ix_evidence_approval_requests_{col}", "evidence_approval_requests", [col])

    if "evidence_approval_history" not in existing:
        op.create_table(
            "evidence_approval_history",
            sa.Column("id", sa.String(length=36), primary_key=True),
            sa.Column(
                "approval_request_id",
                sa.String(length=36),
                sa.ForeignKey("evidence_approval_requests.id"),
                nullable=False,
            ),
            sa.Column("actor_id", sa.String(length=36), sa.ForeignKey("users.id"), nullable=True),
            sa.Column("actor_name", sa.String(length=120), nullable=True),
            sa.Column("actor_role", sa.String(length=40), nullable=True),
            sa.Column("event_type", sa.String(length=40), nullable=False),
            sa.Column("previous_status", sa.String(length=30), nullable=True),
            sa.Column("new_status", sa.String(length=30), nullable=False),
            sa.Column("remarks", sa.Text(), nullable=True),
            sa.Column("metadata_json", sa.JSON(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        )
        op.create_index(
            "ix_evidence_approval_history_approval_request_id",
            "evidence_approval_history",
            ["approval_request_id"],
        )
        op.create_index("ix_evidence_approval_history_created_at", "evidence_approval_history", ["created_at"])

    if "evidence_export_packages" not in existing:
        op.create_table(
            "evidence_export_packages",
            sa.Column("id", sa.String(length=36), primary_key=True),
            sa.Column(
                "approval_request_id",
                sa.String(length=36),
                sa.ForeignKey("evidence_approval_requests.id"),
                nullable=False,
                unique=True,
            ),
            sa.Column("evidence_id", sa.String(length=36), sa.ForeignKey("evidence_items.id"), nullable=False),
            sa.Column("prison_id", sa.String(length=36), sa.ForeignKey("prisons.id"), nullable=True),
            sa.Column("package_filename", sa.String(length=255), nullable=False),
            sa.Column("storage_key", sa.String(length=255), nullable=False),
            sa.Column("package_sha256", sa.String(length=64), nullable=False),
            sa.Column("package_size_bytes", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("manifest_json", sa.JSON(), nullable=True),
            sa.Column("download_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("last_downloaded_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("last_downloaded_by_id", sa.String(length=36), sa.ForeignKey("users.id"), nullable=True),
            sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        )
        op.create_index(
            "ix_evidence_export_packages_approval_request_id",
            "evidence_export_packages",
            ["approval_request_id"],
        )
        op.create_index("ix_evidence_export_packages_evidence_id", "evidence_export_packages", ["evidence_id"])
        op.create_index("ix_evidence_export_packages_prison_id", "evidence_export_packages", ["prison_id"])


def downgrade() -> None:
    op.drop_table("evidence_export_packages")
    op.drop_table("evidence_approval_history")
    op.drop_table("evidence_approval_requests")
    op.drop_table("evidence_approval_policies")
