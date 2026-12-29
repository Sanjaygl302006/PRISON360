"""Add evidence_items and evidence_custody_events tables (and merge heads).

Revision ID: 20261229_phase11
Revises: 0001_initial, 770b52415bb3
Create Date: 2026-12-29
"""

from alembic import op
import sqlalchemy as sa

revision = "20261229_phase11"
down_revision = ("0001_initial", "770b52415bb3")
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    existing = set(insp.get_table_names())

    if "evidence_items" not in existing:
        op.create_table(
            "evidence_items",
            sa.Column("id", sa.String(length=36), primary_key=True),
            sa.Column("evidence_code", sa.String(length=40), nullable=False),
            sa.Column("title", sa.String(length=200), nullable=False),
            sa.Column("evidence_type", sa.String(length=40), nullable=False, server_default="AUDIO"),
            sa.Column("source_label", sa.String(length=160), nullable=False, server_default="Authorised Facility Source"),
            sa.Column("incident_id", sa.String(length=36), sa.ForeignKey("incidents.id"), nullable=True),
            sa.Column("recording_id", sa.String(length=36), sa.ForeignKey("recordings.id"), nullable=True),
            sa.Column("prison_id", sa.String(length=36), sa.ForeignKey("prisons.id"), nullable=True),
            sa.Column("storage_key", sa.String(length=255), nullable=False),
            sa.Column("original_filename", sa.String(length=255), nullable=False),
            sa.Column("content_type", sa.String(length=100), nullable=False, server_default="application/octet-stream"),
            sa.Column("file_size_bytes", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("sha256_checksum", sa.String(length=64), nullable=False),
            sa.Column("uploaded_by_id", sa.String(length=36), sa.ForeignKey("users.id"), nullable=True),
            sa.Column("legal_hold", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("retention_days", sa.Integer(), nullable=False, server_default="365"),
            sa.Column("status", sa.String(length=30), nullable=False, server_default="STORED"),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        )
        op.create_index("ix_evidence_items_evidence_code", "evidence_items", ["evidence_code"], unique=True)
        op.create_index("ix_evidence_items_incident_id", "evidence_items", ["incident_id"])
        op.create_index("ix_evidence_items_prison_id", "evidence_items", ["prison_id"])
        op.create_index("ix_evidence_items_created_at", "evidence_items", ["created_at"])

    if "evidence_custody_events" not in existing:
        op.create_table(
            "evidence_custody_events",
            sa.Column("id", sa.String(length=36), primary_key=True),
            sa.Column("evidence_id", sa.String(length=36), sa.ForeignKey("evidence_items.id"), nullable=False),
            sa.Column("actor_id", sa.String(length=36), sa.ForeignKey("users.id"), nullable=True),
            sa.Column("actor_name", sa.String(length=120), nullable=False, server_default="System"),
            sa.Column("action", sa.String(length=60), nullable=False),
            sa.Column("purpose", sa.Text(), nullable=False, server_default=""),
            sa.Column("source_or_destination", sa.String(length=160), nullable=False, server_default=""),
            sa.Column("checksum_sha256", sa.String(length=64), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        )
        op.create_index("ix_evidence_custody_events_evidence_id", "evidence_custody_events", ["evidence_id"])
        op.create_index("ix_evidence_custody_events_action", "evidence_custody_events", ["action"])
        op.create_index("ix_evidence_custody_events_created_at", "evidence_custody_events", ["created_at"])


def downgrade() -> None:
    op.drop_table("evidence_custody_events")
    op.drop_table("evidence_items")
