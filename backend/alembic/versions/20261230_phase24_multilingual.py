"""Add Phase 24 code-mixed language identification columns to transcript_segments.

Revision ID: 20261230_phase24
Revises: 20261230_phase23
Create Date: 2026-12-30
"""

from alembic import op
import sqlalchemy as sa

revision = "20261230_phase24"
down_revision = "20261230_phase23"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    if "transcript_segments" not in set(insp.get_table_names()):
        return
    existing = {c["name"] for c in insp.get_columns("transcript_segments")}
    with op.batch_alter_table("transcript_segments") as batch_op:
        if "language_confidence" not in existing:
            batch_op.add_column(sa.Column("language_confidence", sa.Float(), nullable=True))
        if "language_identification_method" not in existing:
            batch_op.add_column(sa.Column("language_identification_method", sa.String(length=60), nullable=True, server_default="unicode-script+lexical-lid"))
        if "is_code_mixed" not in existing:
            batch_op.add_column(sa.Column("is_code_mixed", sa.Boolean(), nullable=True, server_default="0"))
        if "language_transition_metadata" not in existing:
            batch_op.add_column(sa.Column("language_transition_metadata", sa.JSON(), nullable=True))
        if "language_model_version" not in existing:
            batch_op.add_column(sa.Column("language_model_version", sa.String(length=40), nullable=True, server_default="lid-codemix-v2"))


def downgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    if "transcript_segments" not in set(insp.get_table_names()):
        return
    existing = {c["name"] for c in insp.get_columns("transcript_segments")}
    with op.batch_alter_table("transcript_segments") as batch_op:
        for col in (
            "language_model_version",
            "language_transition_metadata",
            "is_code_mixed",
            "language_identification_method",
            "language_confidence",
        ):
            if col in existing:
                batch_op.drop_column(col)
