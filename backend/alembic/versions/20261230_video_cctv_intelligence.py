"""Add CameraFeed and VisualEvent tables for CCTV & Video Intelligence.

Revision ID: 20261230_video_cctv_intelligence
Revises: 20261230_phase30_smart_escalation
Create Date: 2026-12-30
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "20261230_video_cctv_intelligence"
down_revision = "20261230_phase30_smart_escalation"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    if not insp.has_table("camera_feeds"):
        op.create_table(
            "camera_feeds",
            sa.Column("id", sa.String(length=36), primary_key=True),
            sa.Column("camera_code", sa.String(length=40), unique=True, nullable=False),
            sa.Column("name", sa.String(length=160), nullable=False),
            sa.Column("prison_id", sa.String(length=36), sa.ForeignKey("prisons.id"), nullable=True),
            sa.Column("location_area", sa.String(length=160), nullable=False, server_default=""),
            sa.Column("stream_type", sa.String(length=30), nullable=False, server_default="TEST_FEED"),
            sa.Column("encrypted_stream_uri", sa.Text(), nullable=False, server_default=""),
            sa.Column("authorization_ref", sa.String(length=120), nullable=False),
            sa.Column("status", sa.String(length=30), nullable=False, server_default="OFFLINE"),
            sa.Column("resolution", sa.String(length=32), nullable=False, server_default=""),
            sa.Column("fps", sa.Float(), nullable=True),
            sa.Column("retention_days", sa.Integer(), nullable=False, server_default="90"),
            sa.Column("is_enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("created_by_id", sa.String(length=36), sa.ForeignKey("users.id"), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        )
    if not insp.has_table("visual_events"):
        op.create_table(
            "visual_events",
            sa.Column("id", sa.String(length=36), primary_key=True),
            sa.Column("event_code", sa.String(length=40), unique=True, nullable=False),
            sa.Column("prison_id", sa.String(length=36), sa.ForeignKey("prisons.id"), nullable=True),
            sa.Column("camera_id", sa.String(length=36), sa.ForeignKey("camera_feeds.id"), nullable=True),
            sa.Column("recording_id", sa.String(length=36), sa.ForeignKey("recordings.id"), nullable=True),
            sa.Column("event_category", sa.String(length=50), nullable=False),
            sa.Column("severity", sa.String(length=20), nullable=False, server_default="MEDIUM"),
            sa.Column("start_time_sec", sa.Float(), nullable=False, server_default="0"),
            sa.Column("end_time_sec", sa.Float(), nullable=False, server_default="0"),
            sa.Column("model_name", sa.String(length=80), nullable=False, server_default="opencv-motion-safety-v1"),
            sa.Column("model_version", sa.String(length=32), nullable=False, server_default="1.0.0"),
            sa.Column("confidence", sa.Float(), nullable=True),
            sa.Column("evidence_frame_key", sa.String(length=255), nullable=True),
            sa.Column("explanation", sa.Text(), nullable=False, server_default=""),
            sa.Column("review_status", sa.String(length=30), nullable=False, server_default="PENDING_REVIEW"),
            sa.Column("reviewer_remarks", sa.Text(), nullable=False, server_default=""),
            sa.Column("reviewed_by_id", sa.String(length=36), sa.ForeignKey("users.id"), nullable=True),
            sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("incident_id", sa.String(length=36), sa.ForeignKey("incidents.id"), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        )


def downgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    if insp.has_table("visual_events"):
        op.drop_table("visual_events")
    if insp.has_table("camera_feeds"):
        op.drop_table("camera_feeds")
