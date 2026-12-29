"""Strict dataset manifest and annotation schemas for PRISON360 ML.

All categories are research annotation labels — never legal conclusions.
"""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field, field_validator


class DatasetTask(str, Enum):
    ASR = "asr"
    LANGUAGE_ID = "language_id"
    SPEAKER_DIARIZATION = "speaker_diarization"
    CONTEXTUAL_CLASSIFICATION = "contextual_classification"


class ContextualLabel(str, Enum):
    DIRECT_THREAT_EXPRESSION = "DIRECT_THREAT_EXPRESSION"
    REPORTED_THREAT = "REPORTED_THREAT"
    HYPOTHETICAL_DISCUSSION = "HYPOTHETICAL_DISCUSSION"
    ROUTINE_CONVERSATION = "ROUTINE_CONVERSATION"
    COERCION_OR_INTIMIDATION = "COERCION_OR_INTIMIDATION"
    VIOLENCE_RELATED_DISCUSSION = "VIOLENCE_RELATED_DISCUSSION"
    ESCAPE_RELATED_DISCUSSION = "ESCAPE_RELATED_DISCUSSION"
    DISTRESS_OR_EMERGENCY = "DISTRESS_OR_EMERGENCY"
    AMBIGUOUS = "AMBIGUOUS"
    OTHER = "OTHER"


class LanguageCode(str, Enum):
    KN = "kn"
    EN = "en"
    HI = "hi"
    CODE_MIXED = "code-mixed"
    UNKNOWN = "unknown"


class AnnotationStatus(str, Enum):
    DRAFT = "DRAFT"
    ANNOTATED = "ANNOTATED"
    REVIEWED = "REVIEWED"
    DISAGREEMENT = "DISAGREEMENT"


class ASRAnnotation(BaseModel):
    record_id: str
    audio_path: str
    transcript: str
    language: LanguageCode = LanguageCode.UNKNOWN
    start_time_sec: float = Field(ge=0.0)
    end_time_sec: float = Field(gt=0.0)
    anonymous_speaker_id: Optional[str] = None
    conversation_id: Optional[str] = None
    annotation_status: AnnotationStatus = AnnotationStatus.DRAFT
    annotator: Optional[str] = None
    reviewer: Optional[str] = None

    @field_validator("end_time_sec")
    @classmethod
    def check_time_order(cls, v: float, info):
        start = info.data.get("start_time_sec", 0.0)
        if v <= start:
            raise ValueError("end_time_sec must be greater than start_time_sec")
        return v


class DiarizationSegment(BaseModel):
    record_id: str
    audio_path: str
    anonymous_speaker_id: str  # Never a real-world identity
    start_time_sec: float = Field(ge=0.0)
    end_time_sec: float = Field(gt=0.0)
    overlapping_speech: bool = False
    annotation_status: AnnotationStatus = AnnotationStatus.DRAFT

    @field_validator("end_time_sec")
    @classmethod
    def check_time_order(cls, v: float, info):
        start = info.data.get("start_time_sec", 0.0)
        if v <= start:
            raise ValueError("end_time_sec must be greater than start_time_sec")
        return v


class ContextualAnnotation(BaseModel):
    record_id: str
    text: str = Field(min_length=1)
    label: ContextualLabel
    context_note: str = ""
    language: LanguageCode = LanguageCode.UNKNOWN
    conversation_id: Optional[str] = None
    anonymous_speaker_id: Optional[str] = None
    annotator: str = Field(min_length=1)
    reviewer: Optional[str] = None
    uncertainty: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    review_status: AnnotationStatus = AnnotationStatus.ANNOTATED
    annotated_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class DatasetManifest(BaseModel):
    dataset_id: str = Field(min_length=2)
    dataset_name: str = Field(min_length=2)
    description: str = ""
    source: str = Field(min_length=2)
    license: str = Field(min_length=2)
    consent_or_auth_ref: str = Field(min_length=2)
    collection_date: Optional[str] = None
    language: str = "multi"
    task: DatasetTask
    recording_format: Optional[str] = None
    annotation_format: str = "jsonl"
    version: str = "1.0.0"
    validation_status: str = "PENDING"
    records: List[Dict[str, Any]] = Field(default_factory=list)

