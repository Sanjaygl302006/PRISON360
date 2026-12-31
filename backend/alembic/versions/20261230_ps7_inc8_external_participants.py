"""Add external_participants table (Increment 8).

Revision ID: 20261230_ps7_inc8
Revises: 20261230_phase36_50
Create Date: 2026-12-30
"""

from alembic import op
import sqlalchemy as sa

revision = "20261230_ps7_inc8"
down_revision = "20261230_phase36_50"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    if "external_participants" not in set(insp.get_table_names()):
        op.create_table(
            "external_participants",
            sa.Column("id", sa.String(length=36), primary_key=True),
            sa.Column("participant_code", sa.String(length=40), nullable=False, unique=True),
            sa.Column("prison_id", sa.String(length=36), sa.ForeignKey("prisons.id"), nullable=True),
            sa.Column("recording_id", sa.String(length=36), sa.ForeignKey("recordings.id"), nullable=True),
            sa.Column("speaker_label", sa.String(length=80), nullable=False, server_default="Unknown Participant"),
            sa.Column("participant_type", sa.String(length=40), nullable=False, server_default="UNKNOWN_PARTICIPANT"),
            sa.Column("display_name", sa.String(length=160), nullable=True),
            sa.Column("relationship_or_role", sa.String(length=120), nullable=True),
            sa.Column("verification_status", sa.String(length=30), nullable=False, server_default="UNVERIFIED"),
            sa.Column("verification_notes", sa.Text(), nullable=True),
            sa.Column("verified_by_id", sa.String(length=36), sa.ForeignKey("users.id"), nullable=True),
            sa.Column("verified_by_name", sa.String(length=120), nullable=True),
            sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("voice_identification_used", sa.Boolean(), nullable=False, server_default=sa.text("false")),
            sa.Column("created_by_id", sa.String(length=36), sa.ForeignKey("users.id"), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        )


def downgrade() -> None:
    op.drop_table("external_participants")
