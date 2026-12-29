"""Add transcript_corrections table and search indexes.

Revision ID: 20261229_phase12
Revises: 20261229_phase11
Create Date: 2026-12-29
"""

from alembic import op
import sqlalchemy as sa

revision = "20261229_phase12"
down_revision = "20261229_phase11"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    existing = set(insp.get_table_names())

    if "transcript_corrections" not in existing:
        op.create_table(
            "transcript_corrections",
            sa.Column("id", sa.String(length=36), primary_key=True),
            sa.Column("segment_id", sa.String(length=36), sa.ForeignKey("transcript_segments.id"), nullable=False),
            sa.Column("version_number", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("original_text", sa.Text(), nullable=False),
            sa.Column("corrected_text", sa.Text(), nullable=False),
            sa.Column("reason", sa.Text(), nullable=False, server_default=""),
            sa.Column("editor_id", sa.String(length=36), sa.ForeignKey("users.id"), nullable=True),
            sa.Column("editor_name", sa.String(length=120), nullable=False, server_default="Officer"),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        )
        op.create_index("ix_transcript_corrections_segment_id", "transcript_corrections", ["segment_id"])
        op.create_index("ix_transcript_corrections_created_at", "transcript_corrections", ["created_at"])


def downgrade() -> None:
    op.drop_table("transcript_corrections")
