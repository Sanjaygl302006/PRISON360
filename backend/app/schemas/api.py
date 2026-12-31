"""Pydantic v2 API schemas for PRISON360."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class ORMBase(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# --- Auth ---
class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=4, max_length=128)
    otp_code: Optional[str] = Field(default=None, max_length=12)
    recovery_code: Optional[str] = Field(default=None, max_length=32)


class RoleSummary(ORMBase):
    id: str
    code: str
    name: str
    description: str
    permissions: List[str] = Field(default_factory=list)


class UserSummary(ORMBase):
    id: str
    email: str
    full_name: str
    badge_number: Optional[str] = None
    facility: str
    prison_id: Optional[str] = None
    is_active: bool
    last_login_at: Optional[datetime] = None
    created_at: datetime
    role: RoleSummary


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in_minutes: int
    refresh_token: Optional[str] = None
    session_id: Optional[str] = None
    mfa_enabled: bool = False
    user: UserSummary


class MfaEnrollOut(BaseModel):
    otpauth_uri: str
    manual_secret: str


class MfaVerifyRequest(BaseModel):
    otp_code: str = Field(min_length=6, max_length=12)


class MfaVerifyOut(BaseModel):
    mfa_enabled: bool
    recovery_codes: List[str] = Field(default_factory=list)


class MfaDisableRequest(BaseModel):
    password: Optional[str] = None
    otp_code: Optional[str] = None


class ReauthRequest(BaseModel):
    password: Optional[str] = None
    otp_code: Optional[str] = None


class RefreshTokenRequest(BaseModel):
    refresh_token: Optional[str] = None


class UserSessionOut(ORMBase):
    id: str
    user_id: str
    status: str
    device_summary: str
    coarse_network: str
    last_activity_at: datetime
    expires_at: datetime
    revoked_at: Optional[datetime] = None
    revocation_reason: str = ""
    created_at: datetime


class SecurityEventOut(ORMBase):
    id: str
    event_type: str
    severity: str
    user_id: Optional[str] = None
    coarse_network: str
    details: Dict[str, Any] = Field(default_factory=dict)
    created_at: datetime


class UserCreateRequest(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=120)
    badge_number: Optional[str] = Field(default=None, max_length=40)
    facility: str = "Unassigned"
    prison_id: Optional[str] = None
    password: str = Field(min_length=8, max_length=128)
    role_code: str


class UserUpdateRequest(BaseModel):
    full_name: Optional[str] = None
    badge_number: Optional[str] = None
    facility: Optional[str] = None
    prison_id: Optional[str] = None
    role_code: Optional[str] = None
    is_active: Optional[bool] = None


# --- Audio Sources ---
class AudioSourceOut(ORMBase):
    id: str
    code: str
    name: str
    source_type: str
    facility_zone: str
    adapter_type: str
    endpoint_uri: Optional[str] = None
    authorisation_ref: str
    is_authorised: bool
    is_active: bool
    health_status: str
    last_heartbeat_at: Optional[datetime] = None
    created_at: datetime


class AudioSourceCreate(BaseModel):
    code: str = Field(min_length=2, max_length=50)
    name: str = Field(min_length=2, max_length=120)
    source_type: str = "TELEPHONY_ADAPTER"
    facility_zone: str
    adapter_type: str = "sip_authorised_trunk"
    endpoint_uri: Optional[str] = None
    authorisation_ref: str = Field(min_length=3, max_length=120)
    is_authorised: bool = True


# --- Transcript & Detections ---
class TranscriptSegmentOut(ORMBase):
    id: str
    recording_id: Optional[str] = None
    live_session_id: Optional[str] = None
    segment_index: int
    start_time_sec: float
    end_time_sec: float
    speaker_label: str
    speaker_uncertainty: bool = True
    language_code: str
    language_label: str
    source_language_code: Optional[str] = None
    language_confidence: Optional[float] = None
    language_identification_method: str = "unicode-script+lexical-lid"
    is_code_mixed: bool = False
    language_transition_metadata: Dict[str, Any] = Field(default_factory=dict)
    language_model_version: str = "lid-codemix-v2"
    text_mode: str = "ORIGINAL"
    text: str
    translated_text: Optional[str] = None
    asr_confidence: Optional[float] = None
    is_flagged: bool
    created_at: datetime


class DetectionOut(ORMBase):
    model_config = ConfigDict(from_attributes=True, protected_namespaces=())

    id: str
    recording_id: Optional[str] = None
    live_session_id: Optional[str] = None
    segment_id: Optional[str] = None
    category_code: str
    category_name: str
    priority: str
    context_classification: str
    transcript_excerpt: str
    surrounding_context: str = ""
    english_translation: Optional[str] = None
    start_time_sec: float
    end_time_sec: float
    language_code: str
    confidence: Optional[float] = None
    evidence_strength: str = "RULE_BASED_SCORE"
    explanation: str
    matched_signals: List[str] = Field(default_factory=list)
    matched_rule_ids: List[Dict[str, Any]] = Field(default_factory=list)
    model_name: str
    model_version: str = "1.0.0"
    language_id_version: str = "lid-script-v1"
    config_version: int
    explanation_details: Dict[str, Any] = Field(default_factory=dict)
    review_status: str
    is_demo_data: bool
    created_at: datetime


class MatchedRuleEvidenceOut(BaseModel):
    rule_id: Optional[str] = None
    phrase: str
    category_code: str
    rule_type: str = "INDICATOR_PHRASE"
    weight: float = 0.0
    language_code: str = "multi"
    version: int = 1
    source: str = "db_rule"


class DetectionModelInfoOut(BaseModel):
    model_config = ConfigDict(protected_namespaces=())

    classifier_name: str
    model_version: str
    rule_config_version: int
    rule_config_summary: Optional[str] = None
    language_code: str
    language_label: str
    language_id_version: str
    model_confidence: Optional[float] = None
    rule_match_strength: Optional[float] = None
    evidence_strength: str


class DetectionEvidenceRefsOut(BaseModel):
    recording_id: Optional[str] = None
    recording_reference: Optional[str] = None
    live_session_id: Optional[str] = None
    live_session_code: Optional[str] = None
    segment_id: Optional[str] = None
    start_time_sec: float = 0.0
    end_time_sec: float = 0.0
    original_transcript: str = ""
    surrounding_context: str = ""
    english_translation: Optional[str] = None
    manual_corrections_count: int = 0
    latest_corrected_text: Optional[str] = None


class DetectionHumanReviewOut(BaseModel):
    review_status: str
    alert_id: Optional[str] = None
    alert_code: Optional[str] = None
    alert_status: Optional[str] = None
    incident_id: Optional[str] = None
    incident_reference: Optional[str] = None
    officer_remarks: str = ""
    history: List[Dict[str, Any]] = Field(default_factory=list)


class DetectionExplanationOut(BaseModel):
    model_config = ConfigDict(protected_namespaces=())

    detection_id: str
    category_code: str
    category_name: str
    priority: str
    context_classification: str
    explanation_summary: str
    context_reason: str
    context_cue: Optional[str] = None
    suppressed: bool = False
    matched_signals: List[str] = Field(default_factory=list)
    matched_rules: List[MatchedRuleEvidenceOut] = Field(default_factory=list)
    model_info: DetectionModelInfoOut
    evidence: DetectionEvidenceRefsOut
    human_review: DetectionHumanReviewOut
    audit_references: List[Dict[str, Any]] = Field(default_factory=list)
    created_at: datetime


# --- Recordings ---
class RecordingOut(ORMBase):
    id: str
    reference_code: str
    title: str
    original_filename: str
    content_type: str
    file_size_bytes: int
    duration_seconds: float
    sample_rate: Optional[int] = None
    channels: Optional[int] = None
    integrity_hash_sha256: str
    facility_zone: str
    source_id: Optional[str] = None
    participant_label: str
    consent_status: str
    processing_status: str
    processing_note: str
    asr_engine_used: Optional[str] = None
    detected_languages: List[str] = Field(default_factory=list)
    waveform_peaks: List[float] = Field(default_factory=list)
    is_demo_data: bool
    retention_days: int
    recorded_at: Optional[datetime] = None
    created_at: datetime
    analyzed_at: Optional[datetime] = None
    has_audio_file: bool = False
    detection_count: int = 0
    segment_count: int = 0


class EvidenceNoteOut(ORMBase):
    id: str
    recording_id: str
    author_name: str
    note: str
    created_at: datetime


class EvidenceNoteCreate(BaseModel):
    note: str = Field(min_length=2, max_length=2000)


class RecordingDetailOut(RecordingOut):
    segments: List[TranscriptSegmentOut] = Field(default_factory=list)
    detections: List[DetectionOut] = Field(default_factory=list)
    evidence_notes: List[EvidenceNoteOut] = Field(default_factory=list)


class AnalyzeTextRequest(BaseModel):
    text: str = Field(min_length=1, max_length=5000)
    speaker_label: str = "Speaker A"
    start_time_sec: float = 0.0
    end_time_sec: float = 5.0


class TranscriptCorrectionCreate(BaseModel):
    corrected_text: str = Field(min_length=1, max_length=5000)
    reason: str = Field(min_length=2, max_length=1000)


class TranscriptCorrectionOut(ORMBase):
    id: str
    segment_id: str
    version_number: int
    original_text: str
    corrected_text: str
    reason: str
    editor_id: Optional[str] = None
    editor_name: str
    created_at: datetime


class TranslateRequest(BaseModel):
    text: str = Field(min_length=1, max_length=10000)
    target_lang: str = Field(default="en", pattern="^(en|kn|hi|ta|te)$")


class SemanticSearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=1000)
    mode: str = Field(default="hybrid", pattern="^(hybrid|semantic|keyword)$")
    prison_id: Optional[str] = None
    language_filter: Optional[str] = None
    date_from: Optional[str] = None
    date_to: Optional[str] = None
    recording_id: Optional[str] = None
    detection_category: Optional[str] = None
    similarity_threshold: float = Field(default=0.15, ge=0.0, le=1.0)
    limit: int = Field(default=20, ge=1, le=100)
    offset: int = Field(default=0, ge=0)


class SemanticSearchResultOut(BaseModel):
    result_id: str
    recording_id: Optional[str] = None
    recording_reference: Optional[str] = None
    recording_title: Optional[str] = None
    live_session_id: Optional[str] = None
    segment_id: str
    excerpt: str
    language_code: str
    language_label: str
    speaker_label: str
    start_time_sec: float
    end_time_sec: float
    similarity_score: float
    keyword_score: float
    combined_score: float
    detection_id: Optional[str] = None
    detection_category: Optional[str] = None
    detection_category_name: Optional[str] = None
    search_model_version: str
    created_at: datetime


class SemanticSearchResponseOut(BaseModel):
    mode: str
    model_name: str
    model_version: str
    total: int
    indexed_count: int
    results: List[SemanticSearchResultOut] = Field(default_factory=list)


class ReindexRequest(BaseModel):
    reindex: bool = False


class EmbeddingJobOut(ORMBase):
    id: str
    job_type: str
    model_name: str
    status: str
    total_segments: int
    processed_segments: int
    failed_segments: int
    error_message: str = ""
    created_at: datetime
    completed_at: Optional[datetime] = None


class LanguageIdentifyRequest(BaseModel):
    text: str = Field(min_length=1, max_length=10000)
    min_confidence: Optional[float] = Field(default=None, ge=0.0, le=1.0)


class LanguageIdentifyOut(BaseModel):
    code: str
    label: str
    confidence: float
    is_code_mixed: bool
    method: str
    model_version: str
    script_breakdown: Dict[str, float] = Field(default_factory=dict)


class TranslateSegmentsRequest(BaseModel):
    target_lang: str = Field(default="en", pattern="^(en|kn|hi|ta|te)$")
    segment_ids: List[str] = Field(default_factory=list)


class EvidenceLedgerEventOut(ORMBase):
    id: str
    ledger_scope: str
    sequence_number: int
    evidence_id: str
    event_type: str
    actor_id: Optional[str] = None
    prison_id: Optional[str] = None
    event_timestamp: str
    previous_event_hash: str
    current_event_hash: str
    content_hash: Optional[str] = None
    metadata_hash: str
    schema_version: str
    created_at: datetime


class EvidenceCheckpointOut(ORMBase):
    id: str
    ledger_scope: str
    highest_sequence: int
    latest_event_hash: str
    key_id: str
    signature_algorithm: str
    signature: str
    created_at: datetime


class CustodyTransferCreate(BaseModel):
    to_custodian_id: str
    reason: str = Field(min_length=2, max_length=1000)


class CustodyTransferAction(BaseModel):
    remarks: str = Field(default="", max_length=1000)


class CustodyTransferOut(ORMBase):
    id: str
    evidence_id: str
    prison_id: Optional[str] = None
    from_custodian_id: Optional[str] = None
    to_custodian_id: str
    reason: str
    status: str
    remarks: str = ""
    created_at: datetime
    responded_at: Optional[datetime] = None


class SpeakerSegmentOut(ORMBase):
    model_config = ConfigDict(from_attributes=True, protected_namespaces=())

    id: str
    recording_id: str
    transcript_segment_id: Optional[str] = None
    speaker_label: str
    start_time_sec: float
    end_time_sec: float
    language_code: str
    transcription_confidence: Optional[float] = None
    diarization_confidence: Optional[float] = None
    is_overlap: bool = False
    is_uncertain: bool = True
    processing_status: str = "COMPLETED"
    model_version: str = "acoustic-agglomerative-v1"
    created_at: datetime


class SpeakerSummaryOut(BaseModel):
    speaker_label: str
    segment_count: int
    total_duration_sec: float
    uncertain_count: int
    overlap_count: int


class SpeakerCorrectionCreate(BaseModel):
    speaker_segment_id: Optional[str] = None
    transcript_segment_id: Optional[str] = None
    corrected_speaker_label: str = Field(min_length=2, max_length=60)
    action_type: str = Field(default="REASSIGN", pattern="^(REASSIGN|MARK_UNKNOWN|MERGE|SPLIT)$")
    reason: str = Field(min_length=2, max_length=1000)


class SpeakerCorrectionOut(ORMBase):
    id: str
    recording_id: str
    speaker_segment_id: Optional[str] = None
    transcript_segment_id: Optional[str] = None
    original_speaker_label: str
    corrected_speaker_label: str
    action_type: str
    reason: str
    officer_id: Optional[str] = None
    officer_name: str
    created_at: datetime


class DiarizationJobOut(ORMBase):
    model_config = ConfigDict(from_attributes=True, protected_namespaces=())

    id: str
    recording_id: str
    model_name: str
    status: str
    speaker_count: int
    segment_count: int
    error_message: str = ""
    created_at: datetime
    completed_at: Optional[datetime] = None


class LanguageIdentifyRequest(BaseModel):
    text: str = Field(min_length=1, max_length=10000)
    min_confidence: Optional[float] = Field(default=None, ge=0.0, le=1.0)


class LanguageIdentifyOut(BaseModel):
    code: str
    label: str
    confidence: float
    is_code_mixed: bool
    method: str
    model_version: str
    script_breakdown: Dict[str, float] = Field(default_factory=dict)


class TranslateSegmentsRequest(BaseModel):
    target_lang: str = Field(default="en", pattern="^(en|kn|hi|ta|te)$")
    segment_ids: List[str] = Field(default_factory=list)


class EvidenceLedgerEventOut(ORMBase):
    id: str
    ledger_scope: str
    sequence_number: int
    evidence_id: str
    event_type: str
    actor_id: Optional[str] = None
    prison_id: Optional[str] = None
    event_timestamp: str
    previous_event_hash: str
    current_event_hash: str
    content_hash: Optional[str] = None
    metadata_hash: str
    schema_version: str
    created_at: datetime


class EvidenceCheckpointOut(ORMBase):
    id: str
    ledger_scope: str
    highest_sequence: int
    latest_event_hash: str
    key_id: str
    signature_algorithm: str
    signature: str
    created_at: datetime


class CustodyTransferCreate(BaseModel):
    to_custodian_id: str
    reason: str = Field(min_length=2, max_length=1000)


class CustodyTransferAction(BaseModel):
    remarks: str = Field(default="", max_length=1000)


class CustodyTransferOut(ORMBase):
    id: str
    evidence_id: str
    prison_id: Optional[str] = None
    from_custodian_id: Optional[str] = None
    to_custodian_id: str
    reason: str
    status: str
    remarks: str = ""
    created_at: datetime
    responded_at: Optional[datetime] = None


# --- Alerts ---
class AlertOut(ORMBase):
    id: str
    alert_code: str
    detection_id: str
    recording_id: Optional[str] = None
    live_session_id: Optional[str] = None
    category_code: str
    category_name: str
    priority: str
    status: str
    summary: str
    excerpt: str
    timestamp_sec: float
    matched_signals: List[str] = Field(default_factory=list)
    explanation: str = ""
    assigned_to_id: Optional[str] = None
    assigned_to_name: Optional[str] = None
    officer_remarks: str
    history: List[Dict[str, Any]] = Field(default_factory=list)
    acknowledged_at: Optional[datetime] = None
    resolved_at: Optional[datetime] = None
    is_demo_data: bool
    created_at: datetime


class AlertUpdateRequest(BaseModel):
    status: Optional[str] = None
    assigned_to_id: Optional[str] = None
    officer_remarks: Optional[str] = None


# --- Incidents ---
class IncidentOut(ORMBase):
    id: str
    reference_code: str
    alert_id: Optional[str] = None
    detection_id: Optional[str] = None
    recording_id: Optional[str] = None
    live_session_id: Optional[str] = None
    category_code: str
    category_name: str
    priority: str
    status: str
    title: str
    transcript_excerpt: str
    start_time_sec: float
    end_time_sec: float
    detection_metadata: Dict[str, Any] = Field(default_factory=dict)
    assigned_to_id: Optional[str] = None
    assigned_to_name: Optional[str] = None
    officer_remarks: str
    review_history: List[Dict[str, Any]] = Field(default_factory=list)
    is_auto_generated: bool
    is_demo_data: bool
    created_at: datetime
    updated_at: datetime


class IncidentUpdateRequest(BaseModel):
    status: Optional[str] = None
    assigned_to_id: Optional[str] = None
    officer_remarks: Optional[str] = None


# --- Evidence Vault & Chain of Custody ---
class EvidenceCustodyEventOut(ORMBase):
    id: str
    evidence_id: str
    actor_id: Optional[str] = None
    actor_name: str
    action: str
    purpose: str
    source_or_destination: str
    checksum_sha256: Optional[str] = None
    created_at: datetime


class EvidenceCustodyCreate(BaseModel):
    action: str = Field(min_length=2, max_length=60)
    purpose: str = Field(min_length=2, max_length=1000)
    source_or_destination: str = Field(default="", max_length=160)
    legal_hold: Optional[bool] = None


class EvidenceItemOut(ORMBase):
    id: str
    evidence_code: str
    title: str
    evidence_type: str
    source_label: str
    incident_id: Optional[str] = None
    recording_id: Optional[str] = None
    prison_id: Optional[str] = None
    original_filename: str
    content_type: str
    file_size_bytes: int
    sha256_checksum: str
    uploaded_by_id: Optional[str] = None
    uploaded_by_name: Optional[str] = None
    legal_hold: bool
    retention_days: int
    status: str
    created_at: datetime


class EvidenceDetailOut(EvidenceItemOut):
    custody_events: List[EvidenceCustodyEventOut] = Field(default_factory=list)


class PasswordResetRequest(BaseModel):
    new_password: str = Field(min_length=8, max_length=128)


# --- Detection Config ---
class DetectionCategoryOut(ORMBase):
    id: str
    code: str
    name: str
    description: str
    default_priority: str
    auto_incident_enabled: bool
    is_enabled: bool
    sort_order: int


class DetectionCategoryUpdate(BaseModel):
    default_priority: Optional[str] = None
    auto_incident_enabled: Optional[bool] = None
    is_enabled: Optional[bool] = None
    description: Optional[str] = None


class DetectionRuleOut(ORMBase):
    id: str
    category_code: str
    language_code: str
    phrase: str
    rule_type: str
    weight: float
    requires_context: bool
    is_enabled: bool
    version: int
    updated_at: datetime


class DetectionRuleCreate(BaseModel):
    category_code: str
    language_code: str = "multi"
    phrase: str = Field(min_length=2, max_length=200)
    rule_type: str = "INDICATOR_PHRASE"
    weight: float = Field(default=0.55, ge=0.0, le=1.0)
    requires_context: bool = True
    is_enabled: bool = True


class DetectionRuleUpdate(BaseModel):
    phrase: Optional[str] = None
    language_code: Optional[str] = None
    rule_type: Optional[str] = None
    weight: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    requires_context: Optional[bool] = None
    is_enabled: Optional[bool] = None


# --- Live Sessions ---
class LiveSessionCreate(BaseModel):
    source_id: Optional[str] = None
    prison_id: Optional[str] = None
    prisoner_id: Optional[str] = None
    contact_id: Optional[str] = None
    consent_confirmed: bool = False
    notes: str = ""


# --- Prisons & Prisoner Management ---
class PrisonCreate(BaseModel):
    code: str = Field(min_length=2, max_length=40)
    name: str = Field(min_length=2, max_length=160)
    location: str = Field(default="", max_length=200)
    permissions_config: Dict[str, Any] = Field(default_factory=dict)


class PrisonUpdate(BaseModel):
    name: Optional[str] = None
    location: Optional[str] = None
    permissions_config: Optional[Dict[str, Any]] = None
    is_active: Optional[bool] = None


class PrisonOut(ORMBase):
    id: str
    code: str
    name: str
    location: str
    permissions_config: Dict[str, Any] = Field(default_factory=dict)
    is_active: bool
    created_at: datetime
    prisoner_count: int = 0
    officer_count: int = 0
    source_count: int = 0


class ApprovedContactCreate(BaseModel):
    contact_name: str = Field(min_length=2, max_length=160)
    relationship_type: str = Field(min_length=2, max_length=80)
    verified_reference: str = Field(default="", max_length=160)
    is_legal_privileged: bool = False
    notes: str = ""


class ApprovedContactUpdate(BaseModel):
    contact_name: Optional[str] = None
    relationship_type: Optional[str] = None
    verified_reference: Optional[str] = None
    is_legal_privileged: Optional[bool] = None
    approval_status: Optional[str] = None  # PENDING | APPROVED | SUSPENDED | REVOKED
    calling_permission_status: Optional[str] = None  # ALLOWED | RESTRICTED | BLOCKED
    notes: Optional[str] = None


class ApprovedContactOut(ORMBase):
    id: str
    contact_code: str
    prisoner_id: str
    contact_name: str
    relationship_type: str
    verified_reference: str
    is_legal_privileged: bool
    approval_status: str
    calling_permission_status: str
    verification_date: Optional[datetime] = None
    authorising_officer_name: str
    notes: str
    created_at: datetime
    updated_at: datetime


class PrisonerHistoryEventOut(ORMBase):
    id: str
    prisoner_id: str
    actor_email: str
    actor_role: str
    event_type: str
    summary: str
    previous_values: Dict[str, Any] = Field(default_factory=dict)
    new_values: Dict[str, Any] = Field(default_factory=dict)
    created_at: datetime


class PrisonerCreate(BaseModel):
    official_ref: str = Field(min_length=2, max_length=80)
    full_name: str = Field(min_length=2, max_length=160)
    prison_id: str
    block_ward: str = Field(default="", max_length=80)
    admission_date: Optional[str] = Field(default=None, max_length=20)
    record_status: str = "ACTIVE"
    calling_allowed: bool = True
    calling_restriction_reason: str = ""
    admin_notes: str = ""


class PrisonerUpdate(BaseModel):
    official_ref: Optional[str] = None
    full_name: Optional[str] = None
    prison_id: Optional[str] = None
    block_ward: Optional[str] = None
    admission_date: Optional[str] = None
    record_status: Optional[str] = None
    calling_allowed: Optional[bool] = None
    calling_restriction_reason: Optional[str] = None
    admin_notes: Optional[str] = None


class PrisonerOut(ORMBase):
    id: str
    prisoner_code: str
    official_ref: str
    full_name: str
    prison_id: str
    prison_name: str = ""
    prison_code: str = ""
    block_ward: str
    admission_date: Optional[str] = None
    record_status: str
    calling_allowed: bool
    calling_restriction_reason: str
    admin_notes: str
    created_at: datetime
    updated_at: datetime
    contact_count: int = 0
    approved_contact_count: int = 0


class LiveSessionOut(ORMBase):
    id: str
    session_code: str
    source_id: Optional[str] = None
    status: str
    consent_confirmed: bool
    notes: str
    duration_seconds: float
    chunks_received: int
    bytes_received: int
    started_at: datetime
    ended_at: Optional[datetime] = None
    is_demo_data: bool


# --- Audit Logs ---
class AuditLogOut(ORMBase):
    id: str
    actor_email: str
    actor_role: str
    action: str
    resource_type: str
    resource_id: Optional[str] = None
    details: Dict[str, Any] = Field(default_factory=dict)
    ip_address: Optional[str] = None
    created_at: datetime


# --- System Settings ---
class SystemSettingOut(ORMBase):
    key: str
    value: Dict[str, Any]
    description: str
    updated_at: datetime


class SystemSettingUpdate(BaseModel):
    value: Dict[str, Any]


# --- Phase 27: Two-Person Evidence Approval ---
class EvidenceApprovalPolicyOut(ORMBase):
    id: str
    action_type: str
    display_name: str
    description: str
    requires_dual_approval: bool
    risk_level: str
    eligible_approver_roles: List[str] = Field(default_factory=list)
    default_expiry_hours: int
    require_same_prison_or_superadmin: bool
    is_active: bool
    updated_at: datetime


class EvidenceApprovalPolicyUpdate(BaseModel):
    requires_dual_approval: Optional[bool] = None
    risk_level: Optional[str] = Field(default=None, pattern="^(LOW|MEDIUM|HIGH|CRITICAL)$")
    eligible_approver_roles: Optional[List[str]] = None
    default_expiry_hours: Optional[int] = Field(default=None, ge=1, le=168)
    require_same_prison_or_superadmin: Optional[bool] = None
    is_active: Optional[bool] = None


class EvidenceApprovalRequestCreate(BaseModel):
    evidence_id: str
    action_type: str = Field(pattern="^(RESTRICTED_EXPORT|CUSTODY_TRANSFER|EXCEPTIONAL_ACCESS|RETENTION_EXCEPTION)$")
    reason: str = Field(min_length=5, max_length=2000)
    request_payload: Dict[str, Any] = Field(default_factory=dict)
    assigned_approver_id: Optional[str] = None
    expiry_hours: Optional[int] = Field(default=None, ge=1, le=168)


class EvidenceApprovalDecisionRequest(BaseModel):
    remarks: str = Field(default="", max_length=2000)


class EvidenceApprovalHistoryOut(ORMBase):
    id: str
    approval_request_id: str
    actor_id: Optional[str] = None
    actor_name: str
    actor_role: str
    event_type: str
    previous_status: str
    new_status: str
    remarks: str
    metadata_json: Dict[str, Any] = Field(default_factory=dict)
    created_at: datetime


class EvidenceExportPackageOut(ORMBase):
    id: str
    approval_request_id: str
    evidence_id: str
    package_filename: str
    package_sha256: str
    package_size_bytes: int
    download_count: int
    last_downloaded_at: Optional[datetime] = None
    expires_at: Optional[datetime] = None
    created_at: datetime


class EvidenceApprovalRequestOut(ORMBase):
    id: str
    request_code: str
    evidence_id: str
    prison_id: Optional[str] = None
    action_type: str
    risk_classification: str
    status: str
    requester_id: str
    requester_name: str
    requester_role: str
    assigned_approver_id: Optional[str] = None
    approver_id: Optional[str] = None
    approver_name: str
    approver_role: str
    reason: str
    decision_remarks: str
    request_payload: Dict[str, Any] = Field(default_factory=dict)
    payload_hash: str
    evidence_checksum_at_request: str
    expires_at: datetime
    decided_at: Optional[datetime] = None
    executed_at: Optional[datetime] = None
    execution_result: Dict[str, Any] = Field(default_factory=dict)
    execution_error: str
    created_at: datetime
    updated_at: datetime
    export_package: Optional[EvidenceExportPackageOut] = None
    history: List[EvidenceApprovalHistoryOut] = Field(default_factory=list)


# --- Phase 28: Backup & Disaster Recovery Centre ---
class BackupCreateRequest(BaseModel):
    backup_type: str = Field(default="FULL", pattern="^(FULL|INCREMENTAL|PRE_RESTORE)$")
    retention_days: Optional[int] = Field(default=None, ge=1, le=3650)
    verify_after_create: bool = True


class BackupScheduleOut(ORMBase):
    id: str
    name: str
    frequency: str
    backup_type: str
    categories: List[str] = Field(default_factory=list)
    retention_days: int
    storage_destination: str
    verification_enabled: bool
    notify_on_failure: bool
    is_enabled: bool
    next_run_at: Optional[datetime] = None
    last_run_at: Optional[datetime] = None


class BackupScheduleUpdateRequest(BaseModel):
    id: str
    frequency: Optional[str] = Field(default=None, pattern="^(DAILY|WEEKLY|MONTHLY|MANUAL)$")
    retention_days: Optional[int] = Field(default=None, ge=1, le=3650)
    storage_destination: Optional[str] = Field(default=None, pattern="^(LOCAL|S3_COMPATIBLE)$")
    verification_enabled: Optional[bool] = None
    notify_on_failure: Optional[bool] = None
    is_enabled: Optional[bool] = None


class BackupArtifactOut(ORMBase):
    id: str
    backup_job_id: str
    storage_destination: str
    storage_reference: str
    file_size_bytes: int
    sha256_checksum: str
    encryption_algorithm: str
    is_encrypted: bool
    key_id: str
    verification_status: str
    retention_expires_at: datetime
    created_at: datetime


class BackupJobOut(ORMBase):
    id: str
    backup_name: str
    backup_type: str
    trigger_mode: str
    status: str
    created_by_name: str
    started_at: datetime
    completed_at: Optional[datetime] = None
    last_error_summary: str
    artifact: Optional[BackupArtifactOut] = None


class BackupVerificationOut(ORMBase):
    id: str
    backup_artifact_id: str
    verification_result: str
    verification_details: Dict[str, Any] = Field(default_factory=dict)
    verified_by_name: str
    created_at: datetime


class RestoreCreateRequest(BaseModel):
    backup_artifact_id: str
    restore_target: str = Field(default="ISOLATED_SANDBOX", pattern="^(ISOLATED_SANDBOX|STAGING|PRODUCTION)$")
    target_path_label: str = Field(default="isolated-recovery-target", max_length=255)
    recovery_reason: str = Field(min_length=5, max_length=2000)
    expected_scope: str = Field(default="FULL_SYSTEM", max_length=160)


class RestoreApproveRequest(BaseModel):
    remarks: str = Field(default="", max_length=2000)


class RestoreJobOut(ORMBase):
    id: str
    restore_code: str
    backup_artifact_id: str
    restore_target: str
    target_path_label: str
    recovery_reason: str
    expected_scope: str
    requested_by_id: str
    requested_by_name: str
    approved_by_id: Optional[str] = None
    approved_by_name: str
    approval_remarks: str
    status: str
    pre_restore_snapshot_id: Optional[str] = None
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    duration_seconds: float
    recovery_result: Dict[str, Any] = Field(default_factory=dict)
    error_summary: str
    created_at: datetime


class RecoveryEventOut(ORMBase):
    id: str
    event_type: str
    severity: str
    description: str
    related_job_id: Optional[str] = None
    created_at: datetime


# --- Phase 29: Advanced NLP & Sentiment Intelligence ---
class NlpAnalyzeRequest(BaseModel):
    text: str = Field(max_length=10000)
    segment_id: Optional[str] = None
    recording_id: Optional[str] = None
    language_hint: Optional[str] = None
    persist: bool = True


class NlpAnalysisOut(BaseModel):
    id: Optional[str] = None
    segment_id: Optional[str] = None
    recording_id: Optional[str] = None
    original_text: str
    language: str
    language_type: str
    sentiment: str
    sentiment_confidence: float
    emotions: List[Dict[str, Any]] = Field(default_factory=list)
    intent: str
    negation_detected: bool
    reported_speech: bool
    hypothetical_expression: bool
    normal_language: bool
    context_category: str
    explanation: str
    model_name: str
    model_version: str
    analysis_timestamp: str
    uncertainty_reason: str = ""
    processing_ms: float = 0.0
    security_interpretation: str = "NO_AUTOMATIC_ALERT"



