"""Add UnifiedEvent table for synchronized audio-video event correlation.

Revision ID: 20261230_unified_intelligence
Revises: 20261230_video_cctv_intelligence
Create Date: 2026-12-30
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "20261230_unified_intelligence"
down_revision = "20261230_video_cctv_intelligence"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    if not insp.has_table("unified_events"):
        op.create_table(
            "unified_events",
            sa.Column("id", sa.String(length=36), primary_key=True),
            sa.Column("event_code", sa.String(length=40), unique=True, nullable=False),
            sa.Column("prison_id", sa.String(length=36), sa.ForeignKey("prisons.id"), nullable=True),
            sa.Column("camera_id", sa.String(length=36), sa.ForeignKey("camera_feeds.id"), nullable=True),
            sa.Column("recording_id", sa.String(length=36), sa.ForeignKey("recordings.id"), nullable=False),
            sa.Column("audio_detection_id", sa.String(length=36), sa.ForeignKey("detections.id"), nullable=False),
            sa.Column("visual_event_id", sa.String(length=36), sa.ForeignKey("visual_events.id"), nullable=False),
            sa.Column("audio_timestamp_sec", sa.Float(), nullable=False, server_default="0"),
            sa.Column("video_timestamp_sec", sa.Float(), nullable=False, server_default="0"),
            sa.Column("window_sec", sa.Float(), nullable=False, server_default="5"),
            sa.Column("audio_category", sa.String(length=60), nullable=False, server_default=""),
            sa.Column("visual_category", sa.String(length=60), nullable=False, server_default=""),
            sa.Column("audio_confidence", sa.Float(), nullable=True),
            sa.Column("visual_confidence", sa.Float(), nullable=True),
            sa.Column("correlation_explanation", sa.Text(), nullable=False, server_default=""),
            sa.Column("review_status", sa.String(length=30), nullable=False, server_default="PENDING_REVIEW"),
            sa.Column("reviewer_remarks", sa.Text(), nullable=False, server_default=""),
            sa.Column("reviewed_by_id", sa.String(length=36), sa.ForeignKey("users.id"), nullable=True),
            sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        )


def downgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    if insp.has_table("unified_events"):
        op.drop_table("unified_events")
