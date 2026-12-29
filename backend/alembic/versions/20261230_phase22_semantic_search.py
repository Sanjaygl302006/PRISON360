"""Add transcript_embeddings and embedding_jobs tables for Phase 22 semantic search.

Revision ID: 20261230_phase22
Revises: 20261230_phase21
Create Date: 2026-12-30
"""

from alembic import op
import sqlalchemy as sa

revision = "20261230_phase22"
down_revision = "20261230_phase21"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    existing = set(insp.get_table_names())

    if "transcript_embeddings" not in existing:
        op.create_table(
            "transcript_embeddings",
            sa.Column("id", sa.String(length=36), primary_key=True),
            sa.Column("segment_id", sa.String(length=36), sa.ForeignKey("transcript_segments.id"), nullable=False),
            sa.Column("recording_id", sa.String(length=36), sa.ForeignKey("recordings.id"), nullable=True),
            sa.Column("live_session_id", sa.String(length=36), sa.ForeignKey("live_sessions.id"), nullable=True),
            sa.Column("prison_id", sa.String(length=36), sa.ForeignKey("prisons.id"), nullable=True),
            sa.Column("content_hash", sa.String(length=64), nullable=False),
            sa.Column("model_name", sa.String(length=120), nullable=False),
            sa.Column("model_version", sa.String(length=40), nullable=False, server_default="1.0.0"),
            sa.Column("dimensions", sa.Integer(), nullable=False, server_default="256"),
            sa.Column("status", sa.String(length=20), nullable=False, server_default="PENDING"),
            sa.Column("error_message", sa.Text(), nullable=False, server_default=""),
            sa.Column("embedding_vector", sa.JSON(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        )
        op.create_index("ix_transcript_embeddings_segment_id", "transcript_embeddings", ["segment_id"])
        op.create_index("ix_transcript_embeddings_recording_id", "transcript_embeddings", ["recording_id"])
        op.create_index("ix_transcript_embeddings_prison_id", "transcript_embeddings", ["prison_id"])
        op.create_index("ix_transcript_embeddings_model_name", "transcript_embeddings", ["model_name"])
        op.create_index("ix_transcript_embeddings_status", "transcript_embeddings", ["status"])

    if "embedding_jobs" not in existing:
        op.create_table(
            "embedding_jobs",
            sa.Column("id", sa.String(length=36), primary_key=True),
            sa.Column("job_type", sa.String(length=30), nullable=False, server_default="INDEX_MISSING"),
            sa.Column("model_name", sa.String(length=120), nullable=False),
            sa.Column("status", sa.String(length=20), nullable=False, server_default="PENDING"),
            sa.Column("total_segments", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("processed_segments", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("failed_segments", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("error_message", sa.Text(), nullable=False, server_default=""),
            sa.Column("requested_by_id", sa.String(length=36), sa.ForeignKey("users.id"), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        )
        op.create_index("ix_embedding_jobs_status", "embedding_jobs", ["status"])
        op.create_index("ix_embedding_jobs_created_at", "embedding_jobs", ["created_at"])


def downgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    existing = set(insp.get_table_names())
    if "embedding_jobs" in existing:
        op.drop_table("embedding_jobs")
    if "transcript_embeddings" in existing:
        op.drop_table("transcript_embeddings")
