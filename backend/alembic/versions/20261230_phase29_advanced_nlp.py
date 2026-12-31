"""Add Phase 29 Advanced NLP & Sentiment Intelligence table.

Revision ID: 20261230_phase29
Revises: 20261230_phase28
Create Date: 2026-12-30
"""

from alembic import op
import sqlalchemy as sa

revision = "20261230_phase29"
down_revision = "20261230_phase28"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    existing = set(insp.get_table_names())

    if "transcript_nlp_analyses" not in existing:
        op.create_table(
            "transcript_nlp_analyses",
            sa.Column("id", sa.String(length=36), primary_key=True),
            sa.Column("segment_id", sa.String(length=36), sa.ForeignKey("transcript_segments.id"), nullable=True),
            sa.Column("recording_id", sa.String(length=36), sa.ForeignKey("recordings.id"), nullable=True),
            sa.Column("prison_id", sa.String(length=36), sa.ForeignKey("prisons.id"), nullable=True),
            sa.Column("original_text", sa.Text(), nullable=False),
            sa.Column("language", sa.String(length=20), nullable=False, server_default="en"),
            sa.Column("language_type", sa.String(length=30), nullable=False, server_default="MONOLINGUAL"),
            sa.Column("sentiment", sa.String(length=20), nullable=False, server_default="NEUTRAL"),
            sa.Column("sentiment_confidence", sa.Float(), nullable=False, server_default="0"),
            sa.Column("emotions", sa.JSON(), nullable=True),
            sa.Column("intent", sa.String(length=60), nullable=False, server_default="GENERAL_CONVERSATION"),
            sa.Column("negation_detected", sa.Boolean(), nullable=False, server_default=sa.text("false")),
            sa.Column("reported_speech", sa.Boolean(), nullable=False, server_default=sa.text("false")),
            sa.Column("hypothetical_expression", sa.Boolean(), nullable=False, server_default=sa.text("false")),
            sa.Column("normal_language", sa.Boolean(), nullable=False, server_default=sa.text("true")),
            sa.Column("context_category", sa.String(length=60), nullable=False, server_default="NORMAL_CONVERSATION"),
            sa.Column("explanation", sa.Text(), nullable=True),
            sa.Column("uncertainty_reason", sa.Text(), nullable=True),
            sa.Column("model_name", sa.String(length=120), nullable=False, server_default="multilingual-lexical-contextual-v1"),
            sa.Column("model_version", sa.String(length=40), nullable=False, server_default="29.1.0"),
            sa.Column("processing_ms", sa.Float(), nullable=False, server_default="0"),
            sa.Column("review_status", sa.String(length=30), nullable=False, server_default="AUTO_ANALYZED"),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        )
        for col in ["segment_id", "recording_id", "prison_id", "language", "sentiment", "intent", "created_at"]:
            op.create_index(f"ix_transcript_nlp_analyses_{col}", "transcript_nlp_analyses", [col])


def downgrade() -> None:
    op.drop_table("transcript_nlp_analyses")
