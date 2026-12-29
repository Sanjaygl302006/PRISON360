"""Initial schema and Phase 4 performance/isolation indexes (non-destructive).

Revision ID: 0001_initial
Revises:
Create Date: 2026-12-29
"""

from __future__ import annotations

from alembic import op
from sqlalchemy import text

from app.core.database import Base
from app.models import entities  # noqa: F401

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    Base.metadata.create_all(bind=bind, checkfirst=True)
    index_statements = [
        "CREATE INDEX IF NOT EXISTS ix_recordings_created_at ON recordings (created_at)",
        "CREATE INDEX IF NOT EXISTS ix_detections_created_at ON detections (created_at)",
        "CREATE INDEX IF NOT EXISTS ix_alerts_detection_id ON alerts (detection_id)",
        "CREATE INDEX IF NOT EXISTS ix_alerts_recording_id ON alerts (recording_id)",
        "CREATE INDEX IF NOT EXISTS ix_alerts_live_session_id ON alerts (live_session_id)",
        "CREATE INDEX IF NOT EXISTS ix_alerts_created_at ON alerts (created_at)",
        "CREATE INDEX IF NOT EXISTS ix_incidents_alert_id ON incidents (alert_id)",
        "CREATE INDEX IF NOT EXISTS ix_incidents_detection_id ON incidents (detection_id)",
        "CREATE INDEX IF NOT EXISTS ix_incidents_recording_id ON incidents (recording_id)",
        "CREATE INDEX IF NOT EXISTS ix_incidents_live_session_id ON incidents (live_session_id)",
        "CREATE INDEX IF NOT EXISTS ix_incidents_created_at ON incidents (created_at)",
    ]
    for stmt in index_statements:
        bind.execute(text(stmt))


def downgrade() -> None:
    # Non-destructive downgrade: only drop Phase 4 secondary indexes, never drop operational tables.
    bind = op.get_bind()
    for idx_name in (
        "ix_incidents_created_at",
        "ix_incidents_live_session_id",
        "ix_incidents_recording_id",
        "ix_incidents_detection_id",
        "ix_incidents_alert_id",
        "ix_alerts_created_at",
        "ix_alerts_live_session_id",
        "ix_alerts_recording_id",
        "ix_alerts_detection_id",
        "ix_detections_created_at",
        "ix_recordings_created_at",
    ):
        bind.execute(text(f"DROP INDEX IF EXISTS {idx_name}"))
