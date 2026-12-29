"""Add Phase 21 explainable AI provenance columns to detections.

Revision ID: 20261230_phase21
Revises: 20261229_phase12
Create Date: 2026-12-30
"""

from alembic import op
import sqlalchemy as sa

revision = "20261230_phase21"
down_revision = "20261229_phase12"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    if "detections" not in set(insp.get_table_names()):
        return
    existing_cols = {c["name"] for c in insp.get_columns("detections")}
    with op.batch_alter_table("detections") as batch_op:
        if "matched_rule_ids" not in existing_cols:
            batch_op.add_column(sa.Column("matched_rule_ids", sa.JSON(), nullable=True))
        if "model_version" not in existing_cols:
            batch_op.add_column(sa.Column("model_version", sa.String(length=80), nullable=True, server_default="1.0.0"))
        if "language_id_version" not in existing_cols:
            batch_op.add_column(sa.Column("language_id_version", sa.String(length=40), nullable=True, server_default="lid-script-v1"))
        if "explanation_details" not in existing_cols:
            batch_op.add_column(sa.Column("explanation_details", sa.JSON(), nullable=True))


def downgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    if "detections" not in set(insp.get_table_names()):
        return
    existing_cols = {c["name"] for c in insp.get_columns("detections")}
    with op.batch_alter_table("detections") as batch_op:
        for col in ("explanation_details", "language_id_version", "model_version", "matched_rule_ids"):
            if col in existing_cols:
                batch_op.drop_column(col)
