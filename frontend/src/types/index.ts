export interface RoleSummary {
  id: string;
  code: string;
  name: string;
  description: string;
  permissions: string[];
}

export interface UserSummary {
  id: string;
  email: string;
  full_name: string;
  badge_number?: string | null;
  facility: string;
  is_active: boolean;
  last_login_at?: string | null;
  created_at: string;
  role: RoleSummary;
}

export interface AudioSource {
  id: string;
  code: string;
  name: string;
  source_type: string;
  facility_zone: string;
  adapter_type: string;
  endpoint_uri?: string | null;
  authorisation_ref: string;
  is_authorised: boolean;
  is_active: boolean;
  health_status: string;
  last_heartbeat_at?: string | null;
  created_at: string;
}

export interface TranscriptSegment {
  id: string;
  recording_id?: string | null;
  live_session_id?: string | null;
  segment_index: number;
  start_time_sec: number;
  end_time_sec: number;
  speaker_label: string;
  speaker_uncertainty?: boolean;
  language_code: string;
  language_label: string;
  source_language_code?: string | null;
  language_confidence?: number | null;
  language_identification_method?: string;
  is_code_mixed?: boolean;
  language_model_version?: string;
  text_mode?: string;
  text: string;
  translated_text?: string | null;
  asr_confidence?: number | null;
  is_flagged: boolean;
  created_at: string;
}

export interface Detection {
  id: string;
  recording_id?: string | null;
  live_session_id?: string | null;
  segment_id?: string | null;
  category_code: string;
  category_name: string;
  priority: string;
  context_classification: string;
  transcript_excerpt: string;
  surrounding_context?: string;
  english_translation?: string | null;
  start_time_sec: number;
  end_time_sec: number;
  language_code: string;
  confidence?: number | null;
  evidence_strength?: string;
  explanation: string;
  matched_signals: string[];
  model_name: string;
  config_version: number;
  review_status: string;
  created_at: string;
}

export interface EvidenceNote {
  id: string;
  recording_id: string;
  author_name: string;
  note: string;
  created_at: string;
}

export interface Recording {
  id: string;
  reference_code: string;
  title: string;
  original_filename: string;
  content_type: string;
  file_size_bytes: number;
  duration_seconds: number;
  sample_rate?: number | null;
  channels?: number | null;
  integrity_hash_sha256: string;
  facility_zone: string;
  source_id?: string | null;
  participant_label: string;
  consent_status: string;
  processing_status: string;
  processing_note: string;
  asr_engine_used?: string | null;
  detected_languages: string[];
  waveform_peaks: number[];
  retention_days: number;
  recorded_at?: string | null;
  created_at: string;
  analyzed_at?: string | null;
  has_audio_file: boolean;
  detection_count: number;
  segment_count: number;
}

export interface RecordingDetail extends Recording {
  segments: TranscriptSegment[];
  detections: Detection[];
  evidence_notes: EvidenceNote[];
}

export interface HistoryItem {
  timestamp: string;
  actor: string;
  action: string;
  note: string;
}

export interface AlertItem {
  id: string;
  alert_code: string;
  detection_id: string;
  recording_id?: string | null;
  live_session_id?: string | null;
  category_code: string;
  category_name: string;
  priority: string;
  status: string;
  summary: string;
  excerpt: string;
  timestamp_sec: number;
  matched_signals?: string[];
  explanation?: string;
  assigned_to_id?: string | null;
  assigned_to_name?: string | null;
  officer_remarks: string;
  history: HistoryItem[];
  acknowledged_at?: string | null;
  resolved_at?: string | null;
  created_at: string;
}

export interface MatchedRuleEvidence {
  rule_id?: string | null;
  phrase: string;
  category_code: string;
  rule_type: string;
  weight: number;
  language_code: string;
  version: number;
  source: string;
}

export interface DetectionExplanation {
  detection_id: string;
  category_code: string;
  category_name: string;
  priority: string;
  context_classification: string;
  explanation_summary: string;
  context_reason: string;
  context_cue?: string | null;
  suppressed: boolean;
  matched_signals: string[];
  matched_rules: MatchedRuleEvidence[];
  model_info: {
    classifier_name: string;
    model_version: string;
    rule_config_version: number;
    rule_config_summary?: string | null;
    language_code: string;
    language_label: string;
    language_id_version: string;
    model_confidence?: number | null;
    rule_match_strength?: number | null;
    evidence_strength: string;
  };
  evidence: {
    recording_id?: string | null;
    recording_reference?: string | null;
    live_session_id?: string | null;
    live_session_code?: string | null;
    segment_id?: string | null;
    start_time_sec: number;
    end_time_sec: number;
    original_transcript: string;
    surrounding_context: string;
    english_translation?: string | null;
    manual_corrections_count: number;
    latest_corrected_text?: string | null;
  };
  human_review: {
    review_status: string;
    alert_id?: string | null;
    alert_code?: string | null;
    alert_status?: string | null;
    incident_id?: string | null;
    incident_reference?: string | null;
    officer_remarks: string;
    history: HistoryItem[];
  };
  audit_references: Array<{
    id: string;
    action: string;
    actor_email: string;
    created_at?: string | null;
  }>;
  created_at: string;
}

export interface SemanticSearchResultItem {
  result_id: string;
  recording_id?: string | null;
  recording_reference?: string | null;
  recording_title?: string | null;
  live_session_id?: string | null;
  segment_id: string;
  excerpt: string;
  language_code: string;
  language_label: string;
  speaker_label: string;
  start_time_sec: number;
  end_time_sec: number;
  similarity_score: number;
  keyword_score: number;
  combined_score: number;
  detection_id?: string | null;
  detection_category?: string | null;
  detection_category_name?: string | null;
  search_model_version: string;
  created_at: string;
}

export interface SemanticSearchResponse {
  mode: string;
  model_name: string;
  model_version: string;
  total: number;
  indexed_count: number;
  results: SemanticSearchResultItem[];
}

export interface SemanticSearchStatus {
  semantic_search_enabled: boolean;
  embedding_model: string;
  embedding_device: string;
  storage_backend: string;
  total_segments: number;
  indexed_segments: number;
}

export interface SpeakerSegmentItem {
  id: string;
  recording_id: string;
  transcript_segment_id?: string | null;
  speaker_label: string;
  start_time_sec: number;
  end_time_sec: number;
  language_code: string;
  transcription_confidence?: number | null;
  diarization_confidence?: number | null;
  is_overlap: boolean;
  is_uncertain: boolean;
  processing_status: string;
  model_version: string;
  created_at: string;
}

export interface SpeakerSummaryItem {
  speaker_label: string;
  segment_count: number;
  total_duration_sec: number;
  uncertain_count: number;
  overlap_count: number;
}

export interface EvidenceLedgerEventItem {
  id: string;
  ledger_scope: string;
  sequence_number: number;
  evidence_id: string;
  event_type: string;
  actor_id?: string | null;
  prison_id?: string | null;
  event_timestamp: string;
  previous_event_hash: string;
  current_event_hash: string;
  content_hash?: string | null;
  metadata_hash: string;
  schema_version: string;
  created_at: string;
}

export interface EvidenceLedgerHealth {
  chain_valid: boolean;
  chain_error?: string | null;
  total_events: number;
  total_evidence: number;
  verified_evidence: number;
  failed_verification: number;
  incomplete_verification: number;
  pending_custody_transfers: number;
  active_signing_keys: number;
  latest_checkpoint?: {
    id: string;
    highest_sequence: number;
    key_id: string;
    signature_algorithm: string;
    created_at: string;
  } | null;
}

export interface IncidentItem {
  id: string;
  reference_code: string;
  alert_id?: string | null;
  detection_id?: string | null;
  recording_id?: string | null;
  live_session_id?: string | null;
  category_code: string;
  category_name: string;
  priority: string;
  status: string;
  title: string;
  transcript_excerpt: string;
  start_time_sec: number;
  end_time_sec: number;
  detection_metadata: Record<string, unknown>;
  assigned_to_id?: string | null;
  assigned_to_name?: string | null;
  officer_remarks: string;
  review_history: HistoryItem[];
  is_auto_generated: boolean;
  created_at: string;
  updated_at: string;
}

export interface DetectionCategory {
  id: string;
  code: string;
  name: string;
  description: string;
  default_priority: string;
  auto_incident_enabled: boolean;
  is_enabled: boolean;
  sort_order: number;
}

export interface DetectionRule {
  id: string;
  category_code: string;
  language_code: string;
  phrase: string;
  rule_type: string;
  weight: number;
  requires_context: boolean;
  is_enabled: boolean;
  version: number;
  updated_at: string;
}

export interface AuditLogItem {
  id: string;
  actor_email: string;
  actor_role: string;
  action: string;
  resource_type: string;
  resource_id?: string | null;
  details: Record<string, unknown>;
  ip_address?: string | null;
  created_at: string;
}

export interface LiveSession {
  id: string;
  session_code: string;
  source_id?: string | null;
  status: string;
  consent_confirmed: boolean;
  notes: string;
  duration_seconds: number;
  chunks_received: number;
  bytes_received: number;
  started_at: string;
  ended_at?: string | null;
}

export interface EvidenceCustodyEvent {
  id: string;
  evidence_id: string;
  actor_id?: string | null;
  actor_name: string;
  action: string;
  purpose: string;
  source_or_destination: string;
  checksum_sha256?: string | null;
  created_at: string;
}

export interface EvidenceItem {
  id: string;
  evidence_code: string;
  title: string;
  evidence_type: string;
  source_label: string;
  incident_id?: string | null;
  recording_id?: string | null;
  prison_id?: string | null;
  original_filename: string;
  content_type: string;
  file_size_bytes: number;
  sha256_checksum: string;
  uploaded_by_id?: string | null;
  uploaded_by_name?: string | null;
  legal_hold: boolean;
  retention_days: number;
  status: string;
  created_at: string;
}

export interface EvidenceDetail extends EvidenceItem {
  custody_events: EvidenceCustodyEvent[];
}

export interface EvidenceApprovalPolicy {
  id: string;
  action_type: string;
  display_name: string;
  description: string;
  requires_dual_approval: boolean;
  risk_level: string;
  eligible_approver_roles: string[];
  default_expiry_hours: number;
  require_same_prison_or_superadmin: boolean;
  is_active: boolean;
  updated_at: string;
}

export interface EvidenceApprovalHistoryItem {
  id: string;
  approval_request_id: string;
  actor_id?: string | null;
  actor_name: string;
  actor_role: string;
  event_type: string;
  previous_status: string;
  new_status: string;
  remarks: string;
  metadata_json: Record<string, unknown>;
  created_at: string;
}

export interface EvidenceExportPackage {
  id: string;
  approval_request_id: string;
  evidence_id: string;
  package_filename: string;
  package_sha256: string;
  package_size_bytes: number;
  download_count: number;
  last_downloaded_at?: string | null;
  expires_at?: string | null;
  created_at: string;
}

export interface EvidenceApprovalRequest {
  id: string;
  request_code: string;
  evidence_id: string;
  prison_id?: string | null;
  action_type: string;
  risk_classification: string;
  status: string;
  requester_id: string;
  requester_name: string;
  requester_role: string;
  assigned_approver_id?: string | null;
  approver_id?: string | null;
  approver_name: string;
  approver_role: string;
  reason: string;
  decision_remarks: string;
  request_payload: Record<string, unknown>;
  payload_hash: string;
  evidence_checksum_at_request: string;
  expires_at: string;
  decided_at?: string | null;
  executed_at?: string | null;
  execution_result: Record<string, unknown>;
  execution_error: string;
  created_at: string;
  updated_at: string;
  export_package?: EvidenceExportPackage | null;
  history: EvidenceApprovalHistoryItem[];
}


