"""SQLAlchemy 2.0 ORM models for PRISON360."""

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


class Role(Base):
    __tablename__ = "roles"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    code: Mapped[str] = mapped_column(String(40), unique=True, index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="")
    permissions: Mapped[list] = mapped_column(JSON, default=list)
    is_system: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    users: Mapped[List["User"]] = relationship("User", back_populates="role")


class Prison(Base):
    __tablename__ = "prisons"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    code: Mapped[str] = mapped_column(String(40), unique=True, index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    location: Mapped[str] = mapped_column(String(200), default="")
    district: Mapped[str] = mapped_column(String(100), default="")
    state: Mapped[str] = mapped_column(String(100), default="Karnataka")
    operational_status: Mapped[str] = mapped_column(String(32), default="ONLINE")
    permissions_config: Mapped[dict] = mapped_column(JSON, default=dict)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    email: Mapped[str] = mapped_column(String(160), unique=True, index=True, nullable=False)
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    badge_number: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    facility: Mapped[str] = mapped_column(String(120), default="Unassigned")
    prison_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("prisons.id"), nullable=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role_id: Mapped[str] = mapped_column(String(36), ForeignKey("roles.id"), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    last_login_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    role: Mapped["Role"] = relationship("Role", back_populates="users")


class Prisoner(Base):
    __tablename__ = "prisoners"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    prisoner_code: Mapped[str] = mapped_column(String(40), unique=True, index=True, nullable=False)
    official_ref: Mapped[str] = mapped_column(String(80), index=True, nullable=False)
    full_name: Mapped[str] = mapped_column(String(160), nullable=False, index=True)
    prison_id: Mapped[str] = mapped_column(String(36), ForeignKey("prisons.id"), nullable=False, index=True)
    block_ward: Mapped[str] = mapped_column(String(80), default="")
    cell_number: Mapped[str] = mapped_column(String(40), default="")
    photo_url: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    age: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    gender: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    admission_date: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)  # ISO YYYY-MM-DD
    record_status: Mapped[str] = mapped_column(
        String(30), default="ACTIVE", index=True
    )  # ACTIVE | TRANSFERRED | RELEASED | ARCHIVED
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    calling_allowed: Mapped[bool] = mapped_column(Boolean, default=True)
    calling_restriction_reason: Mapped[str] = mapped_column(Text, default="")
    admin_notes: Mapped[str] = mapped_column(Text, default="")
    created_by_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)

    prison: Mapped["Prison"] = relationship("Prison")
    contacts: Mapped[List["ApprovedContact"]] = relationship(
        "ApprovedContact", back_populates="prisoner", cascade="all, delete-orphan"
    )
    history_events: Mapped[List["PrisonerHistoryEvent"]] = relationship(
        "PrisonerHistoryEvent", back_populates="prisoner", cascade="all, delete-orphan"
    )


class ApprovedContact(Base):
    __tablename__ = "approved_contacts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    contact_code: Mapped[str] = mapped_column(String(40), unique=True, index=True, nullable=False)
    prisoner_id: Mapped[str] = mapped_column(String(36), ForeignKey("prisoners.id"), nullable=False, index=True)
    contact_name: Mapped[str] = mapped_column(String(160), nullable=False)
    relationship_type: Mapped[str] = mapped_column(String(80), nullable=False)
    verified_reference: Mapped[str] = mapped_column(String(160), default="")
    is_legal_privileged: Mapped[bool] = mapped_column(Boolean, default=False)
    approval_status: Mapped[str] = mapped_column(
        String(30), default="PENDING", index=True
    )  # PENDING | APPROVED | SUSPENDED | REVOKED
    calling_permission_status: Mapped[str] = mapped_column(
        String(30), default="RESTRICTED"
    )  # ALLOWED | RESTRICTED | BLOCKED
    verification_date: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    authorising_officer_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("users.id"), nullable=True)
    authorising_officer_name: Mapped[str] = mapped_column(String(120), default="")
    notes: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)

    prisoner: Mapped["Prisoner"] = relationship("Prisoner", back_populates="contacts")


class PrisonerHistoryEvent(Base):
    __tablename__ = "prisoner_history_events"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    prisoner_id: Mapped[str] = mapped_column(String(36), ForeignKey("prisoners.id"), nullable=False, index=True)
    actor_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("users.id"), nullable=True)
    actor_email: Mapped[str] = mapped_column(String(160), default="system@prison360.local")
    actor_role: Mapped[str] = mapped_column(String(40), default="SYSTEM")
    event_type: Mapped[str] = mapped_column(String(60), nullable=False)
    summary: Mapped[str] = mapped_column(String(255), nullable=False)
    previous_values: Mapped[dict] = mapped_column(JSON, default=dict)
    new_values: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, index=True)

    prisoner: Mapped["Prisoner"] = relationship("Prisoner", back_populates="history_events")


class AudioSource(Base):
    __tablename__ = "audio_sources"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    code: Mapped[str] = mapped_column(String(50), unique=True, index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    source_type: Mapped[str] = mapped_column(String(40), default="BROWSER_MIC_CONSENTED")
    facility_zone: Mapped[str] = mapped_column(String(120), default="")
    prison_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("prisons.id"), nullable=True, index=True)
    adapter_type: Mapped[str] = mapped_column(String(50), default="web_media_devices")
    endpoint_uri: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    authorisation_ref: Mapped[str] = mapped_column(String(120), default="DEMO-AUTH-PENDING")
    is_authorised: Mapped[bool] = mapped_column(Boolean, default=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    health_status: Mapped[str] = mapped_column(String(30), default="READY")  # READY | ACTIVE | OFFLINE | DEGRADED
    last_heartbeat_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class Recording(Base):
    __tablename__ = "recordings"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    reference_code: Mapped[str] = mapped_column(String(40), unique=True, index=True, nullable=False)
    title: Mapped[str] = mapped_column(String(180), nullable=False)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    storage_key: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    content_type: Mapped[str] = mapped_column(String(80), default="audio/wav")
    file_size_bytes: Mapped[int] = mapped_column(Integer, default=0)
    duration_seconds: Mapped[float] = mapped_column(Float, default=0.0)
    sample_rate: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    channels: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    integrity_hash_sha256: Mapped[str] = mapped_column(String(64), default="")
    facility_zone: Mapped[str] = mapped_column(String(120), default="Visitor Wing A")
    prison_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("prisons.id"), nullable=True, index=True)
    prisoner_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("prisoners.id"), nullable=True, index=True)
    contact_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("approved_contacts.id"), nullable=True)
    source_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("audio_sources.id"), nullable=True)
    participant_label: Mapped[str] = mapped_column(String(160), default="Unverified Participants (Call Booth)")
    consent_status: Mapped[str] = mapped_column(String(40), default="AUTHORISED_RECORDING")
    processing_status: Mapped[str] = mapped_column(
        String(30), default="UPLOADED"
    )  # UPLOADED | PROCESSING | COMPLETED | TRANSCRIPTION_PENDING | FAILED
    processing_note: Mapped[str] = mapped_column(Text, default="")
    asr_engine_used: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    detected_languages: Mapped[list] = mapped_column(JSON, default=list)
    waveform_peaks: Mapped[list] = mapped_column(JSON, default=list)
    is_demo_data: Mapped[bool] = mapped_column(Boolean, default=False)
    retention_days: Mapped[int] = mapped_column(Integer, default=365)
    uploaded_by_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("users.id"), nullable=True)
    recorded_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, index=True)
    analyzed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    segments: Mapped[List["TranscriptSegment"]] = relationship(
        "TranscriptSegment", back_populates="recording", cascade="all, delete-orphan"
    )
    detections: Mapped[List["Detection"]] = relationship(
        "Detection", back_populates="recording", cascade="all, delete-orphan"
    )
    evidence_notes: Mapped[List["EvidenceNote"]] = relationship(
        "EvidenceNote", back_populates="recording", cascade="all, delete-orphan"
    )


class LiveSession(Base):
    __tablename__ = "live_sessions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    session_code: Mapped[str] = mapped_column(String(40), unique=True, index=True, nullable=False)
    source_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("audio_sources.id"), nullable=True)
    prison_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("prisons.id"), nullable=True, index=True)
    prisoner_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("prisoners.id"), nullable=True, index=True)
    contact_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("approved_contacts.id"), nullable=True)
    operator_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("users.id"), nullable=True)
    status: Mapped[str] = mapped_column(
        String(30), default="WAITING"
    )  # WAITING | CONNECTING | RECEIVING | PROCESSING | INTERRUPTED | STOPPED
    consent_confirmed: Mapped[bool] = mapped_column(Boolean, default=False)
    notes: Mapped[str] = mapped_column(Text, default="")
    duration_seconds: Mapped[float] = mapped_column(Float, default=0.0)
    chunks_received: Mapped[int] = mapped_column(Integer, default=0)
    bytes_received: Mapped[int] = mapped_column(Integer, default=0)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    ended_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    is_demo_data: Mapped[bool] = mapped_column(Boolean, default=False)

    segments: Mapped[List["TranscriptSegment"]] = relationship(
        "TranscriptSegment", back_populates="live_session", cascade="all, delete-orphan"
    )


class TranscriptSegment(Base):
    __tablename__ = "transcript_segments"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    recording_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("recordings.id"), nullable=True, index=True)
    live_session_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("live_sessions.id"), nullable=True, index=True)
    segment_index: Mapped[int] = mapped_column(Integer, default=0)
    start_time_sec: Mapped[float] = mapped_column(Float, default=0.0)
    end_time_sec: Mapped[float] = mapped_column(Float, default=0.0)
    speaker_label: Mapped[str] = mapped_column(String(60), default="Speaker Unknown")
    speaker_uncertainty: Mapped[bool] = mapped_column(Boolean, default=True)
    language_code: Mapped[str] = mapped_column(String(20), default="und")  # kn | en | hi | ta | te | ml | kn-en | hi-en | ... | und
    language_label: Mapped[str] = mapped_column(String(60), default="Undetermined")
    source_language_code: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    language_confidence: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    language_identification_method: Mapped[str] = mapped_column(String(60), default="unicode-script+lexical-lid")
    is_code_mixed: Mapped[bool] = mapped_column(Boolean, default=False)
    language_transition_metadata: Mapped[dict] = mapped_column(JSON, default=dict)
    language_model_version: Mapped[str] = mapped_column(String(40), default="lid-codemix-v2")
    text_mode: Mapped[str] = mapped_column(String(30), default="ORIGINAL")  # ORIGINAL | ENGLISH_TRANSLATION | UNCERTAIN
    text: Mapped[str] = mapped_column(Text, nullable=False)
    translated_text: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    asr_confidence: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    is_flagged: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    recording: Mapped[Optional["Recording"]] = relationship("Recording", back_populates="segments")
    live_session: Mapped[Optional["LiveSession"]] = relationship("LiveSession", back_populates="segments")
    corrections: Mapped[List["TranscriptCorrection"]] = relationship(
        "TranscriptCorrection", back_populates="segment", cascade="all, delete-orphan"
    )


class TranscriptCorrection(Base):
    """Append-only manual correction versions preserving original AI transcript text."""

    __tablename__ = "transcript_corrections"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    segment_id: Mapped[str] = mapped_column(String(36), ForeignKey("transcript_segments.id"), nullable=False, index=True)
    version_number: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    original_text: Mapped[str] = mapped_column(Text, nullable=False)
    corrected_text: Mapped[str] = mapped_column(Text, nullable=False)
    reason: Mapped[str] = mapped_column(Text, default="")
    editor_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("users.id"), nullable=True)
    editor_name: Mapped[str] = mapped_column(String(120), default="Officer")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, index=True)

    segment: Mapped["TranscriptSegment"] = relationship("TranscriptSegment", back_populates="corrections")


class TranscriptEmbedding(Base):
    """Separate vector storage linked to original transcript segments (never alters evidence)."""

    __tablename__ = "transcript_embeddings"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    segment_id: Mapped[str] = mapped_column(String(36), ForeignKey("transcript_segments.id"), nullable=False, index=True)
    recording_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("recordings.id"), nullable=True, index=True)
    live_session_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("live_sessions.id"), nullable=True, index=True)
    prison_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("prisons.id"), nullable=True, index=True)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    model_name: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    model_version: Mapped[str] = mapped_column(String(40), default="1.0.0")
    dimensions: Mapped[int] = mapped_column(Integer, default=256)
    status: Mapped[str] = mapped_column(String(20), default="PENDING", index=True)  # PENDING | PROCESSING | COMPLETED | FAILED | OUTDATED
    error_message: Mapped[str] = mapped_column(Text, default="")
    embedding_vector: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)


class EmbeddingJob(Base):
    """Tracks batch embedding and re-indexing jobs without blocking live ASR."""

    __tablename__ = "embedding_jobs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    job_type: Mapped[str] = mapped_column(String(30), default="INDEX_MISSING")  # INDEX_MISSING | REINDEX_ALL
    model_name: Mapped[str] = mapped_column(String(120), nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="PENDING", index=True)  # PENDING | PROCESSING | COMPLETED | FAILED
    total_segments: Mapped[int] = mapped_column(Integer, default=0)
    processed_segments: Mapped[int] = mapped_column(Integer, default=0)
    failed_segments: Mapped[int] = mapped_column(Integer, default=0)
    error_message: Mapped[str] = mapped_column(Text, default="")
    requested_by_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, index=True)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)


class SpeakerSegment(Base):
    """Anonymous recording-scoped speaker diarization intervals aligned to transcript segments."""

    __tablename__ = "speaker_segments"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    recording_id: Mapped[str] = mapped_column(String(36), ForeignKey("recordings.id"), nullable=False, index=True)
    transcript_segment_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("transcript_segments.id"), nullable=True, index=True)
    speaker_label: Mapped[str] = mapped_column(String(60), default="Speaker Unknown", index=True)
    start_time_sec: Mapped[float] = mapped_column(Float, default=0.0)
    end_time_sec: Mapped[float] = mapped_column(Float, default=0.0)
    language_code: Mapped[str] = mapped_column(String(20), default="und")
    transcription_confidence: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    diarization_confidence: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    is_overlap: Mapped[bool] = mapped_column(Boolean, default=False)
    is_uncertain: Mapped[bool] = mapped_column(Boolean, default=True)
    processing_status: Mapped[str] = mapped_column(String(30), default="COMPLETED")
    model_version: Mapped[str] = mapped_column(String(80), default="acoustic-agglomerative-v1")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class SpeakerCorrection(Base):
    """Append-only manual speaker corrections preserving original diarization output."""

    __tablename__ = "speaker_corrections"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    recording_id: Mapped[str] = mapped_column(String(36), ForeignKey("recordings.id"), nullable=False, index=True)
    speaker_segment_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("speaker_segments.id"), nullable=True, index=True)
    transcript_segment_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("transcript_segments.id"), nullable=True, index=True)
    original_speaker_label: Mapped[str] = mapped_column(String(60), nullable=False)
    corrected_speaker_label: Mapped[str] = mapped_column(String(60), nullable=False)
    action_type: Mapped[str] = mapped_column(String(30), default="REASSIGN")  # REASSIGN | MARK_UNKNOWN | MERGE | SPLIT
    reason: Mapped[str] = mapped_column(Text, default="")
    officer_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("users.id"), nullable=True)
    officer_name: Mapped[str] = mapped_column(String(120), default="Officer")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, index=True)


class DiarizationJob(Base):
    """Tracks speaker diarization processing jobs per recording."""

    __tablename__ = "diarization_jobs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    recording_id: Mapped[str] = mapped_column(String(36), ForeignKey("recordings.id"), nullable=False, index=True)
    model_name: Mapped[str] = mapped_column(String(120), nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="PENDING", index=True)  # PENDING | PROCESSING | COMPLETED | FAILED
    speaker_count: Mapped[int] = mapped_column(Integer, default=0)
    segment_count: Mapped[int] = mapped_column(Integer, default=0)
    error_message: Mapped[str] = mapped_column(Text, default="")
    requested_by_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, index=True)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)


class EvidenceLedgerEvent(Base):
    """Append-only cryptographic hash-chain event for evidence lifecycle traceability."""

    __tablename__ = "evidence_ledger_events"
    __table_args__ = (UniqueConstraint("ledger_scope", "sequence_number", name="uq_ledger_scope_seq"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    ledger_scope: Mapped[str] = mapped_column(String(80), default="global", index=True)
    sequence_number: Mapped[int] = mapped_column(Integer, nullable=False)
    evidence_id: Mapped[str] = mapped_column(String(36), ForeignKey("evidence_items.id"), nullable=False, index=True)
    event_type: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    actor_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("users.id"), nullable=True)
    prison_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("prisons.id"), nullable=True, index=True)
    event_timestamp: Mapped[str] = mapped_column(String(40), nullable=False)
    previous_event_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    current_event_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True, index=True)
    content_hash: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    metadata_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    schema_version: Mapped[str] = mapped_column(String(20), default="1.0")
    signature_metadata: Mapped[dict] = mapped_column(JSON, default=dict)
    payload_snapshot: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, index=True)


class EvidenceSigningKey(Base):
    """Historical public keys preserved for independent verification (private keys NEVER stored here)."""

    __tablename__ = "evidence_signing_keys"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    key_id: Mapped[str] = mapped_column(String(80), unique=True, index=True, nullable=False)
    algorithm: Mapped[str] = mapped_column(String(30), default="Ed25519")
    public_key_pem: Mapped[str] = mapped_column(Text, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    retired_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)


class EvidenceLedgerCheckpoint(Base):
    """Periodically signed Ed25519 checkpoint over the evidence ledger hash chain."""

    __tablename__ = "evidence_ledger_checkpoints"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    ledger_scope: Mapped[str] = mapped_column(String(80), default="global", index=True)
    highest_sequence: Mapped[int] = mapped_column(Integer, nullable=False)
    latest_event_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    key_id: Mapped[str] = mapped_column(String(80), nullable=False)
    signature_algorithm: Mapped[str] = mapped_column(String(30), default="Ed25519")
    signature: Mapped[str] = mapped_column(Text, nullable=False)
    created_by_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, index=True)


class EvidenceCustodyTransfer(Base):
    """Two-party custody transfer workflow with acceptance/rejection."""

    __tablename__ = "evidence_custody_transfers"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    evidence_id: Mapped[str] = mapped_column(String(36), ForeignKey("evidence_items.id"), nullable=False, index=True)
    prison_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("prisons.id"), nullable=True, index=True)
    from_custodian_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("users.id"), nullable=True)
    to_custodian_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="PENDING", index=True)  # PENDING | ACCEPTED | REJECTED
    remarks: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, index=True)
    responded_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)


class EvidenceVerificationRun(Base):
    """Separate verification history records (never alters original evidence)."""

    __tablename__ = "evidence_verification_runs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    evidence_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("evidence_items.id"), nullable=True, index=True)
    outcome: Mapped[str] = mapped_column(String(40), nullable=False)  # VERIFIED | HASH_MISMATCH | CHAIN_BROKEN | SIGNATURE_INVALID | CHECKPOINT_MISSING | EVIDENCE_MISSING | VERIFICATION_INCOMPLETE
    details: Mapped[dict] = mapped_column(JSON, default=dict)
    checked_by_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, index=True)


class UserMfaSetting(Base):
    """Encrypted RFC 6238 TOTP MFA configuration per user (never stores plaintext secrets)."""

    __tablename__ = "user_mfa_settings"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), unique=True, nullable=False, index=True)
    encrypted_secret: Mapped[str] = mapped_column(Text, nullable=False)
    is_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    enrolled_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)


class RecoveryCode(Base):
    """Single-use SHA-256 hashed MFA recovery codes (never stores plaintext codes)."""

    __tablename__ = "recovery_codes"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), nullable=False, index=True)
    code_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    used_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class UserSession(Base):
    """Tracked authenticated user sessions with idle timeout and revocation."""

    __tablename__ = "user_sessions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(20), default="ACTIVE", index=True)  # ACTIVE | REVOKED | EXPIRED
    device_summary: Mapped[str] = mapped_column(String(160), default="Web Browser")
    coarse_network: Mapped[str] = mapped_column(String(64), default="unknown")
    last_activity_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    revocation_reason: Mapped[str] = mapped_column(String(120), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, index=True)


class RefreshTokenFamily(Base):
    """Refresh-token rotation chain with reuse detection."""

    __tablename__ = "refresh_token_families"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    family_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    session_id: Mapped[str] = mapped_column(String(36), ForeignKey("user_sessions.id"), nullable=False, index=True)
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), nullable=False, index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    is_revoked: Mapped[bool] = mapped_column(Boolean, default=False)
    used_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class SecurityEvent(Base):
    """Detected security events for authorized administrator review."""

    __tablename__ = "security_events"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    event_type: Mapped[str] = mapped_column(String(60), nullable=False, index=True)
    severity: Mapped[str] = mapped_column(String(20), default="MEDIUM", index=True)
    user_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("users.id"), nullable=True, index=True)
    coarse_network: Mapped[str] = mapped_column(String(64), default="unknown")
    details: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, index=True)


class AuthenticationAttempt(Base):
    """Records login & MFA verification outcomes for lockout & brute-force detection."""

    __tablename__ = "authentication_attempts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    email_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    coarse_network: Mapped[str] = mapped_column(String(64), default="unknown")
    success: Mapped[bool] = mapped_column(Boolean, default=False)
    failure_reason: Mapped[str] = mapped_column(String(80), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, index=True)


class ReauthenticationRecord(Base):
    """Short-lived step-up reauthentication record for sensitive operations."""

    __tablename__ = "reauthentication_records"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), nullable=False, index=True)
    method: Mapped[str] = mapped_column(String(30), default="PASSWORD")  # PASSWORD | TOTP
    verified_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class DetectionCategory(Base):
    __tablename__ = "detection_categories"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    code: Mapped[str] = mapped_column(String(50), unique=True, index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="")
    default_priority: Mapped[str] = mapped_column(String(20), default="MEDIUM")  # CRITICAL | HIGH | MEDIUM | LOW | INFO
    auto_incident_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    is_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class DetectionConfigVersion(Base):
    __tablename__ = "detection_config_versions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    version_number: Mapped[int] = mapped_column(Integer, unique=True, nullable=False)
    summary: Mapped[str] = mapped_column(String(255), default="Configuration update")
    created_by_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class DetectionRule(Base):
    __tablename__ = "detection_rules"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    category_code: Mapped[str] = mapped_column(String(50), ForeignKey("detection_categories.code"), nullable=False)
    language_code: Mapped[str] = mapped_column(String(20), default="multi")
    phrase: Mapped[str] = mapped_column(String(200), nullable=False)
    rule_type: Mapped[str] = mapped_column(String(30), default="INDICATOR_PHRASE")  # INDICATOR_PHRASE | CONTEXT_MODIFIER | EXCLUSION
    weight: Mapped[float] = mapped_column(Float, default=0.5)
    requires_context: Mapped[bool] = mapped_column(Boolean, default=True)
    is_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    version: Mapped[int] = mapped_column(Integer, default=1)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class Detection(Base):
    __tablename__ = "detections"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    recording_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("recordings.id"), nullable=True, index=True)
    live_session_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("live_sessions.id"), nullable=True, index=True)
    segment_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("transcript_segments.id"), nullable=True)
    category_code: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    category_name: Mapped[str] = mapped_column(String(120), nullable=False)
    priority: Mapped[str] = mapped_column(String(20), default="MEDIUM")
    context_classification: Mapped[str] = mapped_column(
        String(40), default="DIRECT_INDICATOR"
    )  # DIRECT_INDICATOR | REPORTED_SPEECH | HYPOTHETICAL | ROUTINE_CONTEXT
    transcript_excerpt: Mapped[str] = mapped_column(Text, nullable=False)
    surrounding_context: Mapped[str] = mapped_column(Text, default="")
    english_translation: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    start_time_sec: Mapped[float] = mapped_column(Float, default=0.0)
    end_time_sec: Mapped[float] = mapped_column(Float, default=0.0)
    language_code: Mapped[str] = mapped_column(String(20), default="und")
    confidence: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    evidence_strength: Mapped[str] = mapped_column(String(40), default="RULE_BASED_SCORE")
    explanation: Mapped[str] = mapped_column(Text, default="")
    matched_signals: Mapped[list] = mapped_column(JSON, default=list)
    matched_rule_ids: Mapped[list] = mapped_column(JSON, default=list)
    model_name: Mapped[str] = mapped_column(String(80), default="contextual-rules-v1")
    model_version: Mapped[str] = mapped_column(String(80), default="1.0.0")
    language_id_version: Mapped[str] = mapped_column(String(40), default="lid-script-v1")
    config_version: Mapped[int] = mapped_column(Integer, default=1)
    explanation_details: Mapped[dict] = mapped_column(JSON, default=dict)
    review_status: Mapped[str] = mapped_column(String(30), default="PENDING_REVIEW")
    is_demo_data: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, index=True)

    recording: Mapped[Optional["Recording"]] = relationship("Recording", back_populates="detections")


class Alert(Base):
    __tablename__ = "alerts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    alert_code: Mapped[str] = mapped_column(String(40), unique=True, index=True, nullable=False)
    detection_id: Mapped[str] = mapped_column(String(36), ForeignKey("detections.id"), nullable=False, index=True)
    recording_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("recordings.id"), nullable=True, index=True)
    live_session_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("live_sessions.id"), nullable=True, index=True)
    category_code: Mapped[str] = mapped_column(String(50), nullable=False)
    category_name: Mapped[str] = mapped_column(String(120), nullable=False)
    priority: Mapped[str] = mapped_column(String(20), default="MEDIUM", index=True)
    status: Mapped[str] = mapped_column(
        String(30), default="NEW", index=True
    )  # NEW | ACKNOWLEDGED | UNDER_REVIEW | ESCALATED | RESOLVED | FALSE_POSITIVE
    summary: Mapped[str] = mapped_column(String(255), nullable=False)
    excerpt: Mapped[str] = mapped_column(Text, default="")
    timestamp_sec: Mapped[float] = mapped_column(Float, default=0.0)
    assigned_to_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("users.id"), nullable=True)
    officer_remarks: Mapped[str] = mapped_column(Text, default="")
    history: Mapped[list] = mapped_column(JSON, default=list)
    acknowledged_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    resolved_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    escalation_level: Mapped[int] = mapped_column(Integer, default=1)
    sla_deadline_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    sla_breached: Mapped[bool] = mapped_column(Boolean, default=False)
    is_demo_data: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, index=True)

    detection: Mapped["Detection"] = relationship("Detection")


class AlertEscalationRule(Base):
    __tablename__ = "alert_escalation_rules"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    prison_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("prisons.id"), nullable=True, index=True)
    priority: Mapped[str] = mapped_column(String(20), default="HIGH", index=True)
    category_code: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    escalation_level: Mapped[int] = mapped_column(Integer, default=2)
    target_role_code: Mapped[str] = mapped_column(String(40), default="SUPERVISOR")
    sla_minutes: Mapped[int] = mapped_column(Integer, default=30)
    reminder_interval_minutes: Mapped[int] = mapped_column(Integer, default=15)
    is_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    created_by_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class Incident(Base):
    __tablename__ = "incidents"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    reference_code: Mapped[str] = mapped_column(String(40), unique=True, index=True, nullable=False)
    alert_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("alerts.id"), nullable=True, index=True)
    detection_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("detections.id"), nullable=True, index=True)
    recording_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("recordings.id"), nullable=True, index=True)
    live_session_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("live_sessions.id"), nullable=True, index=True)
    category_code: Mapped[str] = mapped_column(String(50), nullable=False)
    category_name: Mapped[str] = mapped_column(String(120), nullable=False)
    priority: Mapped[str] = mapped_column(String(20), default="MEDIUM")
    status: Mapped[str] = mapped_column(
        String(30), default="PENDING_REVIEW", index=True
    )  # PENDING_REVIEW | UNDER_INVESTIGATION | ESCALATED | CLOSED_ACTION_TAKEN | CLOSED_NO_ISSUE | FALSE_POSITIVE
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    transcript_excerpt: Mapped[str] = mapped_column(Text, default="")
    start_time_sec: Mapped[float] = mapped_column(Float, default=0.0)
    end_time_sec: Mapped[float] = mapped_column(Float, default=0.0)
    detection_metadata: Mapped[dict] = mapped_column(JSON, default=dict)
    assigned_to_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("users.id"), nullable=True)
    officer_remarks: Mapped[str] = mapped_column(Text, default="")
    review_history: Mapped[list] = mapped_column(JSON, default=list)
    is_auto_generated: Mapped[bool] = mapped_column(Boolean, default=True)
    is_demo_data: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)


class EvidenceNote(Base):
    __tablename__ = "evidence_notes"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    recording_id: Mapped[str] = mapped_column(String(36), ForeignKey("recordings.id"), nullable=False, index=True)
    author_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("users.id"), nullable=True)
    author_name: Mapped[str] = mapped_column(String(120), default="System")
    note: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    recording: Mapped["Recording"] = relationship("Recording", back_populates="evidence_notes")


class EvidenceItem(Base):
    __tablename__ = "evidence_items"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    evidence_code: Mapped[str] = mapped_column(String(40), unique=True, index=True, nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    evidence_type: Mapped[str] = mapped_column(String(40), default="AUDIO")  # AUDIO | DOCUMENT | TRANSCRIPT | IMAGE | LOG
    source_label: Mapped[str] = mapped_column(String(160), default="Authorised Facility Source")
    incident_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("incidents.id"), nullable=True, index=True)
    recording_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("recordings.id"), nullable=True, index=True)
    prison_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("prisons.id"), nullable=True, index=True)
    storage_key: Mapped[str] = mapped_column(String(255), nullable=False)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    content_type: Mapped[str] = mapped_column(String(100), default="application/octet-stream")
    file_size_bytes: Mapped[int] = mapped_column(Integer, default=0)
    sha256_checksum: Mapped[str] = mapped_column(String(64), nullable=False)
    uploaded_by_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("users.id"), nullable=True)
    legal_hold: Mapped[bool] = mapped_column(Boolean, default=False)
    retention_days: Mapped[int] = mapped_column(Integer, default=365)
    status: Mapped[str] = mapped_column(String(30), default="STORED")  # STORED | LEGAL_HOLD | RELEASED | DISPOSED
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, index=True)

    custody_events: Mapped[List["EvidenceCustodyEvent"]] = relationship(
        "EvidenceCustodyEvent", back_populates="evidence", cascade="all, delete-orphan"
    )


class EvidenceCustodyEvent(Base):
    """Append-only chain-of-custody event record for an EvidenceItem."""

    __tablename__ = "evidence_custody_events"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    evidence_id: Mapped[str] = mapped_column(String(36), ForeignKey("evidence_items.id"), nullable=False, index=True)
    actor_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("users.id"), nullable=True)
    actor_name: Mapped[str] = mapped_column(String(120), default="System")
    action: Mapped[str] = mapped_column(String(60), nullable=False, index=True)
    purpose: Mapped[str] = mapped_column(Text, default="")
    source_or_destination: Mapped[str] = mapped_column(String(160), default="")
    checksum_sha256: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, index=True)

    evidence: Mapped["EvidenceItem"] = relationship("EvidenceItem", back_populates="custody_events")


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    actor_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("users.id"), nullable=True)
    actor_email: Mapped[str] = mapped_column(String(160), default="system@prison360.local")
    actor_role: Mapped[str] = mapped_column(String(40), default="SYSTEM")
    action: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    resource_type: Mapped[str] = mapped_column(String(50), nullable=False)
    resource_id: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    details: Mapped[dict] = mapped_column(JSON, default=dict)
    ip_address: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, index=True)


class SystemSetting(Base):
    __tablename__ = "system_settings"

    key: Mapped[str] = mapped_column(String(80), primary_key=True)
    value: Mapped[dict] = mapped_column(JSON, default=dict)
    description: Mapped[str] = mapped_column(String(255), default="")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)


# ==============================================================================
# PRISON VISIT & CONSTABLE ALLOTMENT MODELS
# ==============================================================================


class Visitor(Base):
    __tablename__ = "visitors"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    visitor_code: Mapped[str] = mapped_column(String(40), unique=True, index=True, nullable=False)
    full_name: Mapped[str] = mapped_column(String(160), nullable=False, index=True)
    phone: Mapped[str] = mapped_column(String(30), nullable=False, index=True)
    relationship_type: Mapped[str] = mapped_column(String(80), nullable=False)
    id_proof_type: Mapped[str] = mapped_column(String(60), nullable=False)
    id_proof_number: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)


class Constable(Base):
    __tablename__ = "constables"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    constable_code: Mapped[str] = mapped_column(String(40), unique=True, index=True, nullable=False)
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), unique=True, nullable=False)
    full_name: Mapped[str] = mapped_column(String(160), nullable=False, index=True)
    badge_number: Mapped[str] = mapped_column(String(40), unique=True, index=True, nullable=False)
    phone: Mapped[str] = mapped_column(String(30), default="")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)

    user: Mapped["User"] = relationship("User")
    shifts: Mapped[List["DutyShift"]] = relationship(
        "DutyShift", back_populates="constable", cascade="all, delete-orphan"
    )


class DutyShift(Base):
    __tablename__ = "duty_shifts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    constable_id: Mapped[str] = mapped_column(String(36), ForeignKey("constables.id"), nullable=False, index=True)
    start_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    end_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    constable: Mapped["Constable"] = relationship("Constable", back_populates="shifts")


class Room(Base):
    __tablename__ = "rooms"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    room_number: Mapped[str] = mapped_column(String(40), unique=True, index=True, nullable=False)
    location: Mapped[str] = mapped_column(String(160), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)


class Assignment(Base):
    __tablename__ = "assignments"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    assignment_code: Mapped[str] = mapped_column(String(40), unique=True, index=True, nullable=False)
    prisoner_id: Mapped[str] = mapped_column(String(36), ForeignKey("prisoners.id"), nullable=False, index=True)
    visitor_id: Mapped[str] = mapped_column(String(36), ForeignKey("visitors.id"), nullable=False, index=True)
    constable_id: Mapped[str] = mapped_column(String(36), ForeignKey("constables.id"), nullable=False, index=True)
    room_id: Mapped[str] = mapped_column(String(36), ForeignKey("rooms.id"), nullable=False, index=True)
    start_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    end_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    status: Mapped[str] = mapped_column(
        String(30), default="ASSIGNED", nullable=False, index=True
    )  # ASSIGNED | ACKNOWLEDGED | ARRIVED_AT_ROOM | COMPLETED | CANCELLED
    idempotency_key: Mapped[str] = mapped_column(String(100), unique=True, index=True, nullable=False)
    cancel_reason: Mapped[str] = mapped_column(Text, default="")
    created_by_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)

    prisoner: Mapped["Prisoner"] = relationship("Prisoner")
    visitor: Mapped["Visitor"] = relationship("Visitor")
    constable: Mapped["Constable"] = relationship("Constable")
    room: Mapped["Room"] = relationship("Room")
    history: Mapped[List["AssignmentHistory"]] = relationship(
        "AssignmentHistory", back_populates="assignment", cascade="all, delete-orphan"
    )


class AssignmentHistory(Base):
    __tablename__ = "assignment_history"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    assignment_id: Mapped[str] = mapped_column(String(36), ForeignKey("assignments.id"), nullable=False, index=True)
    actor_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("users.id"), nullable=True)
    actor_name: Mapped[str] = mapped_column(String(120), default="")
    actor_role: Mapped[str] = mapped_column(String(40), default="")
    action: Mapped[str] = mapped_column(String(60), nullable=False)
    old_value: Mapped[dict] = mapped_column(JSON, default=dict)
    new_value: Mapped[dict] = mapped_column(JSON, default=dict)
    reason: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, index=True)

    assignment: Mapped["Assignment"] = relationship("Assignment", back_populates="history")


class Notification(Base):
    __tablename__ = "notifications"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), nullable=False, index=True)
    assignment_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("assignments.id"), nullable=True, index=True)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    is_read: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, index=True)


class EvidenceApprovalPolicy(Base):
    """Configurable two-person approval policy per sensitive evidence action type."""

    __tablename__ = "evidence_approval_policies"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    action_type: Mapped[str] = mapped_column(String(60), unique=True, nullable=False, index=True)
    display_name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="")
    requires_dual_approval: Mapped[bool] = mapped_column(Boolean, default=True)
    risk_level: Mapped[str] = mapped_column(String(20), default="HIGH")  # LOW | MEDIUM | HIGH | CRITICAL
    eligible_approver_roles: Mapped[list] = mapped_column(JSON, default=list)
    default_expiry_hours: Mapped[int] = mapped_column(Integer, default=24)
    require_same_prison_or_superadmin: Mapped[bool] = mapped_column(Boolean, default=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    updated_by_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)


class EvidenceApprovalRequest(Base):
    """Dual-authorization request for sensitive evidence operations."""

    __tablename__ = "evidence_approval_requests"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    request_code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    evidence_id: Mapped[str] = mapped_column(String(36), ForeignKey("evidence_items.id"), nullable=False, index=True)
    prison_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("prisons.id"), nullable=True, index=True)
    action_type: Mapped[str] = mapped_column(String(60), nullable=False, index=True)
    risk_classification: Mapped[str] = mapped_column(String(20), default="HIGH", index=True)
    status: Mapped[str] = mapped_column(String(30), default="PENDING", index=True)
    # PENDING | APPROVED | REJECTED | CANCELLED | EXPIRED | EXECUTED | EXECUTION_FAILED
    requester_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), nullable=False, index=True)
    requester_name: Mapped[str] = mapped_column(String(120), default="")
    requester_role: Mapped[str] = mapped_column(String(40), default="")
    assigned_approver_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("users.id"), nullable=True, index=True)
    approver_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("users.id"), nullable=True, index=True)
    approver_name: Mapped[str] = mapped_column(String(120), default="")
    approver_role: Mapped[str] = mapped_column(String(40), default="")
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    decision_remarks: Mapped[str] = mapped_column(Text, default="")
    request_payload: Mapped[dict] = mapped_column(JSON, default=dict)
    payload_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    evidence_checksum_at_request: Mapped[str] = mapped_column(String(64), default="")
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    decided_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    executed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    execution_result: Mapped[dict] = mapped_column(JSON, default=dict)
    execution_error: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)


class EvidenceApprovalHistory(Base):
    """Immutable audit timeline of every state transition on an approval request."""

    __tablename__ = "evidence_approval_history"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    approval_request_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("evidence_approval_requests.id"), nullable=False, index=True
    )
    actor_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("users.id"), nullable=True)
    actor_name: Mapped[str] = mapped_column(String(120), default="")
    actor_role: Mapped[str] = mapped_column(String(40), default="")
    event_type: Mapped[str] = mapped_column(String(40), nullable=False)
    previous_status: Mapped[str] = mapped_column(String(30), default="")
    new_status: Mapped[str] = mapped_column(String(30), nullable=False)
    remarks: Mapped[str] = mapped_column(Text, default="")
    metadata_json: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, index=True)


class EvidenceExportPackage(Base):
    """Controlled evidence export package generated only after valid dual approval."""

    __tablename__ = "evidence_export_packages"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    approval_request_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("evidence_approval_requests.id"), unique=True, nullable=False, index=True
    )
    evidence_id: Mapped[str] = mapped_column(String(36), ForeignKey("evidence_items.id"), nullable=False, index=True)
    prison_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("prisons.id"), nullable=True, index=True)
    package_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    storage_key: Mapped[str] = mapped_column(String(255), nullable=False)
    package_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    package_size_bytes: Mapped[int] = mapped_column(Integer, default=0)
    manifest_json: Mapped[dict] = mapped_column(JSON, default=dict)
    download_count: Mapped[int] = mapped_column(Integer, default=0)
    last_downloaded_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    last_downloaded_by_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("users.id"), nullable=True)
    expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


# =====================================================================
# Phase 28: Backup and Disaster Recovery Centre
# =====================================================================


class BackupSchedule(Base):
    """Configurable automated backup schedule and retention policy."""

    __tablename__ = "backup_schedules"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    name: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    frequency: Mapped[str] = mapped_column(String(30), default="DAILY")  # DAILY | WEEKLY | MONTHLY | MANUAL
    backup_type: Mapped[str] = mapped_column(String(30), default="FULL")  # FULL | INCREMENTAL
    categories: Mapped[list] = mapped_column(JSON, default=list)
    retention_days: Mapped[int] = mapped_column(Integer, default=30)
    storage_destination: Mapped[str] = mapped_column(String(40), default="LOCAL")  # LOCAL | S3_COMPATIBLE
    verification_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    notify_on_failure: Mapped[bool] = mapped_column(Boolean, default=True)
    is_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    next_run_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    last_run_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    updated_by_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)


class BackupJob(Base):
    """Tracks execution of a manual or scheduled backup."""

    __tablename__ = "backup_jobs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    backup_name: Mapped[str] = mapped_column(String(120), unique=True, nullable=False, index=True)
    backup_type: Mapped[str] = mapped_column(String(30), default="FULL", index=True)  # FULL | INCREMENTAL | PRE_RESTORE
    trigger_mode: Mapped[str] = mapped_column(String(30), default="MANUAL")  # MANUAL | DAILY | WEEKLY | MONTHLY
    schedule_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("backup_schedules.id"), nullable=True)
    status: Mapped[str] = mapped_column(String(30), default="RUNNING", index=True)
    # RUNNING | COMPLETED | FAILED | VERIFIED | CORRUPTED | EXPIRED
    created_by_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("users.id"), nullable=True)
    created_by_name: Mapped[str] = mapped_column(String(120), default="System")
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, index=True)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error_summary: Mapped[str] = mapped_column(Text, default="")
    metadata_json: Mapped[dict] = mapped_column(JSON, default=dict)


class BackupArtifact(Base):
    """Encrypted, checksummed backup archive and manifest reference."""

    __tablename__ = "backup_artifacts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    backup_job_id: Mapped[str] = mapped_column(String(36), ForeignKey("backup_jobs.id"), nullable=False, index=True)
    storage_destination: Mapped[str] = mapped_column(String(40), default="LOCAL")
    storage_reference: Mapped[str] = mapped_column(String(255), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(Integer, default=0)
    sha256_checksum: Mapped[str] = mapped_column(String(64), nullable=False)
    encryption_algorithm: Mapped[str] = mapped_column(String(40), default="NONE")  # AES-256-GCM | NONE
    is_encrypted: Mapped[bool] = mapped_column(Boolean, default=False)
    key_id: Mapped[str] = mapped_column(String(64), default="")
    manifest_json: Mapped[dict] = mapped_column(JSON, default=dict)
    verification_status: Mapped[str] = mapped_column(String(30), default="PENDING", index=True)
    # PENDING | VERIFIED | FAILED
    retention_expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, index=True)


class BackupVerification(Base):
    """Records cryptographic integrity verification results for a backup artifact."""

    __tablename__ = "backup_verifications"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    backup_artifact_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("backup_artifacts.id"), nullable=False, index=True
    )
    verification_result: Mapped[str] = mapped_column(String(30), nullable=False, index=True)  # PASSED | FAILED
    verification_details: Mapped[dict] = mapped_column(JSON, default=dict)
    verified_by_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("users.id"), nullable=True)
    verified_by_name: Mapped[str] = mapped_column(String(120), default="Verification Service")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, index=True)


class RestoreJob(Base):
    """Dual-authorized disaster recovery restore request and execution record."""

    __tablename__ = "restore_jobs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    restore_code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    backup_artifact_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("backup_artifacts.id"), nullable=False, index=True
    )
    restore_target: Mapped[str] = mapped_column(String(120), nullable=False)  # ISOLATED_SANDBOX | STAGING | PRODUCTION
    target_path_label: Mapped[str] = mapped_column(String(255), default="isolated-recovery-target")
    recovery_reason: Mapped[str] = mapped_column(Text, nullable=False)
    expected_scope: Mapped[str] = mapped_column(String(160), default="FULL_SYSTEM")
    requested_by_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), nullable=False, index=True)
    requested_by_name: Mapped[str] = mapped_column(String(120), default="")
    approved_by_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("users.id"), nullable=True)
    approved_by_name: Mapped[str] = mapped_column(String(120), default="")
    approval_remarks: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(30), default="PENDING_APPROVAL", index=True)
    # PENDING_APPROVAL | APPROVED | RESTORING | COMPLETED | FAILED | REJECTED
    pre_restore_snapshot_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True)
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    duration_seconds: Mapped[float] = mapped_column(Float, default=0.0)
    recovery_result: Mapped[dict] = mapped_column(JSON, default=dict)
    error_summary: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, index=True)


class RecoveryEvent(Base):
    """Operational and security event log for backup & disaster recovery."""

    __tablename__ = "recovery_events"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    event_type: Mapped[str] = mapped_column(String(60), nullable=False, index=True)
    severity: Mapped[str] = mapped_column(String(20), default="INFO", index=True)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    related_job_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, index=True)


# =====================================================================
# Phase 29: Advanced NLP, Normal Language & Sentiment Intelligence
# =====================================================================


class TranscriptNlpAnalysis(Base):
    """Persisted multilingual NLP, sentiment, emotion & intent analysis for a transcript segment."""

    __tablename__ = "transcript_nlp_analyses"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    segment_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("transcript_segments.id"), nullable=True, index=True
    )
    recording_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("recordings.id"), nullable=True, index=True
    )
    prison_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("prisons.id"), nullable=True, index=True)
    original_text: Mapped[str] = mapped_column(Text, nullable=False)
    language: Mapped[str] = mapped_column(String(20), default="en", index=True)
    language_type: Mapped[str] = mapped_column(String(30), default="MONOLINGUAL")  # MONOLINGUAL | CODE_MIXED | UNCERTAIN
    sentiment: Mapped[str] = mapped_column(String(20), default="NEUTRAL", index=True)
    sentiment_confidence: Mapped[float] = mapped_column(Float, default=0.0)
    emotions: Mapped[list] = mapped_column(JSON, default=list)
    intent: Mapped[str] = mapped_column(String(60), default="GENERAL_CONVERSATION", index=True)
    negation_detected: Mapped[bool] = mapped_column(Boolean, default=False)
    reported_speech: Mapped[bool] = mapped_column(Boolean, default=False)
    hypothetical_expression: Mapped[bool] = mapped_column(Boolean, default=False)
    normal_language: Mapped[bool] = mapped_column(Boolean, default=True)
    context_category: Mapped[str] = mapped_column(String(60), default="NORMAL_CONVERSATION")
    explanation: Mapped[str] = mapped_column(Text, default="")
    uncertainty_reason: Mapped[str] = mapped_column(Text, default="")
    model_name: Mapped[str] = mapped_column(String(120), default="multilingual-lexical-contextual-v1")
    model_version: Mapped[str] = mapped_column(String(40), default="29.1.0")
    processing_ms: Mapped[float] = mapped_column(Float, default=0.0)
    review_status: Mapped[str] = mapped_column(String(30), default="AUTO_ANALYZED")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, index=True)


# =====================================================================
# Phases 36-50: Enterprise Upgrade Models
# =====================================================================


class ConversationGraphNode(Base):
    __tablename__ = "conversation_graph_nodes"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    recording_id: Mapped[str] = mapped_column(String(36), ForeignKey("recordings.id"), nullable=False, index=True)
    prison_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("prisons.id"), nullable=True, index=True)
    node_type: Mapped[str] = mapped_column(String(40), nullable=False, index=True)  # SEGMENT | TOPIC | ENTITY | EVENT
    label: Mapped[str] = mapped_column(String(200), nullable=False)
    language: Mapped[str] = mapped_column(String(20), default="en")
    source_segment_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("transcript_segments.id"), nullable=True)
    timestamp_sec: Mapped[float] = mapped_column(Float, default=0.0)
    confidence: Mapped[float] = mapped_column(Float, default=0.7)
    uncertainty_note: Mapped[str] = mapped_column(Text, default="")
    metadata_json: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class ConversationGraphEdge(Base):
    __tablename__ = "conversation_graph_edges"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    recording_id: Mapped[str] = mapped_column(String(36), ForeignKey("recordings.id"), nullable=False, index=True)
    prison_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("prisons.id"), nullable=True, index=True)
    source_node_id: Mapped[str] = mapped_column(String(36), ForeignKey("conversation_graph_nodes.id"), nullable=False)
    target_node_id: Mapped[str] = mapped_column(String(36), ForeignKey("conversation_graph_nodes.id"), nullable=False)
    relation_type: Mapped[str] = mapped_column(String(60), nullable=False)
    source_segment_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True)
    timestamp_sec: Mapped[float] = mapped_column(Float, default=0.0)
    confidence: Mapped[float] = mapped_column(Float, default=0.7)
    provenance: Mapped[str] = mapped_column(String(160), default="Automated Graph Builder (Preliminary)")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class TranscriptCorrectionReview(Base):
    __tablename__ = "transcript_correction_reviews"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    correction_id: Mapped[str] = mapped_column(String(36), ForeignKey("transcript_corrections.id"), nullable=False, index=True)
    recording_id: Mapped[str] = mapped_column(String(36), ForeignKey("recordings.id"), nullable=False, index=True)
    prison_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("prisons.id"), nullable=True, index=True)
    status: Mapped[str] = mapped_column(String(30), default="APPROVED", index=True)  # PENDING_REVIEW | APPROVED | REJECTED
    reviewer_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), nullable=False)
    reviewer_name: Mapped[str] = mapped_column(String(120), default="")
    remarks: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class AudioQualityReport(Base):
    __tablename__ = "audio_quality_reports"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    recording_id: Mapped[str] = mapped_column(String(36), ForeignKey("recordings.id"), nullable=False, index=True)
    prison_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("prisons.id"), nullable=True, index=True)
    quality_classification: Mapped[str] = mapped_column(String(40), default="GOOD", index=True)  # GOOD | FAIR | POOR | CORRUPT
    duration_seconds: Mapped[float] = mapped_column(Float, default=0.0)
    sample_rate_hz: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    channels: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    rms_level: Mapped[float] = mapped_column(Float, default=0.0)
    peak_level: Mapped[float] = mapped_column(Float, default=0.0)
    clipping_ratio: Mapped[float] = mapped_column(Float, default=0.0)
    silence_ratio: Mapped[float] = mapped_column(Float, default=0.0)
    issues: Mapped[list] = mapped_column(JSON, default=list)
    affected_timestamps: Mapped[list] = mapped_column(JSON, default=list)
    suggested_action: Mapped[str] = mapped_column(Text, default="")
    measurement_limitations: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, index=True)


class OfficerTask(Base):
    __tablename__ = "officer_tasks"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    task_code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    prison_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("prisons.id"), nullable=True, index=True)
    category: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="")
    priority: Mapped[str] = mapped_column(String(20), default="MEDIUM", index=True)
    status: Mapped[str] = mapped_column(String(30), default="OPEN", index=True)  # OPEN | IN_PROGRESS | ESCALATED | COMPLETED
    resource_type: Mapped[str] = mapped_column(String(40), default="RECORDING")
    resource_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True)
    assigned_to_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("users.id"), nullable=True, index=True)
    assigned_to_name: Mapped[str] = mapped_column(String(120), default="")
    created_by_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), nullable=False)
    created_by_name: Mapped[str] = mapped_column(String(120), default="")
    due_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    completion_remarks: Mapped[str] = mapped_column(Text, default="")
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)


class OfficerTaskHistory(Base):
    __tablename__ = "officer_task_history"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    task_id: Mapped[str] = mapped_column(String(36), ForeignKey("officer_tasks.id"), nullable=False, index=True)
    actor_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("users.id"), nullable=True)
    actor_name: Mapped[str] = mapped_column(String(120), default="")
    action: Mapped[str] = mapped_column(String(50), nullable=False)
    remarks: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class GeneratedCaseSummary(Base):
    __tablename__ = "generated_case_summaries"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    recording_id: Mapped[str] = mapped_column(String(36), ForeignKey("recordings.id"), nullable=False, index=True)
    prison_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("prisons.id"), nullable=True, index=True)
    version: Mapped[int] = mapped_column(Integer, default=1)
    language: Mapped[str] = mapped_column(String(20), default="en")
    summary_text: Mapped[str] = mapped_column(Text, nullable=False)
    topics: Mapped[list] = mapped_column(JSON, default=list)
    source_citations: Mapped[list] = mapped_column(JSON, default=list)
    uncertainties: Mapped[list] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(String(30), default="DRAFT", index=True)  # DRAFT | HUMAN_EDITED | APPROVED
    created_by_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("users.id"), nullable=True)
    approved_by_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("users.id"), nullable=True)
    approved_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class ModelEvaluationRun(Base):
    __tablename__ = "model_evaluation_runs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    model_domain: Mapped[str] = mapped_column(String(40), nullable=False, index=True)  # NLP | ASR | LID
    model_name: Mapped[str] = mapped_column(String(120), nullable=False)
    model_version: Mapped[str] = mapped_column(String(40), nullable=False)
    dataset_version: Mapped[str] = mapped_column(String(60), default="synthetic-multilingual-v1")
    accuracy: Mapped[float] = mapped_column(Float, default=0.0)
    macro_f1: Mapped[float] = mapped_column(Float, default=0.0)
    avg_latency_ms: Mapped[float] = mapped_column(Float, default=0.0)
    per_language_metrics: Mapped[dict] = mapped_column(JSON, default=dict)
    confusion_matrix: Mapped[dict] = mapped_column(JSON, default=dict)
    executed_by_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, index=True)


class OfflineSyncJob(Base):
    __tablename__ = "offline_sync_jobs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    prison_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("prisons.id"), nullable=True, index=True)
    idempotency_key: Mapped[str] = mapped_column(String(120), unique=True, nullable=False, index=True)
    operation_type: Mapped[str] = mapped_column(String(60), nullable=False)
    payload_json: Mapped[dict] = mapped_column(JSON, default=dict)
    payload_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(30), default="PENDING_SYNC", index=True)  # PENDING_SYNC | SYNCED | CONFLICT | FAILED
    submitted_by_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), nullable=False)
    client_timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    synced_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class OfflineSyncConflict(Base):
    __tablename__ = "offline_sync_conflicts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    sync_job_id: Mapped[str] = mapped_column(String(36), ForeignKey("offline_sync_jobs.id"), nullable=False, index=True)
    conflict_reason: Mapped[str] = mapped_column(Text, nullable=False)
    resolution_status: Mapped[str] = mapped_column(String(30), default="OPEN")  # OPEN | RESOLVED_KEEP_SERVER | RESOLVED_ACCEPT_OFFLINE
    resolved_by_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("users.id"), nullable=True)
    resolved_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class SecurityIncident(Base):
    __tablename__ = "security_incidents"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    incident_code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    category: Mapped[str] = mapped_column(String(60), nullable=False, index=True)
    severity: Mapped[str] = mapped_column(String(20), default="MEDIUM", index=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(30), default="OPEN", index=True)  # OPEN | INVESTIGATING | RESOLVED
    assigned_to_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("users.id"), nullable=True)
    investigation_notes: Mapped[str] = mapped_column(Text, default="")
    resolution_summary: Mapped[str] = mapped_column(Text, default="")
    related_event_ids: Mapped[list] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, index=True)
    resolved_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)


class DataQualityIssue(Base):
    __tablename__ = "data_quality_issues"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    issue_type: Mapped[str] = mapped_column(String(60), nullable=False, index=True)
    severity: Mapped[str] = mapped_column(String(20), default="MEDIUM", index=True)
    resource_type: Mapped[str] = mapped_column(String(40), nullable=False)
    resource_id: Mapped[str] = mapped_column(String(36), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(30), default="OPEN", index=True)  # OPEN | REPAIRED | IGNORED
    detected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, index=True)


class DataQualityRepair(Base):
    __tablename__ = "data_quality_repairs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    issue_id: Mapped[str] = mapped_column(String(36), ForeignKey("data_quality_issues.id"), nullable=False, index=True)
    actor_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), nullable=False)
    action_taken: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class TrainingScenario(Base):
    __tablename__ = "training_scenarios"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    scenario_code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    category: Mapped[str] = mapped_column(String(60), nullable=False)
    language: Mapped[str] = mapped_column(String(20), default="en")
    synthetic_transcript: Mapped[str] = mapped_column(Text, nullable=False)
    expected_guidance: Mapped[str] = mapped_column(Text, default="")
    data_classification: Mapped[str] = mapped_column(String(30), default="TRAINING_DATA")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class TrainingSession(Base):
    __tablename__ = "training_sessions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    scenario_id: Mapped[str] = mapped_column(String(36), ForeignKey("training_scenarios.id"), nullable=False, index=True)
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), nullable=False, index=True)
    user_name: Mapped[str] = mapped_column(String(120), default="")
    submitted_response: Mapped[str] = mapped_column(Text, default="")
    score: Mapped[float] = mapped_column(Float, default=0.0)
    status: Mapped[str] = mapped_column(String(30), default="COMPLETED")
    data_classification: Mapped[str] = mapped_column(String(30), default="TRAINING_DATA")
    completed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class ExternalParticipant(Base):
    """Unknown or external speaker/participant record (manual verification only; zero voice biometrics)."""

    __tablename__ = "external_participants"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    participant_code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    prison_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("prisons.id"), nullable=True, index=True)
    recording_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("recordings.id"), nullable=True, index=True)
    speaker_label: Mapped[str] = mapped_column(String(80), default="Unknown Participant")
    participant_type: Mapped[str] = mapped_column(String(40), default="UNKNOWN_PARTICIPANT")
    # UNKNOWN_PARTICIPANT | EXTERNAL_PARTICIPANT
    display_name: Mapped[str] = mapped_column(String(160), default="Unverified Participant")
    relationship_or_role: Mapped[str] = mapped_column(String(120), default="")
    verification_status: Mapped[str] = mapped_column(String(30), default="UNVERIFIED", index=True)
    # UNVERIFIED | VERIFIED | REJECTED
    verification_notes: Mapped[str] = mapped_column(Text, default="")
    verified_by_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("users.id"), nullable=True)
    verified_by_name: Mapped[str] = mapped_column(String(120), default="")
    verified_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    voice_identification_used: Mapped[bool] = mapped_column(Boolean, default=False)
    created_by_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, index=True)


class CameraFeed(Base):
    __tablename__ = "camera_feeds"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    camera_code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    prison_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("prisons.id"), nullable=True, index=True)
    location_area: Mapped[str] = mapped_column(String(160), default="")
    stream_type: Mapped[str] = mapped_column(String(30), default="TEST_FEED")
    # RTSP | WEBRTC | BROWSER_TEST | TEST_FEED | UPLOADED
    encrypted_stream_uri: Mapped[str] = mapped_column(Text, default="")
    authorization_ref: Mapped[str] = mapped_column(String(120), nullable=False)
    status: Mapped[str] = mapped_column(String(30), default="OFFLINE", index=True)
    # ONLINE | OFFLINE | RECONNECTING | RECORDING | DISABLED
    resolution: Mapped[str] = mapped_column(String(32), default="")
    fps: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    retention_days: Mapped[int] = mapped_column(Integer, default=90)
    is_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    last_seen_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_by_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class VisualEvent(Base):
    __tablename__ = "visual_events"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    event_code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    prison_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("prisons.id"), nullable=True, index=True)
    camera_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("camera_feeds.id"), nullable=True, index=True)
    recording_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("recordings.id"), nullable=True, index=True)
    event_category: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    # PHYSICAL_ALTERCATION | PERSON_FALLING | UNUSUAL_CROWDING | RESTRICTED_AREA_ENTRY | LOITERING | SMOKE_FIRE | OBJECT_LEFT_BEHIND | GENERAL_SAFETY
    severity: Mapped[str] = mapped_column(String(20), default="MEDIUM", index=True)
    start_time_sec: Mapped[float] = mapped_column(Float, default=0.0)
    end_time_sec: Mapped[float] = mapped_column(Float, default=0.0)
    model_name: Mapped[str] = mapped_column(String(80), default="opencv-motion-safety-v1")
    model_version: Mapped[str] = mapped_column(String(32), default="1.0.0")
    confidence: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    evidence_frame_key: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    explanation: Mapped[str] = mapped_column(Text, default="")
    review_status: Mapped[str] = mapped_column(String(30), default="PENDING_REVIEW", index=True)
    # PENDING_REVIEW | CONFIRMED | FALSE_POSITIVE | ESCALATED
    reviewer_remarks: Mapped[str] = mapped_column(Text, default="")
    reviewed_by_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("users.id"), nullable=True)
    reviewed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    incident_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("incidents.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, index=True)


class UnifiedEvent(Base):
    __tablename__ = "unified_events"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    event_code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    prison_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("prisons.id"), nullable=True, index=True)
    camera_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("camera_feeds.id"), nullable=True, index=True)
    recording_id: Mapped[str] = mapped_column(String(36), ForeignKey("recordings.id"), nullable=False, index=True)
    audio_detection_id: Mapped[str] = mapped_column(String(36), ForeignKey("detections.id"), nullable=False, index=True)
    visual_event_id: Mapped[str] = mapped_column(String(36), ForeignKey("visual_events.id"), nullable=False, index=True)
    audio_timestamp_sec: Mapped[float] = mapped_column(Float, default=0.0)
    video_timestamp_sec: Mapped[float] = mapped_column(Float, default=0.0)
    window_sec: Mapped[float] = mapped_column(Float, default=5.0)
    audio_category: Mapped[str] = mapped_column(String(60), default="")
    visual_category: Mapped[str] = mapped_column(String(60), default="")
    audio_confidence: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    visual_confidence: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    correlation_explanation: Mapped[str] = mapped_column(Text, default="")
    review_status: Mapped[str] = mapped_column(String(30), default="PENDING_REVIEW", index=True)
    reviewer_remarks: Mapped[str] = mapped_column(Text, default="")
    reviewed_by_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("users.id"), nullable=True)
    reviewed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, index=True)




