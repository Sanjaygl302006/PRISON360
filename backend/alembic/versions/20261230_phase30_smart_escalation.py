"""Phase 30: Smart Alert Escalation rules and Alert SLA tracking columns.

Revision ID: 20261230_phase30_smart_escalation
Revises: 20261230_phase29_state_command
Create Date: 2026-12-30
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "20261230_phase30_smart_escalation"
down_revision = "20261230_phase29_state_command"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    alert_cols = {c["name"] for c in insp.get_columns("alerts")}
    with op.batch_alter_table("alerts") as batch:
        if "escalation_level" not in alert_cols:
            batch.add_column(sa.Column("escalation_level", sa.Integer(), nullable=False, server_default="1"))
        if "sla_deadline_at" not in alert_cols:
            batch.add_column(sa.Column("sla_deadline_at", sa.DateTime(timezone=True), nullable=True))
        if "sla_breached" not in alert_cols:
            batch.add_column(sa.Column("sla_breached", sa.Boolean(), nullable=False, server_default=sa.false()))

    if not insp.has_table("alert_escalation_rules"):
        op.create_table(
            "alert_escalation_rules",
            sa.Column("id", sa.String(length=36), primary_key=True),
            sa.Column("name", sa.String(length=120), nullable=False),
            sa.Column("prison_id", sa.String(length=36), sa.ForeignKey("prisons.id"), nullable=True),
            sa.Column("priority", sa.String(length=20), nullable=False, server_default="HIGH"),
            sa.Column("category_code", sa.String(length=50), nullable=True),
            sa.Column("escalation_level", sa.Integer(), nullable=False, server_default="2"),
            sa.Column("target_role_code", sa.String(length=40), nullable=False, server_default="SUPERVISOR"),
            sa.Column("sla_minutes", sa.Integer(), nullable=False, server_default="30"),
            sa.Column("reminder_interval_minutes", sa.Integer(), nullable=False, server_default="15"),
            sa.Column("is_enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("created_by_id", sa.String(length=36), sa.ForeignKey("users.id"), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        )


def downgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    if insp.has_table("alert_escalation_rules"):
        op.drop_table("alert_escalation_rules")
    alert_cols = {c["name"] for c in insp.get_columns("alerts")}
    with op.batch_alter_table("alerts") as batch:
        if "sla_breached" in alert_cols:
            batch.drop_column("sla_breached")
        if "sla_deadline_at" in alert_cols:
            batch.drop_column("sla_deadline_at")
        if "escalation_level" in alert_cols:
            batch.drop_column("escalation_level")
