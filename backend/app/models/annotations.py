"""SQLAlchemy ORM models for the PRISON360 Human Annotation Workspace.

Keeps annotation workflow records completely isolated from production
recordings, alerts, incidents, and model detection logic.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import List, Optional

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


def _uuid() -> str:
    return str(uuid.uuid4())


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class AnnotationSample(Base):
    """Single conversation segment queued for human contextual annotation."""

    __tablename__ = "annotation_samples"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    sample_id: Mapped[str] = mapped_column(String(80), unique=True, index=True, nullable=False)
    conversation_id: Mapped[str] = mapped_column(String(80), index=True, nullable=False)
    segment_id: Mapped[str] = mapped_column(String(80), nullable=False)
    language: Mapped[str] = mapped_column(String(20), default="unknown", index=True)  # kn | hi | en | kn-en | hi-en | unknown
    original_text: Mapped[str] = mapped_column(Text, nullable=False)
    translated_text: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    context_before: Mapped[str] = mapped_column(Text, default="")
    context_after: Mapped[str] = mapped_column(Text, default="")
    source_type: Mapped[str] = mapped_column(String(50), default="MANUALLY_ANNOTATED_AUTHORISED", index=True)
    consent_status: Mapped[str] = mapped_column(String(40), default="AUTHORISED_CONSENTED")
    license: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    provenance_ref: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    dataset_version: Mapped[str] = mapped_column(String(40), default="2.0.0")
    is_legal_privileged: Mapped[bool] = mapped_column(Boolean, default=False)

    # Workflow & adjudication state
    adjudication_status: Mapped[str] = mapped_column(
        String(30), default="OPEN", index=True
    )  # OPEN | AGREED | DISAGREEMENT | ADJUDICATED
    final_primary_label: Mapped[Optional[str]] = mapped_column(String(60), nullable=True)
    final_context_type: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    adjudicated_by_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("users.id"), nullable=True)
    adjudicator_anon_id: Mapped[Optional[str]] = mapped_column(String(60), nullable=True)
    adjudication_note: Mapped[str] = mapped_column(Text, default="")
    adjudicated_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    created_by_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    entries: Mapped[List["AnnotationEntry"]] = relationship(
        "AnnotationEntry", back_populates="sample", cascade="all, delete-orphan"
    )


class AnnotationEntry(Base):
    """Single annotator's Pass 1 or independent blind Pass 2 annotation."""

    __tablename__ = "annotation_entries"
    __table_args__ = (
        UniqueConstraint("sample_ref_id", "annotator_user_id", name="uq_sample_annotator"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    sample_ref_id: Mapped[str] = mapped_column(String(36), ForeignKey("annotation_samples.id"), nullable=False, index=True)
    annotator_user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), nullable=False, index=True)
    annotator_anon_id: Mapped[str] = mapped_column(String(60), nullable=False)
    pass_number: Mapped[int] = mapped_column(Integer, default=1)  # 1 | 2
    primary_label: Mapped[str] = mapped_column(String(60), nullable=False)
    secondary_labels: Mapped[list] = mapped_column(JSON, default=list)
    context_type: Mapped[str] = mapped_column(String(40), nullable=False)
    confidence: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    evidence_span: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="DRAFT", index=True)  # DRAFT | SUBMITTED
    submitted_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)

    sample: Mapped["AnnotationSample"] = relationship("AnnotationSample", back_populates="entries")

