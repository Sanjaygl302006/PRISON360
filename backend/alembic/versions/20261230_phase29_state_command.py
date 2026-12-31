"""Phase 29: Add verified geographic and operational metadata columns to prisons.

Revision ID: 20261230_phase29_state_command
Revises: 20261230_ps7_inc8
Create Date: 2026-12-30
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "20261230_phase29_state_command"
down_revision = "20261230_ps7_inc8"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    cols = {c["name"] for c in insp.get_columns("prisons")}
    with op.batch_alter_table("prisons") as batch:
        if "district" not in cols:
            batch.add_column(sa.Column("district", sa.String(length=100), nullable=False, server_default=""))
        if "state" not in cols:
            batch.add_column(sa.Column("state", sa.String(length=100), nullable=False, server_default="Karnataka"))
        if "operational_status" not in cols:
            batch.add_column(sa.Column("operational_status", sa.String(length=32), nullable=False, server_default="ONLINE"))


def downgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    cols = {c["name"] for c in insp.get_columns("prisons")}
    with op.batch_alter_table("prisons") as batch:
        if "operational_status" in cols:
            batch.drop_column("operational_status")
        if "state" in cols:
            batch.drop_column("state")
        if "district" in cols:
            batch.drop_column("district")
