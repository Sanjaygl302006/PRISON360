"""Add speaker_segments, speaker_corrections, and diarization_jobs tables for Phase 23.

Revision ID: 20261230_phase23
Revises: 20261230_phase22
Create Date: 2026-12-30
"""

from alembic import op
import sqlalchemy as sa

revision = "20261230_phase23"
down_revision = "20261230_phase22"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    existing = set(insp.get_table_names())

    if "speaker_segments" not in existing:
        op.create_table(
            "speaker_segments",
            sa.Column("id", sa.String(length=36), primary_key=True),
            sa.Column("recording_id", sa.String(length=36), sa.ForeignKey("recordings.id"), nullable=False),
            sa.Column("transcript_segment_id", sa.String(length=36), sa.ForeignKey("transcript_segments.id"), nullable=True),
            sa.Column("speaker_label", sa.String(length=60), nullable=False, server_default="Speaker Unknown"),
            sa.Column("start_time_sec", sa.Float(), nullable=False, server_default="0.0"),
            sa.Column("end_time_sec", sa.Float(), nullable=False, server_default="0.0"),
            sa.Column("language_code", sa.String(length=20), nullable=False, server_default="und"),
            sa.Column("transcription_confidence", sa.Float(), nullable=True),
            sa.Column("diarization_confidence", sa.Float(), nullable=True),
            sa.Column("is_overlap", sa.Boolean(), nullable=False, server_default="0"),
            sa.Column("is_uncertain", sa.Boolean(), nullable=False, server_default="1"),
            sa.Column("processing_status", sa.String(length=30), nullable=False, server_default="COMPLETED"),
            sa.Column("model_version", sa.String(length=80), nullable=False, server_default="acoustic-agglomerative-v1"),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        )
        op.create_index("ix_speaker_segments_recording_id", "speaker_segments", ["recording_id"])
        op.create_index("ix_speaker_segments_transcript_segment_id", "speaker_segments", ["transcript_segment_id"])

    if "speaker_corrections" not in existing:
        op.create_table(
            "speaker_corrections",
            sa.Column("id", sa.String(length=36), primary_key=True),
            sa.Column("recording_id", sa.String(length=36), sa.ForeignKey("recordings.id"), nullable=False),
            sa.Column("speaker_segment_id", sa.String(length=36), sa.ForeignKey("speaker_segments.id"), nullable=True),
            sa.Column("transcript_segment_id", sa.String(length=36), sa.ForeignKey("transcript_segments.id"), nullable=True),
            sa.Column("original_speaker_label", sa.String(length=60), nullable=False),
            sa.Column("corrected_speaker_label", sa.String(length=60), nullable=False),
            sa.Column("action_type", sa.String(length=30), nullable=False, server_default="REASSIGN"),
            sa.Column("reason", sa.Text(), nullable=False, server_default=""),
            sa.Column("officer_id", sa.String(length=36), sa.ForeignKey("users.id"), nullable=True),
            sa.Column("officer_name", sa.String(length=120), nullable=False, server_default="Officer"),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        )
        op.create_index("ix_speaker_corrections_recording_id", "speaker_corrections", ["recording_id"])

    if "diarization_jobs" not in existing:
        op.create_table(
            "diarization_jobs",
            sa.Column("id", sa.String(length=36), primary_key=True),
            sa.Column("recording_id", sa.String(length=36), sa.ForeignKey("recordings.id"), nullable=False),
            sa.Column("model_name", sa.String(length=120), nullable=False),
            sa.Column("status", sa.String(length=20), nullable=False, server_default="PENDING"),
            sa.Column("speaker_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("segment_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("error_message", sa.Text(), nullable=False, server_default=""),
            sa.Column("requested_by_id", sa.String(length=36), sa.ForeignKey("users.id"), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        )
        op.create_index("ix_diarization_jobs_recording_id", "diarization_jobs", ["recording_id"])


def downgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    existing = set(insp.get_table_names())
    for tbl in ("diarization_jobs", "speaker_corrections", "speaker_segments"):
        if tbl in existing:
            op.drop_table(tbl)
