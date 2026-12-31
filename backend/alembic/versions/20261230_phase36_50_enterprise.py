"""Add Phases 36-50 enterprise upgrade tables.

Revision ID: 20261230_phase36_50
Revises: 20261230_phase29
Create Date: 2026-12-30
"""

from alembic import op
import sqlalchemy as sa

revision = "20261230_phase36_50"
down_revision = "20261230_phase29"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    existing = set(insp.get_table_names())

    if "conversation_graph_nodes" not in existing:
        op.create_table(
            "conversation_graph_nodes",
            sa.Column("id", sa.String(length=36), primary_key=True),
            sa.Column("recording_id", sa.String(length=36), sa.ForeignKey("recordings.id"), nullable=False),
            sa.Column("prison_id", sa.String(length=36), sa.ForeignKey("prisons.id"), nullable=True),
            sa.Column("node_type", sa.String(length=40), nullable=False),
            sa.Column("label", sa.String(length=200), nullable=False),
            sa.Column("language", sa.String(length=20), nullable=False, server_default="en"),
            sa.Column("source_segment_id", sa.String(length=36), sa.ForeignKey("transcript_segments.id"), nullable=True),
            sa.Column("timestamp_sec", sa.Float(), nullable=False, server_default="0"),
            sa.Column("confidence", sa.Float(), nullable=False, server_default="0.7"),
            sa.Column("uncertainty_note", sa.Text(), nullable=True),
            sa.Column("metadata_json", sa.JSON(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        )

    if "conversation_graph_edges" not in existing:
        op.create_table(
            "conversation_graph_edges",
            sa.Column("id", sa.String(length=36), primary_key=True),
            sa.Column("recording_id", sa.String(length=36), sa.ForeignKey("recordings.id"), nullable=False),
            sa.Column("prison_id", sa.String(length=36), sa.ForeignKey("prisons.id"), nullable=True),
            sa.Column("source_node_id", sa.String(length=36), sa.ForeignKey("conversation_graph_nodes.id"), nullable=False),
            sa.Column("target_node_id", sa.String(length=36), sa.ForeignKey("conversation_graph_nodes.id"), nullable=False),
            sa.Column("relation_type", sa.String(length=60), nullable=False),
            sa.Column("source_segment_id", sa.String(length=36), nullable=True),
            sa.Column("timestamp_sec", sa.Float(), nullable=False, server_default="0"),
            sa.Column("confidence", sa.Float(), nullable=False, server_default="0.7"),
            sa.Column("provenance", sa.String(length=160), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        )

    if "transcript_correction_reviews" not in existing:
        op.create_table(
            "transcript_correction_reviews",
            sa.Column("id", sa.String(length=36), primary_key=True),
            sa.Column("correction_id", sa.String(length=36), sa.ForeignKey("transcript_corrections.id"), nullable=False),
            sa.Column("recording_id", sa.String(length=36), sa.ForeignKey("recordings.id"), nullable=False),
            sa.Column("prison_id", sa.String(length=36), sa.ForeignKey("prisons.id"), nullable=True),
            sa.Column("status", sa.String(length=30), nullable=False, server_default="APPROVED"),
            sa.Column("reviewer_id", sa.String(length=36), sa.ForeignKey("users.id"), nullable=False),
            sa.Column("reviewer_name", sa.String(length=120), nullable=True),
            sa.Column("remarks", sa.Text(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        )

    if "audio_quality_reports" not in existing:
        op.create_table(
            "audio_quality_reports",
            sa.Column("id", sa.String(length=36), primary_key=True),
            sa.Column("recording_id", sa.String(length=36), sa.ForeignKey("recordings.id"), nullable=False),
            sa.Column("prison_id", sa.String(length=36), sa.ForeignKey("prisons.id"), nullable=True),
            sa.Column("quality_classification", sa.String(length=40), nullable=False, server_default="GOOD"),
            sa.Column("duration_seconds", sa.Float(), nullable=False, server_default="0"),
            sa.Column("sample_rate_hz", sa.Integer(), nullable=True),
            sa.Column("channels", sa.Integer(), nullable=True),
            sa.Column("rms_level", sa.Float(), nullable=False, server_default="0"),
            sa.Column("peak_level", sa.Float(), nullable=False, server_default="0"),
            sa.Column("clipping_ratio", sa.Float(), nullable=False, server_default="0"),
            sa.Column("silence_ratio", sa.Float(), nullable=False, server_default="0"),
            sa.Column("issues", sa.JSON(), nullable=True),
            sa.Column("affected_timestamps", sa.JSON(), nullable=True),
            sa.Column("suggested_action", sa.Text(), nullable=True),
            sa.Column("measurement_limitations", sa.Text(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        )

    if "officer_tasks" not in existing:
        op.create_table(
            "officer_tasks",
            sa.Column("id", sa.String(length=36), primary_key=True),
            sa.Column("task_code", sa.String(length=40), nullable=False, unique=True),
            sa.Column("prison_id", sa.String(length=36), sa.ForeignKey("prisons.id"), nullable=True),
            sa.Column("category", sa.String(length=50), nullable=False),
            sa.Column("title", sa.String(length=200), nullable=False),
            sa.Column("description", sa.Text(), nullable=True),
            sa.Column("priority", sa.String(length=20), nullable=False, server_default="MEDIUM"),
            sa.Column("status", sa.String(length=30), nullable=False, server_default="OPEN"),
            sa.Column("resource_type", sa.String(length=40), nullable=False, server_default="RECORDING"),
            sa.Column("resource_id", sa.String(length=36), nullable=True),
            sa.Column("assigned_to_id", sa.String(length=36), sa.ForeignKey("users.id"), nullable=True),
            sa.Column("assigned_to_name", sa.String(length=120), nullable=True),
            sa.Column("created_by_id", sa.String(length=36), sa.ForeignKey("users.id"), nullable=False),
            sa.Column("created_by_name", sa.String(length=120), nullable=True),
            sa.Column("due_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("completion_remarks", sa.Text(), nullable=True),
            sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        )

    if "officer_task_history" not in existing:
        op.create_table(
            "officer_task_history",
            sa.Column("id", sa.String(length=36), primary_key=True),
            sa.Column("task_id", sa.String(length=36), sa.ForeignKey("officer_tasks.id"), nullable=False),
            sa.Column("actor_id", sa.String(length=36), sa.ForeignKey("users.id"), nullable=True),
            sa.Column("actor_name", sa.String(length=120), nullable=True),
            sa.Column("action", sa.String(length=50), nullable=False),
            sa.Column("remarks", sa.Text(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        )

    if "generated_case_summaries" not in existing:
        op.create_table(
            "generated_case_summaries",
            sa.Column("id", sa.String(length=36), primary_key=True),
            sa.Column("recording_id", sa.String(length=36), sa.ForeignKey("recordings.id"), nullable=False),
            sa.Column("prison_id", sa.String(length=36), sa.ForeignKey("prisons.id"), nullable=True),
            sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("language", sa.String(length=20), nullable=False, server_default="en"),
            sa.Column("summary_text", sa.Text(), nullable=False),
            sa.Column("topics", sa.JSON(), nullable=True),
            sa.Column("source_citations", sa.JSON(), nullable=True),
            sa.Column("uncertainties", sa.JSON(), nullable=True),
            sa.Column("status", sa.String(length=30), nullable=False, server_default="DRAFT"),
            sa.Column("created_by_id", sa.String(length=36), sa.ForeignKey("users.id"), nullable=True),
            sa.Column("approved_by_id", sa.String(length=36), sa.ForeignKey("users.id"), nullable=True),
            sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        )

    if "model_evaluation_runs" not in existing:
        op.create_table(
            "model_evaluation_runs",
            sa.Column("id", sa.String(length=36), primary_key=True),
            sa.Column("model_domain", sa.String(length=40), nullable=False),
            sa.Column("model_name", sa.String(length=120), nullable=False),
            sa.Column("model_version", sa.String(length=40), nullable=False),
            sa.Column("dataset_version", sa.String(length=60), nullable=True),
            sa.Column("accuracy", sa.Float(), nullable=False, server_default="0"),
            sa.Column("macro_f1", sa.Float(), nullable=False, server_default="0"),
            sa.Column("avg_latency_ms", sa.Float(), nullable=False, server_default="0"),
            sa.Column("per_language_metrics", sa.JSON(), nullable=True),
            sa.Column("confusion_matrix", sa.JSON(), nullable=True),
            sa.Column("executed_by_id", sa.String(length=36), sa.ForeignKey("users.id"), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        )

    if "offline_sync_jobs" not in existing:
        op.create_table(
            "offline_sync_jobs",
            sa.Column("id", sa.String(length=36), primary_key=True),
            sa.Column("prison_id", sa.String(length=36), sa.ForeignKey("prisons.id"), nullable=True),
            sa.Column("idempotency_key", sa.String(length=120), nullable=False, unique=True),
            sa.Column("operation_type", sa.String(length=60), nullable=False),
            sa.Column("payload_json", sa.JSON(), nullable=True),
            sa.Column("payload_sha256", sa.String(length=64), nullable=False),
            sa.Column("status", sa.String(length=30), nullable=False, server_default="PENDING_SYNC"),
            sa.Column("submitted_by_id", sa.String(length=36), sa.ForeignKey("users.id"), nullable=False),
            sa.Column("client_timestamp", sa.DateTime(timezone=True), nullable=False),
            sa.Column("synced_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        )

    if "offline_sync_conflicts" not in existing:
        op.create_table(
            "offline_sync_conflicts",
            sa.Column("id", sa.String(length=36), primary_key=True),
            sa.Column("sync_job_id", sa.String(length=36), sa.ForeignKey("offline_sync_jobs.id"), nullable=False),
            sa.Column("conflict_reason", sa.Text(), nullable=False),
            sa.Column("resolution_status", sa.String(length=30), nullable=False, server_default="OPEN"),
            sa.Column("resolved_by_id", sa.String(length=36), sa.ForeignKey("users.id"), nullable=True),
            sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        )

    if "security_incidents" not in existing:
        op.create_table(
            "security_incidents",
            sa.Column("id", sa.String(length=36), primary_key=True),
            sa.Column("incident_code", sa.String(length=40), nullable=False, unique=True),
            sa.Column("category", sa.String(length=60), nullable=False),
            sa.Column("severity", sa.String(length=20), nullable=False, server_default="MEDIUM"),
            sa.Column("title", sa.String(length=200), nullable=False),
            sa.Column("description", sa.Text(), nullable=True),
            sa.Column("status", sa.String(length=30), nullable=False, server_default="OPEN"),
            sa.Column("assigned_to_id", sa.String(length=36), sa.ForeignKey("users.id"), nullable=True),
            sa.Column("investigation_notes", sa.Text(), nullable=True),
            sa.Column("resolution_summary", sa.Text(), nullable=True),
            sa.Column("related_event_ids", sa.JSON(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        )

    if "data_quality_issues" not in existing:
        op.create_table(
            "data_quality_issues",
            sa.Column("id", sa.String(length=36), primary_key=True),
            sa.Column("issue_type", sa.String(length=60), nullable=False),
            sa.Column("severity", sa.String(length=20), nullable=False, server_default="MEDIUM"),
            sa.Column("resource_type", sa.String(length=40), nullable=False),
            sa.Column("resource_id", sa.String(length=36), nullable=False),
            sa.Column("description", sa.Text(), nullable=False),
            sa.Column("status", sa.String(length=30), nullable=False, server_default="OPEN"),
            sa.Column("detected_at", sa.DateTime(timezone=True), nullable=True),
        )

    if "data_quality_repairs" not in existing:
        op.create_table(
            "data_quality_repairs",
            sa.Column("id", sa.String(length=36), primary_key=True),
            sa.Column("issue_id", sa.String(length=36), sa.ForeignKey("data_quality_issues.id"), nullable=False),
            sa.Column("actor_id", sa.String(length=36), sa.ForeignKey("users.id"), nullable=False),
            sa.Column("action_taken", sa.Text(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        )

    if "training_scenarios" not in existing:
        op.create_table(
            "training_scenarios",
            sa.Column("id", sa.String(length=36), primary_key=True),
            sa.Column("scenario_code", sa.String(length=40), nullable=False, unique=True),
            sa.Column("title", sa.String(length=200), nullable=False),
            sa.Column("category", sa.String(length=60), nullable=False),
            sa.Column("language", sa.String(length=20), nullable=False, server_default="en"),
            sa.Column("synthetic_transcript", sa.Text(), nullable=False),
            sa.Column("expected_guidance", sa.Text(), nullable=True),
            sa.Column("data_classification", sa.String(length=30), nullable=False, server_default="TRAINING_DATA"),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        )

    if "training_sessions" not in existing:
        op.create_table(
            "training_sessions",
            sa.Column("id", sa.String(length=36), primary_key=True),
            sa.Column("scenario_id", sa.String(length=36), sa.ForeignKey("training_scenarios.id"), nullable=False),
            sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id"), nullable=False),
            sa.Column("user_name", sa.String(length=120), nullable=True),
            sa.Column("submitted_response", sa.Text(), nullable=True),
            sa.Column("score", sa.Float(), nullable=False, server_default="0"),
            sa.Column("status", sa.String(length=30), nullable=False, server_default="COMPLETED"),
            sa.Column("data_classification", sa.String(length=30), nullable=False, server_default="TRAINING_DATA"),
            sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        )


def downgrade() -> None:
    for tbl in [
        "training_sessions",
        "training_scenarios",
        "data_quality_repairs",
        "data_quality_issues",
        "security_incidents",
        "offline_sync_conflicts",
        "offline_sync_jobs",
        "model_evaluation_runs",
        "generated_case_summaries",
        "officer_task_history",
        "officer_tasks",
        "audio_quality_reports",
        "transcript_correction_reviews",
        "conversation_graph_edges",
        "conversation_graph_nodes",
    ]:
        op.drop_table(tbl)
