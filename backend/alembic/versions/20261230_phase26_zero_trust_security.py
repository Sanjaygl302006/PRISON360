"""Add Phase 26 Zero-Trust Security, MFA, sessions, refresh tokens, and security events.

Revision ID: 20261230_phase26
Revises: 20261230_phase25
Create Date: 2026-12-30
"""

from alembic import op
import sqlalchemy as sa

revision = "20261230_phase26"
down_revision = "20261230_phase25"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    existing = set(insp.get_table_names())

    if "user_mfa_settings" not in existing:
        op.create_table(
            "user_mfa_settings",
            sa.Column("id", sa.String(length=36), primary_key=True),
            sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id"), nullable=False, unique=True),
            sa.Column("encrypted_secret", sa.Text(), nullable=False),
            sa.Column("is_enabled", sa.Boolean(), nullable=False, server_default="0"),
            sa.Column("enrolled_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        )

    if "recovery_codes" not in existing:
        op.create_table(
            "recovery_codes",
            sa.Column("id", sa.String(length=36), primary_key=True),
            sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id"), nullable=False),
            sa.Column("code_hash", sa.String(length=64), nullable=False),
            sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        )
        op.create_index("ix_recovery_codes_user_id", "recovery_codes", ["user_id"])

    if "user_sessions" not in existing:
        op.create_table(
            "user_sessions",
            sa.Column("id", sa.String(length=36), primary_key=True),
            sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id"), nullable=False),
            sa.Column("status", sa.String(length=20), nullable=False, server_default="ACTIVE"),
            sa.Column("device_summary", sa.String(length=160), nullable=False, server_default="Web Browser"),
            sa.Column("coarse_network", sa.String(length=64), nullable=False, server_default="unknown"),
            sa.Column("last_activity_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("revocation_reason", sa.String(length=120), nullable=False, server_default=""),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        )
        op.create_index("ix_user_sessions_user_id", "user_sessions", ["user_id"])

    if "refresh_token_families" not in existing:
        op.create_table(
            "refresh_token_families",
            sa.Column("id", sa.String(length=36), primary_key=True),
            sa.Column("family_id", sa.String(length=36), nullable=False),
            sa.Column("session_id", sa.String(length=36), sa.ForeignKey("user_sessions.id"), nullable=False),
            sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id"), nullable=False),
            sa.Column("token_hash", sa.String(length=64), nullable=False, unique=True),
            sa.Column("is_revoked", sa.Boolean(), nullable=False, server_default="0"),
            sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        )

    if "security_events" not in existing:
        op.create_table(
            "security_events",
            sa.Column("id", sa.String(length=36), primary_key=True),
            sa.Column("event_type", sa.String(length=60), nullable=False),
            sa.Column("severity", sa.String(length=20), nullable=False, server_default="MEDIUM"),
            sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id"), nullable=True),
            sa.Column("coarse_network", sa.String(length=64), nullable=False, server_default="unknown"),
            sa.Column("details", sa.JSON(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        )

    if "authentication_attempts" not in existing:
        op.create_table(
            "authentication_attempts",
            sa.Column("id", sa.String(length=36), primary_key=True),
            sa.Column("email_hash", sa.String(length=64), nullable=False),
            sa.Column("coarse_network", sa.String(length=64), nullable=False, server_default="unknown"),
            sa.Column("success", sa.Boolean(), nullable=False, server_default="0"),
            sa.Column("failure_reason", sa.String(length=80), nullable=False, server_default=""),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        )

    if "reauthentication_records" not in existing:
        op.create_table(
            "reauthentication_records",
            sa.Column("id", sa.String(length=36), primary_key=True),
            sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id"), nullable=False),
            sa.Column("method", sa.String(length=30), nullable=False, server_default="PASSWORD"),
            sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        )


def downgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    existing = set(insp.get_table_names())
    for tbl in (
        "reauthentication_records",
        "authentication_attempts",
        "security_events",
        "refresh_token_families",
        "user_sessions",
        "recovery_codes",
        "user_mfa_settings",
    ):
        if tbl in existing:
            op.drop_table(tbl)
