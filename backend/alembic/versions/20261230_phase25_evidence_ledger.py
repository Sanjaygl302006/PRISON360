"""Add Phase 25 tamper-evident evidence ledger, checkpoints, signing keys, and custody transfers.

Revision ID: 20261230_phase25
Revises: 20261230_phase24
Create Date: 2026-12-30
"""

from alembic import op
import sqlalchemy as sa

revision = "20261230_phase25"
down_revision = "20261230_phase24"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    existing = set(insp.get_table_names())

    if "evidence_ledger_events" not in existing:
        op.create_table(
            "evidence_ledger_events",
            sa.Column("id", sa.String(length=36), primary_key=True),
            sa.Column("ledger_scope", sa.String(length=80), nullable=False, server_default="global"),
            sa.Column("sequence_number", sa.Integer(), nullable=False),
            sa.Column("evidence_id", sa.String(length=36), sa.ForeignKey("evidence_items.id"), nullable=False),
            sa.Column("event_type", sa.String(length=40), nullable=False),
            sa.Column("actor_id", sa.String(length=36), sa.ForeignKey("users.id"), nullable=True),
            sa.Column("prison_id", sa.String(length=36), sa.ForeignKey("prisons.id"), nullable=True),
            sa.Column("event_timestamp", sa.String(length=40), nullable=False),
            sa.Column("previous_event_hash", sa.String(length=64), nullable=False),
            sa.Column("current_event_hash", sa.String(length=64), nullable=False, unique=True),
            sa.Column("content_hash", sa.String(length=64), nullable=True),
            sa.Column("metadata_hash", sa.String(length=64), nullable=False),
            sa.Column("schema_version", sa.String(length=20), nullable=False, server_default="1.0"),
            sa.Column("signature_metadata", sa.JSON(), nullable=True),
            sa.Column("payload_snapshot", sa.JSON(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
            sa.UniqueConstraint("ledger_scope", "sequence_number", name="uq_ledger_scope_seq"),
        )
        op.create_index("ix_evidence_ledger_events_evidence_id", "evidence_ledger_events", ["evidence_id"])
        op.create_index("ix_evidence_ledger_events_prison_id", "evidence_ledger_events", ["prison_id"])

    if "evidence_signing_keys" not in existing:
        op.create_table(
            "evidence_signing_keys",
            sa.Column("id", sa.String(length=36), primary_key=True),
            sa.Column("key_id", sa.String(length=80), nullable=False, unique=True),
            sa.Column("algorithm", sa.String(length=30), nullable=False, server_default="Ed25519"),
            sa.Column("public_key_pem", sa.Text(), nullable=False),
            sa.Column("is_active", sa.Boolean(), nullable=False, server_default="1"),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("retired_at", sa.DateTime(timezone=True), nullable=True),
        )

    if "evidence_ledger_checkpoints" not in existing:
        op.create_table(
            "evidence_ledger_checkpoints",
            sa.Column("id", sa.String(length=36), primary_key=True),
            sa.Column("ledger_scope", sa.String(length=80), nullable=False, server_default="global"),
            sa.Column("highest_sequence", sa.Integer(), nullable=False),
            sa.Column("latest_event_hash", sa.String(length=64), nullable=False),
            sa.Column("key_id", sa.String(length=80), nullable=False),
            sa.Column("signature_algorithm", sa.String(length=30), nullable=False, server_default="Ed25519"),
            sa.Column("signature", sa.Text(), nullable=False),
            sa.Column("created_by_id", sa.String(length=36), sa.ForeignKey("users.id"), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        )

    if "evidence_custody_transfers" not in existing:
        op.create_table(
            "evidence_custody_transfers",
            sa.Column("id", sa.String(length=36), primary_key=True),
            sa.Column("evidence_id", sa.String(length=36), sa.ForeignKey("evidence_items.id"), nullable=False),
            sa.Column("prison_id", sa.String(length=36), sa.ForeignKey("prisons.id"), nullable=True),
            sa.Column("from_custodian_id", sa.String(length=36), sa.ForeignKey("users.id"), nullable=True),
            sa.Column("to_custodian_id", sa.String(length=36), sa.ForeignKey("users.id"), nullable=False),
            sa.Column("reason", sa.Text(), nullable=False),
            sa.Column("status", sa.String(length=20), nullable=False, server_default="PENDING"),
            sa.Column("remarks", sa.Text(), nullable=False, server_default=""),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("responded_at", sa.DateTime(timezone=True), nullable=True),
        )

    if "evidence_verification_runs" not in existing:
        op.create_table(
            "evidence_verification_runs",
            sa.Column("id", sa.String(length=36), primary_key=True),
            sa.Column("evidence_id", sa.String(length=36), sa.ForeignKey("evidence_items.id"), nullable=True),
            sa.Column("outcome", sa.String(length=40), nullable=False),
            sa.Column("details", sa.JSON(), nullable=True),
            sa.Column("checked_by_id", sa.String(length=36), sa.ForeignKey("users.id"), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        )


def downgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    existing = set(insp.get_table_names())
    for tbl in (
        "evidence_verification_runs",
        "evidence_custody_transfers",
        "evidence_ledger_checkpoints",
        "evidence_signing_keys",
        "evidence_ledger_events",
    ):
        if tbl in existing:
            op.drop_table(tbl)
