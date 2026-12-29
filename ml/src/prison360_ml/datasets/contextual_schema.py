"""Structured PRISON360 Multilingual Contextual Annotation Schema (v2).

Separate from legacy schemas.py so all existing ML platform tests keep passing.
Labels describe conversation content only — never infer guilt, intent, identity,
or dangerousness. Enforces anonymity, consent/provenance checks, and evidence spans.
"""

from __future__ import annotations

import re
from enum import Enum
from typing import List, Optional

from pydantic import BaseModel, Field, field_validator, model_validator

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
PHONE_IN_RE = re.compile(r"(?<!\d)(?:\+91[\s-]?)?[6-9]\d{9}(?!\d)")
AADHAAR_LIKE_RE = re.compile(r"(?<!\d)\d{4}[\s-]?\d{4}[\s-]?\d{4}(?!\d)")


class PrimaryContextLabel(str, Enum):
    ROUTINE_CONVERSATION = "ROUTINE_CONVERSATION"
    POTENTIAL_THREAT = "POTENTIAL_THREAT"
    ESCAPE_DISCUSSION = "ESCAPE_DISCUSSION"
    EXTORTION_BLACKMAIL = "EXTORTION_BLACKMAIL"
    BRIBERY_CORRUPTION = "BRIBERY_CORRUPTION"
    COORDINATED_ACTIVITY = "COORDINATED_ACTIVITY"
    CONTRABAND_DISCUSSION = "CONTRABAND_DISCUSSION"
    HYPOTHETICAL_DISCUSSION = "HYPOTHETICAL_DISCUSSION"
    FICTION_NEWS_MEDIA_QUOTATION = "FICTION_NEWS_MEDIA_QUOTATION"
    UNCERTAIN_INSUFFICIENT_CONTEXT = "UNCERTAIN_INSUFFICIENT_CONTEXT"


class SupportedLanguage(str, Enum):
    KN = "kn"
    EN = "en"
    KN_EN = "kn-en"
    # Reserved for future expansion (not yet claimed supported)
    HI = "hi"
    HI_EN = "hi-en"
    UNKNOWN = "unknown"


class ContextType(str, Enum):
    DIRECT = "DIRECT"
    REPORTED = "REPORTED"
    HYPOTHETICAL = "HYPOTHETICAL"
    FICTIONAL = "FICTIONAL"
    NEWS_MEDIA_QUOTE = "NEWS_MEDIA_QUOTE"
    JOKE_SARCASTIC = "JOKE_SARCASTIC"
    AMBIGUOUS = "AMBIGUOUS"
    ORDINARY = "ORDINARY"


class AnnotationWorkflowStatus(str, Enum):
    DRAFT = "DRAFT"
    ANNOTATED = "ANNOTATED"
    SECOND_PASS = "SECOND_PASS"
    DISAGREEMENT = "DISAGREEMENT"
    ADJUDICATED = "ADJUDICATED"
    REJECTED = "REJECTED"


class DataSourceType(str, Enum):
    PUBLIC_DATASET = "PUBLIC_DATASET"
    MANUALLY_ANNOTATED_AUTHORISED = "MANUALLY_ANNOTATED_AUTHORISED"
    SYNTHETIC_DEVELOPMENT_ONLY = "SYNTHETIC_DEVELOPMENT_ONLY"
    REAL_WORLD_AUTHORISED_EVAL = "REAL_WORLD_AUTHORISED_EVAL"


class ConsentStatus(str, Enum):
    AUTHORISED_CONSENTED = "AUTHORISED_CONSENTED"
    PUBLIC_LICENSE_VERIFIED = "PUBLIC_LICENSE_VERIFIED"
    NOT_APPLICABLE_SYNTHETIC = "NOT_APPLICABLE_SYNTHETIC"
    PENDING = "PENDING"
    DENIED = "DENIED"
    UNKNOWN = "UNKNOWN"


ALLOWED_IMPORT_CONSENTS = {
    ConsentStatus.AUTHORISED_CONSENTED,
    ConsentStatus.PUBLIC_LICENSE_VERIFIED,
    ConsentStatus.NOT_APPLICABLE_SYNTHETIC,
}


def _check_no_pii_in_id(value: str, field_name: str) -> str:
    if EMAIL_RE.search(value) or PHONE_IN_RE.search(value) or AADHAAR_LIKE_RE.search(value):
        raise ValueError(f"{field_name} must be an anonymous ID with no email, phone, or 12-digit identifier.")
    return value


class ContextualDatasetRecord(BaseModel):
    """Canonical 18-field PRISON360 contextual conversation annotation record."""

    sample_id: str = Field(min_length=2, max_length=80)
    conversation_id: str = Field(min_length=2, max_length=80)
    segment_id: str = Field(min_length=1, max_length=80)
    language: SupportedLanguage
    original_text: str = Field(min_length=1, max_length=5000)
    translated_text: Optional[str] = Field(default=None, max_length=5000)
    context_before: str = Field(default="", max_length=2000)
    context_after: str = Field(default="", max_length=2000)
    primary_label: PrimaryContextLabel
    secondary_labels: List[PrimaryContextLabel] = Field(default_factory=list)
    context_type: ContextType
    annotator_id: str = Field(min_length=2, max_length=60)
    annotation_status: AnnotationWorkflowStatus = AnnotationWorkflowStatus.ANNOTATED
    confidence: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    evidence_span: Optional[str] = Field(default=None, max_length=1000)
    source_type: DataSourceType
    consent_status: ConsentStatus
    dataset_version: str = Field(min_length=1, max_length=40)

    # Optional provenance & adjudication metadata
    license: Optional[str] = Field(default=None, max_length=80)
    provenance_ref: Optional[str] = Field(default=None, max_length=200)
    adjudicator_id: Optional[str] = Field(default=None, max_length=60)
    adjudication_note: Optional[str] = Field(default=None, max_length=1000)

    @field_validator("sample_id", "conversation_id", "segment_id", "annotator_id")
    @classmethod
    def validate_anonymous_ids(cls, v: str, info) -> str:
        return _check_no_pii_in_id(v.strip(), info.field_name)

    @field_validator("adjudicator_id")
    @classmethod
    def validate_adj_id(cls, v: Optional[str]) -> Optional[str]:
        if v is None or not v.strip():
            return None
        return _check_no_pii_in_id(v.strip(), "adjudicator_id")

    @field_validator("original_text")
    @classmethod
    def strip_text(cls, v: str) -> str:
        s = v.strip()
        if not s:
            raise ValueError("original_text cannot be blank.")
        return s

    @model_validator(mode="after")
    def validate_consistency_and_consent(self):
        # 1. Reject unconsented / denied / unknown records on import
        if self.consent_status not in ALLOWED_IMPORT_CONSENTS:
            raise ValueError(
                f"Record rejected: consent_status '{self.consent_status.value}' is not permitted for dataset import."
            )
        # 2. Enforce source_type <-> consent_status integrity
        if self.source_type == DataSourceType.SYNTHETIC_DEVELOPMENT_ONLY:
            if self.consent_status != ConsentStatus.NOT_APPLICABLE_SYNTHETIC:
                raise ValueError(
                    "SYNTHETIC_DEVELOPMENT_ONLY records must use consent_status='NOT_APPLICABLE_SYNTHETIC'."
                )
        elif self.source_type == DataSourceType.PUBLIC_DATASET:
            if self.consent_status != ConsentStatus.PUBLIC_LICENSE_VERIFIED:
                raise ValueError(
                    "PUBLIC_DATASET records must use consent_status='PUBLIC_LICENSE_VERIFIED'."
                )
            if not self.license or not self.provenance_ref:
                raise ValueError("PUBLIC_DATASET records require both 'license' and 'provenance_ref'.")
        elif self.source_type in (
            DataSourceType.MANUALLY_ANNOTATED_AUTHORISED,
            DataSourceType.REAL_WORLD_AUTHORISED_EVAL,
        ):
            if self.consent_status != ConsentStatus.AUTHORISED_CONSENTED:
                raise ValueError(
                    f"{self.source_type.value} records require consent_status='AUTHORISED_CONSENTED'."
                )
        # 3. Validate evidence_span occurs inside original_text or translated_text
        if self.evidence_span:
            span_low = self.evidence_span.strip().lower()
            orig_low = self.original_text.lower()
            trans_low = (self.translated_text or "").lower()
            if span_low and (span_low not in orig_low) and (span_low not in trans_low):
                raise ValueError(
                    f"evidence_span '{self.evidence_span}' not found inside original_text or translated_text."
                )
        # 4. Prevent duplicate/primary overlap in secondary_labels
        self.secondary_labels = [lb for lb in dict.fromkeys(self.secondary_labels) if lb != self.primary_label]
        # 5. Self-adjudication prohibited
        if self.annotation_status == AnnotationWorkflowStatus.ADJUDICATED:
            if not self.adjudicator_id:
                raise ValueError("ADJUDICATED records require adjudicator_id.")
            if self.adjudicator_id == self.annotator_id:
                raise ValueError("adjudicator_id must differ from annotator_id (no self-adjudication).")
        return self


REQUIRED_ANNOTATION_FIELDS = [
    "sample_id",
    "conversation_id",
    "segment_id",
    "language",
    "original_text",
    "translated_text",
    "context_before",
    "context_after",
    "primary_label",
    "secondary_labels",
    "context_type",
    "annotator_id",
    "annotation_status",
    "confidence",
    "evidence_span",
    "source_type",
    "consent_status",
    "dataset_version",
]

