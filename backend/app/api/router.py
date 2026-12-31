"""PRISON360 unified REST and WebSocket API routers."""

from __future__ import annotations

import asyncio
import csv
import io
import json
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    Request,
    UploadFile,
    WebSocket,
    WebSocketDisconnect,
    status,
)
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
from sqlalchemy import func, or_, text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import SessionLocal, get_db
from app.core.security import (
    create_access_token,
    decode_access_token,
    get_current_user,
    get_user_permissions,
    hash_password,
    require_permissions,
    verify_password,
)
from app.core.storage import (
    ALLOWED_AUDIO_EXTENSIONS,
    ALLOWED_EVIDENCE_EXTENSIONS,
    get_storage_backend,
    validate_audio_signature,
    validate_evidence_signature,
)
from app.models.entities import (
    Alert,
    AlertEscalationRule,
    AudioQualityReport,
    AudioSource,
    AuditLog,
    BackupArtifact,
    BackupJob,
    BackupSchedule,
    BackupVerification,
    CameraFeed,
    ConversationGraphEdge,
    ConversationGraphNode,
    DataQualityIssue,
    Detection,
    DetectionCategory,
    DetectionConfigVersion,
    DetectionRule,
    DiarizationJob,
    EvidenceCustodyEvent,
    EvidenceCustodyTransfer,
    EvidenceApprovalHistory,
    EvidenceApprovalPolicy,
    EvidenceApprovalRequest,
    EvidenceExportPackage,
    EvidenceItem,
    EvidenceLedgerCheckpoint,
    EvidenceLedgerEvent,
    EvidenceNote,
    EvidenceSigningKey,
    EvidenceVerificationRun,
    ExternalParticipant,
    GeneratedCaseSummary,
    Incident,
    LiveSession,
    ModelEvaluationRun,
    OfflineSyncJob,
    OfficerTask,
    Prison,
    RecoveryEvent,
    Recording,
    RestoreJob,
    Role,
    SecurityEvent,
    SecurityIncident,
    SpeakerCorrection,
    SpeakerSegment,
    SystemSetting,
    TrainingScenario,
    TrainingSession,
    TranscriptCorrection,
    TranscriptNlpAnalysis,
    TranscriptSegment,
    UnifiedEvent,
    User,
    UserMfaSetting,
    UserSession,
    VisualEvent,
)
from app.schemas.api import (
    AlertOut,
    AlertUpdateRequest,
    AnalyzeTextRequest,
    AudioSourceCreate,
    AudioSourceOut,
    AuditLogOut,
    BackupArtifactOut,
    BackupCreateRequest,
    BackupJobOut,
    BackupScheduleOut,
    BackupScheduleUpdateRequest,
    BackupVerificationOut,
    CustodyTransferAction,
    CustodyTransferCreate,
    CustodyTransferOut,
    DetectionCategoryOut,
    DetectionCategoryUpdate,
    DetectionExplanationOut,
    DetectionOut,
    DiarizationJobOut,
    EmbeddingJobOut,
    DetectionRuleCreate,
    DetectionRuleOut,
    DetectionRuleUpdate,
    EvidenceApprovalDecisionRequest,
    EvidenceApprovalHistoryOut,
    EvidenceApprovalPolicyOut,
    EvidenceApprovalPolicyUpdate,
    EvidenceApprovalRequestCreate,
    EvidenceApprovalRequestOut,
    EvidenceCheckpointOut,
    EvidenceCustodyCreate,
    EvidenceCustodyEventOut,
    EvidenceDetailOut,
    EvidenceExportPackageOut,
    EvidenceItemOut,
    EvidenceLedgerEventOut,
    EvidenceNoteCreate,
    EvidenceNoteOut,
    IncidentOut,
    IncidentUpdateRequest,
    LanguageIdentifyOut,
    LanguageIdentifyRequest,
    LiveSessionCreate,
    LiveSessionOut,
    LoginRequest,
    MfaDisableRequest,
    MfaEnrollOut,
    MfaVerifyOut,
    MfaVerifyRequest,
    NlpAnalysisOut,
    NlpAnalyzeRequest,
    PasswordResetRequest,
    RecoveryEventOut,
    ReauthRequest,
    RecordingDetailOut,
    RecordingOut,
    RefreshTokenRequest,
    RestoreApproveRequest,
    RestoreCreateRequest,
    RestoreJobOut,
    RoleSummary,
    SecurityEventOut,
    SemanticSearchRequest,
    SemanticSearchResponseOut,
    SpeakerCorrectionCreate,
    SpeakerCorrectionOut,
    SpeakerSegmentOut,
    SpeakerSummaryOut,
    ReindexRequest,
    TranscriptCorrectionCreate,
    TranscriptCorrectionOut,
    TranslateSegmentsRequest,
    SystemSettingOut,
    SystemSettingUpdate,
    TokenResponse,
    TranscriptSegmentOut,
    TranslateRequest,
    UserCreateRequest,
    UserSessionOut,
    UserSummary,
    UserUpdateRequest,
)
from app.services.asr_adapter import get_asr_adapter
from app.services.audio_utils import inspect_audio_metadata
from app.services.audit import record_audit_event
from app.services.contextual_classifier import get_contextual_classifier
from app.services.evidence_ledger import (
    SigningKeyUnavailableError,
    append_ledger_event,
    create_signed_checkpoint,
    verify_chain_continuity,
    verify_checkpoint_signature,
    verify_evidence_integrity,
)
from app.services.language_id import (
    LANGUAGE_LABELS,
    analyze_language_transitions,
    identify_segment_language,
)
from app.services.live_hub import alert_hub
from app.services.pipeline import analyze_and_persist_segment
from app.services.semantic_search import (
    EmbeddingModelUnavailableError,
    SemanticSearchDisabledError,
    index_segments_batch,
    run_semantic_search,
)
from app.services.zero_trust import (
    build_otpauth_uri,
    consume_recovery_code,
    create_user_session_and_refresh,
    decrypt_totp_secret,
    encrypt_totp_secret,
    generate_recovery_codes,
    generate_totp_secret,
    has_recent_reauthentication,
    record_auth_attempt,
    record_reauthentication,
    record_security_event,
    revoke_session,
    rotate_refresh_token,
    verify_totp_code,
)

api_router = APIRouter()
ws_router = APIRouter()
_setup_lock = threading.Lock()
_login_failures: Dict[str, List[float]] = {}
_login_lock = threading.Lock()
LOGIN_MAX_FAILURES = 10
LOGIN_WINDOW_SEC = 300.0


def _is_global_scope(user: User) -> bool:
    return "*" in get_user_permissions(user)


def _assert_prison_scope(user: User, prison_id: Optional[str]) -> None:
    """Enforce prison-level isolation for non-global-admin officers."""
    if "*" in get_user_permissions(user):
        return
    if user.prison_id and prison_id and user.prison_id != prison_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied: resource belongs to another prison facility.",
        )


def _filter_prison_scope(query, model, user: User):
    if "*" in get_user_permissions(user):
        return query
    if user.prison_id:
        return query.filter(or_(model.prison_id == user.prison_id, model.prison_id.is_(None)))
    return query


def _assert_linked_prison_scope(
    db: Session,
    user: User,
    recording_id: Optional[str],
    live_session_id: Optional[str],
) -> None:
    if "*" in get_user_permissions(user) or not user.prison_id:
        return
    if recording_id:
        rec = db.query(Recording).filter(Recording.id == recording_id).first()
        if rec:
            _assert_prison_scope(user, rec.prison_id)
    if live_session_id:
        sess = db.query(LiveSession).filter(LiveSession.id == live_session_id).first()
        if sess:
            _assert_prison_scope(user, sess.prison_id)


def _check_login_rate_limit(key: str) -> None:
    now = time.monotonic()
    with _login_lock:
        recent = [t for t in _login_failures.get(key, []) if now - t < LOGIN_WINDOW_SEC]
        _login_failures[key] = recent
        if len(recent) >= LOGIN_MAX_FAILURES:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many failed login attempts. Please wait before retrying.",
            )


def _record_login_failure(key: str) -> None:
    now = time.monotonic()
    with _login_lock:
        recent = [t for t in _login_failures.get(key, []) if now - t < LOGIN_WINDOW_SEC]
        recent.append(now)
        _login_failures[key] = recent


def _serialize_recording(rec: Recording, db: Session) -> RecordingOut:
    seg_count = db.query(func.count(TranscriptSegment.id)).filter(TranscriptSegment.recording_id == rec.id).scalar() or 0
    det_count = (
        db.query(func.count(Detection.id))
        .filter(Detection.recording_id == rec.id, Detection.category_code != "ROUTINE")
        .scalar()
        or 0
    )
    return RecordingOut(
        id=rec.id,
        reference_code=rec.reference_code,
        title=rec.title,
        original_filename=rec.original_filename,
        content_type=rec.content_type,
        file_size_bytes=rec.file_size_bytes,
        duration_seconds=rec.duration_seconds,
        sample_rate=rec.sample_rate,
        channels=rec.channels,
        integrity_hash_sha256=rec.integrity_hash_sha256,
        facility_zone=rec.facility_zone,
        source_id=rec.source_id,
        participant_label=rec.participant_label,
        consent_status=rec.consent_status,
        processing_status=rec.processing_status,
        processing_note=rec.processing_note,
        asr_engine_used=rec.asr_engine_used,
        detected_languages=list(rec.detected_languages or []),
        waveform_peaks=list(rec.waveform_peaks or []),
        is_demo_data=rec.is_demo_data,
        retention_days=rec.retention_days,
        recorded_at=rec.recorded_at,
        created_at=rec.created_at,
        analyzed_at=rec.analyzed_at,
        has_audio_file=bool(rec.storage_key and get_storage_backend().exists(rec.storage_key)),
        detection_count=det_count,
        segment_count=seg_count,
    )


def _user_name_map(db: Session) -> dict[str, str]:
    return {u.id: u.full_name for u in db.query(User).all()}


def _serialize_alert(alert: Alert, names: dict[str, str]) -> AlertOut:
    det = getattr(alert, "detection", None)
    return AlertOut(
        id=alert.id,
        alert_code=alert.alert_code,
        detection_id=alert.detection_id,
        recording_id=alert.recording_id,
        live_session_id=alert.live_session_id,
        category_code=alert.category_code,
        category_name=alert.category_name,
        priority=alert.priority,
        status=alert.status,
        summary=alert.summary,
        excerpt=alert.excerpt,
        timestamp_sec=alert.timestamp_sec,
        matched_signals=list(det.matched_signals or []) if det else [],
        explanation=det.explanation if det else "",
        assigned_to_id=alert.assigned_to_id,
        assigned_to_name=names.get(alert.assigned_to_id) if alert.assigned_to_id else None,
        officer_remarks=alert.officer_remarks,
        history=list(alert.history or []),
        acknowledged_at=alert.acknowledged_at,
        resolved_at=alert.resolved_at,
        is_demo_data=alert.is_demo_data,
        created_at=alert.created_at,
    )


def _serialize_incident(inc: Incident, names: dict[str, str]) -> IncidentOut:
    return IncidentOut(
        id=inc.id,
        reference_code=inc.reference_code,
        alert_id=inc.alert_id,
        detection_id=inc.detection_id,
        recording_id=inc.recording_id,
        live_session_id=inc.live_session_id,
        category_code=inc.category_code,
        category_name=inc.category_name,
        priority=inc.priority,
        status=inc.status,
        title=inc.title,
        transcript_excerpt=inc.transcript_excerpt,
        start_time_sec=inc.start_time_sec,
        end_time_sec=inc.end_time_sec,
        detection_metadata=dict(inc.detection_metadata or {}),
        assigned_to_id=inc.assigned_to_id,
        assigned_to_name=names.get(inc.assigned_to_id) if inc.assigned_to_id else None,
        officer_remarks=inc.officer_remarks,
        review_history=list(inc.review_history or []),
        is_auto_generated=inc.is_auto_generated,
        is_demo_data=inc.is_demo_data,
        created_at=inc.created_at,
        updated_at=inc.updated_at,
    )


def _bump_config_version(db: Session, summary: str, actor: User) -> int:
    latest = db.query(DetectionConfigVersion).order_by(DetectionConfigVersion.version_number.desc()).first()
    next_ver = (latest.version_number + 1) if latest else 1
    db.add(DetectionConfigVersion(version_number=next_ver, summary=summary, created_by_id=actor.id))
    db.flush()
    return next_ver


# ==============================================================================
# HEALTH & AI ENGINE STATUS
# ==============================================================================
@api_router.get("/health", tags=["Health"])
def health_check(db: Session = Depends(get_db)):
    settings = get_settings()
    asr = get_asr_adapter().status_info()
    db_ok = True
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        db_ok = False
    return {
        "status": "ok" if db_ok else "degraded",
        "database_backend": "sqlite" if settings.is_sqlite else "postgresql",
        "asr_engine": asr,
        "classifier": {"provider": settings.classifier_provider, "model_name": "contextual-rules-v1"},
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


@api_router.get("/ready", tags=["Health"])
def readiness_check(db: Session = Depends(get_db)):
    """Readiness probe verifying database connectivity and evidence storage accessibility."""
    try:
        db.execute(text("SELECT 1"))
        storage = get_storage_backend()
        _ = storage.exists("__ready_probe__")
    except Exception:
        return JSONResponse(status_code=503, content={"status": "not_ready"})
    return {"status": "ready"}


@api_router.get("/intelligence/status", tags=["AI Intelligence"])
def intelligence_status(current_user: User = Depends(get_current_user)):
    from app.services.diarization_adapter import get_diarization_adapter
    from app.services.ml_offensive_adapter import get_offensive_ml_classifier

    settings = get_settings()
    off_ml = get_offensive_ml_classifier()
    off_ready = off_ml.is_available()
    asr_info = get_asr_adapter().status_info()
    asr_info["multilingual_strategy"] = (
        "100% offline native-language transcription ONLY (task='transcribe', translation disabled) "
        "using local Faster-Whisper."
    )
    return {
        "asr": asr_info,
        "diarization": get_diarization_adapter().status_info(),
        "classifier": {
            "provider": settings.classifier_provider,
            "model_name": "contextual-rules-v1 + dcm-kn-en-charword-v2" if off_ready else "contextual-rules-v1",
            "auxiliary_ml_model": {
                "model_id": off_ml.model_id,
                "available": off_ready,
                "scope": "Kannada / Kannada-English abusive language fallback ONLY (trained on YouTube comments, NOT prison threats).",
                "format": "Pure NumPy/JSON portable weights (zero pickle skew)",
            },
            "capabilities": [
                "Contextual negation, news-report & hypothetical suppression",
                "Reported-speech de-escalation across surrounding segments",
                "Source-language preservation separate from English translation",
                "Versioned administrator-managed indicator rules (11 categories incl. Extortion & Bribery)",
            ],
            "note": (
                "Local-first deterministic contextual engine with rule-based indicator scores "
                "(NOT calibrated probabilities). No external LLM API required. All outputs are "
                "preliminary indicators requiring human verification."
            ),
        },
        "ethics_guardrails": {
            "voice_id_as_proof_of_identity": False,
            "emotion_or_guilt_inference": False,
            "mandatory_human_verification": True,
        },
    }


# ==============================================================================
# AUTHENTICATION & ONE-TIME INITIAL SETUP
# ==============================================================================
@api_router.get("/auth/setup-status", tags=["Auth"])
def setup_status(db: Session = Depends(get_db)):
    """Check whether initial administrator setup is required (zero users exist)."""
    return {"setup_required": (db.query(func.count(User.id)).scalar() or 0) == 0}


@api_router.post("/auth/setup", response_model=TokenResponse, status_code=201, tags=["Auth"])
def initial_admin_setup(payload: UserCreateRequest, request: Request, db: Session = Depends(get_db)):
    """One-time creation of the initial system administrator account.

    Guarded by a process lock and database transaction; disabled permanently once any user exists.
    """
    with _setup_lock:
        if (db.query(func.count(User.id)).scalar() or 0) > 0:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Initial setup is already complete. Please sign in.",
            )
        admin_role = db.query(Role).filter(Role.code == "ADMIN").first()
        if not admin_role:
            raise HTTPException(status_code=500, detail="System roles are not initialized.")

        user = User(
            email=payload.email.lower().strip(),
            full_name=payload.full_name.strip(),
            badge_number=payload.badge_number,
            facility=payload.facility.strip() or "Unassigned",
            password_hash=hash_password(payload.password),
            role_id=admin_role.id,
            is_active=True,
            last_login_at=datetime.now(timezone.utc),
        )
        db.add(user)
        db.flush()
        record_audit_event(
            db,
            action="INITIAL_ADMIN_CREATED",
            resource_type="USER",
            resource_id=user.id,
            actor=user,
            details={"email": user.email},
            ip_address=request.client.host if request.client else None,
        )
        db.commit()
        db.refresh(user)

    settings = get_settings()
    token = create_access_token(subject=user.id, role=user.role.code)
    return TokenResponse(
        access_token=token,
        expires_in_minutes=settings.access_token_expire_minutes,
        user=UserSummary.model_validate(user),
    )


@api_router.post("/auth/login", response_model=TokenResponse, tags=["Auth"])
def login(payload: LoginRequest, request: Request, response: Response, db: Session = Depends(get_db)):
    ip = request.client.host if request.client else "unknown"
    settings = get_settings()
    rate_key = f"{ip}:{payload.email.lower().strip()}"
    _check_login_rate_limit(rate_key)
    user = db.query(User).filter(User.email == payload.email.lower().strip()).first()
    if not user or not verify_password(payload.password, user.password_hash):
        _record_login_failure(rate_key)
        record_auth_attempt(db, email=payload.email, ip=ip, success=False, failure_reason="INVALID_CREDENTIALS")
        attempts = len(_login_failures.get(rate_key, []))
        if attempts >= settings.login_max_attempts:
            record_security_event(
                db,
                event_type="REPEATED_FAILED_LOGINS",
                severity="HIGH",
                user_id=user.id if user else None,
                ip=ip,
                details={"attempts": attempts},
            )
        record_audit_event(
            db,
            action="LOGIN_FAILED",
            resource_type="AUTH",
            details={"email": payload.email},
            ip_address=ip,
        )
        db.commit()
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password.")
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account is deactivated.")

    mfa = db.query(UserMfaSetting).filter(UserMfaSetting.user_id == user.id, UserMfaSetting.is_enabled == True).first()  # noqa: E712
    mfa_active = bool(mfa and settings.mfa_enabled)
    if mfa_active:
        if not payload.otp_code and not payload.recovery_code:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="MFA verification code required.",
                headers={"X-MFA-Required": "true"},
            )
        ok_mfa = False
        if payload.otp_code:
            secret = decrypt_totp_secret(mfa.encrypted_secret)
            ok_mfa = verify_totp_code(secret, payload.otp_code)
        elif payload.recovery_code:
            ok_mfa = consume_recovery_code(db, user.id, payload.recovery_code)
        if not ok_mfa:
            record_auth_attempt(db, email=payload.email, ip=ip, success=False, failure_reason="INVALID_MFA")
            record_security_event(
                db,
                event_type="INVALID_MFA_ATTEMPT",
                severity="HIGH",
                user_id=user.id,
                ip=ip,
                details={"method": "recovery" if payload.recovery_code else "totp"},
            )
            db.commit()
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid MFA or recovery code.")

    user.last_login_at = datetime.now(timezone.utc)
    record_auth_attempt(db, email=payload.email, ip=ip, success=True)
    ua = request.headers.get("user-agent", "Web Browser")
    sess, raw_refresh = create_user_session_and_refresh(db, user=user, device_summary=ua, ip=ip)
    record_audit_event(
        db,
        action="LOGIN_SUCCESS",
        resource_type="AUTH",
        resource_id=user.id,
        actor=user,
        details={"session_id": sess.id, "mfa_verified": mfa_active},
        ip_address=ip,
    )
    db.commit()
    db.refresh(user)

    token = create_access_token(subject=user.id, role=user.role.code, extra_claims={"sid": sess.id})
    response.set_cookie(
        key="prison360_access_token",
        value=token,
        httponly=True,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
        max_age=settings.access_token_expire_minutes * 60,
    )
    response.set_cookie(
        key="prison360_refresh_token",
        value=raw_refresh,
        httponly=True,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
        max_age=settings.refresh_token_ttl_days * 86400,
    )
    return TokenResponse(
        access_token=token,
        expires_in_minutes=settings.access_token_expire_minutes,
        refresh_token=raw_refresh,
        session_id=sess.id,
        mfa_enabled=mfa_active,
        user=UserSummary.model_validate(user),
    )


@api_router.get("/auth/me", response_model=UserSummary, tags=["Auth"])
def get_me(current_user: User = Depends(get_current_user)):
    return UserSummary.model_validate(current_user)


@api_router.post("/auth/mfa/enroll", response_model=MfaEnrollOut, tags=["Auth & Zero-Trust"])
def enroll_mfa(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    secret = generate_totp_secret()
    enc = encrypt_totp_secret(secret)
    existing = db.query(UserMfaSetting).filter(UserMfaSetting.user_id == current_user.id).first()
    if existing:
        existing.encrypted_secret = enc
        existing.is_enabled = False
    else:
        db.add(UserMfaSetting(user_id=current_user.id, encrypted_secret=enc, is_enabled=False))
    record_audit_event(db, action="MFA_ENROLLMENT_STARTED", resource_type="AUTH", resource_id=current_user.id, actor=current_user)
    db.commit()
    return MfaEnrollOut(otpauth_uri=build_otpauth_uri(current_user.email, secret), manual_secret=secret)


@api_router.post("/auth/mfa/verify-enrollment", response_model=MfaVerifyOut, tags=["Auth & Zero-Trust"])
def verify_mfa_enrollment(
    payload: MfaVerifyRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    mfa = db.query(UserMfaSetting).filter(UserMfaSetting.user_id == current_user.id).first()
    if not mfa:
        raise HTTPException(status_code=400, detail="MFA enrollment has not been initiated.")
    secret = decrypt_totp_secret(mfa.encrypted_secret)
    if not verify_totp_code(secret, payload.otp_code):
        raise HTTPException(status_code=400, detail="Invalid verification code.")
    mfa.is_enabled = True
    mfa.enrolled_at = datetime.now(timezone.utc)
    codes = generate_recovery_codes(db, current_user.id, count=8)
    record_reauthentication(db, current_user.id, "TOTP")
    record_audit_event(db, action="MFA_ENABLED", resource_type="AUTH", resource_id=current_user.id, actor=current_user)
    db.commit()
    return MfaVerifyOut(mfa_enabled=True, recovery_codes=codes)


@api_router.post("/auth/mfa/disable", tags=["Auth & Zero-Trust"])
def disable_mfa(
    payload: MfaDisableRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    mfa = db.query(UserMfaSetting).filter(UserMfaSetting.user_id == current_user.id, UserMfaSetting.is_enabled == True).first()  # noqa: E712
    if not mfa:
        return {"mfa_enabled": False}
    if not has_recent_reauthentication(db, current_user.id):
        if not payload.password or not verify_password(payload.password, current_user.password_hash):
            raise HTTPException(status_code=403, detail="Recent reauthentication or valid password required to disable MFA.")
    mfa.is_enabled = False
    record_audit_event(db, action="MFA_DISABLED", resource_type="AUTH", resource_id=current_user.id, actor=current_user)
    db.commit()
    return {"mfa_enabled": False}


@api_router.post("/auth/mfa/recovery", response_model=MfaVerifyOut, tags=["Auth & Zero-Trust"])
def regenerate_mfa_recovery_codes(
    payload: ReauthRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    mfa = db.query(UserMfaSetting).filter(UserMfaSetting.user_id == current_user.id, UserMfaSetting.is_enabled == True).first()  # noqa: E712
    if not mfa:
        raise HTTPException(status_code=400, detail="MFA is not enabled on this account.")
    if not has_recent_reauthentication(db, current_user.id):
        if not payload.password or not verify_password(payload.password, current_user.password_hash):
            raise HTTPException(status_code=403, detail="Reauthentication required to regenerate recovery codes.")
    codes = generate_recovery_codes(db, current_user.id, count=8)
    record_audit_event(db, action="MFA_RECOVERY_CODES_REGENERATED", resource_type="AUTH", resource_id=current_user.id, actor=current_user)
    db.commit()
    return MfaVerifyOut(mfa_enabled=True, recovery_codes=codes)


@api_router.post("/auth/reauthenticate", tags=["Auth & Zero-Trust"])
def reauthenticate_user(
    payload: ReauthRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    verified = False
    method = "PASSWORD"
    if payload.password and verify_password(payload.password, current_user.password_hash):
        verified = True
        method = "PASSWORD"
    elif payload.otp_code:
        mfa = db.query(UserMfaSetting).filter(UserMfaSetting.user_id == current_user.id, UserMfaSetting.is_enabled == True).first()  # noqa: E712
        if mfa and verify_totp_code(decrypt_totp_secret(mfa.encrypted_secret), payload.otp_code):
            verified = True
            method = "TOTP"
    if not verified:
        raise HTTPException(status_code=401, detail="Reauthentication failed.")
    rec = record_reauthentication(db, current_user.id, method)
    record_audit_event(db, action="REAUTHENTICATION_VERIFIED", resource_type="AUTH", resource_id=current_user.id, actor=current_user, details={"method": method})
    db.commit()
    return {"reauthenticated": True, "method": method, "expires_at": rec.expires_at.isoformat()}


@api_router.post("/auth/refresh", response_model=TokenResponse, tags=["Auth & Zero-Trust"])
def refresh_session_token(
    payload: RefreshTokenRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    raw = payload.refresh_token or request.cookies.get("prison360_refresh_token")
    if not raw:
        raise HTTPException(status_code=401, detail="Refresh token required.")
    ip = request.client.host if request.client else "unknown"
    user, sess, new_refresh = rotate_refresh_token(db, raw, ip)
    settings = get_settings()
    token = create_access_token(subject=user.id, role=user.role.code, extra_claims={"sid": sess.id})
    response.set_cookie(
        key="prison360_access_token",
        value=token,
        httponly=True,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
        max_age=settings.access_token_expire_minutes * 60,
    )
    response.set_cookie(
        key="prison360_refresh_token",
        value=new_refresh,
        httponly=True,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
        max_age=settings.refresh_token_ttl_days * 86400,
    )
    db.commit()
    return TokenResponse(
        access_token=token,
        expires_in_minutes=settings.access_token_expire_minutes,
        refresh_token=new_refresh,
        session_id=sess.id,
        user=UserSummary.model_validate(user),
    )


@api_router.post("/auth/logout", tags=["Auth & Zero-Trust"])
def logout_current_session(
    request: Request,
    response: Response,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    raw_tok = request.headers.get("authorization", "").replace("Bearer ", "").strip() or request.cookies.get("prison360_access_token")
    if raw_tok:
        try:
            claims = decode_access_token(raw_tok)
            sid = claims.get("sid")
            if sid:
                sess = db.query(UserSession).filter(UserSession.id == sid, UserSession.user_id == current_user.id).first()
                if sess:
                    revoke_session(db, sess, "USER_LOGOUT")
        except HTTPException:
            pass
    response.delete_cookie("prison360_access_token")
    response.delete_cookie("prison360_refresh_token")
    record_audit_event(db, action="LOGOUT", resource_type="AUTH", resource_id=current_user.id, actor=current_user)
    db.commit()
    return {"status": "logged_out"}


@api_router.post("/auth/logout-all", tags=["Auth & Zero-Trust"])
def logout_all_sessions(
    response: Response,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    sessions = db.query(UserSession).filter(UserSession.user_id == current_user.id, UserSession.status == "ACTIVE").all()
    for sess in sessions:
        revoke_session(db, sess, "USER_LOGOUT_ALL")
    response.delete_cookie("prison360_access_token")
    response.delete_cookie("prison360_refresh_token")
    record_audit_event(db, action="LOGOUT_ALL_SESSIONS", resource_type="AUTH", resource_id=current_user.id, actor=current_user, details={"revoked_count": len(sessions)})
    db.commit()
    return {"status": "logged_out_all", "revoked_count": len(sessions)}


@api_router.get("/auth/sessions", response_model=List[UserSessionOut], tags=["Auth & Zero-Trust"])
def list_my_sessions(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows = db.query(UserSession).filter(UserSession.user_id == current_user.id).order_by(UserSession.created_at.desc()).limit(50).all()
    return [UserSessionOut.model_validate(r) for r in rows]


@api_router.delete("/auth/sessions/{session_id}", tags=["Auth & Zero-Trust"])
def revoke_my_session(
    session_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    sess = db.query(UserSession).filter(UserSession.id == session_id, UserSession.user_id == current_user.id).first()
    if not sess:
        raise HTTPException(status_code=404, detail="Session not found.")
    revoke_session(db, sess, "USER_REVOKED")
    record_audit_event(db, action="SESSION_REVOKED", resource_type="SESSION", resource_id=sess.id, actor=current_user)
    db.commit()
    return {"status": "revoked", "session_id": sess.id}


@api_router.get("/admin/security/events", response_model=List[SecurityEventOut], tags=["Zero-Trust Admin"])
def list_security_events(
    limit: int = Query(default=100, ge=1, le=500),
    current_user: User = Depends(require_permissions("admin:manage")),
    db: Session = Depends(get_db),
):
    rows = db.query(SecurityEvent).order_by(SecurityEvent.created_at.desc()).limit(limit).all()
    return [SecurityEventOut.model_validate(r) for r in rows]


@api_router.post("/admin/security/sessions/{session_id}/revoke", tags=["Zero-Trust Admin"])
def admin_revoke_session(
    session_id: str,
    current_user: User = Depends(require_permissions("admin:manage")),
    db: Session = Depends(get_db),
):
    sess = db.query(UserSession).filter(UserSession.id == session_id).first()
    if not sess:
        raise HTTPException(status_code=404, detail="Session not found.")
    revoke_session(db, sess, "ADMIN_REVOKED")
    record_security_event(db, event_type="ADMIN_SESSION_REVOKED", severity="MEDIUM", user_id=sess.user_id, details={"session_id": sess.id, "revoked_by": current_user.id})
    record_audit_event(db, action="ADMIN_SESSION_REVOKED", resource_type="SESSION", resource_id=sess.id, actor=current_user, details={"target_user_id": sess.user_id})
    db.commit()
    return {"status": "revoked", "session_id": sess.id}


# ==============================================================================
# DASHBOARD OVERVIEW
# ==============================================================================
@api_router.get("/dashboard/overview", tags=["Dashboard"])
def dashboard_overview(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    total_recordings = db.query(func.count(Recording.id)).scalar() or 0
    active_live = (
        db.query(func.count(LiveSession.id))
        .filter(LiveSession.status.in_(["CONNECTING", "RECEIVING", "PROCESSING"]))
        .scalar()
        or 0
    )
    pending_reviews = (
        db.query(func.count(Alert.id))
        .filter(Alert.status.in_(["NEW", "ACKNOWLEDGED", "UNDER_REVIEW", "ESCALATED"]))
        .scalar()
        or 0
    )
    flagged_segments = (
        db.query(func.count(TranscriptSegment.id))
        .filter(TranscriptSegment.is_flagged == True)  # noqa: E712
        .scalar()
        or 0
    )
    open_incidents = (
        db.query(func.count(Incident.id))
        .filter(Incident.status.in_(["PENDING_REVIEW", "UNDER_INVESTIGATION", "ESCALATED"]))
        .scalar()
        or 0
    )

    cat_rows = (
        db.query(Detection.category_name, func.count(Detection.id))
        .filter(Detection.category_code != "ROUTINE")
        .group_by(Detection.category_name)
        .all()
    )
    category_distribution = [{"category": name, "count": cnt} for name, cnt in cat_rows]

    names = _user_name_map(db)
    recent_alerts = [
        _serialize_alert(a, names).model_dump(mode="json")
        for a in db.query(Alert).order_by(Alert.created_at.desc()).limit(6).all()
    ]
    recent_incidents = [
        _serialize_incident(i, names).model_dump(mode="json")
        for i in db.query(Incident).order_by(Incident.created_at.desc()).limit(6).all()
    ]
    recent_recordings = [
        _serialize_recording(r, db).model_dump(mode="json")
        for r in db.query(Recording).order_by(Recording.created_at.desc()).limit(6).all()
    ]
    sources = [
        AudioSourceOut.model_validate(s).model_dump(mode="json")
        for s in db.query(AudioSource).order_by(AudioSource.code.asc()).all()
    ]
    recent_audit = [
        AuditLogOut.model_validate(l).model_dump(mode="json")
        for l in db.query(AuditLog).order_by(AuditLog.created_at.desc()).limit(8).all()
    ]

    return {
        "metrics": {
            "total_recordings": total_recordings,
            "active_live_sessions": active_live,
            "pending_officer_reviews": pending_reviews,
            "flagged_segments": flagged_segments,
            "open_incidents": open_incidents,
        },
        "category_distribution": category_distribution,
        "recent_alerts": recent_alerts,
        "recent_incidents": recent_incidents,
        "recent_recordings": recent_recordings,
        "audio_sources": sources,
        "recent_audit_logs": recent_audit,
    }


# ==============================================================================
# RECORDED AUDIO ANALYSIS
# ==============================================================================
@api_router.get("/recordings", response_model=List[RecordingOut], tags=["Recordings"])
def list_recordings(
    search: Optional[str] = None,
    status_filter: Optional[str] = Query(default=None, alias="status"),
    flagged_only: bool = False,
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(require_permissions("recordings:view")),
    db: Session = Depends(get_db),
):
    q = _filter_prison_scope(db.query(Recording), Recording, current_user)
    if search and search.strip():
        like = f"%{search.strip()}%"
        matching_seg_rec_ids = (
            db.query(TranscriptSegment.recording_id)
            .filter(
                TranscriptSegment.recording_id.isnot(None),
                TranscriptSegment.text.ilike(like),
            )
            .subquery()
        )
        q = q.filter(
            or_(
                Recording.title.ilike(like),
                Recording.reference_code.ilike(like),
                Recording.facility_zone.ilike(like),
                Recording.original_filename.ilike(like),
                Recording.id.in_(matching_seg_rec_ids),
            )
        )
    if status_filter:
        q = q.filter(Recording.processing_status == status_filter)
    if flagged_only:
        flagged_rec_ids = (
            db.query(Detection.recording_id)
            .filter(Detection.recording_id.isnot(None), Detection.category_code != "ROUTINE")
            .subquery()
        )
        q = q.filter(Recording.id.in_(flagged_rec_ids))

    rows = q.order_by(Recording.created_at.desc()).offset(offset).limit(limit).all()
    return [_serialize_recording(r, db) for r in rows]


@api_router.post("/recordings/upload", response_model=RecordingDetailOut, status_code=201, tags=["Recordings"])
async def upload_recording(
    request: Request,
    file: UploadFile = File(...),
    title: str = Form(""),
    facility_zone: str = Form("Visitor Wing A"),
    participant_label: str = Form("Unverified Participants"),
    consent_status: str = Form("AUTHORISED_RECORDING"),
    manual_transcript: str = Form(""),
    run_asr: bool = Form(True),
    language: str = Form("auto"),
    current_user: User = Depends(require_permissions("recordings:upload")),
    db: Session = Depends(get_db),
):
    settings = get_settings()
    filename = file.filename or "recording.wav"
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_AUDIO_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported audio format '{ext}'. Allowed: {', '.join(sorted(ALLOWED_AUDIO_EXTENSIONS))}",
        )

    data = await file.read()
    max_bytes = settings.max_upload_size_mb * 1024 * 1024
    if len(data) == 0:
        raise HTTPException(status_code=400, detail="Uploaded audio file is empty.")
    if len(data) > max_bytes:
        raise HTTPException(status_code=413, detail=f"File exceeds {settings.max_upload_size_mb} MB limit.")
    if not validate_audio_signature(data, ext):
        raise HTTPException(status_code=400, detail=f"File contents do not match declared audio format '{ext}'.")

    storage = get_storage_backend()
    storage_key, sha256_hex, size_bytes = storage.save_bytes(data, filename, prefix="recordings")
    saved_path = storage.get_path(storage_key)
    duration_sec, sample_rate, channels, peaks = inspect_audio_metadata(saved_path)

    ref_code = f"REC-{datetime.now(timezone.utc).strftime('%Y%m%d')}-{uuid.uuid4().hex[:5].upper()}"
    rec = Recording(
        reference_code=ref_code,
        title=title.strip() or Path(filename).stem.replace("_", " ").title(),
        original_filename=filename,
        storage_key=storage_key,
        content_type=file.content_type or f"audio/{ext.lstrip('.')}",
        file_size_bytes=size_bytes,
        duration_seconds=duration_sec,
        sample_rate=sample_rate,
        channels=channels,
        integrity_hash_sha256=sha256_hex,
        facility_zone=facility_zone.strip() or "Visitor Wing A",
        prison_id=current_user.prison_id,
        participant_label=participant_label.strip() or "Unverified Participants",
        consent_status=consent_status,
        processing_status="PROCESSING",
        waveform_peaks=peaks,
        is_demo_data=False,
        uploaded_by_id=current_user.id,
        recorded_at=datetime.now(timezone.utc),
    )
    db.add(rec)
    db.flush()

    created_alerts: List[Alert] = []
    if manual_transcript.strip():
        lines = [ln.strip() for ln in manual_transcript.splitlines() if ln.strip()]
        seg_dur = (duration_sec / len(lines)) if (duration_sec > 0 and lines) else 6.0
        prev_txt = ""
        for idx, line in enumerate(lines):
            _, _, alert, _ = analyze_and_persist_segment(
                db=db,
                text=line,
                start_time_sec=idx * seg_dur,
                end_time_sec=(idx + 1) * seg_dur,
                speaker_label="Speaker Unknown",
                asr_confidence=None,
                recording=rec,
                segment_index=idx,
                neighbor_context=prev_txt,
                is_demo_data=False,
            )
            if alert:
                created_alerts.append(alert)
            prev_txt = line
        rec.processing_status = "COMPLETED"
        rec.asr_engine_used = "manual-transcript-input"
        rec.processing_note = f"Analyzed {len(lines)} submitted transcript segment(s) with contextual classifier."
        rec.analyzed_at = datetime.now(timezone.utc)
    elif run_asr:
        lang_arg = None if language in ("auto", "", "und") else language.split("-")[0]
        asr_result = await asyncio.to_thread(get_asr_adapter().transcribe_file, saved_path, language=lang_arg)
        rec.asr_engine_used = asr_result.engine
        rec.processing_note = asr_result.note
        if asr_result.status == "COMPLETED" and asr_result.segments:
            n_segs = len(asr_result.segments)
            for idx, seg in enumerate(asr_result.segments):
                prev_ctx = asr_result.segments[idx - 1].text if idx > 0 else ""
                next_ctx = asr_result.segments[idx + 1].text if idx + 1 < n_segs else ""
                neighbor = " | ".join(x for x in (prev_ctx, next_ctx) if x)
                _, _, alert, _ = analyze_and_persist_segment(
                    db=db,
                    text=seg.text,
                    start_time_sec=seg.start_time_sec,
                    end_time_sec=seg.end_time_sec,
                    speaker_label=seg.speaker_label,
                    speaker_uncertainty=seg.speaker_uncertainty,
                    asr_confidence=seg.confidence,
                    recording=rec,
                    segment_index=idx,
                    neighbor_context=neighbor,
                    source_language_code=seg.detected_language or lang_arg,
                    text_mode=seg.text_mode,
                    translated_text=seg.translated_text,
                    is_demo_data=False,
                )
                if alert:
                    created_alerts.append(alert)
            rec.processing_status = "COMPLETED"
            rec.analyzed_at = datetime.now(timezone.utc)
        else:
            rec.processing_status = asr_result.status
    else:
        rec.processing_status = "TRANSCRIPTION_PENDING"
        rec.processing_note = "Audio securely stored. Automatic ASR skipped by request."

    record_audit_event(
        db,
        action="RECORDING_UPLOADED",
        resource_type="RECORDING",
        resource_id=rec.id,
        actor=current_user,
        details={"reference_code": ref_code, "filename": filename, "size_bytes": size_bytes, "status": rec.processing_status},
        ip_address=request.client.host if request.client else None,
    )
    db.commit()

    # Broadcast newly generated alerts to live subscribers within prison scope
    names = _user_name_map(db)
    for alert in created_alerts:
        await alert_hub.broadcast("alert.created", _serialize_alert(alert, names).model_dump(mode="json"), prison_id=rec.prison_id)

    return get_recording_detail(rec.id, request, current_user, db)


@api_router.get("/recordings/{recording_id}", response_model=RecordingDetailOut, tags=["Recordings"])
def get_recording_detail(
    recording_id: str,
    request: Request,
    current_user: User = Depends(require_permissions("recordings:view")),
    db: Session = Depends(get_db),
):
    rec = db.query(Recording).filter(Recording.id == recording_id).first()
    if not rec:
        raise HTTPException(status_code=404, detail="Recording not found.")
    _assert_prison_scope(current_user, rec.prison_id)
    base = _serialize_recording(rec, db)
    segments = (
        db.query(TranscriptSegment)
        .filter(TranscriptSegment.recording_id == rec.id)
        .order_by(TranscriptSegment.start_time_sec.asc(), TranscriptSegment.segment_index.asc())
        .all()
    )
    detections = (
        db.query(Detection)
        .filter(Detection.recording_id == rec.id)
        .order_by(Detection.start_time_sec.asc())
        .all()
    )
    notes = (
        db.query(EvidenceNote)
        .filter(EvidenceNote.recording_id == rec.id)
        .order_by(EvidenceNote.created_at.desc())
        .all()
    )
    return RecordingDetailOut(
        **base.model_dump(),
        segments=[TranscriptSegmentOut.model_validate(s) for s in segments],
        detections=[DetectionOut.model_validate(d) for d in detections],
        evidence_notes=[EvidenceNoteOut.model_validate(n) for n in notes],
    )


@api_router.get("/recordings/{recording_id}/audio", tags=["Recordings"])
def stream_recording_audio(
    recording_id: str,
    request: Request,
    current_user: User = Depends(require_permissions("recordings:view")),
    db: Session = Depends(get_db),
):
    """Protected audio streaming endpoint — requires auth and logs access."""
    rec = db.query(Recording).filter(Recording.id == recording_id).first()
    if not rec:
        raise HTTPException(status_code=404, detail="Recording not found.")
    _assert_prison_scope(current_user, rec.prison_id)
    if not rec.storage_key:
        raise HTTPException(status_code=404, detail="No binary audio file attached to this simulated demo record.")
    storage = get_storage_backend()
    if not storage.exists(rec.storage_key):
        raise HTTPException(status_code=404, detail="Protected audio file missing from storage vault.")
    record_audit_event(
        db,
        action="EVIDENCE_AUDIO_ACCESSED",
        resource_type="RECORDING",
        resource_id=rec.id,
        actor=current_user,
        details={"reference_code": rec.reference_code},
        ip_address=request.client.host if request.client else None,
    )
    db.commit()
    return FileResponse(path=storage.get_path(rec.storage_key), media_type=rec.content_type, filename=rec.original_filename)


@api_router.post("/recordings/{recording_id}/reprocess", response_model=RecordingDetailOut, tags=["Recordings"])
async def reprocess_recording_asr(
    recording_id: str,
    request: Request,
    language: Optional[str] = Query(default=None),
    current_user: User = Depends(require_permissions("recordings:upload")),
    db: Session = Depends(get_db),
):
    """Re-run automatic multilingual speech-to-text and contextual detection on an uploaded recording."""
    rec = db.query(Recording).filter(Recording.id == recording_id).first()
    if not rec:
        raise HTTPException(status_code=404, detail="Recording not found.")
    _assert_prison_scope(current_user, rec.prison_id)
    if not rec.storage_key:
        raise HTTPException(
            status_code=400,
            detail="Cannot run ASR on a simulated demo record with no attached audio binary.",
        )
    storage = get_storage_backend()
    if not storage.exists(rec.storage_key):
        raise HTTPException(status_code=404, detail="Audio file not found in protected storage vault.")
    if rec.processing_status == "PROCESSING":
        raise HTTPException(status_code=409, detail="Recording is already being processed.")

    previous_status = rec.processing_status
    previous_engine = rec.asr_engine_used
    rec.processing_status = "PROCESSING"
    db.commit()

    saved_path = storage.get_path(rec.storage_key)
    lang_arg = None if (not language or language in ("auto", "und")) else language.split("-")[0]
    try:
        asr_result = await asyncio.to_thread(get_asr_adapter().transcribe_file, saved_path, language=lang_arg)
    except Exception as exc:
        rec.processing_status = "FAILED" if previous_status != "COMPLETED" else previous_status
        rec.processing_note = f"ASR reprocessing error: {str(exc)[:180]}"
        db.commit()
        raise HTTPException(status_code=500, detail="ASR reprocessing failed safely; existing data preserved.")

    rec.asr_engine_used = asr_result.engine
    rec.processing_note = asr_result.note

    created_alerts: List[Alert] = []
    if asr_result.status == "COMPLETED" and asr_result.segments:
        # Preserve previous transcript version in EvidenceNote before replacing unreviewed segments
        old_segs = (
            db.query(TranscriptSegment)
            .filter(TranscriptSegment.recording_id == rec.id)
            .order_by(TranscriptSegment.start_time_sec.asc(), TranscriptSegment.segment_index.asc())
            .all()
        )
        if old_segs:
            archived_lines = [
                f"[{s.start_time_sec:.1f}-{s.end_time_sec:.1f}s] {s.speaker_label} ({s.language_code}): {s.text}"
                for s in old_segs[:50]
            ]
            archive_body = (
                f"[Reprocess Archive | Previous Engine: {previous_engine or 'unknown'} | "
                f"Analyzed At: {rec.analyzed_at.isoformat() if rec.analyzed_at else 'n/a'} | "
                f"Segments: {len(old_segs)}]\n" + "\n".join(archived_lines)
            )
            db.add(
                EvidenceNote(
                    recording_id=rec.id,
                    author_id=current_user.id,
                    author_name=f"{current_user.full_name} (Reprocess Archive)",
                    note=archive_body,
                )
            )
        # Preserve human-reviewed alerts and incidents! Only remove unreviewed NEW/PENDING records
        # linked to this recording before inserting fresh segments & detections.
        db.query(Incident).filter(
            Incident.recording_id == rec.id,
            Incident.is_auto_generated == True,  # noqa: E712
            Incident.status == "PENDING_REVIEW",
        ).delete(synchronize_session=False)
        db.query(Alert).filter(
            Alert.recording_id == rec.id,
            Alert.status == "NEW",
        ).delete(synchronize_session=False)
        # Detach any remaining reviewed alerts' FK to old detections before replacing detections
        remaining_det_ids = {
            a.detection_id for a in db.query(Alert).filter(Alert.recording_id == rec.id).all() if a.detection_id
        }
        del_det_q = db.query(Detection).filter(Detection.recording_id == rec.id)
        if remaining_det_ids:
            del_det_q = del_det_q.filter(~Detection.id.in_(remaining_det_ids))
        del_det_q.delete(synchronize_session=False)
        # Detach segment references from any retained reviewed detections
        if remaining_det_ids:
            db.query(Detection).filter(Detection.id.in_(remaining_det_ids)).update(
                {Detection.segment_id: None}, synchronize_session=False
            )
        db.query(TranscriptSegment).filter(TranscriptSegment.recording_id == rec.id).delete(synchronize_session=False)
        rec.detected_languages = []
        db.flush()

        n_segs = len(asr_result.segments)
        for idx, seg in enumerate(asr_result.segments):
            prev_ctx = asr_result.segments[idx - 1].text if idx > 0 else ""
            next_ctx = asr_result.segments[idx + 1].text if idx + 1 < n_segs else ""
            neighbor = " | ".join(x for x in (prev_ctx, next_ctx) if x)
            _, _, alert, _ = analyze_and_persist_segment(
                db=db,
                text=seg.text,
                start_time_sec=seg.start_time_sec,
                end_time_sec=seg.end_time_sec,
                speaker_label=seg.speaker_label,
                speaker_uncertainty=seg.speaker_uncertainty,
                asr_confidence=seg.confidence,
                recording=rec,
                segment_index=idx,
                neighbor_context=neighbor,
                source_language_code=seg.detected_language or lang_arg,
                text_mode=seg.text_mode,
                translated_text=seg.translated_text,
                is_demo_data=rec.is_demo_data,
            )
            if alert:
                created_alerts.append(alert)
        rec.processing_status = "COMPLETED"
        rec.analyzed_at = datetime.now(timezone.utc)
    else:
        # Never silently replace existing original transcripts when ASR fails or returns 0 segments!
        existing_seg_cnt = db.query(func.count(TranscriptSegment.id)).filter(TranscriptSegment.recording_id == rec.id).scalar() or 0
        if existing_seg_cnt == 0:
            rec.processing_status = asr_result.status
        else:
            rec.processing_status = "COMPLETED" if previous_status == "PROCESSING" else previous_status
            rec.processing_note = f"{asr_result.note} (Preserved {existing_seg_cnt} existing transcript segment(s).)"

    record_audit_event(
        db,
        action="RECORDING_ASR_REPROCESSED",
        resource_type="RECORDING",
        resource_id=rec.id,
        actor=current_user,
        details={"status": rec.processing_status, "engine": rec.asr_engine_used, "segments": len(asr_result.segments)},
        ip_address=request.client.host if request.client else None,
    )
    db.commit()

    names = _user_name_map(db)
    for alert in created_alerts:
        await alert_hub.broadcast("alert.created", _serialize_alert(alert, names).model_dump(mode="json"), prison_id=rec.prison_id)

    return get_recording_detail(rec.id, request, current_user, db)


@api_router.post("/recordings/reprocess-pending", tags=["Recordings"])
async def reprocess_pending_recordings(
    request: Request,
    limit: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(require_permissions("recordings:upload")),
    db: Session = Depends(get_db),
):
    """Batch-reprocess authorized recordings stuck in TRANSCRIPTION_PENDING."""
    perms = get_user_permissions(current_user)
    q = db.query(Recording).filter(Recording.processing_status == "TRANSCRIPTION_PENDING")
    if "*" not in perms and current_user.prison_id:
        q = q.filter(Recording.prison_id == current_user.prison_id)

    pending = q.order_by(Recording.created_at.asc()).limit(limit).all()
    storage = get_storage_backend()
    processed: List[Dict[str, Any]] = []
    for rec in pending:
        if not rec.storage_key or not storage.exists(rec.storage_key):
            rec.processing_status = "FAILED"
            rec.processing_note = "Audio file missing from protected storage; cannot transcribe."
            processed.append({"id": rec.id, "reference_code": rec.reference_code, "status": rec.processing_status})
            continue
        asr_result = await asyncio.to_thread(get_asr_adapter().transcribe_file, storage.get_path(rec.storage_key), language=None)
        rec.asr_engine_used = asr_result.engine
        rec.processing_note = asr_result.note
        if asr_result.status == "COMPLETED" and asr_result.segments:
            n_segs = len(asr_result.segments)
            for idx, seg in enumerate(asr_result.segments):
                prev_ctx = asr_result.segments[idx - 1].text if idx > 0 else ""
                next_ctx = asr_result.segments[idx + 1].text if idx + 1 < n_segs else ""
                analyze_and_persist_segment(
                    db=db,
                    text=seg.text,
                    start_time_sec=seg.start_time_sec,
                    end_time_sec=seg.end_time_sec,
                    speaker_label=seg.speaker_label,
                    speaker_uncertainty=seg.speaker_uncertainty,
                    asr_confidence=seg.confidence,
                    recording=rec,
                    segment_index=idx,
                    neighbor_context=" | ".join(x for x in (prev_ctx, next_ctx) if x),
                    source_language_code=seg.detected_language,
                    text_mode=seg.text_mode,
                    translated_text=seg.translated_text,
                    is_demo_data=rec.is_demo_data,
                )
            rec.processing_status = "COMPLETED"
            rec.analyzed_at = datetime.now(timezone.utc)
        else:
            rec.processing_status = asr_result.status
        processed.append({"id": rec.id, "reference_code": rec.reference_code, "status": rec.processing_status})

    record_audit_event(
        db,
        action="RECORDINGS_BATCH_REPROCESS_PENDING",
        resource_type="RECORDING",
        resource_id="batch",
        actor=current_user,
        details={"count": len(processed)},
        ip_address=request.client.host if request.client else None,
    )
    db.commit()
    return {"processed_count": len(processed), "items": processed}


@api_router.delete("/recordings/{recording_id}", status_code=204, tags=["Recordings"])
def delete_recording(
    recording_id: str,
    request: Request,
    current_user: User = Depends(require_permissions("recordings:upload")),
    db: Session = Depends(get_db),
):
    """Delete a recording and its protected vault file (Admin or uploader only)."""
    rec = db.query(Recording).filter(Recording.id == recording_id).first()
    if not rec:
        raise HTTPException(status_code=404, detail="Recording not found.")
    _assert_prison_scope(current_user, rec.prison_id)
    is_admin = "*" in (current_user.role.permissions or [])
    if not is_admin and rec.uploaded_by_id != current_user.id:
        raise HTTPException(status_code=403, detail="Only administrators or the uploading officer may delete this recording.")

    # Increment 4: Block deletion if linked evidence is under Legal Hold or an open incident exists
    held_evidence = (
        db.query(EvidenceItem)
        .filter(
            EvidenceItem.recording_id == rec.id,
            or_(EvidenceItem.legal_hold.is_(True), EvidenceItem.status == "LEGAL_HOLD"),
        )
        .first()
    )
    if held_evidence:
        record_audit_event(
            db,
            action="RECORDING_DELETE_BLOCKED",
            resource_type="RECORDING",
            resource_id=rec.id,
            actor=current_user,
            details={"reason": "LEGAL_HOLD", "evidence_id": held_evidence.id},
            ip_address=request.client.host if request.client else None,
        )
        db.commit()
        raise HTTPException(
            status_code=409,
            detail="Recording cannot be deleted while linked evidence is under Legal Hold.",
        )

    open_incident = (
        db.query(Incident)
        .filter(Incident.recording_id == rec.id, Incident.status != "CLOSED")
        .first()
    )
    if open_incident:
        record_audit_event(
            db,
            action="RECORDING_DELETE_BLOCKED",
            resource_type="RECORDING",
            resource_id=rec.id,
            actor=current_user,
            details={"reason": "OPEN_INCIDENT", "incident_id": open_incident.id, "status": open_incident.status},
            ip_address=request.client.host if request.client else None,
        )
        db.commit()
        raise HTTPException(
            status_code=409,
            detail=f"Recording cannot be deleted while linked incident {open_incident.reference_code} is {open_incident.status}.",
        )

    if rec.storage_key:
        try:
            get_storage_backend().delete(rec.storage_key)
        except Exception:
            pass

    db.query(EvidenceItem).filter(EvidenceItem.recording_id == rec.id).update(
        {EvidenceItem.recording_id: None}, synchronize_session=False
    )
    db.query(Incident).filter(Incident.recording_id == rec.id).delete(synchronize_session=False)
    db.query(Alert).filter(Alert.recording_id == rec.id).delete(synchronize_session=False)
    ref_code = rec.reference_code
    db.delete(rec)
    record_audit_event(
        db,
        action="RECORDING_DELETED",
        resource_type="RECORDING",
        resource_id=recording_id,
        actor=current_user,
        details={"reference_code": ref_code},
        ip_address=request.client.host if request.client else None,
    )
    db.commit()
    return None


def _run_integrity_verification(recording_id: str, request: Request, current_user: User, db: Session) -> dict:
    rec = db.query(Recording).filter(Recording.id == recording_id).first()
    if not rec:
        raise HTTPException(status_code=404, detail="Recording not found.")
    _assert_prison_scope(current_user, rec.prison_id)
    disclaimer = (
        "A checksum match establishes file integrity against the recorded checksum; "
        "it does not independently prove authenticity or chain of custody."
    )
    if not rec.storage_key:
        return {
            "verified": False,
            "reason": "Simulated demo record has no attached binary file.",
            "expected_sha256": rec.integrity_hash_sha256,
            "current_sha256": None,
            "note": disclaimer,
        }
    storage = get_storage_backend()
    current_sha256 = storage.compute_sha256(rec.storage_key)
    verified = bool(current_sha256 and current_sha256.lower() == rec.integrity_hash_sha256.lower())
    record_audit_event(
        db,
        action="INTEGRITY_VERIFIED",
        resource_type="RECORDING",
        resource_id=rec.id,
        actor=current_user,
        details={"verified": verified, "expected_sha256": rec.integrity_hash_sha256, "current_sha256": current_sha256},
        ip_address=request.client.host if request.client else None,
    )
    db.commit()
    return {
        "verified": verified,
        "expected_sha256": rec.integrity_hash_sha256,
        "current_sha256": current_sha256,
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "note": disclaimer,
    }


@api_router.get("/recordings/{recording_id}/verify", tags=["Recordings"])
def verify_recording_integrity_get(
    recording_id: str,
    request: Request,
    current_user: User = Depends(require_permissions("recordings:view")),
    db: Session = Depends(get_db),
):
    return _run_integrity_verification(recording_id, request, current_user, db)


@api_router.post("/recordings/{recording_id}/verify-integrity", tags=["Recordings"])
def verify_recording_integrity(
    recording_id: str,
    request: Request,
    current_user: User = Depends(require_permissions("recordings:view")),
    db: Session = Depends(get_db),
):
    return _run_integrity_verification(recording_id, request, current_user, db)


@api_router.get("/recordings/{recording_id}/speakers", tags=["Speaker Diarization"])
def get_recording_speakers(
    recording_id: str,
    current_user: User = Depends(require_permissions("recordings:view")),
    db: Session = Depends(get_db),
):
    rec = db.query(Recording).filter(Recording.id == recording_id).first()
    if not rec:
        raise HTTPException(status_code=404, detail="Recording not found.")
    _assert_prison_scope(current_user, rec.prison_id)

    rows = (
        db.query(SpeakerSegment)
        .filter(SpeakerSegment.recording_id == recording_id)
        .order_by(SpeakerSegment.start_time_sec.asc())
        .all()
    )
    summary_map: Dict[str, Dict[str, Any]] = {}
    for r in rows:
        entry = summary_map.setdefault(
            r.speaker_label,
            {
                "speaker_label": r.speaker_label,
                "segment_count": 0,
                "total_duration_sec": 0.0,
                "uncertain_count": 0,
                "overlap_count": 0,
            },
        )
        entry["segment_count"] += 1
        entry["total_duration_sec"] = round(entry["total_duration_sec"] + max(0.0, r.end_time_sec - r.start_time_sec), 2)
        if r.is_uncertain:
            entry["uncertain_count"] += 1
        if r.is_overlap:
            entry["overlap_count"] += 1

    corrections = (
        db.query(SpeakerCorrection)
        .filter(SpeakerCorrection.recording_id == recording_id)
        .order_by(SpeakerCorrection.created_at.desc())
        .all()
    )
    return {
        "recording_id": recording_id,
        "speakers": [SpeakerSummaryOut(**v).model_dump(mode="json") for v in summary_map.values()],
        "corrections": [SpeakerCorrectionOut.model_validate(c).model_dump(mode="json") for c in corrections],
    }


@api_router.get("/recordings/{recording_id}/speaker-segments", response_model=List[SpeakerSegmentOut], tags=["Speaker Diarization"])
def get_recording_speaker_segments(
    recording_id: str,
    current_user: User = Depends(require_permissions("recordings:view")),
    db: Session = Depends(get_db),
):
    rec = db.query(Recording).filter(Recording.id == recording_id).first()
    if not rec:
        raise HTTPException(status_code=404, detail="Recording not found.")
    _assert_prison_scope(current_user, rec.prison_id)

    rows = (
        db.query(SpeakerSegment)
        .filter(SpeakerSegment.recording_id == recording_id)
        .order_by(SpeakerSegment.start_time_sec.asc())
        .all()
    )
    return [SpeakerSegmentOut.model_validate(r) for r in rows]


@api_router.post("/recordings/{recording_id}/diarize", response_model=DiarizationJobOut, tags=["Speaker Diarization"])
def diarize_recording_endpoint(
    recording_id: str,
    current_user: User = Depends(require_permissions("recordings:upload")),
    db: Session = Depends(get_db),
):
    from app.services.diarization_adapter import (
        DiarizationDisabledError,
        DiarizationModelUnavailableError,
        diarize_recording,
    )

    rec = db.query(Recording).filter(Recording.id == recording_id).first()
    if not rec:
        raise HTTPException(status_code=404, detail="Recording not found.")
    _assert_prison_scope(current_user, rec.prison_id)
    if not rec.storage_key:
        raise HTTPException(status_code=400, detail="Recording has no stored audio file to diarize.")
    audio_path = get_storage_backend().get_path(rec.storage_key)
    if not audio_path or not audio_path.exists():
        raise HTTPException(status_code=404, detail="Stored audio file is missing.")

    try:
        job, _ = diarize_recording(db, rec, audio_path, requested_by_id=current_user.id)
    except DiarizationDisabledError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except DiarizationModelUnavailableError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    record_audit_event(
        db,
        action="RECORDING_DIARIZED",
        resource_type="recording",
        resource_id=rec.id,
        actor=current_user,
        details={"job_id": job.id, "speaker_count": job.speaker_count, "segment_count": job.segment_count},
    )
    db.commit()
    return DiarizationJobOut.model_validate(job)


@api_router.get("/speakers/processing-status/{job_id}", response_model=DiarizationJobOut, tags=["Speaker Diarization"])
def get_diarization_job_status(
    job_id: str,
    current_user: User = Depends(require_permissions("recordings:view")),
    db: Session = Depends(get_db),
):
    job = db.query(DiarizationJob).filter(DiarizationJob.id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="Diarization job not found.")
    rec = db.query(Recording).filter(Recording.id == job.recording_id).first()
    if rec:
        _assert_prison_scope(current_user, rec.prison_id)
    return DiarizationJobOut.model_validate(job)


@api_router.post("/recordings/{recording_id}/speaker-corrections", response_model=SpeakerCorrectionOut, status_code=201, tags=["Speaker Diarization"])
def correct_speaker_assignment(
    recording_id: str,
    payload: SpeakerCorrectionCreate,
    current_user: User = Depends(require_permissions("recordings:upload")),
    db: Session = Depends(get_db),
):
    rec = db.query(Recording).filter(Recording.id == recording_id).first()
    if not rec:
        raise HTTPException(status_code=404, detail="Recording not found.")
    _assert_prison_scope(current_user, rec.prison_id)

    sp_seg = None
    if payload.speaker_segment_id:
        sp_seg = (
            db.query(SpeakerSegment)
            .filter(SpeakerSegment.id == payload.speaker_segment_id, SpeakerSegment.recording_id == recording_id)
            .first()
        )
        if not sp_seg:
            raise HTTPException(status_code=404, detail="Speaker segment not found.")

    tr_seg = None
    tr_seg_id = payload.transcript_segment_id or (sp_seg.transcript_segment_id if sp_seg else None)
    if tr_seg_id:
        tr_seg = (
            db.query(TranscriptSegment)
            .filter(TranscriptSegment.id == tr_seg_id, TranscriptSegment.recording_id == recording_id)
            .first()
        )

    new_label = "Speaker Unknown" if payload.action_type == "MARK_UNKNOWN" else payload.corrected_speaker_label.strip()
    orig_label = (sp_seg.speaker_label if sp_seg else (tr_seg.speaker_label if tr_seg else "Speaker Unknown"))

    corr = SpeakerCorrection(
        recording_id=recording_id,
        speaker_segment_id=sp_seg.id if sp_seg else None,
        transcript_segment_id=tr_seg.id if tr_seg else None,
        original_speaker_label=orig_label,
        corrected_speaker_label=new_label,
        action_type=payload.action_type,
        reason=payload.reason.strip(),
        officer_id=current_user.id,
        officer_name=current_user.full_name,
    )
    db.add(corr)

    if sp_seg:
        sp_seg.speaker_label = new_label
        sp_seg.is_uncertain = new_label == "Speaker Unknown"
    if tr_seg:
        tr_seg.speaker_label = new_label
        tr_seg.speaker_uncertainty = new_label == "Speaker Unknown"

    record_audit_event(
        db,
        action="SPEAKER_ASSIGNMENT_CORRECTED",
        resource_type="recording",
        resource_id=recording_id,
        actor=current_user,
        details={
            "action_type": payload.action_type,
            "original_speaker_label": orig_label,
            "corrected_speaker_label": new_label,
        },
    )
    db.commit()
    db.refresh(corr)
    return SpeakerCorrectionOut.model_validate(corr)


@api_router.get("/recordings/{recording_id}/speaker-transcript", tags=["Speaker Diarization"])
def get_speaker_transcript(
    recording_id: str,
    speaker: Optional[str] = Query(default=None),
    current_user: User = Depends(require_permissions("recordings:view")),
    db: Session = Depends(get_db),
):
    rec = db.query(Recording).filter(Recording.id == recording_id).first()
    if not rec:
        raise HTTPException(status_code=404, detail="Recording not found.")
    _assert_prison_scope(current_user, rec.prison_id)

    q = db.query(TranscriptSegment).filter(TranscriptSegment.recording_id == recording_id)
    if speaker:
        q = q.filter(TranscriptSegment.speaker_label == speaker)
    segs = q.order_by(TranscriptSegment.start_time_sec.asc(), TranscriptSegment.segment_index.asc()).all()
    latest_job = (
        db.query(DiarizationJob)
        .filter(DiarizationJob.recording_id == recording_id)
        .order_by(DiarizationJob.created_at.desc())
        .first()
    )
    return {
        "recording_id": recording_id,
        "diarization_model": latest_job.model_name if latest_job else get_settings().diarization_model,
        "segments": [
            {
                "segment_id": s.id,
                "recording_id": s.recording_id,
                "start_time_sec": s.start_time_sec,
                "end_time_sec": s.end_time_sec,
                "speaker_label": s.speaker_label,
                "speaker_uncertainty": s.speaker_uncertainty,
                "speaker_status": "UNCERTAIN" if s.speaker_uncertainty else "ASSIGNED",
                "language_code": s.language_code,
                "text": s.text,
            }
            for s in segs
        ],
    }


@api_router.patch("/recordings/{recording_id}/segments/{segment_id}/speaker", response_model=SpeakerCorrectionOut, tags=["Speaker Diarization"])
def patch_segment_speaker(
    recording_id: str,
    segment_id: str,
    payload: Dict[str, Any],
    current_user: User = Depends(require_permissions("recordings:upload")),
    db: Session = Depends(get_db),
):
    _assert_not_auditor(current_user)
    rec = db.query(Recording).filter(Recording.id == recording_id).first()
    if not rec:
        raise HTTPException(status_code=404, detail="Recording not found.")
    _assert_prison_scope(current_user, rec.prison_id)

    tr_seg = (
        db.query(TranscriptSegment)
        .filter(TranscriptSegment.id == segment_id, TranscriptSegment.recording_id == recording_id)
        .first()
    )
    if not tr_seg:
        raise HTTPException(status_code=404, detail="Transcript segment not found.")

    action_type = str(payload.get("action_type", "REASSIGN")).upper()
    if action_type not in {"REASSIGN", "MARK_UNKNOWN", "MERGE", "SPLIT"}:
        action_type = "REASSIGN"
    new_label = "Speaker Unknown" if action_type == "MARK_UNKNOWN" else str(payload.get("speaker_label") or "Speaker Unknown").strip()
    reason = str(payload.get("reason") or "Manual speaker correction").strip()
    orig_label = tr_seg.speaker_label

    corr = SpeakerCorrection(
        recording_id=recording_id,
        transcript_segment_id=tr_seg.id,
        original_speaker_label=orig_label,
        corrected_speaker_label=new_label,
        action_type=action_type,
        reason=reason,
        officer_id=current_user.id,
        officer_name=current_user.full_name,
    )
    db.add(corr)
    tr_seg.speaker_label = new_label
    tr_seg.speaker_uncertainty = new_label == "Speaker Unknown"
    record_audit_event(
        db,
        action="SPEAKER_ASSIGNMENT_CORRECTED",
        resource_type="transcript_segment",
        resource_id=tr_seg.id,
        actor=current_user,
        details={"recording_id": recording_id, "original_speaker_label": orig_label, "corrected_speaker_label": new_label, "reason": reason},
    )
    db.commit()
    db.refresh(corr)
    return SpeakerCorrectionOut.model_validate(corr)


@api_router.get("/live/sessions/{session_id}/speakers", tags=["Speaker Diarization"])
def get_live_session_speakers(
    session_id: str,
    current_user: User = Depends(require_permissions("live:monitor")),
    db: Session = Depends(get_db),
):
    session = db.query(LiveSession).filter(LiveSession.id == session_id).first()
    if not session:
        raise HTTPException(status_code=404, detail="Live session not found.")
    _assert_prison_scope(current_user, session.prison_id)

    segs = (
        db.query(TranscriptSegment)
        .filter(TranscriptSegment.live_session_id == session_id)
        .order_by(TranscriptSegment.start_time_sec.asc())
        .all()
    )
    summary: Dict[str, Dict[str, Any]] = {}
    for s in segs:
        lbl = s.speaker_label or "Speaker Unknown"
        entry = summary.setdefault(
            lbl,
            {
                "speaker_label": lbl,
                "segment_count": 0,
                "uncertain_segments": 0,
                "is_anonymous": True,
            },
        )
        entry["segment_count"] += 1
        if s.speaker_uncertainty:
            entry["uncertain_segments"] += 1
    return {"session_id": session_id, "speakers": list(summary.values())}


@api_router.post("/recordings/{recording_id}/analyze-text", tags=["Recordings"])
async def add_and_analyze_segment(
    recording_id: str,
    payload: AnalyzeTextRequest,
    current_user: User = Depends(require_permissions("recordings:upload")),
    db: Session = Depends(get_db),
):
    rec = db.query(Recording).filter(Recording.id == recording_id).first()
    if not rec:
        raise HTTPException(status_code=404, detail="Recording not found.")
    _assert_prison_scope(current_user, rec.prison_id)
    idx = db.query(func.count(TranscriptSegment.id)).filter(TranscriptSegment.recording_id == rec.id).scalar() or 0
    seg, det, alert, inc = analyze_and_persist_segment(
        db=db,
        text=payload.text,
        start_time_sec=payload.start_time_sec,
        end_time_sec=payload.end_time_sec,
        speaker_label=payload.speaker_label,
        asr_confidence=None,
        recording=rec,
        segment_index=idx,
        is_demo_data=rec.is_demo_data,
    )
    rec.processing_status = "COMPLETED"
    rec.analyzed_at = datetime.now(timezone.utc)
    record_audit_event(
        db,
        action="SEGMENT_ANALYZED",
        resource_type="RECORDING",
        resource_id=rec.id,
        actor=current_user,
        details={"segment_id": seg.id, "category": det.category_code},
    )
    db.commit()
    names = _user_name_map(db)
    if alert:
        await alert_hub.broadcast("alert.created", _serialize_alert(alert, names).model_dump(mode="json"), prison_id=rec.prison_id)
    return {
        "segment": TranscriptSegmentOut.model_validate(seg).model_dump(mode="json"),
        "detection": DetectionOut.model_validate(det).model_dump(mode="json"),
        "alert": _serialize_alert(alert, names).model_dump(mode="json") if alert else None,
        "incident": _serialize_incident(inc, names).model_dump(mode="json") if inc else None,
    }


@api_router.get("/recordings/{recording_id}/detections", response_model=List[DetectionOut], tags=["Recordings"])
def list_recording_detections(
    recording_id: str,
    current_user: User = Depends(require_permissions("intelligence:view")),
    db: Session = Depends(get_db),
):
    rec = db.query(Recording).filter(Recording.id == recording_id).first()
    if not rec:
        raise HTTPException(status_code=404, detail="Recording not found.")
    _assert_prison_scope(current_user, rec.prison_id)
    rows = (
        db.query(Detection)
        .filter(Detection.recording_id == rec.id)
        .order_by(Detection.created_at.desc())
        .all()
    )
    return [DetectionOut.model_validate(d) for d in rows]


@api_router.post("/recordings/{recording_id}/analyze", tags=["Recordings"])
def reanalyze_recording_segments(
    recording_id: str,
    current_user: User = Depends(require_permissions("recordings:upload")),
    db: Session = Depends(get_db),
):
    """Re-run contextual & custom-keyword detection on all existing transcript segments of a recording."""
    rec = db.query(Recording).filter(Recording.id == recording_id).first()
    if not rec:
        raise HTTPException(status_code=404, detail="Recording not found.")
    _assert_prison_scope(current_user, rec.prison_id)
    segs = (
        db.query(TranscriptSegment)
        .filter(TranscriptSegment.recording_id == rec.id)
        .order_by(TranscriptSegment.segment_index.asc())
        .all()
    )
    clf = get_contextual_classifier()
    flagged = 0
    for idx, seg in enumerate(segs):
        prev_text = segs[idx - 1].text if idx > 0 else ""
        res = clf.classify_segment(
            text=seg.text or "",
            language_code=seg.language_code or "und",
            db=db,
            neighbor_context=prev_text,
        )
        if res.should_alert:
            flagged += 1
    rec.analyzed_at = datetime.now(timezone.utc)
    record_audit_event(
        db,
        action="RECORDING_REANALYZED",
        resource_type="RECORDING",
        resource_id=rec.id,
        actor=current_user,
        details={"prison_id": rec.prison_id, "segments_checked": len(segs), "flagged_segments": flagged},
    )
    db.commit()
    return {"recording_id": rec.id, "segments_checked": len(segs), "flagged_segments": flagged}


@api_router.post("/recordings/{recording_id}/notes", response_model=EvidenceNoteOut, tags=["Evidence"])
def add_evidence_note(
    recording_id: str,
    payload: EvidenceNoteCreate,
    current_user: User = Depends(require_permissions("alerts:manage")),
    db: Session = Depends(get_db),
):
    rec = db.query(Recording).filter(Recording.id == recording_id).first()
    if not rec:
        raise HTTPException(status_code=404, detail="Recording not found.")
    _assert_prison_scope(current_user, rec.prison_id)
    note = EvidenceNote(
        recording_id=rec.id,
        author_id=current_user.id,
        author_name=current_user.full_name,
        note=payload.note.strip(),
    )
    db.add(note)
    record_audit_event(
        db,
        action="EVIDENCE_NOTE_ADDED",
        resource_type="RECORDING",
        resource_id=rec.id,
        actor=current_user,
    )
    db.commit()
    db.refresh(note)
    return EvidenceNoteOut.model_validate(note)


def _serialize_evidence(item: EvidenceItem, names: Dict[str, str]) -> EvidenceItemOut:
    return EvidenceItemOut(
        id=item.id,
        evidence_code=item.evidence_code,
        title=item.title,
        evidence_type=item.evidence_type,
        source_label=item.source_label,
        incident_id=item.incident_id,
        recording_id=item.recording_id,
        prison_id=item.prison_id,
        original_filename=item.original_filename,
        content_type=item.content_type,
        file_size_bytes=item.file_size_bytes,
        sha256_checksum=item.sha256_checksum,
        uploaded_by_id=item.uploaded_by_id,
        uploaded_by_name=names.get(item.uploaded_by_id or ""),
        legal_hold=item.legal_hold,
        retention_days=item.retention_days,
        status=item.status,
        created_at=item.created_at,
    )


def _assert_not_auditor(current_user: User) -> None:
    if current_user.role and current_user.role.code.upper() == "AUDITOR":
        raise HTTPException(status_code=403, detail="Auditors have read-only access to evidence.")


@api_router.get("/evidence", response_model=List[EvidenceItemOut], tags=["Evidence"])
def list_evidence_items(
    search: Optional[str] = None,
    incident_id: Optional[str] = None,
    evidence_type: Optional[str] = None,
    legal_hold: Optional[bool] = None,
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(require_permissions("evidence:view")),
    db: Session = Depends(get_db),
):
    q = _filter_prison_scope(db.query(EvidenceItem), EvidenceItem, current_user)
    if incident_id:
        q = q.filter(EvidenceItem.incident_id == incident_id)
    if evidence_type:
        q = q.filter(EvidenceItem.evidence_type == evidence_type.upper())
    if legal_hold is not None:
        q = q.filter(EvidenceItem.legal_hold == legal_hold)
    if search and search.strip():
        like = f"%{search.strip()}%"
        q = q.filter(or_(EvidenceItem.evidence_code.ilike(like), EvidenceItem.title.ilike(like), EvidenceItem.original_filename.ilike(like)))
    rows = q.order_by(EvidenceItem.created_at.desc()).offset(offset).limit(limit).all()
    names = _user_name_map(db)
    return [_serialize_evidence(r, names) for r in rows]


@api_router.post("/evidence/upload", response_model=EvidenceDetailOut, status_code=201, tags=["Evidence"])
async def upload_evidence_item(
    request: Request,
    file: UploadFile = File(...),
    title: str = Form(""),
    evidence_type: str = Form("DOCUMENT"),
    source_label: str = Form("Authorised Facility Source"),
    incident_id: Optional[str] = Form(None),
    recording_id: Optional[str] = Form(None),
    legal_hold: bool = Form(False),
    retention_days: int = Form(365),
    current_user: User = Depends(require_permissions("evidence:view")),
    db: Session = Depends(get_db),
):
    _assert_not_auditor(current_user)
    settings = get_settings()
    filename = file.filename or "evidence.bin"
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_EVIDENCE_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported evidence file type '{ext}'. Allowed: {', '.join(sorted(ALLOWED_EVIDENCE_EXTENSIONS))}",
        )
    data = await file.read()
    if len(data) == 0:
        raise HTTPException(status_code=400, detail="Uploaded evidence file is empty.")
    if len(data) > settings.max_upload_size_mb * 1024 * 1024:
        raise HTTPException(status_code=413, detail=f"Evidence file exceeds {settings.max_upload_size_mb} MB limit.")
    if not validate_evidence_signature(data, ext):
        raise HTTPException(status_code=400, detail=f"File contents do not match declared format '{ext}'.")

    target_prison_id = current_user.prison_id
    if incident_id:
        inc = db.query(Incident).filter(Incident.id == incident_id).first()
        if not inc:
            raise HTTPException(status_code=404, detail="Linked incident not found.")
        _assert_linked_prison_scope(db, current_user, inc.recording_id, inc.live_session_id)
    if recording_id:
        rec = db.query(Recording).filter(Recording.id == recording_id).first()
        if not rec:
            raise HTTPException(status_code=404, detail="Linked recording not found.")
        _assert_prison_scope(current_user, rec.prison_id)
        target_prison_id = rec.prison_id or target_prison_id

    storage = get_storage_backend()
    storage_key, sha256_hex, size_bytes = storage.save_bytes(data, filename, prefix="evidence")
    ev_code = f"EVD-{datetime.now(timezone.utc).strftime('%Y%m%d')}-{uuid.uuid4().hex[:5].upper()}"
    item = EvidenceItem(
        evidence_code=ev_code,
        title=title.strip() or Path(filename).stem.replace("_", " ").title(),
        evidence_type=(evidence_type or "DOCUMENT").upper(),
        source_label=source_label.strip() or "Authorised Facility Source",
        incident_id=incident_id or None,
        recording_id=recording_id or None,
        prison_id=target_prison_id,
        storage_key=storage_key,
        original_filename=Path(filename).name,
        content_type=file.content_type or "application/octet-stream",
        file_size_bytes=size_bytes,
        sha256_checksum=sha256_hex,
        uploaded_by_id=current_user.id,
        legal_hold=legal_hold,
        retention_days=max(1, retention_days),
        status="LEGAL_HOLD" if legal_hold else "STORED",
    )
    db.add(item)
    db.flush()

    db.add(
        EvidenceCustodyEvent(
            evidence_id=item.id,
            actor_id=current_user.id,
            actor_name=current_user.full_name,
            action="UPLOADED_AND_STORED",
            purpose="Initial evidence intake and SHA-256 checksum registration.",
            source_or_destination=source_label.strip() or "Evidence Vault",
            checksum_sha256=sha256_hex,
        )
    )
    append_ledger_event(
        db,
        evidence_id=item.id,
        event_type="EVIDENCE_UPLOADED",
        actor_id=current_user.id,
        prison_id=item.prison_id,
        content_hash=sha256_hex,
        metadata={"evidence_code": ev_code, "original_filename": item.original_filename, "size_bytes": size_bytes},
    )
    record_audit_event(
        db,
        action="EVIDENCE_UPLOADED",
        resource_type="EVIDENCE",
        resource_id=item.id,
        actor=current_user,
        details={"evidence_code": ev_code, "size_bytes": size_bytes, "legal_hold": legal_hold},
        ip_address=request.client.host if request.client else None,
    )
    db.commit()
    return get_evidence_detail(item.id, current_user, db)


@api_router.get("/evidence/approval-requests", response_model=List[EvidenceApprovalRequestOut], tags=["Evidence Approval"])
def list_evidence_approval_requests(
    status_filter: Optional[str] = Query(default=None, alias="status"),
    action_type: Optional[str] = Query(default=None),
    mine_only: bool = Query(default=False),
    pending_for_me: bool = Query(default=False),
    evidence_id: Optional[str] = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    current_user: User = Depends(require_permissions("evidence:view")),
    db: Session = Depends(get_db),
):
    from app.services.two_person_approval import ensure_default_approval_policies, expire_stale_requests

    ensure_default_approval_policies(db)
    perms = get_user_permissions(current_user)
    prison_scope = None if "*" in perms else current_user.prison_id
    if expire_stale_requests(db, prison_id=prison_scope):
        db.commit()

    q = db.query(EvidenceApprovalRequest)
    if "*" not in perms and current_user.prison_id:
        q = q.filter(or_(EvidenceApprovalRequest.prison_id == current_user.prison_id, EvidenceApprovalRequest.prison_id.is_(None)))
    if status_filter:
        q = q.filter(EvidenceApprovalRequest.status == status_filter)
    if action_type:
        q = q.filter(EvidenceApprovalRequest.action_type == action_type)
    if evidence_id:
        q = q.filter(EvidenceApprovalRequest.evidence_id == evidence_id)
    if mine_only:
        q = q.filter(EvidenceApprovalRequest.requester_id == current_user.id)
    if pending_for_me:
        q = q.filter(
            EvidenceApprovalRequest.status == "PENDING",
            EvidenceApprovalRequest.requester_id != current_user.id,
        )

    rows = q.order_by(EvidenceApprovalRequest.created_at.desc()).limit(limit).all()
    return [_serialize_approval_request(db, r, include_history=False) for r in rows]


@api_router.get("/evidence/{evidence_id}", response_model=EvidenceDetailOut, tags=["Evidence"])
def get_evidence_detail(
    evidence_id: str,
    current_user: User = Depends(require_permissions("evidence:view")),
    db: Session = Depends(get_db),
):
    item = db.query(EvidenceItem).filter(EvidenceItem.id == evidence_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Evidence item not found.")
    _assert_prison_scope(current_user, item.prison_id)
    events = (
        db.query(EvidenceCustodyEvent)
        .filter(EvidenceCustodyEvent.evidence_id == item.id)
        .order_by(EvidenceCustodyEvent.created_at.asc())
        .all()
    )
    base = _serialize_evidence(item, _user_name_map(db))
    return EvidenceDetailOut(
        **base.model_dump(),
        custody_events=[EvidenceCustodyEventOut.model_validate(e) for e in events],
    )


@api_router.get("/evidence/{evidence_id}/download", tags=["Evidence"])
def download_evidence_file(
    evidence_id: str,
    request: Request,
    current_user: User = Depends(require_permissions("evidence:view")),
    db: Session = Depends(get_db),
):
    item = db.query(EvidenceItem).filter(EvidenceItem.id == evidence_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Evidence item not found.")
    _assert_prison_scope(current_user, item.prison_id)
    storage = get_storage_backend()
    if not storage.exists(item.storage_key):
        raise HTTPException(status_code=404, detail="Evidence file missing from protected storage vault.")
    db.add(
        EvidenceCustodyEvent(
            evidence_id=item.id,
            actor_id=current_user.id,
            actor_name=current_user.full_name,
            action="ACCESSED_VIEWED",
            purpose="Authorized evidence download.",
            source_or_destination=request.client.host if request.client else "API Client",
            checksum_sha256=item.sha256_checksum,
        )
    )
    append_ledger_event(
        db,
        evidence_id=item.id,
        event_type="EVIDENCE_ACCESSED",
        actor_id=current_user.id,
        prison_id=item.prison_id,
        content_hash=item.sha256_checksum,
        metadata={"evidence_code": item.evidence_code, "action": "download"},
    )
    record_audit_event(
        db,
        action="EVIDENCE_DOWNLOADED",
        resource_type="EVIDENCE",
        resource_id=item.id,
        actor=current_user,
        details={"evidence_code": item.evidence_code},
        ip_address=request.client.host if request.client else None,
    )
    db.commit()
    return FileResponse(path=storage.get_path(item.storage_key), media_type=item.content_type, filename=item.original_filename)


@api_router.get("/evidence/ledger/checkpoints", response_model=List[EvidenceCheckpointOut], tags=["Evidence Ledger"])
def list_evidence_checkpoints(
    current_user: User = Depends(require_permissions("evidence:view")),
    db: Session = Depends(get_db),
):
    rows = db.query(EvidenceLedgerCheckpoint).order_by(EvidenceLedgerCheckpoint.highest_sequence.desc()).limit(50).all()
    return [EvidenceCheckpointOut.model_validate(r) for r in rows]


@api_router.post("/evidence/ledger/checkpoints", response_model=EvidenceCheckpointOut, status_code=201, tags=["Evidence Ledger"])
def create_evidence_checkpoint_endpoint(
    current_user: User = Depends(require_permissions("admin:manage")),
    db: Session = Depends(get_db),
):
    try:
        cp = create_signed_checkpoint(db, created_by_id=current_user.id, ledger_scope="global")
    except SigningKeyUnavailableError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    record_audit_event(
        db,
        action="EVIDENCE_CHECKPOINT_SIGNED",
        resource_type="EVIDENCE_LEDGER",
        resource_id=cp.id,
        actor=current_user,
        details={"highest_sequence": cp.highest_sequence, "key_id": cp.key_id},
    )
    db.commit()
    db.refresh(cp)
    return EvidenceCheckpointOut.model_validate(cp)


@api_router.get("/evidence/{evidence_id}/verify", tags=["Evidence"])
def verify_evidence_checksum(
    evidence_id: str,
    request: Request,
    current_user: User = Depends(require_permissions("evidence:view")),
    db: Session = Depends(get_db),
):
    item = db.query(EvidenceItem).filter(EvidenceItem.id == evidence_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Evidence item not found.")
    _assert_prison_scope(current_user, item.prison_id)
    res = verify_evidence_integrity(db, item, checked_by_id=current_user.id)
    db.add(
        EvidenceCustodyEvent(
            evidence_id=item.id,
            actor_id=current_user.id,
            actor_name=current_user.full_name,
            action="CHECKSUM_VERIFIED",
            purpose=f"Verification outcome: {res['outcome']}.",
            source_or_destination="Evidence Vault",
            checksum_sha256=res["current_sha256"],
        )
    )
    append_ledger_event(
        db,
        evidence_id=item.id,
        event_type="EVIDENCE_VERIFIED",
        actor_id=current_user.id,
        prison_id=item.prison_id,
        content_hash=res["current_sha256"],
        metadata={"outcome": res["outcome"], "verified": res["verified"]},
    )
    record_audit_event(
        db,
        action="EVIDENCE_VERIFIED",
        resource_type="EVIDENCE",
        resource_id=item.id,
        actor=current_user,
        details={"evidence_code": item.evidence_code, "verified": res["verified"], "outcome": res["outcome"]},
        ip_address=request.client.host if request.client else None,
    )
    db.commit()
    return res


@api_router.get("/evidence/{evidence_id}/ledger", response_model=List[EvidenceLedgerEventOut], tags=["Evidence Ledger"])
def get_evidence_ledger(
    evidence_id: str,
    current_user: User = Depends(require_permissions("evidence:view")),
    db: Session = Depends(get_db),
):
    item = db.query(EvidenceItem).filter(EvidenceItem.id == evidence_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Evidence item not found.")
    _assert_prison_scope(current_user, item.prison_id)
    events = (
        db.query(EvidenceLedgerEvent)
        .filter(EvidenceLedgerEvent.evidence_id == item.id)
        .order_by(EvidenceLedgerEvent.sequence_number.asc())
        .all()
    )
    return [EvidenceLedgerEventOut.model_validate(e) for e in events]


@api_router.post("/evidence/{evidence_id}/custody-transfers", response_model=CustodyTransferOut, status_code=201, tags=["Evidence Ledger"])
def initiate_custody_transfer(
    evidence_id: str,
    payload: CustodyTransferCreate,
    current_user: User = Depends(require_permissions("evidence:view")),
    db: Session = Depends(get_db),
):
    _assert_not_auditor(current_user)
    item = db.query(EvidenceItem).filter(EvidenceItem.id == evidence_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Evidence item not found.")
    _assert_prison_scope(current_user, item.prison_id)
    recipient = db.query(User).filter(User.id == payload.to_custodian_id, User.is_active == True).first()  # noqa: E712
    if not recipient:
        raise HTTPException(status_code=404, detail="Proposed receiving custodian not found.")

    transfer = EvidenceCustodyTransfer(
        evidence_id=item.id,
        prison_id=item.prison_id,
        from_custodian_id=current_user.id,
        to_custodian_id=recipient.id,
        reason=payload.reason.strip(),
        status="PENDING",
    )
    db.add(transfer)
    db.flush()
    append_ledger_event(
        db,
        evidence_id=item.id,
        event_type="EVIDENCE_TRANSFERRED",
        actor_id=current_user.id,
        prison_id=item.prison_id,
        content_hash=item.sha256_checksum,
        metadata={"transfer_id": transfer.id, "stage": "INITIATED", "to_custodian_id": recipient.id},
    )
    record_audit_event(
        db,
        action="EVIDENCE_CUSTODY_TRANSFER_INITIATED",
        resource_type="EVIDENCE",
        resource_id=item.id,
        actor=current_user,
        details={"transfer_id": transfer.id, "to_custodian_id": recipient.id},
    )
    db.commit()
    db.refresh(transfer)
    return CustodyTransferOut.model_validate(transfer)


@api_router.post("/evidence/custody-transfers/{transfer_id}/accept", response_model=CustodyTransferOut, tags=["Evidence Ledger"])
def accept_custody_transfer(
    transfer_id: str,
    payload: CustodyTransferAction,
    current_user: User = Depends(require_permissions("evidence:view")),
    db: Session = Depends(get_db),
):
    _assert_not_auditor(current_user)
    transfer = db.query(EvidenceCustodyTransfer).filter(EvidenceCustodyTransfer.id == transfer_id).first()
    if not transfer:
        raise HTTPException(status_code=404, detail="Custody transfer not found.")
    _assert_prison_scope(current_user, transfer.prison_id)
    perms = get_user_permissions(current_user)
    if transfer.to_custodian_id != current_user.id and "*" not in perms:
        raise HTTPException(status_code=403, detail="Only the designated receiving custodian can accept this transfer.")
    if transfer.status != "PENDING":
        raise HTTPException(status_code=409, detail=f"Transfer is already {transfer.status}.")

    transfer.status = "ACCEPTED"
    transfer.remarks = payload.remarks.strip()
    transfer.responded_at = datetime.now(timezone.utc)
    item = db.query(EvidenceItem).filter(EvidenceItem.id == transfer.evidence_id).first()
    append_ledger_event(
        db,
        evidence_id=transfer.evidence_id,
        event_type="EVIDENCE_TRANSFERRED",
        actor_id=current_user.id,
        prison_id=transfer.prison_id,
        content_hash=item.sha256_checksum if item else None,
        metadata={"transfer_id": transfer.id, "stage": "ACCEPTED"},
    )
    db.commit()
    db.refresh(transfer)
    return CustodyTransferOut.model_validate(transfer)


@api_router.post("/evidence/custody-transfers/{transfer_id}/reject", response_model=CustodyTransferOut, tags=["Evidence Ledger"])
def reject_custody_transfer(
    transfer_id: str,
    payload: CustodyTransferAction,
    current_user: User = Depends(require_permissions("evidence:view")),
    db: Session = Depends(get_db),
):
    _assert_not_auditor(current_user)
    transfer = db.query(EvidenceCustodyTransfer).filter(EvidenceCustodyTransfer.id == transfer_id).first()
    if not transfer:
        raise HTTPException(status_code=404, detail="Custody transfer not found.")
    _assert_prison_scope(current_user, transfer.prison_id)
    perms = get_user_permissions(current_user)
    if transfer.to_custodian_id != current_user.id and "*" not in perms:
        raise HTTPException(status_code=403, detail="Only the designated receiving custodian can reject this transfer.")
    if transfer.status != "PENDING":
        raise HTTPException(status_code=409, detail=f"Transfer is already {transfer.status}.")

    transfer.status = "REJECTED"
    transfer.remarks = payload.remarks.strip()
    transfer.responded_at = datetime.now(timezone.utc)
    item = db.query(EvidenceItem).filter(EvidenceItem.id == transfer.evidence_id).first()
    append_ledger_event(
        db,
        evidence_id=transfer.evidence_id,
        event_type="EVIDENCE_REVIEWED",
        actor_id=current_user.id,
        prison_id=transfer.prison_id,
        content_hash=item.sha256_checksum if item else None,
        metadata={"transfer_id": transfer.id, "stage": "REJECTED"},
    )
    db.commit()
    db.refresh(transfer)
    return CustodyTransferOut.model_validate(transfer)


@api_router.get("/evidence/{evidence_id}/custody-history", tags=["Evidence Ledger"])
def get_evidence_custody_history(
    evidence_id: str,
    current_user: User = Depends(require_permissions("evidence:view")),
    db: Session = Depends(get_db),
):
    item = db.query(EvidenceItem).filter(EvidenceItem.id == evidence_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Evidence item not found.")
    _assert_prison_scope(current_user, item.prison_id)
    transfers = (
        db.query(EvidenceCustodyTransfer)
        .filter(EvidenceCustodyTransfer.evidence_id == item.id)
        .order_by(EvidenceCustodyTransfer.created_at.desc())
        .all()
    )
    events = (
        db.query(EvidenceCustodyEvent)
        .filter(EvidenceCustodyEvent.evidence_id == item.id)
        .order_by(EvidenceCustodyEvent.created_at.asc())
        .all()
    )
    return {
        "evidence_id": item.id,
        "transfers": [CustodyTransferOut.model_validate(t).model_dump(mode="json") for t in transfers],
        "custody_events": [EvidenceCustodyEventOut.model_validate(e).model_dump(mode="json") for e in events],
    }


@api_router.post("/admin/evidence-ledger/verify", tags=["Evidence Ledger"])
def admin_verify_full_ledger(
    current_user: User = Depends(require_permissions("admin:manage")),
    db: Session = Depends(get_db),
):
    chain_valid, chain_err, total_events = verify_chain_continuity(db, "global")
    items = db.query(EvidenceItem).all()
    verified_count = 0
    failed_count = 0
    incomplete_count = 0
    for it in items:
        res = verify_evidence_integrity(db, it, checked_by_id=current_user.id)
        if res["outcome"] == "VERIFIED":
            verified_count += 1
        elif res["outcome"] in ("HASH_MISMATCH", "CHAIN_BROKEN", "SIGNATURE_INVALID", "EVIDENCE_MISSING"):
            failed_count += 1
        else:
            incomplete_count += 1

    latest_cp = (
        db.query(EvidenceLedgerCheckpoint)
        .filter(EvidenceLedgerCheckpoint.ledger_scope == "global")
        .order_by(EvidenceLedgerCheckpoint.highest_sequence.desc())
        .first()
    )
    cp_valid, cp_reason = verify_checkpoint_signature(db, latest_cp) if latest_cp else (None, "NO_CHECKPOINT")
    db.commit()
    return {
        "chain_valid": chain_valid,
        "chain_error": chain_err,
        "total_events": total_events,
        "total_evidence": len(items),
        "verified_evidence": verified_count,
        "failed_verification": failed_count,
        "incomplete_verification": incomplete_count,
        "checkpoint_valid": cp_valid,
        "checkpoint_status": cp_reason,
    }


@api_router.get("/admin/evidence-ledger/health", tags=["Evidence Ledger"])
def admin_evidence_ledger_health(
    current_user: User = Depends(require_permissions("evidence:view")),
    db: Session = Depends(get_db),
):
    chain_valid, chain_err, total_events = verify_chain_continuity(db, "global")
    latest_cp = (
        db.query(EvidenceLedgerCheckpoint)
        .filter(EvidenceLedgerCheckpoint.ledger_scope == "global")
        .order_by(EvidenceLedgerCheckpoint.highest_sequence.desc())
        .first()
    )
    pending_transfers = db.query(EvidenceCustodyTransfer).filter(EvidenceCustodyTransfer.status == "PENDING").count()
    active_keys = db.query(EvidenceSigningKey).filter(EvidenceSigningKey.is_active == True).count()  # noqa: E712
    total_ev = _filter_prison_scope(db.query(EvidenceItem), EvidenceItem, current_user).count()
    runs = db.query(EvidenceVerificationRun).order_by(EvidenceVerificationRun.created_at.desc()).limit(200).all()
    latest_by_ev: Dict[str, str] = {}
    for r in runs:
        if r.evidence_id and r.evidence_id not in latest_by_ev:
            latest_by_ev[r.evidence_id] = r.outcome
    verified_ct = sum(1 for o in latest_by_ev.values() if o == "VERIFIED")
    failed_ct = sum(1 for o in latest_by_ev.values() if o in ("HASH_MISMATCH", "CHAIN_BROKEN", "SIGNATURE_INVALID", "EVIDENCE_MISSING"))
    incomplete_ct = sum(1 for o in latest_by_ev.values() if o in ("VERIFICATION_INCOMPLETE", "CHECKPOINT_MISSING"))
    return {
        "chain_valid": chain_valid,
        "chain_error": chain_err,
        "total_events": total_events,
        "total_evidence": total_ev,
        "verified_evidence": verified_ct,
        "failed_verification": failed_ct,
        "incomplete_verification": incomplete_ct,
        "pending_custody_transfers": pending_transfers,
        "active_signing_keys": active_keys,
        "latest_checkpoint": EvidenceCheckpointOut.model_validate(latest_cp).model_dump(mode="json") if latest_cp else None,
    }


ALLOWED_CUSTODY_ACTIONS = {
    "COLLECTED",
    "ACCESSED_VIEWED",
    "CHECKSUM_VERIFIED",
    "TRANSFERRED",
    "EXPORTED",
    "LEGAL_HOLD_APPLIED",
    "LEGAL_HOLD_RELEASED",
    "RELEASED",
    "DISPOSED",
}


@api_router.post("/evidence/{evidence_id}/custody", response_model=EvidenceDetailOut, status_code=201, tags=["Evidence"])
def append_custody_event(
    evidence_id: str,
    payload: EvidenceCustodyCreate,
    request: Request,
    current_user: User = Depends(require_permissions("evidence:view")),
    db: Session = Depends(get_db),
):
    _assert_not_auditor(current_user)
    item = db.query(EvidenceItem).filter(EvidenceItem.id == evidence_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Evidence item not found.")
    _assert_prison_scope(current_user, item.prison_id)

    action = payload.action.strip().upper()
    if action not in ALLOWED_CUSTODY_ACTIONS:
        raise HTTPException(status_code=400, detail=f"Unsupported custody action '{action}'.")
    if action in ("RELEASED", "DISPOSED") and item.legal_hold and payload.legal_hold is not False:
        raise HTTPException(status_code=409, detail="Cannot release or dispose evidence while under legal hold.")

    if payload.legal_hold is not None:
        item.legal_hold = payload.legal_hold
        item.status = "LEGAL_HOLD" if payload.legal_hold else "STORED"
    elif action == "LEGAL_HOLD_APPLIED":
        item.legal_hold = True
        item.status = "LEGAL_HOLD"
    elif action == "LEGAL_HOLD_RELEASED":
        item.legal_hold = False
        item.status = "STORED"
    elif action in ("RELEASED", "DISPOSED"):
        item.status = action

    db.add(
        EvidenceCustodyEvent(
            evidence_id=item.id,
            actor_id=current_user.id,
            actor_name=current_user.full_name,
            action=action,
            purpose=payload.purpose.strip(),
            source_or_destination=payload.source_or_destination.strip(),
            checksum_sha256=item.sha256_checksum,
        )
    )
    record_audit_event(
        db,
        action="EVIDENCE_CUSTODY_EVENT",
        resource_type="EVIDENCE",
        resource_id=item.id,
        actor=current_user,
        details={"evidence_code": item.evidence_code, "custody_action": action},
        ip_address=request.client.host if request.client else None,
    )
    db.commit()
    return get_evidence_detail(item.id, current_user, db)


# ==============================================================================
# TRANSCRIPT EXPLORER
# ==============================================================================
@api_router.get("/transcripts/search", tags=["Transcripts"])
def search_transcripts(
    q: Optional[str] = None,
    language: Optional[str] = None,
    category: Optional[str] = None,
    recording_id: Optional[str] = None,
    incident_id: Optional[str] = None,
    status_filter: Optional[str] = Query(default=None, alias="status"),
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    flagged_only: bool = False,
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(require_permissions("recordings:view")),
    db: Session = Depends(get_db),
):
    query = db.query(TranscriptSegment)
    perms = get_user_permissions(current_user)
    if "*" not in perms and current_user.prison_id:
        allowed_rec_ids = db.query(Recording.id).filter(
            or_(Recording.prison_id == current_user.prison_id, Recording.prison_id.is_(None))
        ).subquery()
        allowed_sess_ids = db.query(LiveSession.id).filter(
            or_(LiveSession.prison_id == current_user.prison_id, LiveSession.prison_id.is_(None))
        ).subquery()
        query = query.filter(
            or_(
                TranscriptSegment.recording_id.in_(allowed_rec_ids),
                TranscriptSegment.live_session_id.in_(allowed_sess_ids),
            )
        )
    if q and q.strip():
        query = query.filter(TranscriptSegment.text.ilike(f"%{q.strip()}%"))
    if language:
        query = query.filter(TranscriptSegment.language_code == language)
    if recording_id:
        query = query.filter(TranscriptSegment.recording_id == recording_id)
    if incident_id:
        inc = db.query(Incident).filter(Incident.id == incident_id).first()
        if not inc:
            return []
        _assert_linked_prison_scope(db, current_user, inc.recording_id, inc.live_session_id)
        if inc.recording_id:
            query = query.filter(TranscriptSegment.recording_id == inc.recording_id)
        elif inc.live_session_id:
            query = query.filter(TranscriptSegment.live_session_id == inc.live_session_id)
        else:
            return []
    if status_filter:
        matching_recs = db.query(Recording.id).filter(Recording.processing_status == status_filter).subquery()
        query = query.filter(TranscriptSegment.recording_id.in_(matching_recs))
    if date_from:
        try:
            query = query.filter(TranscriptSegment.created_at >= datetime.fromisoformat(date_from))
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid date_from format; expected ISO-8601.")
    if date_to:
        try:
            query = query.filter(TranscriptSegment.created_at <= datetime.fromisoformat(date_to))
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid date_to format; expected ISO-8601.")
    if flagged_only:
        query = query.filter(TranscriptSegment.is_flagged == True)  # noqa: E712

    segments = query.order_by(TranscriptSegment.created_at.desc()).offset(offset).limit(limit).all()
    seg_ids = [s.id for s in segments]
    rec_ids = {s.recording_id for s in segments if s.recording_id}
    rec_map = {r.id: r for r in db.query(Recording).filter(Recording.id.in_(rec_ids)).all()} if rec_ids else {}
    det_by_seg = {}
    if seg_ids:
        for d in db.query(Detection).filter(Detection.segment_id.in_(seg_ids)).all():
            if d.segment_id:
                det_by_seg[d.segment_id] = d
    corr_by_seg: Dict[str, List[TranscriptCorrection]] = {}
    if seg_ids:
        for c in (
            db.query(TranscriptCorrection)
            .filter(TranscriptCorrection.segment_id.in_(seg_ids))
            .order_by(TranscriptCorrection.version_number.desc())
            .all()
        ):
            corr_by_seg.setdefault(c.segment_id, []).append(c)

    results = []
    for s in segments:
        det = det_by_seg.get(s.id)
        if category and (not det or det.category_code != category):
            continue
        rec = rec_map.get(s.recording_id) if s.recording_id else None
        corrs = corr_by_seg.get(s.id, [])
        latest_corr = corrs[0] if corrs else None
        results.append({
            **TranscriptSegmentOut.model_validate(s).model_dump(mode="json"),
            "recording_title": rec.title if rec else None,
            "recording_ref": rec.reference_code if rec else None,
            "processing_status": rec.processing_status if rec else "COMPLETED",
            "is_demo_data": rec.is_demo_data if rec else False,
            "detection_category": det.category_code if det else "ROUTINE",
            "detection_category_name": det.category_name if det else "Routine Communication",
            "detection_priority": det.priority if det else "INFO",
            "context_classification": det.context_classification if det else "ROUTINE_CONTEXT",
            "explanation": det.explanation if det else "",
            "correction_count": len(corrs),
            "latest_correction": TranscriptCorrectionOut.model_validate(latest_corr).model_dump(mode="json") if latest_corr else None,
        })
    return results


@api_router.get("/transcripts/segments/{segment_id}/corrections", response_model=List[TranscriptCorrectionOut], tags=["Transcripts"])
def list_segment_corrections(
    segment_id: str,
    current_user: User = Depends(require_permissions("recordings:view")),
    db: Session = Depends(get_db),
):
    seg = db.query(TranscriptSegment).filter(TranscriptSegment.id == segment_id).first()
    if not seg:
        raise HTTPException(status_code=404, detail="Transcript segment not found.")
    _assert_linked_prison_scope(db, current_user, seg.recording_id, seg.live_session_id)
    rows = (
        db.query(TranscriptCorrection)
        .filter(TranscriptCorrection.segment_id == seg.id)
        .order_by(TranscriptCorrection.version_number.asc())
        .all()
    )
    return [TranscriptCorrectionOut.model_validate(r) for r in rows]


@api_router.post("/transcripts/segments/{segment_id}/corrections", response_model=TranscriptCorrectionOut, status_code=201, tags=["Transcripts"])
def create_segment_correction(
    segment_id: str,
    payload: TranscriptCorrectionCreate,
    request: Request,
    current_user: User = Depends(require_permissions("transcripts:correct")),
    db: Session = Depends(get_db),
):
    _assert_not_auditor(current_user)
    seg = db.query(TranscriptSegment).filter(TranscriptSegment.id == segment_id).first()
    if not seg:
        raise HTTPException(status_code=404, detail="Transcript segment not found.")
    _assert_linked_prison_scope(db, current_user, seg.recording_id, seg.live_session_id)
    latest_ver = (
        db.query(func.max(TranscriptCorrection.version_number))
        .filter(TranscriptCorrection.segment_id == seg.id)
        .scalar()
        or 0
    )
    corr = TranscriptCorrection(
        segment_id=seg.id,
        version_number=latest_ver + 1,
        original_text=seg.text,
        corrected_text=payload.corrected_text.strip(),
        reason=payload.reason.strip(),
        editor_id=current_user.id,
        editor_name=current_user.full_name,
    )
    db.add(corr)
    record_audit_event(
        db,
        action="TRANSCRIPT_CORRECTED",
        resource_type="TRANSCRIPT_SEGMENT",
        resource_id=seg.id,
        actor=current_user,
        details={"version_number": corr.version_number, "recording_id": seg.recording_id},
        ip_address=request.client.host if request.client else None,
    )
    db.commit()
    db.refresh(corr)
    return TranscriptCorrectionOut.model_validate(corr)


# ==============================================================================
# AI INTELLIGENCE SANDBOX & DETECTIONS
# ==============================================================================
@api_router.get("/detections", response_model=List[DetectionOut], tags=["AI Intelligence"])
def list_detections(
    category: Optional[str] = None,
    include_routine: bool = False,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(Detection)
    if not include_routine:
        q = q.filter(Detection.category_code != "ROUTINE")
    if category:
        q = q.filter(Detection.category_code == category)
    return [DetectionOut.model_validate(d) for d in q.order_by(Detection.created_at.desc()).limit(120).all()]


@api_router.post("/intelligence/evaluate-text", tags=["AI Intelligence"])
def evaluate_text_contextual(
    payload: AnalyzeTextRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Non-persistent interactive contextual analysis endpoint for testing Kannada/English/Hindi text."""
    lang = identify_segment_language(payload.text)
    result = get_contextual_classifier().classify_segment(
        text=payload.text,
        language_code=lang.code,
        db=db,
    )
    return {
        "input_text": payload.text,
        "language": {
            "code": lang.code,
            "label": lang.label,
            "confidence": lang.confidence,
            "script_breakdown": lang.script_breakdown,
        },
        "classification": {
            "category_code": result.category_code,
            "category_name": result.category_name,
            "priority": result.priority,
            "context_classification": result.context_classification,
            "confidence": result.confidence,
            "explanation": result.explanation,
            "matched_signals": result.matched_signals,
            "should_alert": result.should_alert,
            "should_create_incident": result.should_create_incident,
            "model_name": result.model_name,
            "config_version": result.config_version,
        },
    }


@api_router.get("/intelligence/keywords", tags=["AI Intelligence"])
def get_custom_keywords(
    current_user: User = Depends(require_permissions("intelligence:view")),
    db: Session = Depends(get_db),
):
    from app.services.custom_keywords import list_custom_keywords_payload

    return list_custom_keywords_payload(db)


@api_router.post("/intelligence/keywords", status_code=201, tags=["AI Intelligence"])
def create_custom_keyword(
    payload: dict,
    current_user: User = Depends(require_permissions("rules:manage")),
    db: Session = Depends(get_db),
):
    from app.services.custom_keywords import add_custom_keyword

    return add_custom_keyword(
        db=db,
        category=str(payload.get("category") or "").strip(),
        keyword=str(payload.get("keyword") or ""),
        actor=current_user,
    )


@api_router.patch("/intelligence/keywords/{entry_id}", tags=["AI Intelligence"])
def patch_custom_keyword(
    entry_id: str,
    payload: dict,
    current_user: User = Depends(require_permissions("rules:manage")),
    db: Session = Depends(get_db),
):
    from app.services.custom_keywords import update_custom_keyword

    return update_custom_keyword(
        db=db,
        entry_id=entry_id,
        actor=current_user,
        new_keyword=payload.get("keyword"),
        new_category=payload.get("category"),
        category_enabled=payload.get("enabled"),
    )


@api_router.delete("/intelligence/keywords/{entry_id}", tags=["AI Intelligence"])
def remove_custom_keyword(
    entry_id: str,
    current_user: User = Depends(require_permissions("rules:manage")),
    db: Session = Depends(get_db),
):
    from app.services.custom_keywords import delete_custom_keyword

    return delete_custom_keyword(db=db, entry_id=entry_id, actor=current_user)


@api_router.post("/intelligence/test-detection", tags=["AI Intelligence"])
def test_detection_endpoint(
    payload: AnalyzeTextRequest,
    current_user: User = Depends(require_permissions("intelligence:view")),
    db: Session = Depends(get_db),
):
    from app.services.custom_keywords import match_custom_keywords

    lang = identify_segment_language(payload.text)
    result = get_contextual_classifier().classify_segment(
        text=payload.text,
        language_code=lang.code,
        db=db,
    )
    return {
        "input_text": payload.text,
        "language": {"code": lang.code, "label": lang.label, "confidence": lang.confidence},
        "custom_keyword_hits": match_custom_keywords(payload.text),
        "classification": {
            "category_code": result.category_code,
            "category_name": result.category_name,
            "priority": result.priority,
            "context_classification": result.context_classification,
            "confidence": result.confidence,
            "explanation": result.explanation,
            "matched_signals": result.matched_signals,
            "should_alert": result.should_alert,
            "model_name": result.model_name,
            "config_version": result.config_version,
            "explanation_details": result.explanation_details,
        },
    }


@api_router.get("/intelligence/detection-history", response_model=List[DetectionOut], tags=["AI Intelligence"])
def get_detection_history(
    limit: int = Query(default=100, ge=1, le=300),
    current_user: User = Depends(require_permissions("intelligence:view")),
    db: Session = Depends(get_db),
):
    q = db.query(Detection)
    if not _is_global_scope(current_user):
        q = q.filter(Detection.prison_id == current_user.prison_id)
    return [DetectionOut.model_validate(d) for d in q.order_by(Detection.created_at.desc()).limit(limit).all()]


@api_router.get("/intelligence/gemini-status", tags=["AI Intelligence"])
def get_gemini_analyzer_status(
    current_user: User = Depends(require_permissions("intelligence:view")),
    db: Session = Depends(get_db),
):
    from app.services.gemini_analyzer import get_gemini_status

    return get_gemini_status(db)


@api_router.get("/search/status", tags=["Semantic Search"])
def semantic_search_status(
    current_user: User = Depends(require_permissions("recordings:view")),
    db: Session = Depends(get_db),
):
    from app.models.entities import EmbeddingJob, TranscriptEmbedding

    settings = get_settings()
    total_segments = db.query(TranscriptSegment).count()
    indexed_segments = (
        db.query(TranscriptEmbedding)
        .filter(
            TranscriptEmbedding.model_name == settings.embedding_model,
            TranscriptEmbedding.status == "COMPLETED",
        )
        .count()
    )
    latest_job = db.query(EmbeddingJob).order_by(EmbeddingJob.created_at.desc()).first()
    return {
        "semantic_search_enabled": settings.semantic_search_enabled,
        "embedding_model": settings.embedding_model,
        "embedding_device": settings.embedding_device,
        "storage_backend": settings.embedding_storage_backend,
        "total_segments": total_segments,
        "indexed_segments": indexed_segments,
        "latest_job": EmbeddingJobOut.model_validate(latest_job).model_dump(mode="json") if latest_job else None,
    }


@api_router.post("/search/reindex", response_model=EmbeddingJobOut, tags=["Semantic Search"])
def reindex_semantic_embeddings(
    payload: ReindexRequest,
    current_user: User = Depends(require_permissions("recordings:upload")),
    db: Session = Depends(get_db),
):
    perms = get_user_permissions(current_user)
    seg_q = db.query(TranscriptSegment)
    if "*" not in perms and current_user.prison_id:
        allowed_recs = db.query(Recording.id).filter(
            or_(Recording.prison_id == current_user.prison_id, Recording.prison_id.is_(None))
        ).subquery()
        allowed_sess = db.query(LiveSession.id).filter(
            or_(LiveSession.prison_id == current_user.prison_id, LiveSession.prison_id.is_(None))
        ).subquery()
        seg_q = seg_q.filter(
            or_(
                TranscriptSegment.recording_id.in_(allowed_recs),
                TranscriptSegment.live_session_id.in_(allowed_sess),
            )
        )
    segments = seg_q.order_by(TranscriptSegment.created_at.asc()).all()
    try:
        job = index_segments_batch(
            db,
            segments=segments,
            reindex=payload.reindex,
            requested_by_id=current_user.id,
        )
    except SemanticSearchDisabledError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except EmbeddingModelUnavailableError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    record_audit_event(
        db,
        action="SEMANTIC_INDEX_RUN",
        resource_type="embedding_job",
        resource_id=job.id,
        actor=current_user,
        details={"reindex": payload.reindex, "processed": job.processed_segments, "failed": job.failed_segments},
    )
    db.commit()
    return EmbeddingJobOut.model_validate(job)


@api_router.post("/search/semantic", response_model=SemanticSearchResponseOut, tags=["Semantic Search"])
def semantic_search_endpoint(
    payload: SemanticSearchRequest,
    current_user: User = Depends(require_permissions("recordings:view")),
    db: Session = Depends(get_db),
):
    perms = get_user_permissions(current_user)
    # Never trust a prison_id supplied by frontend unless user has global ("*") permission
    if "*" not in perms:
        if payload.prison_id and current_user.prison_id and payload.prison_id != current_user.prison_id:
            raise HTTPException(status_code=403, detail="Cross-prison semantic search is forbidden.")
        effective_prison_id = current_user.prison_id
    else:
        effective_prison_id = payload.prison_id

    dt_from = None
    dt_to = None
    if payload.date_from:
        try:
            dt_from = datetime.fromisoformat(payload.date_from)
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid date_from format; expected ISO-8601.")
    if payload.date_to:
        try:
            dt_to = datetime.fromisoformat(payload.date_to)
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid date_to format; expected ISO-8601.")

    if payload.recording_id:
        rec = db.query(Recording).filter(Recording.id == payload.recording_id).first()
        if not rec:
            raise HTTPException(status_code=404, detail="Recording not found.")
        _assert_linked_prison_scope(db, current_user, rec.id, None)

    try:
        res = run_semantic_search(
            db=db,
            query=payload.query,
            mode=payload.mode,
            prison_scope_id=effective_prison_id,
            language_filter=payload.language_filter,
            date_from=dt_from,
            date_to=dt_to,
            recording_id=payload.recording_id,
            detection_category=payload.detection_category,
            similarity_threshold=payload.similarity_threshold,
            limit=payload.limit,
            offset=payload.offset,
        )
    except SemanticSearchDisabledError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except EmbeddingModelUnavailableError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    # Privacy-preserving audit: record scope, mode, filters, and result count — NOT raw query text
    record_audit_event(
        db,
        action="SEMANTIC_SEARCH_EXECUTED",
        resource_type="transcript_search",
        resource_id=effective_prison_id,
        actor=current_user,
        details={
            "mode": payload.mode,
            "prison_scope": effective_prison_id or "ALL",
            "language_filter": payload.language_filter,
            "detection_category": payload.detection_category,
            "result_count": res["total"],
        },
    )
    db.commit()
    return res


@api_router.get(
    "/intelligence/detections/{detection_id}/explanation",
    response_model=DetectionExplanationOut,
    tags=["AI Intelligence"],
)
def get_detection_explanation(
    detection_id: str,
    current_user: User = Depends(require_permissions("alerts:view")),
    db: Session = Depends(get_db),
):
    """Return full explainable AI provenance, evidence references, and human review history for a detection."""
    det = db.query(Detection).filter(Detection.id == detection_id).first()
    if not det:
        raise HTTPException(status_code=404, detail="Detection not found.")
    _assert_linked_prison_scope(db, current_user, det.recording_id, det.live_session_id)

    rec = db.query(Recording).filter(Recording.id == det.recording_id).first() if det.recording_id else None
    sess = db.query(LiveSession).filter(LiveSession.id == det.live_session_id).first() if det.live_session_id else None
    seg = db.query(TranscriptSegment).filter(TranscriptSegment.id == det.segment_id).first() if det.segment_id else None
    cfg = (
        db.query(DetectionConfigVersion)
        .filter(DetectionConfigVersion.version_number == det.config_version)
        .first()
    )
    alert = db.query(Alert).filter(Alert.detection_id == det.id).first()
    incident = (
        db.query(Incident)
        .filter(or_(Incident.detection_id == det.id, Incident.alert_id == (alert.id if alert else "__none__")))
        .first()
    )

    corrections: List[TranscriptCorrection] = []
    if seg:
        corrections = (
            db.query(TranscriptCorrection)
            .filter(TranscriptCorrection.segment_id == seg.id)
            .order_by(TranscriptCorrection.version_number.desc())
            .all()
        )

    audit_ids = [det.id]
    if alert:
        audit_ids.append(alert.id)
    audit_rows = (
        db.query(AuditLog)
        .filter(AuditLog.resource_id.in_(audit_ids))
        .order_by(AuditLog.created_at.desc())
        .limit(15)
        .all()
    )

    details = det.explanation_details if isinstance(det.explanation_details, dict) else {}
    raw_rules = det.matched_rule_ids if isinstance(det.matched_rule_ids, list) else []
    lang_code = det.language_code or (seg.language_code if seg else "und")
    lang_label = (seg.language_label if seg else None) or LANGUAGE_LABELS.get(lang_code, lang_code)

    is_ml = det.evidence_strength == "AUXILIARY_ML_SCORE"
    model_conf = details.get("model_confidence")
    if model_conf is None and is_ml:
        model_conf = det.confidence
    rule_strength = details.get("rule_match_strength")
    if rule_strength is None and not is_ml and det.confidence is not None:
        rule_strength = det.confidence

    default_ctx_reasons = {
        "DIRECT_INDICATOR": "Direct contextual indicator based on matched phrases and surrounding context.",
        "REPORTED_SPEECH": "Reported speech framing: phrase appears attributed to another speaker or news report.",
        "HYPOTHETICAL": "Hypothetical or negated framing: suppressed from automatic alert escalation.",
        "ROUTINE_CONTEXT": "Routine conversation with no actionable threat or prohibited-activity indicators.",
    }
    context_reason = details.get("context_reason") or default_ctx_reasons.get(
        det.context_classification, "Contextual evaluation recorded."
    )
    suppressed = bool(
        details.get("suppressed")
        if "suppressed" in details
        else (det.evidence_strength == "SUPPRESSED_BY_CONTEXT" and alert is None)
    )

    record_audit_event(
        db,
        action="DETECTION_EXPLANATION_VIEWED",
        resource_type="detection",
        resource_id=det.id,
        actor=current_user,
        details={"category_code": det.category_code, "config_version": det.config_version},
    )
    db.commit()
    audit_rows = (
        db.query(AuditLog)
        .filter(AuditLog.resource_id.in_(audit_ids))
        .order_by(AuditLog.created_at.desc())
        .limit(15)
        .all()
    )

    return {
        "detection_id": det.id,
        "category_code": det.category_code,
        "category_name": det.category_name,
        "priority": det.priority,
        "context_classification": det.context_classification,
        "explanation_summary": det.explanation or details.get("why_summary") or "No explanation recorded.",
        "context_reason": context_reason,
        "context_cue": details.get("context_cue"),
        "suppressed": suppressed,
        "matched_signals": list(det.matched_signals or []),
        "matched_rules": [
            {
                "rule_id": r.get("rule_id"),
                "phrase": r.get("phrase", ""),
                "category_code": r.get("category_code", det.category_code),
                "rule_type": r.get("rule_type", "INDICATOR_PHRASE"),
                "weight": float(r.get("weight", 0.0)),
                "language_code": r.get("language_code", lang_code),
                "version": int(r.get("version", det.config_version)),
                "source": r.get("source", "db_rule"),
            }
            for r in raw_rules
            if isinstance(r, dict)
        ],
        "model_info": {
            "classifier_name": det.model_name or "contextual-rules-v1",
            "model_version": det.model_version or "1.0.0",
            "rule_config_version": det.config_version,
            "rule_config_summary": cfg.summary if cfg else None,
            "language_code": lang_code,
            "language_label": lang_label,
            "language_id_version": det.language_id_version or "lid-script-v1",
            "model_confidence": model_conf,
            "rule_match_strength": rule_strength,
            "evidence_strength": det.evidence_strength,
        },
        "evidence": {
            "recording_id": det.recording_id,
            "recording_reference": rec.reference_code if rec else None,
            "live_session_id": det.live_session_id,
            "live_session_code": sess.session_code if sess else None,
            "segment_id": det.segment_id,
            "start_time_sec": det.start_time_sec,
            "end_time_sec": det.end_time_sec,
            "original_transcript": seg.text if seg else det.transcript_excerpt,
            "surrounding_context": det.surrounding_context or "",
            "english_translation": det.english_translation or (seg.translated_text if seg else None),
            "manual_corrections_count": len(corrections),
            "latest_corrected_text": corrections[0].corrected_text if corrections else None,
        },
        "human_review": {
            "review_status": det.review_status,
            "alert_id": alert.id if alert else None,
            "alert_code": alert.alert_code if alert else None,
            "alert_status": alert.status if alert else None,
            "incident_id": incident.id if incident else None,
            "incident_reference": incident.reference_code if incident else None,
            "officer_remarks": alert.officer_remarks if alert else "",
            "history": list(alert.history or []) if alert else [],
        },
        "audit_references": [
            {
                "id": row.id,
                "action": row.action,
                "actor_email": row.actor_email,
                "created_at": row.created_at.isoformat() if row.created_at else None,
            }
            for row in audit_rows
        ],
        "created_at": det.created_at,
    }


# ==============================================================================
# ALERTS
# ==============================================================================
SUPPORTED_TRANSLATION_TARGETS = {"en", "kn", "hi", "ta", "te"}


@api_router.post("/translate", tags=["Intelligence"])
def translate_text(
    payload: TranslateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Translate transcript text into English, Kannada, Hindi, Tamil, or Telugu."""
    import json as _json
    import urllib.parse
    import urllib.request
    from app.services.ai_provider_vault import get_active_provider_secret

    text = payload.text.strip()
    target = payload.target_lang.strip().lower()
    if target not in SUPPORTED_TRANSLATION_TARGETS:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported target language '{target}'. Supported: {', '.join(sorted(SUPPORTED_TRANSLATION_TARGETS))}",
        )
    if not text:
        return {
            "translated_text": "",
            "target_lang": target,
            "source_language": "und",
            "source_language_label": LANGUAGE_LABELS.get("und", "Undetermined"),
            "text_mode": "MACHINE_TRANSLATION",
            "is_machine_translation": True,
            "translation_label": "Machine Translation",
        }

    src_lang = identify_segment_language(text).code
    src_label = LANGUAGE_LABELS.get(src_lang, src_lang)
    if src_lang == target:
        return {
            "translated_text": text,
            "target_lang": target,
            "source_language": src_lang,
            "source_language_label": src_label,
            "text_mode": "ORIGINAL",
            "is_machine_translation": False,
            "translation_label": "Original Source Text",
        }

    # Increment 7: Optional vault-configured Gemini translation (off by default)
    vault_provider = get_active_provider_secret(db, task="translation")
    if vault_provider and vault_provider.get("provider") == "gemini":
        model_name = vault_provider.get("model") or "gemini-2.0-flash"
        api_key = vault_provider["api_key"]
        gem_url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{urllib.parse.quote(model_name)}:generateContent?key={urllib.parse.quote(api_key)}"
        )
        prompt = (
            f"Translate the following text into {LANGUAGE_LABELS.get(target, target)}. "
            "Return ONLY the translated text without commentary.\n\n"
            f"{text}"
        )
        body = _json.dumps({"contents": [{"parts": [{"text": prompt}]}]}).encode("utf-8")
        try:
            g_req = urllib.request.Request(gem_url, data=body, headers={"Content-Type": "application/json"}, method="POST")
            with urllib.request.urlopen(g_req, timeout=10) as resp:
                g_data = _json.loads(resp.read().decode("utf-8"))
            translated = (
                g_data.get("candidates", [{}])[0]
                .get("content", {})
                .get("parts", [{}])[0]
                .get("text", "")
                .strip()
            )
            if translated:
                return {
                    "translated_text": translated,
                    "target_lang": target,
                    "source_language": src_lang,
                    "source_language_label": src_label,
                    "text_mode": "MACHINE_TRANSLATION",
                    "is_machine_translation": True,
                    "translation_label": "Machine Translation",
                    "provider": "gemini (vault)",
                }
        except Exception as exc:
            raise HTTPException(
                status_code=503,
                detail=f"Vault translation provider unavailable ({type(exc).__name__}).",
            ) from exc

    url = (
        "https://translate.googleapis.com/translate_a/single"
        f"?client=gtx&sl=auto&tl={urllib.parse.quote(target)}&dt=t&q={urllib.parse.quote(text)}"
    )
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=8) as resp:
            data = _json.loads(resp.read().decode("utf-8"))
        translated = "".join(part[0] for part in (data[0] or []) if part and part[0]).strip()
        if not translated:
            raise ValueError("Empty translation response")
        return {
            "translated_text": translated,
            "target_lang": target,
            "source_language": src_lang,
            "source_language_label": src_label,
            "text_mode": "MACHINE_TRANSLATION",
            "is_machine_translation": True,
            "translation_label": "Machine Translation",
        }
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Translation service unavailable: {exc}") from exc


@api_router.post("/languages/identify", response_model=LanguageIdentifyOut, tags=["Multilingual Intelligence"])
def identify_language_endpoint(
    payload: LanguageIdentifyRequest,
    current_user: User = Depends(get_current_user),
):
    settings = get_settings()
    floor = payload.min_confidence if payload.min_confidence is not None else settings.lid_confidence_floor
    res = identify_segment_language(payload.text, min_confidence=floor)
    return LanguageIdentifyOut(
        code=res.code,
        label=res.label,
        confidence=res.confidence,
        is_code_mixed=res.is_code_mixed,
        method=res.method,
        model_version=res.model_version,
        script_breakdown=res.script_breakdown,
    )


@api_router.get("/transcripts/{recording_id}/languages", tags=["Multilingual Intelligence"])
@api_router.get("/recordings/{recording_id}/language-analysis", tags=["Multilingual Intelligence"])
def get_recording_language_analysis(
    recording_id: str,
    current_user: User = Depends(require_permissions("recordings:view")),
    db: Session = Depends(get_db),
):
    rec = db.query(Recording).filter(Recording.id == recording_id).first()
    if not rec:
        raise HTTPException(status_code=404, detail="Recording not found.")
    _assert_prison_scope(current_user, rec.prison_id)

    segs = (
        db.query(TranscriptSegment)
        .filter(TranscriptSegment.recording_id == recording_id)
        .order_by(TranscriptSegment.segment_index.asc())
        .all()
    )
    analysis = analyze_language_transitions(segs)
    return {
        "recording_id": recording_id,
        "recording_reference": rec.reference_code,
        **analysis,
        "segments": [TranscriptSegmentOut.model_validate(s).model_dump(mode="json") for s in segs],
    }


@api_router.get("/transcripts/{recording_id}/language-segments", tags=["Multilingual Intelligence"])
def get_transcript_language_segments(
    recording_id: str,
    current_user: User = Depends(require_permissions("recordings:view")),
    db: Session = Depends(get_db),
):
    rec = db.query(Recording).filter(Recording.id == recording_id).first()
    if not rec:
        raise HTTPException(status_code=404, detail="Recording not found.")
    _assert_prison_scope(current_user, rec.prison_id)

    segs = (
        db.query(TranscriptSegment)
        .filter(TranscriptSegment.recording_id == recording_id)
        .order_by(TranscriptSegment.segment_index.asc())
        .all()
    )
    analysis = analyze_language_transitions(segs)
    transition_seg_ids = {t.get("segment_id") for t in analysis["transition_points"]}
    return {
        "recording_id": recording_id,
        "language_distribution": analysis["language_distribution"],
        "transition_points": analysis["transition_points"],
        "segments": [
            {
                **TranscriptSegmentOut.model_validate(s).model_dump(mode="json"),
                "is_transition": s.id in transition_seg_ids,
            }
            for s in segs
        ],
    }


@api_router.post("/transcripts/{recording_id}/reanalyze-language", tags=["Multilingual Intelligence"])
def reanalyze_transcript_language(
    recording_id: str,
    request: Request,
    current_user: User = Depends(require_permissions("recordings:upload")),
    db: Session = Depends(get_db),
):
    _assert_not_auditor(current_user)
    rec = db.query(Recording).filter(Recording.id == recording_id).first()
    if not rec:
        raise HTTPException(status_code=404, detail="Recording not found.")
    _assert_prison_scope(current_user, rec.prison_id)

    settings = get_settings()
    segs = (
        db.query(TranscriptSegment)
        .filter(TranscriptSegment.recording_id == recording_id)
        .order_by(TranscriptSegment.segment_index.asc())
        .all()
    )
    updated = 0
    for seg in segs:
        res = identify_segment_language(seg.text, min_confidence=settings.lid_confidence_floor)
        seg.language_code = res.code
        seg.language_label = res.label
        seg.language_confidence = res.confidence
        seg.language_identification_method = res.method
        seg.is_code_mixed = res.is_code_mixed
        seg.language_transition_metadata = {"script_breakdown": res.script_breakdown}
        seg.language_model_version = res.model_version
        updated += 1

    record_audit_event(
        db,
        action="TRANSCRIPT_LANGUAGE_REANALYZED",
        resource_type="RECORDING",
        resource_id=recording_id,
        actor=current_user,
        details={"segments_reanalyzed": updated},
        ip_address=request.client.host if request.client else None,
    )
    db.commit()
    return {
        "recording_id": recording_id,
        "segments_reanalyzed": updated,
        **analyze_language_transitions(segs),
    }


@api_router.post("/transcripts/{recording_id}/translate-segments", tags=["Multilingual Intelligence"])
@api_router.post("/recordings/{recording_id}/translate-segments", tags=["Multilingual Intelligence"])
def translate_recording_segments(
    recording_id: str,
    payload: TranslateSegmentsRequest,
    current_user: User = Depends(require_permissions("recordings:view")),
    db: Session = Depends(get_db),
):
    rec = db.query(Recording).filter(Recording.id == recording_id).first()
    if not rec:
        raise HTTPException(status_code=404, detail="Recording not found.")
    _assert_prison_scope(current_user, rec.prison_id)

    q = db.query(TranscriptSegment).filter(TranscriptSegment.recording_id == recording_id)
    if payload.segment_ids:
        q = q.filter(TranscriptSegment.id.in_(payload.segment_ids))
    segs = q.order_by(TranscriptSegment.segment_index.asc()).all()
    if not segs:
        return {"recording_id": recording_id, "target_lang": payload.target_lang, "translated_count": 0, "segments": []}

    out_items = []
    for seg in segs:
        tr = translate_text(
            TranslateRequest(text=seg.text, target_lang=payload.target_lang),
            current_user=current_user,
        )
        # Store translation separately; never overwrite original seg.text
        seg.translated_text = tr["translated_text"]
        out_items.append({
            "segment_id": seg.id,
            "original_text": seg.text,
            "source_language": seg.language_code,
            "translated_text": tr["translated_text"],
            "target_lang": payload.target_lang,
            "translation_model_version": "gtx-translate-v1",
        })

    record_audit_event(
        db,
        action="RECORDING_SEGMENTS_TRANSLATED",
        resource_type="recording",
        resource_id=recording_id,
        actor=current_user,
        details={"target_lang": payload.target_lang, "translated_count": len(out_items)},
    )
    db.commit()
    return {
        "recording_id": recording_id,
        "target_lang": payload.target_lang,
        "translation_model_version": "gtx-translate-v1",
        "translated_count": len(out_items),
        "segments": out_items,
    }


ALLOWED_ALERT_TRANSITIONS: Dict[str, set[str]] = {
    "NEW": {"UNDER_REVIEW", "ACKNOWLEDGED", "CONFIRMED", "FALSE_POSITIVE", "ESCALATED", "RESOLVED"},
    "ACKNOWLEDGED": {"UNDER_REVIEW", "CONFIRMED", "FALSE_POSITIVE", "ESCALATED", "RESOLVED"},
    "UNDER_REVIEW": {"CONFIRMED", "FALSE_POSITIVE", "ESCALATED", "RESOLVED"},
    "CONFIRMED": {"ESCALATED", "RESOLVED"},
    "ESCALATED": {"RESOLVED"},
    "FALSE_POSITIVE": set(),
    "RESOLVED": set(),
}


@api_router.get("/alerts", response_model=List[AlertOut], tags=["Alerts"])
def list_alerts(
    status_filter: Optional[str] = Query(default=None, alias="status"),
    priority: Optional[str] = None,
    category: Optional[str] = None,
    prison_id: Optional[str] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    search: Optional[str] = None,
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(require_permissions("alerts:view")),
    db: Session = Depends(get_db),
):
    q = db.query(Alert)
    perms = get_user_permissions(current_user)
    if "*" not in perms and current_user.prison_id:
        rec_ids = db.query(Recording.id).filter(or_(Recording.prison_id == current_user.prison_id, Recording.prison_id.is_(None))).subquery()
        sess_ids = db.query(LiveSession.id).filter(or_(LiveSession.prison_id == current_user.prison_id, LiveSession.prison_id.is_(None))).subquery()
        q = q.filter(or_(Alert.recording_id.in_(rec_ids), Alert.live_session_id.in_(sess_ids), Alert.recording_id.is_(None)))
    elif prison_id:
        rec_ids = db.query(Recording.id).filter(Recording.prison_id == prison_id).subquery()
        sess_ids = db.query(LiveSession.id).filter(LiveSession.prison_id == prison_id).subquery()
        q = q.filter(or_(Alert.recording_id.in_(rec_ids), Alert.live_session_id.in_(sess_ids)))
    if status_filter:
        q = q.filter(Alert.status == status_filter)
    if priority:
        q = q.filter(Alert.priority == priority)
    if category:
        q = q.filter(Alert.category_code == category)
    if date_from:
        try:
            q = q.filter(Alert.created_at >= datetime.fromisoformat(date_from))
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid date_from format; expected ISO-8601.")
    if date_to:
        try:
            q = q.filter(Alert.created_at <= datetime.fromisoformat(date_to))
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid date_to format; expected ISO-8601.")
    if search:
        like = f"%{search.strip()}%"
        q = q.filter(or_(Alert.alert_code.ilike(like), Alert.summary.ilike(like), Alert.excerpt.ilike(like)))
    names = _user_name_map(db)
    prio_rank = {"CRITICAL": 0, "HIGH": 1, "MEDIUM": 2, "LOW": 3, "INFO": 4}
    rows = q.order_by(Alert.created_at.desc()).all()
    rows.sort(key=lambda a: prio_rank.get((a.priority or "").upper(), 9))
    rows = rows[offset : offset + limit]
    return [_serialize_alert(a, names) for a in rows]


@api_router.patch("/alerts/{alert_id}", response_model=AlertOut, tags=["Alerts"])
async def update_alert(
    alert_id: str,
    payload: AlertUpdateRequest,
    current_user: User = Depends(require_permissions("alerts:manage")),
    db: Session = Depends(get_db),
):
    alert = db.query(Alert).filter(Alert.id == alert_id).first()
    if not alert:
        raise HTTPException(status_code=404, detail="Alert not found.")
    _assert_linked_prison_scope(db, current_user, alert.recording_id, alert.live_session_id)
    history = list(alert.history or [])
    now = datetime.now(timezone.utc)
    audit_action = "ALERT_UPDATED"
    if payload.status and payload.status != alert.status:
        old_status = alert.status
        allowed_next = ALLOWED_ALERT_TRANSITIONS.get(old_status, set())
        if payload.status not in allowed_next:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid alert status transition from '{old_status}' to '{payload.status}'.",
            )
        if payload.status in ("FALSE_POSITIVE", "ESCALATED") and not (payload.officer_remarks or alert.officer_remarks or "").strip():
            raise HTTPException(
                status_code=400,
                detail=f"Officer remarks are required when marking an alert as {payload.status}.",
            )
        alert.status = payload.status
        if payload.status in ("ACKNOWLEDGED", "UNDER_REVIEW") and not alert.acknowledged_at:
            alert.acknowledged_at = now
        if payload.status in ("RESOLVED", "FALSE_POSITIVE"):
            alert.resolved_at = now
            det = db.query(Detection).filter(Detection.id == alert.detection_id).first()
            if det:
                det.review_status = payload.status
        elif payload.status == "CONFIRMED":
            det = db.query(Detection).filter(Detection.id == alert.detection_id).first()
            if det:
                det.review_status = "CONFIRMED"
        elif payload.status == "ESCALATED":
            audit_action = "ALERT_ESCALATED"
            esc_remark = (payload.officer_remarks or alert.officer_remarks or "").strip()
            existing_inc = db.query(Incident).filter(Incident.alert_id == alert.id).first()
            if existing_inc:
                existing_inc.status = "ESCALATED"
                if esc_remark:
                    existing_inc.officer_remarks = esc_remark
                inc_hist = list(existing_inc.review_history or [])
                inc_hist.append({
                    "timestamp": now.isoformat(),
                    "actor": current_user.full_name,
                    "action": "ESCALATED_FROM_ALERT",
                    "note": esc_remark or f"Escalated from alert {alert.alert_code}.",
                })
                existing_inc.review_history = inc_hist
            else:
                det = db.query(Detection).filter(Detection.id == alert.detection_id).first()
                inc = Incident(
                    reference_code=f"INC-{now.strftime('%Y%m%d')}-{uuid.uuid4().hex[:5].upper()}",
                    alert_id=alert.id,
                    detection_id=alert.detection_id,
                    recording_id=alert.recording_id,
                    live_session_id=alert.live_session_id,
                    category_code=alert.category_code,
                    category_name=alert.category_name,
                    priority=alert.priority,
                    status="ESCALATED",
                    title=f"Escalated Alert: {alert.category_name} ({alert.alert_code})",
                    transcript_excerpt=(alert.excerpt or "")[:500],
                    start_time_sec=alert.timestamp_sec,
                    end_time_sec=det.end_time_sec if det else alert.timestamp_sec,
                    officer_remarks=(payload.officer_remarks or alert.officer_remarks or "").strip(),
                    detection_metadata={
                        "escalated_from_alert": alert.alert_code,
                        "escalated_by": current_user.full_name,
                    },
                    review_history=[
                        {
                            "timestamp": now.isoformat(),
                            "actor": current_user.full_name,
                            "action": "ESCALATED_FROM_ALERT",
                            "note": (payload.officer_remarks or alert.officer_remarks or "").strip(),
                        }
                    ],
                    is_auto_generated=False,
                    is_demo_data=alert.is_demo_data,
                )
                db.add(inc)
        history.append({
            "timestamp": now.isoformat(),
            "actor": current_user.full_name,
            "previous_status": old_status,
            "new_status": payload.status,
            "action": f"STATUS_{payload.status}",
            "note": (payload.officer_remarks or "").strip() or f"Changed status from {old_status} to {payload.status}.",
        })
    if payload.assigned_to_id is not None:
        alert.assigned_to_id = payload.assigned_to_id or None
    if payload.officer_remarks is not None:
        alert.officer_remarks = payload.officer_remarks
    alert.history = history
    record_audit_event(
        db,
        action=audit_action,
        resource_type="ALERT",
        resource_id=alert.id,
        actor=current_user,
        details={"status": alert.status, "alert_code": alert.alert_code},
    )
    db.commit()
    db.refresh(alert)
    out = _serialize_alert(alert, _user_name_map(db))
    alert_prison_id: Optional[str] = None
    if alert.recording_id:
        r_obj = db.query(Recording.prison_id).filter(Recording.id == alert.recording_id).first()
        alert_prison_id = r_obj[0] if r_obj else None
    elif alert.live_session_id:
        s_obj = db.query(LiveSession.prison_id).filter(LiveSession.id == alert.live_session_id).first()
        alert_prison_id = s_obj[0] if s_obj else None
    event_name = {
        "CONFIRMED": "alert.confirmed",
        "FALSE_POSITIVE": "alert.false_positive",
        "ESCALATED": "alert.escalated",
        "RESOLVED": "alert.resolved",
    }.get(alert.status, "alert.updated")
    await alert_hub.broadcast(event_name, out.model_dump(mode="json"), prison_id=alert_prison_id)
    return out


# ==============================================================================
# INCIDENTS
# ==============================================================================
@api_router.get("/incidents", response_model=List[IncidentOut], tags=["Incidents"])
def list_incidents(
    status_filter: Optional[str] = Query(default=None, alias="status"),
    priority: Optional[str] = None,
    search: Optional[str] = None,
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(require_permissions("incidents:view")),
    db: Session = Depends(get_db),
):
    q = db.query(Incident)
    if "*" not in get_user_permissions(current_user) and current_user.prison_id:
        rec_ids = db.query(Recording.id).filter(or_(Recording.prison_id == current_user.prison_id, Recording.prison_id.is_(None))).subquery()
        q = q.filter(or_(Incident.recording_id.in_(rec_ids), Incident.recording_id.is_(None)))
    if status_filter:
        q = q.filter(Incident.status == status_filter)
    if priority:
        q = q.filter(Incident.priority == priority)
    if search and search.strip():
        like = f"%{search.strip()}%"
        q = q.filter(or_(Incident.reference_code.ilike(like), Incident.title.ilike(like), Incident.transcript_excerpt.ilike(like)))
    names = _user_name_map(db)
    return [_serialize_incident(i, names) for i in q.order_by(Incident.created_at.desc()).offset(offset).limit(limit).all()]


@api_router.get("/incidents/{incident_id}", response_model=IncidentOut, tags=["Incidents"])
def get_incident(
    incident_id: str,
    current_user: User = Depends(require_permissions("incidents:view")),
    db: Session = Depends(get_db),
):
    inc = db.query(Incident).filter(Incident.id == incident_id).first()
    if not inc:
        raise HTTPException(status_code=404, detail="Incident not found.")
    _assert_linked_prison_scope(db, current_user, inc.recording_id, inc.live_session_id)
    if inc.recording_id:
        rec = db.query(Recording).filter(Recording.id == inc.recording_id).first()
        if rec:
            _assert_prison_scope(current_user, rec.prison_id)
    return _serialize_incident(inc, _user_name_map(db))


@api_router.patch("/incidents/{incident_id}", response_model=IncidentOut, tags=["Incidents"])
def update_incident(
    incident_id: str,
    payload: IncidentUpdateRequest,
    current_user: User = Depends(require_permissions("incidents:manage")),
    db: Session = Depends(get_db),
):
    inc = db.query(Incident).filter(Incident.id == incident_id).first()
    if not inc:
        raise HTTPException(status_code=404, detail="Incident not found.")
    _assert_linked_prison_scope(db, current_user, inc.recording_id, inc.live_session_id)
    history = list(inc.review_history or [])
    if payload.status and payload.status != inc.status:
        old = inc.status
        inc.status = payload.status
        history.append({
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "actor": current_user.full_name,
            "action": f"STATUS_{payload.status}",
            "note": payload.officer_remarks or f"Updated from {old} to {payload.status}.",
        })
    if payload.assigned_to_id is not None:
        if payload.assigned_to_id:
            assignee = db.query(User).filter(User.id == payload.assigned_to_id, User.is_active == True).first()  # noqa: E712
            if not assignee:
                raise HTTPException(status_code=404, detail="Assigned officer not found.")
            if "*" not in get_user_permissions(current_user) and current_user.prison_id and assignee.prison_id and assignee.prison_id != current_user.prison_id:
                raise HTTPException(status_code=403, detail="Cannot assign incident to an officer from another prison.")
            history.append({
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "actor": current_user.full_name,
                "action": "ASSIGNED",
                "note": f"Assigned to {assignee.full_name}.",
            })
        inc.assigned_to_id = payload.assigned_to_id or None
    if payload.officer_remarks is not None:
        inc.officer_remarks = payload.officer_remarks
    inc.review_history = history
    record_audit_event(
        db,
        action="INCIDENT_UPDATED",
        resource_type="INCIDENT",
        resource_id=inc.id,
        actor=current_user,
        details={"reference_code": inc.reference_code, "status": inc.status},
    )
    db.commit()
    db.refresh(inc)
    return _serialize_incident(inc, _user_name_map(db))


@api_router.get("/incidents/{incident_id}/report.pdf", tags=["Incidents"])
def download_incident_pdf(
    incident_id: str,
    translation: Optional[str] = Query(default=None),
    current_user: User = Depends(require_permissions("incidents:view")),
    db: Session = Depends(get_db),
):
    """Generate and download a Unicode-shaped PDF report for an incident."""
    from fastapi.responses import Response
    from app.services.pdf_report import build_incident_report_html, render_html_to_pdf

    inc = db.query(Incident).filter(Incident.id == incident_id).first()
    if not inc:
        raise HTTPException(status_code=404, detail="Incident not found.")
    _assert_linked_prison_scope(db, current_user, inc.recording_id, inc.live_session_id)

    names = _user_name_map(db)
    det = db.query(Detection).filter(Detection.id == inc.detection_id).first() if inc.detection_id else None
    rec = db.query(Recording).filter(Recording.id == inc.recording_id).first() if inc.recording_id else None

    seg_rows: List[Dict[str, Any]] = []
    if inc.recording_id:
        segs = (
            db.query(TranscriptSegment)
            .filter(TranscriptSegment.recording_id == inc.recording_id)
            .order_by(TranscriptSegment.segment_index.asc())
            .all()
        )
        seg_rows = [
            {
                "start_time_sec": s.start_time_sec,
                "end_time_sec": s.end_time_sec,
                "speaker_label": s.speaker_label,
                "language_label": s.language_label,
                "language_code": s.language_code,
                "text": s.text,
            }
            for s in segs
        ]
    elif inc.live_session_id:
        segs = (
            db.query(TranscriptSegment)
            .filter(TranscriptSegment.live_session_id == inc.live_session_id)
            .order_by(TranscriptSegment.segment_index.asc())
            .all()
        )
        seg_rows = [
            {
                "start_time_sec": s.start_time_sec,
                "end_time_sec": s.end_time_sec,
                "speaker_label": s.speaker_label,
                "language_label": s.language_label,
                "language_code": s.language_code,
                "text": s.text,
            }
            for s in segs
        ]

    reviewed_actions = [h for h in (inc.review_history or []) if str(h.get("action", "")).startswith("STATUS_")]
    if reviewed_actions:
        officer_decision = inc.status
        officer_name = str(reviewed_actions[-1].get("actor") or names.get(inc.assigned_to_id or "") or "Officer")
    else:
        officer_decision = "Not yet reviewed"
        officer_name = names.get(inc.assigned_to_id or "", "Not yet reviewed") if inc.assigned_to_id else "Not yet reviewed"

    html_doc = build_incident_report_html(
        incident_id=inc.id,
        reference_code=inc.reference_code,
        recording_ref=rec.reference_code if rec else (inc.recording_id or "N/A"),
        created_at_iso=inc.created_at.isoformat(),
        category_name=inc.category_name,
        category_code=inc.category_code,
        priority=inc.priority,
        why_flagged=det.explanation if det else "Flagged by contextual detection engine.",
        start_time_sec=inc.start_time_sec,
        end_time_sec=inc.end_time_sec,
        segments=seg_rows,
        excerpt=inc.transcript_excerpt,
        translation=translation.strip() if (translation and translation.strip()) else "Not requested",
        officer_decision=officer_decision,
        officer_name=officer_name,
        officer_remarks=inc.officer_remarks.strip() if (inc.officer_remarks and inc.officer_remarks.strip()) else "Not yet reviewed",
    )
    pdf_bytes = render_html_to_pdf(html_doc)

    record_audit_event(
        db,
        action="INCIDENT_PDF_DOWNLOADED",
        resource_type="INCIDENT",
        resource_id=inc.id,
        actor=current_user,
        details={"reference_code": inc.reference_code},
    )
    db.commit()

    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{inc.reference_code}_report.pdf"'},
    )


# ==============================================================================
# LIVE MONITORING
# ==============================================================================
@api_router.get("/live/sessions", response_model=List[LiveSessionOut], tags=["Live Monitoring"])
def list_live_sessions(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return [LiveSessionOut.model_validate(s) for s in db.query(LiveSession).order_by(LiveSession.started_at.desc()).limit(25).all()]


@api_router.post("/live/sessions", response_model=LiveSessionOut, status_code=201, tags=["Live Monitoring"])
def start_live_session(
    payload: LiveSessionCreate,
    current_user: User = Depends(require_permissions("live:monitor")),
    db: Session = Depends(get_db),
):
    if not payload.consent_confirmed:
        raise HTTPException(
            status_code=400,
            detail="Explicit confirmation of authorised/consented audio source is required before live monitoring.",
        )
    # Protected legal communications MUST NOT be routed into monitoring
    if payload.contact_id:
        from app.models.entities import ApprovedContact
        contact = db.query(ApprovedContact).filter(ApprovedContact.id == payload.contact_id).first()
        if contact and contact.is_legal_privileged:
            record_audit_event(
                db,
                action="LIVE_SESSION_BLOCKED_PRIVILEGED_LEGAL",
                resource_type="APPROVED_CONTACT",
                resource_id=contact.id,
                actor=current_user,
                details={"prisoner_id": payload.prisoner_id},
            )
            db.commit()
            raise HTTPException(
                status_code=403,
                detail="Privileged legal communications are protected and must not be routed into monitoring.",
            )
    code = f"LIVE-{datetime.now(timezone.utc).strftime('%Y%m%d')}-{uuid.uuid4().hex[:5].upper()}"
    session = LiveSession(
        session_code=code,
        source_id=payload.source_id,
        prison_id=payload.prison_id,
        prisoner_id=payload.prisoner_id,
        contact_id=payload.contact_id,
        operator_id=current_user.id,
        status="CONNECTING",
        consent_confirmed=True,
        notes=payload.notes,
        is_demo_data=False,
    )
    db.add(session)
    record_audit_event(
        db,
        action="LIVE_SESSION_STARTED",
        resource_type="LIVE_SESSION",
        resource_id=session.id,
        actor=current_user,
        details={"session_code": code, "source_id": payload.source_id},
    )
    db.commit()
    db.refresh(session)
    return LiveSessionOut.model_validate(session)


@api_router.post("/live/sessions/{session_id}/stop", response_model=LiveSessionOut, tags=["Live Monitoring"])
def stop_live_session(
    session_id: str,
    current_user: User = Depends(require_permissions("live:monitor")),
    db: Session = Depends(get_db),
):
    session = db.query(LiveSession).filter(LiveSession.id == session_id).first()
    if not session:
        raise HTTPException(status_code=404, detail="Live session not found.")
    session.status = "STOPPED"
    session.ended_at = datetime.now(timezone.utc)
    record_audit_event(
        db,
        action="LIVE_SESSION_STOPPED",
        resource_type="LIVE_SESSION",
        resource_id=session.id,
        actor=current_user,
        details={"session_code": session.session_code, "chunks_received": session.chunks_received},
    )
    db.commit()
    db.refresh(session)
    return LiveSessionOut.model_validate(session)


def _recent_live_context(db: Session, session_id: str, limit: int = 3) -> str:
    rows = (
        db.query(TranscriptSegment.text)
        .filter(TranscriptSegment.live_session_id == session_id)
        .order_by(TranscriptSegment.segment_index.desc())
        .limit(limit)
        .all()
    )
    return " ".join(r[0] for r in reversed(rows) if r and r[0])


@api_router.post("/live/sessions/{session_id}/transcribe-chunk", tags=["Live Monitoring"])
async def transcribe_live_chunk(
    session_id: str,
    file: UploadFile = File(...),
    language: str = Form("auto"),
    start_time_sec: float = Form(0.0),
    current_user: User = Depends(require_permissions("live:monitor")),
    db: Session = Depends(get_db),
):
    """Transcribe a live browser audio chunk locally via faster-whisper (works in ALL browsers including Brave)."""
    import tempfile

    session = db.query(LiveSession).filter(LiveSession.id == session_id).first()
    if not session:
        raise HTTPException(status_code=404, detail="Live session not found.")

    data = await file.read()
    if len(data) < 200:
        active_provider = get_asr_adapter().status_info().get("provider", "asr")
        return {"status": "SKIPPED", "engine": active_provider, "items": []}

    ext = Path(file.filename or "chunk.webm").suffix.lower() or ".webm"
    tmp_path: Optional[Path] = None
    try:
        with tempfile.NamedTemporaryFile(delete=False, suffix=ext) as tmp:
            tmp.write(data)
            tmp_path = Path(tmp.name)

        lang_arg = None if language in ("auto", "", "und") else language.split("-")[0]
        asr_res = await asyncio.to_thread(get_asr_adapter().transcribe_file, tmp_path, language=lang_arg)
    finally:
        if tmp_path and tmp_path.exists():
            try:
                tmp_path.unlink()
            except Exception:
                pass

    if asr_res.status != "COMPLETED":
        return {"status": asr_res.status, "engine": asr_res.engine, "note": asr_res.note, "items": []}

    session.chunks_received += 1
    session.bytes_received += len(data)
    session.status = "PROCESSING"

    idx = db.query(func.count(TranscriptSegment.id)).filter(TranscriptSegment.live_session_id == session.id).scalar() or 0
    names = _user_name_map(db)
    items = []
    created_alerts: List[Alert] = []

    n_segs = len(asr_res.segments)
    for local_i, seg_data in enumerate(asr_res.segments):
        txt = seg_data.text.strip()
        if not txt:
            continue
        prev_ctx = asr_res.segments[local_i - 1].text if local_i > 0 else ""
        next_ctx = asr_res.segments[local_i + 1].text if local_i + 1 < n_segs else ""
        neighbor = " | ".join(x for x in (prev_ctx, next_ctx) if x)
        seg, det, alert, inc = analyze_and_persist_segment(
            db=db,
            text=txt,
            start_time_sec=start_time_sec + seg_data.start_time_sec,
            end_time_sec=start_time_sec + seg_data.end_time_sec,
            speaker_label=seg_data.speaker_label,
            speaker_uncertainty=seg_data.speaker_uncertainty,
            asr_confidence=seg_data.confidence,
            live_session=session,
            segment_index=idx,
            neighbor_context=_recent_live_context(db, session.id),
            is_demo_data=False,
        )
        idx += 1
        if alert:
            created_alerts.append(alert)
        items.append({
            "segment": TranscriptSegmentOut.model_validate(seg).model_dump(mode="json"),
            "detection": DetectionOut.model_validate(det).model_dump(mode="json"),
            "alert": _serialize_alert(alert, names).model_dump(mode="json") if alert else None,
        })

    db.commit()
    for alert in created_alerts:
        await alert_hub.broadcast("alert.created", _serialize_alert(alert, names).model_dump(mode="json"), prison_id=session.prison_id)

    return {"status": "COMPLETED", "engine": asr_res.engine, "items": items}


@api_router.post("/live/sessions/{session_id}/segment", tags=["Live Monitoring"])
async def submit_live_segment(
    session_id: str,
    payload: AnalyzeTextRequest,
    current_user: User = Depends(require_permissions("live:monitor")),
    db: Session = Depends(get_db),
):
    """Ingest a live transcript segment (e.g. from browser speech preview or authorised feed) and run contextual AI."""
    session = db.query(LiveSession).filter(LiveSession.id == session_id).first()
    if not session:
        raise HTTPException(status_code=404, detail="Live session not found.")
    idx = db.query(func.count(TranscriptSegment.id)).filter(TranscriptSegment.live_session_id == session.id).scalar() or 0
    seg, det, alert, inc = analyze_and_persist_segment(
        db=db,
        text=payload.text,
        start_time_sec=payload.start_time_sec,
        end_time_sec=payload.end_time_sec,
        speaker_label=payload.speaker_label,
        asr_confidence=None,
        live_session=session,
        segment_index=idx,
        neighbor_context=_recent_live_context(db, session.id),
        is_demo_data=False,
    )
    db.commit()
    names = _user_name_map(db)
    if alert:
        await alert_hub.broadcast("alert.created", _serialize_alert(alert, names).model_dump(mode="json"), prison_id=session.prison_id)
    return {
        "segment": TranscriptSegmentOut.model_validate(seg).model_dump(mode="json"),
        "detection": DetectionOut.model_validate(det).model_dump(mode="json"),
        "alert": _serialize_alert(alert, names).model_dump(mode="json") if alert else None,
        "incident": _serialize_incident(inc, names).model_dump(mode="json") if inc else None,
    }


@ws_router.websocket("/ws/alerts")
async def websocket_alerts(websocket: WebSocket, token: Optional[str] = Query(default=None)):
    """Authenticated WebSocket stream for officers authorised with alerts:view."""
    if not token:
        await websocket.close(code=4401)
        return
    try:
        payload = decode_access_token(token)
        user_id = payload.get("sub")
    except HTTPException:
        await websocket.close(code=4401)
        return

    db = SessionLocal()
    try:
        user = db.query(User).filter(User.id == user_id, User.is_active == True).first()  # noqa: E712
        perms = set(user.role.permissions or []) if (user and user.role) else set()
        role_code = user.role.code if (user and user.role) else ""
        if not user or ("*" not in perms and "alerts:view" not in perms):
            record_audit_event(
                db,
                action="WS_ALERTS_REJECTED",
                resource_type="WEBSOCKET",
                actor=user,
                details={"reason": "missing_alerts_view_permission", "close_code": 4403},
            )
            db.commit()
            await websocket.close(code=4403)
            return
        user_prison_id = user.prison_id
        record_audit_event(
            db,
            action="WS_ALERTS_CONNECTED",
            resource_type="WEBSOCKET",
            actor=user,
            details={"prison_id": user_prison_id},
        )
        db.commit()
    finally:
        db.close()

    await alert_hub.connect(
        websocket,
        user_id=str(user_id or ""),
        role_code=role_code,
        permissions=perms,
        prison_id=user_prison_id,
    )
    try:
        while True:
            raw = await websocket.receive_text()
            if raw.strip().lower() == "ping":
                await websocket.send_json({"type": "pong", "timestamp": datetime.now(timezone.utc).isoformat()})
                continue
            try:
                msg = json.loads(raw)
                if isinstance(msg, dict) and msg.get("type") == "ping":
                    await websocket.send_json({"type": "pong", "timestamp": datetime.now(timezone.utc).isoformat()})
            except Exception:
                pass
    except WebSocketDisconnect:
        alert_hub.disconnect(websocket)
    except Exception:
        alert_hub.disconnect(websocket)


@ws_router.websocket("/ws/live/{session_id}")
async def websocket_live_audio(websocket: WebSocket, session_id: str, token: Optional[str] = Query(default=None)):
    """Receives authorised browser MediaDevices binary audio chunks and reports real connection/stream status."""
    if not token:
        await websocket.close(code=4401)
        return
    try:
        payload = decode_access_token(token)
        user_id = payload.get("sub")
    except HTTPException:
        await websocket.close(code=4401)
        return

    db = SessionLocal()
    try:
        user = db.query(User).filter(User.id == user_id, User.is_active == True).first()  # noqa: E712
        perms = set(user.role.permissions or []) if (user and user.role) else set()
        if not user or ("*" not in perms and "live:monitor" not in perms):
            await websocket.close(code=4403)
            return
        session = db.query(LiveSession).filter(LiveSession.id == session_id).first()
        if not session:
            await websocket.close(code=4404)
            return
        if "*" not in perms and user.prison_id and session.prison_id and user.prison_id != session.prison_id:
            await websocket.close(code=4403)
            return

        await websocket.accept()

        session.status = "WAITING"
        db.commit()
        await websocket.send_json({
            "type": "status",
            "status": "WAITING",
            "message": "WebSocket connected. Waiting for browser microphone audio chunks.",
        })

        while True:
            msg = await websocket.receive()
            if msg.get("type") == "websocket.disconnect":
                break
            raw_bytes = msg.get("bytes")
            if raw_bytes:
                session.chunks_received += 1
                session.bytes_received += len(raw_bytes)
                session.status = "RECEIVING"
                session.duration_seconds = round(session.chunks_received * 1.0, 1)
                if session.chunks_received % 3 == 0:
                    db.commit()
                await websocket.send_json({
                    "type": "ack",
                    "status": "RECEIVING",
                    "chunks_received": session.chunks_received,
                    "bytes_received": session.bytes_received,
                    "message": "Receiving live audio stream. Real-time server ASR requires cached local Whisper weights.",
                })
            elif msg.get("text"):
                if msg["text"] == "stop":
                    session.status = "STOPPED"
                    session.ended_at = datetime.now(timezone.utc)
                    db.commit()
                    await websocket.send_json({"type": "status", "status": "STOPPED", "message": "Monitoring stopped."})
                    break
    except WebSocketDisconnect:
        pass
    finally:
        try:
            session = db.query(LiveSession).filter(LiveSession.id == session_id).first()
            if session and session.status != "STOPPED":
                session.status = "INTERRUPTED"
                session.ended_at = datetime.now(timezone.utc)
                db.commit()
        except Exception:
            pass
        db.close()


# ==============================================================================
# REPORTS & ANALYTICS
# ==============================================================================
@api_router.get("/reports/analytics", tags=["Reports"])
def reports_analytics(
    current_user: User = Depends(require_permissions("reports:view")),
    db: Session = Depends(get_db),
):
    total_recordings = db.query(func.count(Recording.id)).scalar() or 0
    total_alerts = db.query(func.count(Alert.id)).scalar() or 0
    false_positives = db.query(func.count(Alert.id)).filter(Alert.status == "FALSE_POSITIVE").scalar() or 0
    resolved_alerts = db.query(func.count(Alert.id)).filter(Alert.status == "RESOLVED").scalar() or 0
    pending_alerts = db.query(func.count(Alert.id)).filter(Alert.status.in_(["NEW", "ACKNOWLEDGED", "UNDER_REVIEW", "ESCALATED"])).scalar() or 0

    # Average acknowledgement time (only computed from actually acknowledged alerts)
    ack_alerts = db.query(Alert).filter(Alert.acknowledged_at.isnot(None)).all()
    avg_ack_sec = None
    if ack_alerts:
        deltas = [(a.acknowledged_at - a.created_at).total_seconds() for a in ack_alerts if a.acknowledged_at >= a.created_at]
        avg_ack_sec = round(sum(deltas) / len(deltas), 1) if deltas else None

    cat_rows = (
        db.query(Detection.category_name, func.count(Detection.id))
        .filter(Detection.category_code != "ROUTINE")
        .group_by(Detection.category_name)
        .all()
    )
    lang_rows = (
        db.query(TranscriptSegment.language_label, func.count(TranscriptSegment.id))
        .group_by(TranscriptSegment.language_label)
        .all()
    )
    outcome_rows = (
        db.query(Alert.status, func.count(Alert.id))
        .group_by(Alert.status)
        .all()
    )

    inc_q = db.query(Incident)
    if "*" not in get_user_permissions(current_user) and current_user.prison_id:
        rec_ids = db.query(Recording.id).filter(or_(Recording.prison_id == current_user.prison_id, Recording.prison_id.is_(None))).subquery()
        inc_q = inc_q.filter(or_(Incident.recording_id.in_(rec_ids), Incident.recording_id.is_(None)))
    inc_cat_map: Dict[str, Dict[str, Any]] = {}
    for inc in inc_q.all():
        key = inc.category_code or "UNCATEGORIZED"
        bucket = inc_cat_map.setdefault(
            key,
            {"category_code": key, "category_name": inc.category_name or key, "total": 0, "open": 0, "closed": 0},
        )
        bucket["total"] += 1
        if (inc.status or "").upper() == "CLOSED":
            bucket["closed"] += 1
        else:
            bucket["open"] += 1
    incident_category_breakdown = sorted(inc_cat_map.values(), key=lambda x: x["total"], reverse=True)

    reviewed_total = resolved_alerts + false_positives
    fp_rate = round((false_positives / reviewed_total) * 100, 1) if reviewed_total > 0 else None

    from app.services.accuracy_eval import evaluate_labelled_testset

    accuracy_report = evaluate_labelled_testset(db)

    return {
        "data_disclaimer": "All operational metrics are computed strictly from persisted database records. Benchmark metrics below come from the labelled EN/KN test set without modifying production data.",
        "summary": {
            "total_recordings": total_recordings,
            "total_alerts": total_alerts,
            "pending_alerts": pending_alerts,
            "resolved_alerts": resolved_alerts,
            "false_positives": false_positives,
            "measured_false_positive_rate_pct": fp_rate,
            "avg_acknowledgement_time_sec": avg_ack_sec,
        },
        "category_distribution": [{"category": name, "count": cnt} for name, cnt in cat_rows],
        "incident_category_breakdown": incident_category_breakdown,
        "language_breakdown": [{"language": name, "segments": cnt} for name, cnt in lang_rows],
        "review_outcomes": [{"status": st, "count": cnt} for st, cnt in outcome_rows],
        "model_evaluation": {
            "benchmark_status": "EVALUATED_SMALL_TESTSET",
            "label": accuracy_report["label"],
            "precision": accuracy_report["precision"],
            "recall": accuracy_report["recall"],
            "f1_score": accuracy_report["f1_score"],
            "note": accuracy_report["label"],
        },
        "accuracy_report": accuracy_report,
    }


@api_router.get("/reports/export.csv", tags=["Reports"])
def export_incidents_csv(
    current_user: User = Depends(require_permissions("reports:view")),
    db: Session = Depends(get_db),
):
    q = db.query(Incident)
    if "*" not in get_user_permissions(current_user) and current_user.prison_id:
        rec_ids = db.query(Recording.id).filter(or_(Recording.prison_id == current_user.prison_id, Recording.prison_id.is_(None))).subquery()
        q = q.filter(or_(Incident.recording_id.in_(rec_ids), Incident.recording_id.is_(None)))
    incidents = q.order_by(Incident.created_at.desc()).all()
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["Reference", "Category", "Priority", "Status", "Title", "Excerpt", "Is Demo Data", "Created At"])
    for inc in incidents:
        writer.writerow([
            inc.reference_code,
            inc.category_name,
            inc.priority,
            inc.status,
            inc.title,
            inc.transcript_excerpt,
            "YES" if inc.is_demo_data else "NO",
            inc.created_at.isoformat(),
        ])
    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=prison360_incidents_report.csv"},
    )


# ==============================================================================
# ADMINISTRATION
# ==============================================================================
def _is_super_admin(user: User) -> bool:
    return bool(user.role and user.role.code.upper() == "SUPER_ADMIN")


def _active_super_admin_count(db: Session) -> int:
    sa_role = db.query(Role).filter(Role.code == "SUPER_ADMIN").first()
    if not sa_role:
        return 0
    return db.query(func.count(User.id)).filter(User.role_id == sa_role.id, User.is_active == True).scalar() or 0  # noqa: E712


@api_router.get("/admin/users", response_model=List[UserSummary], tags=["Administration"])
def admin_list_users(
    search: Optional[str] = None,
    prison_id: Optional[str] = None,
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(require_permissions("audit:view")),
    db: Session = Depends(get_db),
):
    q = db.query(User)
    if "*" not in get_user_permissions(current_user) and current_user.prison_id:
        q = q.filter(User.prison_id == current_user.prison_id)
    elif prison_id:
        q = q.filter(User.prison_id == prison_id)
    if search and search.strip():
        like = f"%{search.strip()}%"
        q = q.filter(or_(User.full_name.ilike(like), User.email.ilike(like), User.facility.ilike(like)))
    return [UserSummary.model_validate(u) for u in q.order_by(User.created_at.asc()).offset(offset).limit(limit).all()]


@api_router.post("/admin/users", response_model=UserSummary, status_code=201, tags=["Administration"])
def admin_create_user(
    payload: UserCreateRequest,
    current_user: User = Depends(require_permissions("*")),
    db: Session = Depends(get_db),
):
    target_role_code = payload.role_code.upper()
    if target_role_code == "SUPER_ADMIN" and not _is_super_admin(current_user):
        raise HTTPException(status_code=403, detail="Only SUPER_ADMIN may create another SUPER_ADMIN account.")
    if db.query(User).filter(User.email == payload.email.lower()).first():
        raise HTTPException(status_code=409, detail="A user with this email already exists.")
    role = db.query(Role).filter(Role.code == target_role_code).first()
    if not role:
        raise HTTPException(status_code=400, detail=f"Invalid role code: {payload.role_code}")
    user = User(
        email=payload.email.lower(),
        full_name=payload.full_name,
        badge_number=payload.badge_number,
        facility=payload.facility,
        prison_id=payload.prison_id,
        password_hash=hash_password(payload.password),
        role_id=role.id,
        is_active=True,
    )
    db.add(user)
    record_audit_event(db, action="USER_CREATED", resource_type="USER", resource_id=user.id, actor=current_user, details={"email": user.email, "role": role.code})
    db.commit()
    db.refresh(user)
    return UserSummary.model_validate(user)


@api_router.patch("/admin/users/{user_id}", response_model=UserSummary, tags=["Administration"])
def admin_update_user(
    user_id: str,
    payload: UserUpdateRequest,
    current_user: User = Depends(require_permissions("*")),
    db: Session = Depends(get_db),
):
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found.")
    if _is_super_admin(user) and not _is_super_admin(current_user):
        raise HTTPException(status_code=403, detail="Only SUPER_ADMIN may modify a SUPER_ADMIN account.")
    if payload.full_name is not None:
        user.full_name = payload.full_name
    if payload.badge_number is not None:
        user.badge_number = payload.badge_number
    if payload.facility is not None:
        user.facility = payload.facility
    if payload.prison_id is not None:
        user.prison_id = payload.prison_id or None
    if payload.is_active is not None:
        if user.id == current_user.id and not payload.is_active:
            raise HTTPException(status_code=400, detail="Administrators cannot deactivate their own account.")
        if _is_super_admin(user) and not payload.is_active and _active_super_admin_count(db) <= 1:
            raise HTTPException(status_code=409, detail="Cannot deactivate the last active SUPER_ADMIN account.")
        user.is_active = payload.is_active
    if payload.role_code is not None:
        if user.id == current_user.id:
            raise HTTPException(status_code=400, detail="Administrators cannot modify their own role.")
        target_role_code = payload.role_code.upper()
        if target_role_code == "SUPER_ADMIN" and not _is_super_admin(current_user):
            raise HTTPException(status_code=403, detail="Only SUPER_ADMIN may assign the SUPER_ADMIN role.")
        if _is_super_admin(user) and target_role_code != "SUPER_ADMIN" and _active_super_admin_count(db) <= 1:
            raise HTTPException(status_code=409, detail="Cannot demote the last active SUPER_ADMIN account.")
        role = db.query(Role).filter(Role.code == target_role_code).first()
        if not role:
            raise HTTPException(status_code=400, detail="Invalid role code.")
        user.role_id = role.id
    record_audit_event(db, action="USER_UPDATED", resource_type="USER", resource_id=user.id, actor=current_user, details={"is_active": user.is_active})
    db.commit()
    db.refresh(user)
    return UserSummary.model_validate(user)


@api_router.post("/admin/users/{user_id}/reset-password", response_model=UserSummary, tags=["Administration"])
def admin_reset_user_password(
    user_id: str,
    payload: PasswordResetRequest,
    current_user: User = Depends(require_permissions("*")),
    db: Session = Depends(get_db),
):
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found.")
    if _is_super_admin(user) and not _is_super_admin(current_user):
        raise HTTPException(status_code=403, detail="Only SUPER_ADMIN may reset a SUPER_ADMIN password.")
    user.password_hash = hash_password(payload.new_password)
    record_audit_event(db, action="USER_PASSWORD_RESET", resource_type="USER", resource_id=user.id, actor=current_user)
    db.commit()
    db.refresh(user)
    return UserSummary.model_validate(user)


@api_router.get("/admin/roles", response_model=List[RoleSummary], tags=["Administration"])
def admin_list_roles(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return [RoleSummary.model_validate(r) for r in db.query(Role).order_by(Role.code.asc()).all()]


@api_router.get("/admin/categories", response_model=List[DetectionCategoryOut], tags=["Administration"])
def admin_list_categories(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return [DetectionCategoryOut.model_validate(c) for c in db.query(DetectionCategory).order_by(DetectionCategory.sort_order.asc()).all()]


@api_router.patch("/admin/categories/{category_id}", response_model=DetectionCategoryOut, tags=["Administration"])
def admin_update_category(
    category_id: str,
    payload: DetectionCategoryUpdate,
    current_user: User = Depends(require_permissions("*")),
    db: Session = Depends(get_db),
):
    cat = db.query(DetectionCategory).filter(DetectionCategory.id == category_id).first()
    if not cat:
        raise HTTPException(status_code=404, detail="Category not found.")
    if payload.default_priority is not None:
        cat.default_priority = payload.default_priority
    if payload.auto_incident_enabled is not None:
        cat.auto_incident_enabled = payload.auto_incident_enabled
    if payload.is_enabled is not None:
        cat.is_enabled = payload.is_enabled
    if payload.description is not None:
        cat.description = payload.description
    _bump_config_version(db, f"Updated category {cat.code}", current_user)
    record_audit_event(db, action="CATEGORY_UPDATED", resource_type="DETECTION_CATEGORY", resource_id=cat.id, actor=current_user, details={"code": cat.code})
    db.commit()
    db.refresh(cat)
    return DetectionCategoryOut.model_validate(cat)


@api_router.get("/admin/rules", response_model=List[DetectionRuleOut], tags=["Administration"])
def admin_list_rules(category: Optional[str] = None, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    q = db.query(DetectionRule)
    if category:
        q = q.filter(DetectionRule.category_code == category)
    return [DetectionRuleOut.model_validate(r) for r in q.order_by(DetectionRule.category_code.asc(), DetectionRule.phrase.asc()).all()]


@api_router.post("/admin/rules", response_model=DetectionRuleOut, status_code=201, tags=["Administration"])
def admin_create_rule(
    payload: DetectionRuleCreate,
    current_user: User = Depends(require_permissions("*")),
    db: Session = Depends(get_db),
):
    ver = _bump_config_version(db, f"Added rule '{payload.phrase}' to {payload.category_code}", current_user)
    rule = DetectionRule(
        category_code=payload.category_code,
        language_code=payload.language_code,
        phrase=payload.phrase.strip(),
        rule_type=payload.rule_type,
        weight=payload.weight,
        requires_context=payload.requires_context,
        is_enabled=payload.is_enabled,
        version=ver,
    )
    db.add(rule)
    record_audit_event(db, action="RULE_CREATED", resource_type="DETECTION_RULE", actor=current_user, details={"phrase": payload.phrase, "version": ver})
    db.commit()
    db.refresh(rule)
    return DetectionRuleOut.model_validate(rule)


@api_router.patch("/admin/rules/{rule_id}", response_model=DetectionRuleOut, tags=["Administration"])
def admin_update_rule(
    rule_id: str,
    payload: DetectionRuleUpdate,
    current_user: User = Depends(require_permissions("*")),
    db: Session = Depends(get_db),
):
    rule = db.query(DetectionRule).filter(DetectionRule.id == rule_id).first()
    if not rule:
        raise HTTPException(status_code=404, detail="Rule not found.")
    ver = _bump_config_version(db, f"Updated rule '{rule.phrase}'", current_user)
    if payload.phrase is not None:
        rule.phrase = payload.phrase.strip()
    if payload.language_code is not None:
        rule.language_code = payload.language_code
    if payload.rule_type is not None:
        rule.rule_type = payload.rule_type
    if payload.weight is not None:
        rule.weight = payload.weight
    if payload.requires_context is not None:
        rule.requires_context = payload.requires_context
    if payload.is_enabled is not None:
        rule.is_enabled = payload.is_enabled
    rule.version = ver
    record_audit_event(db, action="RULE_UPDATED", resource_type="DETECTION_RULE", resource_id=rule.id, actor=current_user, details={"version": ver, "is_enabled": rule.is_enabled})
    db.commit()
    db.refresh(rule)
    return DetectionRuleOut.model_validate(rule)


@api_router.delete("/admin/rules/{rule_id}", status_code=204, tags=["Administration"])
def admin_delete_rule(
    rule_id: str,
    current_user: User = Depends(require_permissions("*")),
    db: Session = Depends(get_db),
):
    rule = db.query(DetectionRule).filter(DetectionRule.id == rule_id).first()
    if not rule:
        raise HTTPException(status_code=404, detail="Rule not found.")
    ver = _bump_config_version(db, f"Deleted rule '{rule.phrase}'", current_user)
    db.delete(rule)
    record_audit_event(db, action="RULE_DELETED", resource_type="DETECTION_RULE", resource_id=rule_id, actor=current_user, details={"version": ver})
    db.commit()
    return None


@api_router.get("/admin/config-versions", tags=["Administration"])
def admin_list_config_versions(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.query(DetectionConfigVersion).order_by(DetectionConfigVersion.version_number.desc()).limit(20).all()
    return [{"version_number": r.version_number, "summary": r.summary, "created_at": r.created_at.isoformat()} for r in rows]


@api_router.get("/admin/sources", response_model=List[AudioSourceOut], tags=["Administration"])
def list_audio_sources(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return [AudioSourceOut.model_validate(s) for s in db.query(AudioSource).order_by(AudioSource.code.asc()).all()]


@api_router.post("/admin/sources", response_model=AudioSourceOut, status_code=201, tags=["Administration"])
def create_audio_source(
    payload: AudioSourceCreate,
    current_user: User = Depends(require_permissions("*")),
    db: Session = Depends(get_db),
):
    if db.query(AudioSource).filter(AudioSource.code == payload.code).first():
        raise HTTPException(status_code=409, detail="Audio source code already exists.")
    src = AudioSource(**payload.model_dump(), health_status="READY")
    db.add(src)
    record_audit_event(db, action="AUDIO_SOURCE_ADDED", resource_type="AUDIO_SOURCE", actor=current_user, details={"code": payload.code})
    db.commit()
    db.refresh(src)
    return AudioSourceOut.model_validate(src)


@api_router.delete("/admin/sources/{source_id}", status_code=204, tags=["Administration"])
def delete_audio_source(
    source_id: str,
    current_user: User = Depends(require_permissions("*")),
    db: Session = Depends(get_db),
):
    src = db.query(AudioSource).filter(AudioSource.id == source_id).first()
    if not src:
        raise HTTPException(status_code=404, detail="Audio source not found.")
    code = src.code
    db.delete(src)
    record_audit_event(db, action="AUDIO_SOURCE_DELETED", resource_type="AUDIO_SOURCE", resource_id=source_id, actor=current_user, details={"code": code})
    db.commit()
    return None


def _build_audit_query(
    db: Session,
    action: Optional[str] = None,
    actor: Optional[str] = None,
    resource_type: Optional[str] = None,
    search: Optional[str] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
):
    q = db.query(AuditLog)
    if action and action.strip():
        q = q.filter(AuditLog.action.ilike(f"%{action.strip()}%"))
    if actor and actor.strip():
        like = f"%{actor.strip()}%"
        q = q.filter(or_(AuditLog.actor_email.ilike(like), AuditLog.actor_role.ilike(like)))
    if resource_type and resource_type.strip():
        q = q.filter(AuditLog.resource_type == resource_type.strip().upper())
    if search and search.strip():
        like = f"%{search.strip()}%"
        q = q.filter(or_(AuditLog.action.ilike(like), AuditLog.actor_email.ilike(like), AuditLog.resource_type.ilike(like), AuditLog.resource_id.ilike(like)))
    if date_from:
        try:
            q = q.filter(AuditLog.created_at >= datetime.fromisoformat(date_from))
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid date_from format; expected ISO-8601.")
    if date_to:
        try:
            q = q.filter(AuditLog.created_at <= datetime.fromisoformat(date_to))
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid date_to format; expected ISO-8601.")
    return q


@api_router.get("/admin/audit-logs", response_model=List[AuditLogOut], tags=["Administration"])
def list_audit_logs(
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    action: Optional[str] = None,
    actor: Optional[str] = None,
    resource_type: Optional[str] = None,
    search: Optional[str] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    current_user: User = Depends(require_permissions("audit:view")),
    db: Session = Depends(get_db),
):
    q = _build_audit_query(db, action=action, actor=actor, resource_type=resource_type, search=search, date_from=date_from, date_to=date_to)
    return [AuditLogOut.model_validate(l) for l in q.order_by(AuditLog.created_at.desc()).offset(offset).limit(limit).all()]


@api_router.get("/admin/audit-logs/export.csv", tags=["Administration"])
def export_audit_logs_csv(
    action: Optional[str] = None,
    actor: Optional[str] = None,
    resource_type: Optional[str] = None,
    current_user: User = Depends(require_permissions("audit:view")),
    db: Session = Depends(get_db),
):
    rows = _build_audit_query(db, action=action, actor=actor, resource_type=resource_type).order_by(AuditLog.created_at.desc()).limit(1000).all()
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["id", "created_at", "action", "actor_email", "actor_role", "resource_type", "resource_id", "ip_address"])
    for r in rows:
        writer.writerow([r.id, r.created_at.isoformat() if r.created_at else "", r.action, r.actor_email, r.actor_role, r.resource_type, r.resource_id or "", r.ip_address or ""])
    record_audit_event(db, action="AUDIT_LOGS_EXPORTED", resource_type="AUDIT_LOG", actor=current_user, details={"count": len(rows)})
    db.commit()
    return Response(content=buf.getvalue(), media_type="text/csv", headers={"Content-Disposition": 'attachment; filename="prison360_audit_logs.csv"'})


SECRET_SETTING_MARKERS = ("secret", "password", "token", "api_key", "jwt", "private_key")


def _is_secret_key(key: str) -> bool:
    low = key.lower()
    return any(m in low for m in SECRET_SETTING_MARKERS)


@api_router.get("/admin/settings", response_model=List[SystemSettingOut], tags=["Administration"])
def list_settings(
    current_user: User = Depends(require_permissions("audit:view")),
    db: Session = Depends(get_db),
):
    rows = db.query(SystemSetting).order_by(SystemSetting.key.asc()).all()
    out: List[SystemSettingOut] = []
    for s in rows:
        item = SystemSettingOut.model_validate(s)
        if _is_secret_key(s.key):
            item.value = {"redacted": True}
        else:
            item.value = {k: ("***REDACTED***" if _is_secret_key(str(k)) else v) for k, v in (s.value or {}).items()}
        out.append(item)
    return out


@api_router.patch("/admin/settings/{key}", response_model=SystemSettingOut, tags=["Administration"])
def update_setting(
    key: str,
    payload: SystemSettingUpdate,
    current_user: User = Depends(require_permissions("*")),
    db: Session = Depends(get_db),
):
    if _is_secret_key(key) or any(_is_secret_key(str(k)) for k in (payload.value or {}).keys()):
        raise HTTPException(status_code=400, detail="Secret values must be managed via environment variables, not database settings.")
    setting = db.query(SystemSetting).filter(SystemSetting.key == key).first()
    if not setting:
        raise HTTPException(status_code=404, detail="Setting not found.")
    prev_val = setting.value
    setting.value = payload.value
    _bump_config_version(db, f"Updated setting {key}", current_user)
    record_audit_event(db, action="SETTING_UPDATED", resource_type="SETTING", resource_id=key, actor=current_user, details={"previous": prev_val, "new": payload.value})
    db.commit()
    db.refresh(setting)
    return SystemSettingOut.model_validate(setting)


# =====================================================================
# Phase 27: Two-Person Evidence Approval
# =====================================================================


def _serialize_approval_request(db: Session, req: EvidenceApprovalRequest, include_history: bool = False) -> EvidenceApprovalRequestOut:
    out = EvidenceApprovalRequestOut.model_validate(req)
    pkg = db.query(EvidenceExportPackage).filter(EvidenceExportPackage.approval_request_id == req.id).first()
    if pkg:
        out.export_package = EvidenceExportPackageOut.model_validate(pkg)
    if include_history:
        hist = (
            db.query(EvidenceApprovalHistory)
            .filter(EvidenceApprovalHistory.approval_request_id == req.id)
            .order_by(EvidenceApprovalHistory.created_at.asc())
            .all()
        )
        out.history = [EvidenceApprovalHistoryOut.model_validate(h) for h in hist]
    return out


@api_router.post(
    "/evidence/approval-requests",
    response_model=EvidenceApprovalRequestOut,
    status_code=status.HTTP_201_CREATED,
    tags=["Evidence Approval"],
)
def create_evidence_approval_request(
    payload: EvidenceApprovalRequestCreate,
    request: Request,
    current_user: User = Depends(require_permissions("evidence:view")),
    db: Session = Depends(get_db),
):
    from app.services.two_person_approval import create_approval_request

    _assert_not_auditor(current_user)
    item = db.query(EvidenceItem).filter(EvidenceItem.id == payload.evidence_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Evidence item not found.")
    _assert_prison_scope(current_user, item.prison_id)

    req = create_approval_request(
        db,
        evidence=item,
        requester=current_user,
        action_type=payload.action_type,
        reason=payload.reason,
        request_payload=payload.request_payload,
        assigned_approver_id=payload.assigned_approver_id,
        expiry_hours=payload.expiry_hours,
        ip_address=request.client.host if request.client else None,
    )
    return _serialize_approval_request(db, req, include_history=True)


@api_router.get("/evidence/approval-requests/{request_id}", response_model=EvidenceApprovalRequestOut, tags=["Evidence Approval"])
def get_evidence_approval_request(
    request_id: str,
    current_user: User = Depends(require_permissions("evidence:view")),
    db: Session = Depends(get_db),
):
    from app.services.two_person_approval import expire_stale_requests

    req = db.query(EvidenceApprovalRequest).filter(EvidenceApprovalRequest.id == request_id).first()
    if not req:
        raise HTTPException(status_code=404, detail="Approval request not found.")
    _assert_prison_scope(current_user, req.prison_id)
    if expire_stale_requests(db, prison_id=req.prison_id):
        db.commit()
        db.refresh(req)
    return _serialize_approval_request(db, req, include_history=True)


@api_router.post("/evidence/approval-requests/{request_id}/approve", response_model=EvidenceApprovalRequestOut, tags=["Evidence Approval"])
def approve_evidence_approval_request(
    request_id: str,
    payload: EvidenceApprovalDecisionRequest,
    request: Request,
    current_user: User = Depends(require_permissions("evidence:view")),
    db: Session = Depends(get_db),
):
    from app.services.two_person_approval import approve_request

    req = db.query(EvidenceApprovalRequest).filter(EvidenceApprovalRequest.id == request_id).first()
    if not req:
        raise HTTPException(status_code=404, detail="Approval request not found.")
    _assert_prison_scope(current_user, req.prison_id)
    updated = approve_request(
        db,
        request_id=request_id,
        approver=current_user,
        remarks=payload.remarks,
        ip_address=request.client.host if request.client else None,
    )
    return _serialize_approval_request(db, updated, include_history=True)


@api_router.post("/evidence/approval-requests/{request_id}/reject", response_model=EvidenceApprovalRequestOut, tags=["Evidence Approval"])
def reject_evidence_approval_request(
    request_id: str,
    payload: EvidenceApprovalDecisionRequest,
    request: Request,
    current_user: User = Depends(require_permissions("evidence:view")),
    db: Session = Depends(get_db),
):
    from app.services.two_person_approval import reject_request

    req = db.query(EvidenceApprovalRequest).filter(EvidenceApprovalRequest.id == request_id).first()
    if not req:
        raise HTTPException(status_code=404, detail="Approval request not found.")
    _assert_prison_scope(current_user, req.prison_id)
    updated = reject_request(
        db,
        request_id=request_id,
        approver=current_user,
        remarks=payload.remarks,
        ip_address=request.client.host if request.client else None,
    )
    return _serialize_approval_request(db, updated, include_history=True)


@api_router.post("/evidence/approval-requests/{request_id}/cancel", response_model=EvidenceApprovalRequestOut, tags=["Evidence Approval"])
def cancel_evidence_approval_request(
    request_id: str,
    payload: EvidenceApprovalDecisionRequest,
    request: Request,
    current_user: User = Depends(require_permissions("evidence:view")),
    db: Session = Depends(get_db),
):
    from app.services.two_person_approval import cancel_request

    req = db.query(EvidenceApprovalRequest).filter(EvidenceApprovalRequest.id == request_id).first()
    if not req:
        raise HTTPException(status_code=404, detail="Approval request not found.")
    _assert_prison_scope(current_user, req.prison_id)
    updated = cancel_request(
        db,
        request_id=request_id,
        actor=current_user,
        remarks=payload.remarks,
        ip_address=request.client.host if request.client else None,
    )
    return _serialize_approval_request(db, updated, include_history=True)


@api_router.get("/evidence/approval-requests/{request_id}/history", response_model=List[EvidenceApprovalHistoryOut], tags=["Evidence Approval"])
def get_evidence_approval_history(
    request_id: str,
    current_user: User = Depends(require_permissions("evidence:view")),
    db: Session = Depends(get_db),
):
    req = db.query(EvidenceApprovalRequest).filter(EvidenceApprovalRequest.id == request_id).first()
    if not req:
        raise HTTPException(status_code=404, detail="Approval request not found.")
    _assert_prison_scope(current_user, req.prison_id)
    rows = (
        db.query(EvidenceApprovalHistory)
        .filter(EvidenceApprovalHistory.approval_request_id == request_id)
        .order_by(EvidenceApprovalHistory.created_at.asc())
        .all()
    )
    return [EvidenceApprovalHistoryOut.model_validate(r) for r in rows]


@api_router.get("/evidence/approval-requests/{request_id}/export", tags=["Evidence Approval"])
def download_approved_evidence_export_package(
    request_id: str,
    request: Request,
    current_user: User = Depends(require_permissions("evidence:view")),
    db: Session = Depends(get_db),
):
    req = db.query(EvidenceApprovalRequest).filter(EvidenceApprovalRequest.id == request_id).first()
    if not req:
        raise HTTPException(status_code=404, detail="Approval request not found.")
    _assert_prison_scope(current_user, req.prison_id)
    if req.status != "EXECUTED":
        raise HTTPException(status_code=403, detail=f"Export package unavailable; approval status is {req.status}.")

    pkg = db.query(EvidenceExportPackage).filter(EvidenceExportPackage.approval_request_id == req.id).first()
    if not pkg:
        raise HTTPException(status_code=404, detail="Export package not found for this approval request.")
    if pkg.expires_at and pkg.expires_at.replace(tzinfo=timezone.utc) <= datetime.now(timezone.utc):
        raise HTTPException(status_code=410, detail="Approved export package has expired.")

    storage = get_storage_backend()
    if not storage.exists(pkg.storage_key) or not storage.verify_integrity(pkg.storage_key, pkg.package_sha256):
        raise HTTPException(status_code=409, detail="Export package integrity verification failed.")

    pkg.download_count += 1
    pkg.last_downloaded_at = datetime.now(timezone.utc)
    pkg.last_downloaded_by_id = current_user.id
    record_audit_event(
        db,
        action="EVIDENCE_EXPORT_PACKAGE_DOWNLOADED",
        resource_type="EVIDENCE_EXPORT",
        resource_id=pkg.id,
        actor=current_user,
        details={"request_code": req.request_code, "package_sha256": pkg.package_sha256, "download_count": pkg.download_count},
        ip_address=request.client.host if request.client else None,
    )
    db.commit()
    return FileResponse(path=storage.get_path(pkg.storage_key), media_type="application/zip", filename=pkg.package_filename)


@api_router.get("/admin/evidence/approval-policies", response_model=List[EvidenceApprovalPolicyOut], tags=["Evidence Approval"])
def list_evidence_approval_policies(
    current_user: User = Depends(require_permissions("evidence:view")),
    db: Session = Depends(get_db),
):
    from app.services.two_person_approval import ensure_default_approval_policies

    policies = ensure_default_approval_policies(db)
    db.commit()
    return [EvidenceApprovalPolicyOut.model_validate(p) for p in policies]


@api_router.patch("/admin/evidence/approval-policies/{action_type}", response_model=EvidenceApprovalPolicyOut, tags=["Evidence Approval"])
def update_evidence_approval_policy(
    action_type: str,
    payload: EvidenceApprovalPolicyUpdate,
    request: Request,
    current_user: User = Depends(require_permissions("*")),
    db: Session = Depends(get_db),
):
    from app.services.two_person_approval import ensure_default_approval_policies

    ensure_default_approval_policies(db)
    policy = db.query(EvidenceApprovalPolicy).filter(EvidenceApprovalPolicy.action_type == action_type).first()
    if not policy:
        raise HTTPException(status_code=404, detail="Approval policy not found.")

    updates = payload.model_dump(exclude_none=True)
    for k, v in updates.items():
        setattr(policy, k, v)
    policy.updated_by_id = current_user.id
    record_audit_event(
        db,
        action="EVIDENCE_APPROVAL_POLICY_UPDATED",
        resource_type="EVIDENCE_APPROVAL_POLICY",
        resource_id=action_type,
        actor=current_user,
        details=updates,
        ip_address=request.client.host if request.client else None,
    )
    db.commit()
    db.refresh(policy)
    return EvidenceApprovalPolicyOut.model_validate(policy)


# =====================================================================
# Phase 28: Backup and Disaster Recovery Centre
# =====================================================================


def _serialize_backup_job(db: Session, job: BackupJob) -> BackupJobOut:
    out = BackupJobOut.model_validate(job)
    art = db.query(BackupArtifact).filter(BackupArtifact.backup_job_id == job.id).first()
    if art:
        out.artifact = BackupArtifactOut.model_validate(art)
    return out


@api_router.get("/admin/backups", response_model=List[BackupJobOut], tags=["Backup & DR"])
def list_backups(
    limit: int = Query(default=50, ge=1, le=200),
    current_user: User = Depends(require_permissions("*")),
    db: Session = Depends(get_db),
):
    jobs = db.query(BackupJob).order_by(BackupJob.started_at.desc()).limit(limit).all()
    return [_serialize_backup_job(db, j) for j in jobs]


@api_router.post("/admin/backups", response_model=BackupJobOut, status_code=status.HTTP_201_CREATED, tags=["Backup & DR"])
def trigger_manual_backup(
    payload: BackupCreateRequest,
    request: Request,
    current_user: User = Depends(require_permissions("*")),
    db: Session = Depends(get_db),
):
    from app.services.backup_dr import create_backup, verify_backup_artifact

    job, artifact = create_backup(
        db,
        actor=current_user,
        backup_type=payload.backup_type,
        trigger_mode="MANUAL",
        retention_days=payload.retention_days,
        ip_address=request.client.host if request.client else None,
    )
    if payload.verify_after_create:
        verify_backup_artifact(
            db,
            artifact_id=artifact.id,
            actor=current_user,
            ip_address=request.client.host if request.client else None,
        )
        db.refresh(job)
    return _serialize_backup_job(db, job)


@api_router.get("/admin/backups/schedules", response_model=List[BackupScheduleOut], tags=["Backup & DR"])
def list_backup_schedules(
    current_user: User = Depends(require_permissions("*")),
    db: Session = Depends(get_db),
):
    from app.services.backup_dr import ensure_default_backup_schedules

    rows = ensure_default_backup_schedules(db)
    db.commit()
    return [BackupScheduleOut.model_validate(r) for r in rows]


@api_router.patch("/admin/backups/schedules", response_model=BackupScheduleOut, tags=["Backup & DR"])
def update_backup_schedule(
    payload: BackupScheduleUpdateRequest,
    request: Request,
    current_user: User = Depends(require_permissions("*")),
    db: Session = Depends(get_db),
):
    from app.services.backup_dr import ensure_default_backup_schedules

    ensure_default_backup_schedules(db)
    sched = db.query(BackupSchedule).filter(BackupSchedule.id == payload.id).first()
    if not sched:
        raise HTTPException(status_code=404, detail="Backup schedule not found.")
    updates = payload.model_dump(exclude_none=True, exclude={"id"})
    for k, v in updates.items():
        setattr(sched, k, v)
    sched.updated_by_id = current_user.id
    record_audit_event(
        db,
        action="BACKUP_SCHEDULE_UPDATED",
        resource_type="BACKUP_SCHEDULE",
        resource_id=sched.id,
        actor=current_user,
        details=updates,
        ip_address=request.client.host if request.client else None,
    )
    db.commit()
    db.refresh(sched)
    return BackupScheduleOut.model_validate(sched)


@api_router.get("/admin/backups/{backup_id}", response_model=BackupJobOut, tags=["Backup & DR"])
def get_backup_detail(
    backup_id: str,
    current_user: User = Depends(require_permissions("*")),
    db: Session = Depends(get_db),
):
    job = db.query(BackupJob).filter(BackupJob.id == backup_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="Backup job not found.")
    return _serialize_backup_job(db, job)


@api_router.post("/admin/backups/{backup_id}/verify", response_model=BackupVerificationOut, tags=["Backup & DR"])
def verify_backup_endpoint(
    backup_id: str,
    request: Request,
    current_user: User = Depends(require_permissions("*")),
    db: Session = Depends(get_db),
):
    from app.services.backup_dr import verify_backup_artifact

    art = db.query(BackupArtifact).filter(BackupArtifact.backup_job_id == backup_id).first()
    if not art:
        art = db.query(BackupArtifact).filter(BackupArtifact.id == backup_id).first()
    if not art:
        raise HTTPException(status_code=404, detail="Backup artifact not found.")
    ver = verify_backup_artifact(
        db,
        artifact_id=art.id,
        actor=current_user,
        ip_address=request.client.host if request.client else None,
    )
    return BackupVerificationOut.model_validate(ver)


@api_router.get("/admin/backups/{backup_id}/manifest", tags=["Backup & DR"])
def get_backup_manifest(
    backup_id: str,
    current_user: User = Depends(require_permissions("*")),
    db: Session = Depends(get_db),
):
    art = db.query(BackupArtifact).filter(BackupArtifact.backup_job_id == backup_id).first()
    if not art:
        art = db.query(BackupArtifact).filter(BackupArtifact.id == backup_id).first()
    if not art:
        raise HTTPException(status_code=404, detail="Backup artifact not found.")
    return art.manifest_json or {}


@api_router.post("/admin/restores", response_model=RestoreJobOut, status_code=status.HTTP_201_CREATED, tags=["Backup & DR"])
def request_restore(
    payload: RestoreCreateRequest,
    request: Request,
    current_user: User = Depends(require_permissions("*")),
    db: Session = Depends(get_db),
):
    from app.services.backup_dr import create_restore_request

    rj = create_restore_request(
        db,
        artifact_id=payload.backup_artifact_id,
        restore_target=payload.restore_target,
        recovery_reason=payload.recovery_reason,
        expected_scope=payload.expected_scope,
        actor=current_user,
        target_path_label=payload.target_path_label,
        ip_address=request.client.host if request.client else None,
    )
    return RestoreJobOut.model_validate(rj)


@api_router.get("/admin/restores", response_model=List[RestoreJobOut], tags=["Backup & DR"])
def list_restores(
    limit: int = Query(default=50, ge=1, le=200),
    current_user: User = Depends(require_permissions("*")),
    db: Session = Depends(get_db),
):
    rows = db.query(RestoreJob).order_by(RestoreJob.created_at.desc()).limit(limit).all()
    return [RestoreJobOut.model_validate(r) for r in rows]


@api_router.get("/admin/restores/{restore_id}", response_model=RestoreJobOut, tags=["Backup & DR"])
def get_restore_detail(
    restore_id: str,
    current_user: User = Depends(require_permissions("*")),
    db: Session = Depends(get_db),
):
    rj = db.query(RestoreJob).filter(RestoreJob.id == restore_id).first()
    if not rj:
        raise HTTPException(status_code=404, detail="Restore job not found.")
    return RestoreJobOut.model_validate(rj)


@api_router.post("/admin/restores/{restore_id}/approve", response_model=RestoreJobOut, tags=["Backup & DR"])
def approve_restore_endpoint(
    restore_id: str,
    payload: RestoreApproveRequest,
    request: Request,
    current_user: User = Depends(require_permissions("*")),
    db: Session = Depends(get_db),
):
    from app.services.backup_dr import approve_and_execute_restore

    rj = approve_and_execute_restore(
        db,
        restore_id=restore_id,
        approver=current_user,
        remarks=payload.remarks,
        ip_address=request.client.host if request.client else None,
    )
    return RestoreJobOut.model_validate(rj)


@api_router.get("/admin/recovery/status", tags=["Backup & DR"])
def get_recovery_status(
    current_user: User = Depends(require_permissions("*")),
    db: Session = Depends(get_db),
):
    from app.services.backup_dr import ensure_default_backup_schedules

    settings = get_settings()
    schedules = ensure_default_backup_schedules(db)
    db.commit()
    artifacts = db.query(BackupArtifact).order_by(BackupArtifact.created_at.desc()).all()
    jobs = db.query(BackupJob).order_by(BackupJob.started_at.desc()).all()
    restores = db.query(RestoreJob).order_by(RestoreJob.created_at.desc()).all()

    verified_count = sum(1 for a in artifacts if a.verification_status == "VERIFIED")
    failed_count = sum(1 for j in jobs if j.status in {"FAILED", "CORRUPTED"})
    pending_ver = sum(1 for a in artifacts if a.verification_status == "PENDING")
    total_bytes = sum(a.file_size_bytes for a in artifacts)
    last_ok = next((j for j in jobs if j.status in {"COMPLETED", "VERIFIED"}), None)
    last_restore = next((r for r in restores if r.status == "COMPLETED"), None)
    next_sched = min((s.next_run_at for s in schedules if s.is_enabled and s.next_run_at), default=None)

    return {
        "overall_health": "HEALTHY" if failed_count == 0 else "ATTENTION_REQUIRED",
        "last_successful_backup_at": last_ok.completed_at.isoformat() if last_ok and last_ok.completed_at else None,
        "next_scheduled_backup_at": next_sched.isoformat() if next_sched else None,
        "total_backups": len(jobs),
        "total_verified_backups": verified_count,
        "failed_backups": failed_count,
        "pending_verification": pending_ver,
        "storage_usage_bytes": total_bytes,
        "configured_rpo_minutes": settings.backup_rpo_minutes,
        "configured_rto_minutes": settings.backup_rto_minutes,
        "measured_last_rto_seconds": last_restore.duration_seconds if last_restore else None,
        "encryption_key_configured": bool(settings.backup_encryption_key),
    }


@api_router.get("/admin/recovery/events", response_model=List[RecoveryEventOut], tags=["Backup & DR"])
def list_recovery_events(
    limit: int = Query(default=100, ge=1, le=300),
    current_user: User = Depends(require_permissions("*")),
    db: Session = Depends(get_db),
):
    rows = db.query(RecoveryEvent).order_by(RecoveryEvent.created_at.desc()).limit(limit).all()
    return [RecoveryEventOut.model_validate(r) for r in rows]


# =====================================================================
# Phase 29: Advanced NLP, Normal Language & Sentiment Intelligence
# =====================================================================


@api_router.post("/nlp/analyze", response_model=NlpAnalysisOut, tags=["NLP Intelligence"])
def analyze_nlp_text(
    payload: NlpAnalyzeRequest,
    current_user: User = Depends(require_permissions("recordings:view")),
    db: Session = Depends(get_db),
):
    from app.services.nlp import analyze_text

    prison_id = current_user.prison_id
    recording_id = payload.recording_id
    if payload.segment_id:
        seg = db.query(TranscriptSegment).filter(TranscriptSegment.id == payload.segment_id).first()
        if not seg:
            raise HTTPException(status_code=404, detail="Transcript segment not found.")
        rec = db.query(Recording).filter(Recording.id == seg.recording_id).first()
        if rec:
            _assert_prison_scope(current_user, rec.prison_id)
            prison_id = rec.prison_id
            recording_id = rec.id
    elif recording_id:
        rec = db.query(Recording).filter(Recording.id == recording_id).first()
        if not rec:
            raise HTTPException(status_code=404, detail="Recording not found.")
        _assert_prison_scope(current_user, rec.prison_id)
        prison_id = rec.prison_id

    res = analyze_text(payload.text, segment_id=payload.segment_id, language_hint=payload.language_hint)
    out_dict = res.to_dict()

    if payload.persist:
        row = TranscriptNlpAnalysis(
            segment_id=payload.segment_id,
            recording_id=recording_id,
            prison_id=prison_id,
            original_text=res.original_text,
            language=res.language,
            language_type=res.language_type,
            sentiment=res.sentiment,
            sentiment_confidence=res.sentiment_confidence,
            emotions=res.emotions,
            intent=res.intent,
            negation_detected=res.negation_detected,
            reported_speech=res.reported_speech,
            hypothetical_expression=res.hypothetical_expression,
            normal_language=res.normal_language,
            context_category=res.context_category,
            explanation=res.explanation,
            uncertainty_reason=res.uncertainty_reason,
            model_name=res.model_name,
            model_version=res.model_version,
            processing_ms=res.processing_ms,
        )
        db.add(row)
        db.commit()
        db.refresh(row)
        out_dict["id"] = row.id
        out_dict["recording_id"] = recording_id

    return NlpAnalysisOut(**out_dict)


@api_router.get("/nlp/segments/{segment_id}", response_model=NlpAnalysisOut, tags=["NLP Intelligence"])
def get_segment_nlp_analysis(
    segment_id: str,
    current_user: User = Depends(require_permissions("recordings:view")),
    db: Session = Depends(get_db),
):
    from app.services.nlp import analyze_text

    seg = db.query(TranscriptSegment).filter(TranscriptSegment.id == segment_id).first()
    if not seg:
        raise HTTPException(status_code=404, detail="Transcript segment not found.")
    rec = db.query(Recording).filter(Recording.id == seg.recording_id).first()
    if rec:
        _assert_prison_scope(current_user, rec.prison_id)

    existing = (
        db.query(TranscriptNlpAnalysis)
        .filter(TranscriptNlpAnalysis.segment_id == segment_id)
        .order_by(TranscriptNlpAnalysis.created_at.desc())
        .first()
    )
    if existing:
        return NlpAnalysisOut(
            id=existing.id,
            segment_id=existing.segment_id,
            recording_id=existing.recording_id,
            original_text=existing.original_text,
            language=existing.language,
            language_type=existing.language_type,
            sentiment=existing.sentiment,
            sentiment_confidence=existing.sentiment_confidence,
            emotions=existing.emotions or [],
            intent=existing.intent,
            negation_detected=existing.negation_detected,
            reported_speech=existing.reported_speech,
            hypothetical_expression=existing.hypothetical_expression,
            normal_language=existing.normal_language,
            context_category=existing.context_category,
            explanation=existing.explanation,
            model_name=existing.model_name,
            model_version=existing.model_version,
            analysis_timestamp=existing.created_at.isoformat(),
            uncertainty_reason=existing.uncertainty_reason,
            processing_ms=existing.processing_ms,
        )

    res = analyze_text(seg.text, segment_id=seg.id)
    row = TranscriptNlpAnalysis(
        segment_id=seg.id,
        recording_id=seg.recording_id,
        prison_id=rec.prison_id if rec else None,
        original_text=res.original_text,
        language=res.language,
        language_type=res.language_type,
        sentiment=res.sentiment,
        sentiment_confidence=res.sentiment_confidence,
        emotions=res.emotions,
        intent=res.intent,
        negation_detected=res.negation_detected,
        reported_speech=res.reported_speech,
        hypothetical_expression=res.hypothetical_expression,
        normal_language=res.normal_language,
        context_category=res.context_category,
        explanation=res.explanation,
        uncertainty_reason=res.uncertainty_reason,
        model_name=res.model_name,
        model_version=res.model_version,
        processing_ms=res.processing_ms,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    d = res.to_dict()
    d["id"] = row.id
    d["recording_id"] = seg.recording_id
    return NlpAnalysisOut(**d)


@api_router.get("/nlp/recordings/{recording_id}", response_model=List[NlpAnalysisOut], tags=["NLP Intelligence"])
def get_recording_nlp_analyses(
    recording_id: str,
    current_user: User = Depends(require_permissions("recordings:view")),
    db: Session = Depends(get_db),
):
    from app.services.nlp import analyze_text

    rec = db.query(Recording).filter(Recording.id == recording_id).first()
    if not rec:
        raise HTTPException(status_code=404, detail="Recording not found.")
    _assert_prison_scope(current_user, rec.prison_id)

    segs = (
        db.query(TranscriptSegment)
        .filter(TranscriptSegment.recording_id == recording_id)
        .order_by(TranscriptSegment.start_time_sec.asc())
        .all()
    )
    out: List[NlpAnalysisOut] = []
    for seg in segs:
        res = analyze_text(seg.text, segment_id=seg.id)
        d = res.to_dict()
        d["recording_id"] = recording_id
        out.append(NlpAnalysisOut(**d))
    return out


@api_router.post("/nlp/segments/{segment_id}/reanalyze", response_model=NlpAnalysisOut, tags=["NLP Intelligence"])
def reanalyze_segment_nlp(
    segment_id: str,
    request: Request,
    current_user: User = Depends(require_permissions("recordings:view")),
    db: Session = Depends(get_db),
):
    from app.services.nlp import analyze_text

    _assert_not_auditor(current_user)
    seg = db.query(TranscriptSegment).filter(TranscriptSegment.id == segment_id).first()
    if not seg:
        raise HTTPException(status_code=404, detail="Transcript segment not found.")
    rec = db.query(Recording).filter(Recording.id == seg.recording_id).first()
    if rec:
        _assert_prison_scope(current_user, rec.prison_id)

    res = analyze_text(seg.text, segment_id=seg.id)
    row = TranscriptNlpAnalysis(
        segment_id=seg.id,
        recording_id=seg.recording_id,
        prison_id=rec.prison_id if rec else None,
        original_text=res.original_text,
        language=res.language,
        language_type=res.language_type,
        sentiment=res.sentiment,
        sentiment_confidence=res.sentiment_confidence,
        emotions=res.emotions,
        intent=res.intent,
        negation_detected=res.negation_detected,
        reported_speech=res.reported_speech,
        hypothetical_expression=res.hypothetical_expression,
        normal_language=res.normal_language,
        context_category=res.context_category,
        explanation=res.explanation,
        uncertainty_reason=res.uncertainty_reason,
        model_name=res.model_name,
        model_version=res.model_version,
        processing_ms=res.processing_ms,
        review_status="REANALYZED",
    )
    db.add(row)
    record_audit_event(
        db,
        action="NLP_SEGMENT_REANALYZED",
        resource_type="TRANSCRIPT_SEGMENT",
        resource_id=seg.id,
        actor=current_user,
        details={"sentiment": res.sentiment, "intent": res.intent, "model_version": res.model_version},
        ip_address=request.client.host if request.client else None,
    )
    db.commit()
    db.refresh(row)
    d = res.to_dict()
    d["id"] = row.id
    d["recording_id"] = seg.recording_id
    return NlpAnalysisOut(**d)


@api_router.get("/nlp/models/status", tags=["NLP Intelligence"])
def nlp_models_status(current_user: User = Depends(require_permissions("recordings:view"))):
    from app.services.nlp import get_nlp_model_status

    return get_nlp_model_status()


@api_router.get("/nlp/analytics", tags=["NLP Intelligence"])
def nlp_analytics(
    current_user: User = Depends(require_permissions("recordings:view")),
    db: Session = Depends(get_db),
):
    perms = get_user_permissions(current_user)
    q = db.query(TranscriptNlpAnalysis)
    if "*" not in perms and current_user.prison_id:
        q = q.filter(or_(TranscriptNlpAnalysis.prison_id == current_user.prison_id, TranscriptNlpAnalysis.prison_id.is_(None)))
    rows = q.all()

    sentiment_dist: Dict[str, int] = {}
    emotion_dist: Dict[str, int] = {}
    intent_dist: Dict[str, int] = {}
    language_dist: Dict[str, int] = {}
    code_mixed_count = 0
    uncertain_count = 0
    total_ms = 0.0

    for r in rows:
        sentiment_dist[r.sentiment] = sentiment_dist.get(r.sentiment, 0) + 1
        intent_dist[r.intent] = intent_dist.get(r.intent, 0) + 1
        language_dist[r.language] = language_dist.get(r.language, 0) + 1
        if r.language_type == "CODE_MIXED":
            code_mixed_count += 1
        if r.sentiment == "UNCERTAIN":
            uncertain_count += 1
        for em in r.emotions or []:
            lbl = str(em.get("label", "NEUTRAL"))
            emotion_dist[lbl] = emotion_dist.get(lbl, 0) + 1
        total_ms += float(r.processing_ms or 0.0)

    return {
        "total_analyzed_segments": len(rows),
        "sentiment_distribution": sentiment_dist,
        "emotion_distribution": emotion_dist,
        "intent_distribution": intent_dist,
        "language_distribution": language_dist,
        "code_mixed_segment_count": code_mixed_count,
        "uncertain_classification_count": uncertain_count,
        "avg_processing_ms": round(total_ms / len(rows), 2) if rows else 0.0,
    }


# =====================================================================
# Phases 36-50: Enterprise Intelligence, Governance & Operations
# =====================================================================


@api_router.post("/recordings/{recording_id}/audio-quality", tags=["Enterprise Audio Quality"])
def analyze_audio_quality_endpoint(
    recording_id: str,
    current_user: User = Depends(require_permissions("recordings:view")),
    db: Session = Depends(get_db),
):
    from app.services.enterprise.audio_quality import analyze_recording_audio_quality

    rec = db.query(Recording).filter(Recording.id == recording_id).first()
    if not rec:
        raise HTTPException(status_code=404, detail="Recording not found.")
    _assert_prison_scope(current_user, rec.prison_id)
    report = analyze_recording_audio_quality(db, rec)
    db.commit()
    db.refresh(report)
    return {
        "id": report.id,
        "recording_id": report.recording_id,
        "quality_classification": report.quality_classification,
        "duration_seconds": report.duration_seconds,
        "sample_rate_hz": report.sample_rate_hz,
        "channels": report.channels,
        "rms_level": report.rms_level,
        "peak_level": report.peak_level,
        "clipping_ratio": report.clipping_ratio,
        "silence_ratio": report.silence_ratio,
        "issues": report.issues,
        "suggested_action": report.suggested_action,
        "measurement_limitations": report.measurement_limitations,
    }


@api_router.get("/recordings/{recording_id}/duplicates", tags=["Enterprise Audio Quality"])
def check_recording_duplicates(
    recording_id: str,
    current_user: User = Depends(require_permissions("recordings:view")),
    db: Session = Depends(get_db),
):
    rec = db.query(Recording).filter(Recording.id == recording_id).first()
    if not rec:
        raise HTTPException(status_code=404, detail="Recording not found.")
    _assert_prison_scope(current_user, rec.prison_id)
    if not rec.integrity_hash_sha256:
        return {"recording_id": rec.id, "status": "REVIEW_REQUIRED", "matches": []}

    q = db.query(Recording).filter(Recording.integrity_hash_sha256 == rec.integrity_hash_sha256, Recording.id != rec.id)
    perms = get_user_permissions(current_user)
    if "*" not in perms and current_user.prison_id:
        q = q.filter(Recording.prison_id == current_user.prison_id)
    matches = [{"id": m.id, "reference_code": m.reference_code, "created_at": m.created_at.isoformat()} for m in q.all()]
    return {
        "recording_id": rec.id,
        "sha256_checksum": rec.integrity_hash_sha256,
        "status": "EXACT_MATCH" if matches else "UNIQUE",
        "matches": matches,
    }


@api_router.post("/recordings/{recording_id}/knowledge-graph", tags=["Enterprise Knowledge Graph"])
def generate_knowledge_graph_endpoint(
    recording_id: str,
    current_user: User = Depends(require_permissions("recordings:view")),
    db: Session = Depends(get_db),
):
    from app.services.enterprise.knowledge_graph import build_recording_knowledge_graph

    rec = db.query(Recording).filter(Recording.id == recording_id).first()
    if not rec:
        raise HTTPException(status_code=404, detail="Recording not found.")
    _assert_prison_scope(current_user, rec.prison_id)
    data = build_recording_knowledge_graph(db, rec)
    return {
        "recording_id": rec.id,
        "nodes": [{"id": n.id, "node_type": n.node_type, "label": n.label, "language": n.language, "timestamp_sec": n.timestamp_sec, "confidence": n.confidence, "uncertainty_note": n.uncertainty_note} for n in data["nodes"]],
        "edges": [{"id": e.id, "source_node_id": e.source_node_id, "target_node_id": e.target_node_id, "relation_type": e.relation_type, "provenance": e.provenance, "confidence": e.confidence} for e in data["edges"]],
    }


@api_router.get("/recordings/{recording_id}/timeline", tags=["Enterprise Timeline"])
def get_recording_timeline_endpoint(
    recording_id: str,
    current_user: User = Depends(require_permissions("recordings:view")),
    db: Session = Depends(get_db),
):
    from app.services.enterprise.timeline_and_summary import build_recording_timeline

    rec = db.query(Recording).filter(Recording.id == recording_id).first()
    if not rec:
        raise HTTPException(status_code=404, detail="Recording not found.")
    _assert_prison_scope(current_user, rec.prison_id)
    return {"recording_id": rec.id, "events": build_recording_timeline(db, rec)}


@api_router.post("/recordings/{recording_id}/summary", tags=["Enterprise Case Summaries"])
def create_recording_summary_endpoint(
    recording_id: str,
    payload: Dict[str, Any] = {},
    current_user: User = Depends(require_permissions("recordings:view")),
    db: Session = Depends(get_db),
):
    from app.services.enterprise.timeline_and_summary import generate_grounded_case_summary

    _assert_not_auditor(current_user)
    rec = db.query(Recording).filter(Recording.id == recording_id).first()
    if not rec:
        raise HTTPException(status_code=404, detail="Recording not found.")
    _assert_prison_scope(current_user, rec.prison_id)
    s = generate_grounded_case_summary(db, rec=rec, actor=current_user, language=str(payload.get("language", "en")))
    return {
        "id": s.id,
        "recording_id": s.recording_id,
        "version": s.version,
        "language": s.language,
        "summary_text": s.summary_text,
        "source_citations": s.source_citations,
        "uncertainties": s.uncertainties,
        "status": s.status,
    }


@api_router.post("/search/assistant", tags=["Enterprise NL Search"])
def natural_language_search_endpoint(
    payload: Dict[str, Any],
    request: Request,
    current_user: User = Depends(require_permissions("recordings:view")),
    db: Session = Depends(get_db),
):
    from app.services.enterprise.nl_search import execute_natural_language_search

    return execute_natural_language_search(
        db,
        query_text=str(payload.get("query", "")),
        current_user=current_user,
        limit=min(50, max(1, int(payload.get("limit", 20)))),
        ip_address=request.client.host if request.client else None,
    )


@api_router.get("/tasks", tags=["Enterprise Tasks"])
def list_officer_tasks_endpoint(
    current_user: User = Depends(require_permissions("recordings:view")),
    db: Session = Depends(get_db),
):
    perms = get_user_permissions(current_user)
    q = db.query(OfficerTask)
    if "*" not in perms and current_user.prison_id:
        q = q.filter(or_(OfficerTask.prison_id == current_user.prison_id, OfficerTask.prison_id.is_(None)))
    rows = q.order_by(OfficerTask.created_at.desc()).limit(100).all()
    return [
        {
            "id": t.id,
            "task_code": t.task_code,
            "category": t.category,
            "title": t.title,
            "priority": t.priority,
            "status": t.status,
            "assigned_to_name": t.assigned_to_name,
            "created_by_name": t.created_by_name,
            "created_at": t.created_at.isoformat(),
        }
        for t in rows
    ]


@api_router.post("/tasks", status_code=status.HTTP_201_CREATED, tags=["Enterprise Tasks"])
def create_officer_task_endpoint(
    payload: Dict[str, Any],
    current_user: User = Depends(require_permissions("recordings:view")),
    db: Session = Depends(get_db),
):
    from app.services.enterprise.governance_ops import create_officer_task

    _assert_not_auditor(current_user)
    t = create_officer_task(
        db,
        actor=current_user,
        category=str(payload.get("category", "TRANSCRIPT_VERIFICATION")),
        title=str(payload.get("title", "Review Task")),
        description=str(payload.get("description", "")),
        priority=str(payload.get("priority", "MEDIUM")),
        assigned_to_id=payload.get("assigned_to_id"),
        resource_type=str(payload.get("resource_type", "RECORDING")),
        resource_id=payload.get("resource_id"),
    )
    return {"id": t.id, "task_code": t.task_code, "status": t.status, "title": t.title}


@api_router.post("/offline/sync", tags=["Enterprise Offline Mode"])
def submit_offline_sync_endpoint(
    payload: Dict[str, Any],
    current_user: User = Depends(require_permissions("recordings:view")),
    db: Session = Depends(get_db),
):
    from app.services.enterprise.governance_ops import submit_offline_sync_job

    _assert_not_auditor(current_user)
    res = submit_offline_sync_job(
        db,
        actor=current_user,
        idempotency_key=str(payload.get("idempotency_key") or uuid.uuid4()),
        operation_type=str(payload.get("operation_type", "TRANSCRIPT_CORRECTION")),
        payload=dict(payload.get("payload") or {}),
        client_timestamp=datetime.now(timezone.utc),
    )
    job = res["job"]
    return {
        "id": job.id,
        "idempotency_key": job.idempotency_key,
        "status": job.status,
        "deduplicated": res["deduplicated"],
        "payload_sha256": job.payload_sha256,
    }


@api_router.post("/admin/models/evaluate", tags=["Enterprise Model Performance"])
def evaluate_models_endpoint(
    current_user: User = Depends(require_permissions("*")),
    db: Session = Depends(get_db),
):
    from app.services.enterprise.governance_ops import run_and_record_nlp_evaluation

    run = run_and_record_nlp_evaluation(db, current_user)
    return {
        "id": run.id,
        "model_domain": run.model_domain,
        "model_name": run.model_name,
        "model_version": run.model_version,
        "dataset_version": run.dataset_version,
        "accuracy": run.accuracy,
        "macro_f1": run.macro_f1,
        "per_language_metrics": run.per_language_metrics,
        "confusion_matrix": run.confusion_matrix,
    }


@api_router.get("/admin/models/performance", tags=["Enterprise Model Performance"])
def list_model_evaluations_endpoint(
    current_user: User = Depends(require_permissions("*")),
    db: Session = Depends(get_db),
):
    rows = db.query(ModelEvaluationRun).order_by(ModelEvaluationRun.created_at.desc()).limit(25).all()
    return [
        {
            "id": r.id,
            "model_domain": r.model_domain,
            "model_name": r.model_name,
            "model_version": r.model_version,
            "accuracy": r.accuracy,
            "macro_f1": r.macro_f1,
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]


@api_router.post("/admin/permissions/simulate", tags=["Enterprise Permission Simulator"])
def simulate_permissions_endpoint(
    payload: Dict[str, Any],
    current_user: User = Depends(require_permissions("*")),
    db: Session = Depends(get_db),
):
    from app.services.enterprise.governance_ops import simulate_permissions

    return simulate_permissions(
        db,
        role_code=str(payload.get("role_code", "OFFICER")),
        target_prison_id=payload.get("target_prison_id"),
        actor_prison_id=payload.get("actor_prison_id"),
    )


@api_router.post("/admin/data-quality/scan", tags=["Enterprise Data Quality"])
def scan_data_quality_endpoint(
    current_user: User = Depends(require_permissions("*")),
    db: Session = Depends(get_db),
):
    from app.services.enterprise.governance_ops import run_data_quality_scan

    issues = run_data_quality_scan(db)
    return [{"id": i.id, "issue_type": i.issue_type, "severity": i.severity, "resource_type": i.resource_type, "description": i.description, "status": i.status} for i in issues]


@api_router.get("/admin/security-incidents", tags=["Enterprise Security Incidents"])
def list_security_incidents_endpoint(
    current_user: User = Depends(require_permissions("*")),
    db: Session = Depends(get_db),
):
    from app.services.enterprise.governance_ops import scan_and_create_security_incidents

    scan_and_create_security_incidents(db)
    rows = db.query(SecurityIncident).order_by(SecurityIncident.created_at.desc()).limit(50).all()
    return [{"id": r.id, "incident_code": r.incident_code, "category": r.category, "severity": r.severity, "title": r.title, "status": r.status} for r in rows]


@api_router.get("/training/scenarios", tags=["Enterprise Training Centre"])
def list_training_scenarios_endpoint(
    current_user: User = Depends(require_permissions("recordings:view")),
    db: Session = Depends(get_db),
):
    from app.services.enterprise.governance_ops import ensure_default_training_scenarios

    rows = ensure_default_training_scenarios(db)
    return [
        {
            "id": s.id,
            "scenario_code": s.scenario_code,
            "title": s.title,
            "category": s.category,
            "language": s.language,
            "synthetic_transcript": s.synthetic_transcript,
            "expected_guidance": s.expected_guidance,
            "data_classification": s.data_classification,
        }
        for s in rows
    ]


@api_router.post("/training/sessions", status_code=status.HTTP_201_CREATED, tags=["Enterprise Training Centre"])
def submit_training_session_endpoint(
    payload: Dict[str, Any],
    current_user: User = Depends(require_permissions("recordings:view")),
    db: Session = Depends(get_db),
):
    scenario = db.query(TrainingScenario).filter(TrainingScenario.id == payload.get("scenario_id")).first()
    if not scenario:
        raise HTTPException(status_code=404, detail="Training scenario not found.")
    sess = TrainingSession(
        scenario_id=scenario.id,
        user_id=current_user.id,
        user_name=current_user.full_name,
        submitted_response=str(payload.get("submitted_response", "")),
        score=100.0 if len(str(payload.get("submitted_response", "")).strip()) >= 5 else 50.0,
        status="COMPLETED",
        data_classification="TRAINING_DATA",
    )
    db.add(sess)
    db.commit()
    db.refresh(sess)
    return {"id": sess.id, "scenario_id": sess.scenario_id, "score": sess.score, "data_classification": sess.data_classification}


@api_router.get("/admin/ai-providers", tags=["Administration"])
def get_ai_providers_endpoint(
    current_user: User = Depends(require_permissions("*")),
    db: Session = Depends(get_db),
):
    from app.services.ai_provider_vault import list_provider_configs

    return list_provider_configs(db)


@api_router.post("/admin/ai-providers", tags=["Administration"])
def update_ai_provider_endpoint(
    payload: Dict[str, Any],
    request: Request,
    current_user: User = Depends(require_permissions("*")),
    db: Session = Depends(get_db),
):
    from app.services.ai_provider_vault import upsert_provider_config

    return upsert_provider_config(
        db,
        actor=current_user,
        provider=str(payload.get("provider", "")),
        api_key=payload.get("api_key"),
        model=payload.get("model"),
        enabled=payload.get("enabled"),
        use_for_translation=payload.get("use_for_translation"),
        use_for_detection=payload.get("use_for_detection"),
        endpoint_url=payload.get("endpoint_url"),
        clear_key=bool(payload.get("clear_key", False)),
        ip_address=request.client.host if request.client else None,
    )


# =====================================================================
# Increment 8: External & Unknown Participant Management (No Voice ID)
# =====================================================================


def _serialize_external_participant(p: ExternalParticipant) -> Dict[str, Any]:
    return {
        "id": p.id,
        "participant_code": p.participant_code,
        "prison_id": p.prison_id,
        "recording_id": p.recording_id,
        "speaker_label": p.speaker_label,
        "participant_type": p.participant_type,
        "display_name": p.display_name,
        "relationship_or_role": p.relationship_or_role,
        "verification_status": p.verification_status,
        "verification_notes": p.verification_notes,
        "verified_by_id": p.verified_by_id,
        "verified_by_name": p.verified_by_name,
        "verified_at": p.verified_at.isoformat() if p.verified_at else None,
        "voice_identification_used": False,
        "created_at": p.created_at.isoformat(),
    }


@api_router.get("/participants/external", tags=["Participants"])
def list_external_participants(
    recording_id: Optional[str] = Query(default=None),
    verification_status: Optional[str] = Query(default=None),
    current_user: User = Depends(require_permissions("recordings:view")),
    db: Session = Depends(get_db),
):
    perms = get_user_permissions(current_user)
    q = db.query(ExternalParticipant)
    if "*" not in perms and current_user.prison_id:
        q = q.filter(or_(ExternalParticipant.prison_id == current_user.prison_id, ExternalParticipant.prison_id.is_(None)))
    if recording_id:
        q = q.filter(ExternalParticipant.recording_id == recording_id)
    if verification_status:
        q = q.filter(ExternalParticipant.verification_status == verification_status)
    return [_serialize_external_participant(p) for p in q.order_by(ExternalParticipant.created_at.desc()).limit(100).all()]


@api_router.post("/participants/external", status_code=status.HTTP_201_CREATED, tags=["Participants"])
def create_external_participant(
    payload: Dict[str, Any],
    request: Request,
    current_user: User = Depends(require_permissions("recordings:view")),
    db: Session = Depends(get_db),
):
    _assert_not_auditor(current_user)
    rec_id = payload.get("recording_id")
    prison_id = current_user.prison_id
    if rec_id:
        rec = db.query(Recording).filter(Recording.id == rec_id).first()
        if not rec:
            raise HTTPException(status_code=404, detail="Linked recording not found.")
        _assert_prison_scope(current_user, rec.prison_id)
        prison_id = rec.prison_id

    ptype = str(payload.get("participant_type", "UNKNOWN_PARTICIPANT")).upper()
    if ptype not in {"UNKNOWN_PARTICIPANT", "EXTERNAL_PARTICIPANT"}:
        raise HTTPException(status_code=400, detail="participant_type must be UNKNOWN_PARTICIPANT or EXTERNAL_PARTICIPANT.")

    code = f"EXT-{datetime.now(timezone.utc).strftime('%Y%m%d')}-{uuid.uuid4().hex[:5].upper()}"
    row = ExternalParticipant(
        participant_code=code,
        prison_id=prison_id,
        recording_id=rec_id,
        speaker_label=str(payload.get("speaker_label") or ("External Participant" if ptype == "EXTERNAL_PARTICIPANT" else "Unknown Participant"))[:80],
        participant_type=ptype,
        display_name=str(payload.get("display_name") or "Unverified Participant")[:160],
        relationship_or_role=str(payload.get("relationship_or_role") or "")[:120],
        verification_status="UNVERIFIED",
        voice_identification_used=False,
        created_by_id=current_user.id,
    )
    db.add(row)
    record_audit_event(
        db,
        action="EXTERNAL_PARTICIPANT_CREATED",
        resource_type="EXTERNAL_PARTICIPANT",
        resource_id=row.id,
        actor=current_user,
        details={"participant_code": code, "participant_type": ptype, "voice_identification_used": False},
        ip_address=request.client.host if request.client else None,
    )
    db.commit()
    db.refresh(row)
    return _serialize_external_participant(row)


# =====================================================================
# Admin Data Export (ZIP) & Safe Operational Data Reset
# =====================================================================


@api_router.get("/admin/export-all.zip", tags=["Administration"])
def export_all_data_zip(
    request: Request,
    current_user: User = Depends(require_permissions("*")),
    db: Session = Depends(get_db),
):
    """Export all sanitized operational records and protected media files as a ZIP archive (secrets excluded)."""
    import zipfile

    storage = get_storage_backend()
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        recordings_data = [
            {
                "id": r.id,
                "reference_code": r.reference_code,
                "title": r.title,
                "processing_status": r.processing_status,
                "duration_seconds": r.duration_seconds,
                "integrity_hash_sha256": r.integrity_hash_sha256,
                "created_at": r.created_at.isoformat(),
            }
            for r in db.query(Recording).all()
        ]
        alerts_data = [
            {
                "id": a.id,
                "alert_code": a.alert_code,
                "category_code": a.category_code,
                "priority": a.priority,
                "status": a.status,
                "title": a.title,
                "created_at": a.created_at.isoformat(),
            }
            for a in db.query(Alert).all()
        ]
        incidents_data = [
            {
                "id": i.id,
                "reference_code": i.reference_code,
                "category_code": i.category_code,
                "status": i.status,
                "title": i.title,
                "created_at": i.created_at.isoformat(),
            }
            for i in db.query(Incident).all()
        ]
        zf.writestr("data/recordings.json", json.dumps(recordings_data, indent=2))
        zf.writestr("data/alerts.json", json.dumps(alerts_data, indent=2))
        zf.writestr("data/incidents.json", json.dumps(incidents_data, indent=2))

        for r in db.query(Recording).filter(Recording.storage_key.is_not(None)).all():
            p = storage.get_path(r.storage_key)
            if p.exists() and p.is_file():
                zf.write(p, arcname=f"media/{r.reference_code}_{Path(r.original_filename).name}")

    record_audit_event(
        db,
        action="ADMIN_EXPORT_ALL_ZIP",
        resource_type="SYSTEM",
        resource_id="export-all",
        actor=current_user,
        details={"recordings": len(recordings_data), "alerts": len(alerts_data)},
        ip_address=request.client.host if request.client else None,
    )
    db.commit()
    buf.seek(0)
    return StreamingResponse(
        buf,
        media_type="application/zip",
        headers={"Content-Disposition": 'attachment; filename="prison360_full_export.zip"'},
    )


@api_router.post("/admin/reset-operational-data", tags=["Administration"])
def reset_operational_data(
    payload: Dict[str, Any],
    request: Request,
    current_user: User = Depends(require_permissions("*")),
    db: Session = Depends(get_db),
):
    """Create a pre-reset backup snapshot, then clear non-held recordings, alerts, and closed incidents."""
    from app.services.backup_dr import create_backup

    if str(payload.get("confirm", "")).strip() != "RESET":
        raise HTTPException(status_code=400, detail="Explicit confirmation 'RESET' is required.")

    # Always create a backup snapshot first so data can be restored anytime
    backup_job, _ = create_backup(
        db,
        actor=current_user,
        backup_type="PRE_RESTORE",
        trigger_mode="MANUAL",
        ip_address=request.client.host if request.client else None,
    )

    held_rec_ids = {
        ev.recording_id
        for ev in db.query(EvidenceItem)
        .filter(EvidenceItem.recording_id.is_not(None), or_(EvidenceItem.legal_hold.is_(True), EvidenceItem.status == "LEGAL_HOLD"))
        .all()
    }
    open_inc_rec_ids = {
        inc.recording_id
        for inc in db.query(Incident).filter(Incident.recording_id.is_not(None), Incident.status != "CLOSED").all()
    }
    protected_rec_ids = held_rec_ids | open_inc_rec_ids

    deleted_alerts = db.query(Alert).filter(~Alert.recording_id.in_(protected_rec_ids) if protected_rec_ids else True).delete(synchronize_session=False)
    deleted_segs = db.query(TranscriptSegment).filter(~TranscriptSegment.recording_id.in_(protected_rec_ids) if protected_rec_ids else True).delete(synchronize_session=False)
    deleted_recs = db.query(Recording).filter(~Recording.id.in_(protected_rec_ids) if protected_rec_ids else True).delete(synchronize_session=False)

    record_audit_event(
        db,
        action="OPERATIONAL_DATA_RESET",
        resource_type="SYSTEM",
        resource_id="reset",
        actor=current_user,
        details={"backup_name": backup_job.backup_name, "deleted_recordings": deleted_recs, "preserved_protected": len(protected_rec_ids)},
        ip_address=request.client.host if request.client else None,
    )
    db.commit()
    return {
        "backup_name": backup_job.backup_name,
        "deleted_recordings": deleted_recs,
        "deleted_segments": deleted_segs,
        "deleted_alerts": deleted_alerts,
        "preserved_protected_recordings": len(protected_rec_ids),
    }


# ---------------------------------------------------------------------------
# Phase 29: Multi-Prison State Command Centre
# ---------------------------------------------------------------------------

def _scoped_prisons_query(db: Session, current_user: User):
    q = db.query(Prison)
    if not _is_global_scope(current_user):
        q = q.filter(Prison.id == current_user.prison_id)
    return q


def _facility_metrics(db: Session, prison: Prison) -> dict:
    rec_total = db.query(func.count(Recording.id)).filter(Recording.prison_id == prison.id).scalar() or 0
    rec_failed = (
        db.query(func.count(Recording.id))
        .filter(Recording.prison_id == prison.id, Recording.processing_status == "FAILED")
        .scalar()
        or 0
    )
    live_active = (
        db.query(func.count(LiveSession.id))
        .filter(LiveSession.prison_id == prison.id, LiveSession.status == "ACTIVE")
        .scalar()
        or 0
    )
    rec_ids = [r[0] for r in db.query(Recording.id).filter(Recording.prison_id == prison.id).all()]
    live_ids = [s[0] for s in db.query(LiveSession.id).filter(LiveSession.prison_id == prison.id).all()]

    def _scope_cond(model):
        clauses = []
        if rec_ids:
            clauses.append(model.recording_id.in_(rec_ids))
        if live_ids:
            clauses.append(model.live_session_id.in_(live_ids))
        return or_(*clauses) if clauses else None

    alert_cond = _scope_cond(Alert)
    open_alerts = (
        db.query(func.count(Alert.id))
        .filter(alert_cond, Alert.status.in_(["NEW", "ACKNOWLEDGED", "ESCALATED"]))
        .scalar()
        or 0
    ) if alert_cond is not None else 0
    critical_alerts = (
        db.query(func.count(Alert.id))
        .filter(alert_cond, Alert.priority == "CRITICAL", Alert.status.in_(["NEW", "ACKNOWLEDGED", "ESCALATED"]))
        .scalar()
        or 0
    ) if alert_cond is not None else 0

    inc_cond = _scope_cond(Incident)
    open_incidents = (
        db.query(func.count(Incident.id))
        .filter(inc_cond, ~Incident.status.in_(["CLOSED_ACTION_TAKEN", "CLOSED_NO_ISSUE", "FALSE_POSITIVE"]))
        .scalar()
        or 0
    ) if inc_cond is not None else 0
    pending_approvals = (
        db.query(func.count(EvidenceApprovalRequest.id))
        .filter(EvidenceApprovalRequest.prison_id == prison.id, EvidenceApprovalRequest.status == "PENDING")
        .scalar()
        or 0
    )
    return {
        "prison_id": prison.id,
        "code": prison.code,
        "name": prison.name,
        "location": prison.location,
        "district": getattr(prison, "district", "") or "",
        "state": getattr(prison, "state", "Karnataka") or "Karnataka",
        "operational_status": getattr(prison, "operational_status", "ONLINE") or "ONLINE",
        "is_active": prison.is_active,
        "recordings_total": rec_total,
        "recordings_failed": rec_failed,
        "active_live_sessions": live_active,
        "open_alerts": open_alerts,
        "critical_alerts": critical_alerts,
        "open_incidents": open_incidents,
        "pending_evidence_approvals": pending_approvals,
    }


@api_router.get("/state-command/dashboard", tags=["State Command Centre"])
def state_command_dashboard(
    current_user: User = Depends(require_permissions("reports:view")),
    db: Session = Depends(get_db),
):
    prisons = _scoped_prisons_query(db, current_user).order_by(Prison.code.asc()).all()
    facilities = [_facility_metrics(db, p) for p in prisons]
    return {
        "scope": "STATE_WIDE" if _is_global_scope(current_user) else "FACILITY_SCOPED",
        "total_prisons": len(facilities),
        "active_prisons": sum(1 for f in facilities if f["is_active"]),
        "active_live_sessions": sum(f["active_live_sessions"] for f in facilities),
        "recordings_total": sum(f["recordings_total"] for f in facilities),
        "recordings_failed": sum(f["recordings_failed"] for f in facilities),
        "open_alerts": sum(f["open_alerts"] for f in facilities),
        "critical_alerts": sum(f["critical_alerts"] for f in facilities),
        "open_incidents": sum(f["open_incidents"] for f in facilities),
        "pending_evidence_approvals": sum(f["pending_evidence_approvals"] for f in facilities),
        "system_availability": "ONLINE",
        "facilities": facilities,
    }


@api_router.get("/state-command/prisons", tags=["State Command Centre"])
def state_command_prisons(
    current_user: User = Depends(require_permissions("reports:view")),
    db: Session = Depends(get_db),
):
    prisons = _scoped_prisons_query(db, current_user).order_by(Prison.name.asc()).all()
    return [_facility_metrics(db, p) for p in prisons]


@api_router.get("/state-command/prisons/{prison_id}", tags=["State Command Centre"])
def state_command_prison_detail(
    prison_id: str,
    current_user: User = Depends(require_permissions("reports:view")),
    db: Session = Depends(get_db),
):
    _assert_prison_scope(current_user, prison_id)
    prison = db.query(Prison).filter(Prison.id == prison_id).first()
    if not prison:
        raise HTTPException(status_code=404, detail="Prison facility not found.")
    metrics = _facility_metrics(db, prison)
    metrics["permissions_config"] = prison.permissions_config or {}
    return metrics


@api_router.get("/state-command/analytics", tags=["State Command Centre"])
def state_command_analytics(
    current_user: User = Depends(require_permissions("reports:view")),
    db: Session = Depends(get_db),
):
    prisons = _scoped_prisons_query(db, current_user).order_by(Prison.code.asc()).all()
    comparison = [_facility_metrics(db, p) for p in prisons]
    return {
        "note": "Alert volume reflects communication & rule-match volume across varying call counts; never use raw alert counts as a measure of prison quality or officer performance.",
        "comparison": comparison,
    }


@api_router.patch("/state-command/prisons/{prison_id}/config", tags=["State Command Centre"])
def state_command_update_prison_config(
    prison_id: str,
    payload: dict,
    current_user: User = Depends(require_permissions("prisons:manage")),
    db: Session = Depends(get_db),
):
    _assert_prison_scope(current_user, prison_id)
    prison = db.query(Prison).filter(Prison.id == prison_id).first()
    if not prison:
        raise HTTPException(status_code=404, detail="Prison facility not found.")

    if "location" in payload and payload["location"] is not None:
        prison.location = str(payload["location"]).strip()[:200]
    if "district" in payload and payload["district"] is not None:
        prison.district = str(payload["district"]).strip()[:100]
    if "state" in payload and payload["state"] is not None:
        prison.state = str(payload["state"]).strip()[:100]
    if "operational_status" in payload and payload["operational_status"] is not None:
        status_val = str(payload["operational_status"]).strip().upper()
        if status_val not in {"ONLINE", "MAINTENANCE", "DEGRADED", "OFFLINE"}:
            raise HTTPException(status_code=400, detail="Invalid operational_status.")
        prison.operational_status = status_val
    if "is_active" in payload and payload["is_active"] is not None:
        prison.is_active = bool(payload["is_active"])

    record_audit_event(
        db,
        action="STATE_COMMAND_PRISON_CONFIG_UPDATED",
        resource_type="PRISON",
        resource_id=prison.id,
        actor=current_user,
        details={
            "prison_id": prison.id,
            "district": prison.district,
            "state": prison.state,
            "operational_status": prison.operational_status,
            "is_active": prison.is_active,
        },
    )
    db.commit()
    return _facility_metrics(db, prison)


# ---------------------------------------------------------------------------
# Phase 30: Smart Alert Escalation Workflow
# ---------------------------------------------------------------------------

def _serialize_escalation_rule(r: AlertEscalationRule) -> dict:
    return {
        "id": r.id,
        "name": r.name,
        "prison_id": r.prison_id,
        "priority": r.priority,
        "category_code": r.category_code,
        "escalation_level": r.escalation_level,
        "target_role_code": r.target_role_code,
        "sla_minutes": r.sla_minutes,
        "reminder_interval_minutes": r.reminder_interval_minutes,
        "is_enabled": r.is_enabled,
        "created_at": r.created_at.isoformat() if r.created_at else None,
    }


@api_router.get("/alerts/escalation-rules", tags=["Alerts Escalation"])
def list_escalation_rules(
    current_user: User = Depends(require_permissions("alerts:view")),
    db: Session = Depends(get_db),
):
    q = db.query(AlertEscalationRule)
    if not _is_global_scope(current_user) and current_user.prison_id:
        q = q.filter(or_(AlertEscalationRule.prison_id == current_user.prison_id, AlertEscalationRule.prison_id.is_(None)))
    return [_serialize_escalation_rule(r) for r in q.order_by(AlertEscalationRule.escalation_level.asc()).all()]


@api_router.post("/alerts/escalation-rules", status_code=201, tags=["Alerts Escalation"])
def create_escalation_rule(
    payload: dict,
    current_user: User = Depends(require_permissions("rules:manage")),
    db: Session = Depends(get_db),
):
    prison_id = payload.get("prison_id")
    if not _is_global_scope(current_user):
        prison_id = current_user.prison_id
    rule = AlertEscalationRule(
        name=str(payload.get("name") or "Escalation Rule").strip()[:120],
        prison_id=prison_id,
        priority=str(payload.get("priority") or "HIGH").upper(),
        category_code=payload.get("category_code"),
        escalation_level=max(1, min(4, int(payload.get("escalation_level") or 2))),
        target_role_code=str(payload.get("target_role_code") or "SUPERVISOR").upper(),
        sla_minutes=max(1, int(payload.get("sla_minutes") or 30)),
        reminder_interval_minutes=max(1, int(payload.get("reminder_interval_minutes") or 15)),
        is_enabled=bool(payload.get("is_enabled", True)),
        created_by_id=current_user.id,
    )
    db.add(rule)
    db.flush()
    record_audit_event(
        db,
        action="ESCALATION_RULE_CREATED",
        resource_type="ALERT_ESCALATION_RULE",
        resource_id=rule.id,
        actor=current_user,
        details={"name": rule.name, "priority": rule.priority, "sla_minutes": rule.sla_minutes},
    )
    db.commit()
    return _serialize_escalation_rule(rule)


@api_router.patch("/alerts/escalation-rules/{rule_id}", tags=["Alerts Escalation"])
def update_escalation_rule(
    rule_id: str,
    payload: dict,
    current_user: User = Depends(require_permissions("rules:manage")),
    db: Session = Depends(get_db),
):
    rule = db.query(AlertEscalationRule).filter(AlertEscalationRule.id == rule_id).first()
    if not rule:
        raise HTTPException(status_code=404, detail="Escalation rule not found.")
    if rule.prison_id:
        _assert_prison_scope(current_user, rule.prison_id)
    for fld in ("name", "priority", "category_code", "target_role_code"):
        if fld in payload and payload[fld] is not None:
            setattr(rule, fld, str(payload[fld]).strip())
    for int_fld in ("escalation_level", "sla_minutes", "reminder_interval_minutes"):
        if int_fld in payload and payload[int_fld] is not None:
            setattr(rule, int_fld, max(1, int(payload[int_fld])))
    if "is_enabled" in payload and payload["is_enabled"] is not None:
        rule.is_enabled = bool(payload["is_enabled"])
    record_audit_event(
        db,
        action="ESCALATION_RULE_UPDATED",
        resource_type="ALERT_ESCALATION_RULE",
        resource_id=rule.id,
        actor=current_user,
        details={"is_enabled": rule.is_enabled, "sla_minutes": rule.sla_minutes},
    )
    db.commit()
    return _serialize_escalation_rule(rule)


@api_router.get("/alerts/escalation-summary", tags=["Alerts Escalation"])
def get_escalation_summary(
    current_user: User = Depends(require_permissions("alerts:view")),
    db: Session = Depends(get_db),
):
    q = db.query(Alert)
    if not _is_global_scope(current_user) and current_user.prison_id:
        rec_ids = [r[0] for r in db.query(Recording.id).filter(Recording.prison_id == current_user.prison_id).all()]
        live_ids = [s[0] for s in db.query(LiveSession.id).filter(LiveSession.prison_id == current_user.prison_id).all()]
        clauses = []
        if rec_ids:
            clauses.append(Alert.recording_id.in_(rec_ids))
        if live_ids:
            clauses.append(Alert.live_session_id.in_(live_ids))
        alerts = q.filter(or_(*clauses)).all() if clauses else []
    else:
        alerts = q.all()

    now = datetime.now(timezone.utc)
    overdue = 0
    for a in alerts:
        if a.status in ("NEW", "ACKNOWLEDGED", "UNDER_REVIEW", "ESCALATED") and a.sla_deadline_at:
            dl = a.sla_deadline_at if a.sla_deadline_at.tzinfo else a.sla_deadline_at.replace(tzinfo=timezone.utc)
            if dl < now:
                overdue += 1
    return {
        "total": len(alerts),
        "new": sum(1 for a in alerts if a.status == "NEW"),
        "assigned": sum(1 for a in alerts if a.assigned_to_id is not None and a.status not in ("RESOLVED", "FALSE_POSITIVE")),
        "escalated": sum(1 for a in alerts if a.status == "ESCALATED"),
        "overdue": overdue,
        "resolved": sum(1 for a in alerts if a.status in ("RESOLVED", "FALSE_POSITIVE")),
    }


@api_router.post("/alerts/{alert_id}/assign", response_model=AlertOut, tags=["Alerts Escalation"])
def assign_alert_to_officer(
    alert_id: str,
    payload: dict,
    current_user: User = Depends(require_permissions("alerts:manage")),
    db: Session = Depends(get_db),
):
    alert = db.query(Alert).filter(Alert.id == alert_id).first()
    if not alert:
        raise HTTPException(status_code=404, detail="Alert not found.")
    _assert_linked_prison_scope(db, current_user, alert.recording_id, alert.live_session_id)
    assignee_id = str(payload.get("assigned_to_id") or "").strip()
    assignee = db.query(User).filter(User.id == assignee_id, User.is_active == True).first()  # noqa: E712
    if not assignee:
        raise HTTPException(status_code=404, detail="Target active officer not found.")
    alert.assigned_to_id = assignee.id
    hist = list(alert.history or [])
    hist.append({
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "actor": current_user.full_name,
        "action": "ASSIGNED",
        "assigned_to": assignee.full_name,
    })
    alert.history = hist
    record_audit_event(
        db,
        action="ALERT_ASSIGNED",
        resource_type="ALERT",
        resource_id=alert.id,
        actor=current_user,
        details={"assigned_to_id": assignee.id},
    )
    db.commit()
    return _serialize_alert(alert, _user_name_map(db))


@api_router.post("/alerts/{alert_id}/escalate", response_model=AlertOut, tags=["Alerts Escalation"])
def escalate_alert_workflow(
    alert_id: str,
    payload: dict,
    current_user: User = Depends(require_permissions("alerts:manage")),
    db: Session = Depends(get_db),
):
    alert = db.query(Alert).filter(Alert.id == alert_id).first()
    if not alert:
        raise HTTPException(status_code=404, detail="Alert not found.")
    _assert_linked_prison_scope(db, current_user, alert.recording_id, alert.live_session_id)
    remarks = str(payload.get("officer_remarks") or "").strip()
    if not remarks:
        raise HTTPException(status_code=400, detail="Officer remarks are required to escalate an alert.")

    now = datetime.now(timezone.utc)
    alert.status = "ESCALATED"
    alert.escalation_level = min(4, int(alert.escalation_level or 1) + 1)
    alert.officer_remarks = remarks
    hist = list(alert.history or [])
    hist.append({
        "timestamp": now.isoformat(),
        "actor": current_user.full_name,
        "action": f"ESCALATED_LEVEL_{alert.escalation_level}",
        "remarks": remarks,
    })
    alert.history = hist
    record_audit_event(
        db,
        action="ALERT_ESCALATED",
        resource_type="ALERT",
        resource_id=alert.id,
        actor=current_user,
        details={"escalation_level": alert.escalation_level},
    )
    db.commit()
    return _serialize_alert(alert, _user_name_map(db))


# ---------------------------------------------------------------------------
# Phase 31: System Health Monitoring Centre
# ---------------------------------------------------------------------------

@api_router.get("/system-health/metrics", tags=["System Health"])
def get_system_health_metrics(
    current_user: User = Depends(require_permissions("prisons:manage")),
    db: Session = Depends(get_db),
):
    from app.services.system_health import collect_system_health_metrics

    return collect_system_health_metrics(db)


@api_router.get("/system-health/alerts", tags=["System Health"])
def get_system_health_alerts(
    current_user: User = Depends(require_permissions("prisons:manage")),
    db: Session = Depends(get_db),
):
    from app.services.system_health import collect_system_health_metrics

    metrics = collect_system_health_metrics(db)
    return {"overall_status": metrics["overall_status"], "alerts": metrics["health_alerts"]}


# ---------------------------------------------------------------------------
# Phase 32: Advanced Intelligence Analytics
# ---------------------------------------------------------------------------

@api_router.get("/reports/analytics/advanced", tags=["Reports"])
def advanced_intelligence_analytics(
    granularity: str = Query(default="daily", pattern="^(daily|weekly|monthly)$"),
    date_from: Optional[str] = Query(default=None),
    date_to: Optional[str] = Query(default=None),
    prison_id: Optional[str] = Query(default=None),
    current_user: User = Depends(require_permissions("reports:view")),
    db: Session = Depends(get_db),
):
    target_prison_id = prison_id
    if not _is_global_scope(current_user):
        if target_prison_id and current_user.prison_id and target_prison_id != current_user.prison_id:
            raise HTTPException(status_code=403, detail="Access denied: cannot query another prison's analytics.")
        target_prison_id = current_user.prison_id

    rec_q = db.query(Recording.id)
    live_q = db.query(LiveSession.id)
    if target_prison_id:
        rec_q = rec_q.filter(Recording.prison_id == target_prison_id)
        live_q = live_q.filter(LiveSession.prison_id == target_prison_id)
    rec_ids = [r[0] for r in rec_q.all()]
    live_ids = [s[0] for s in live_q.all()]

    def _dt_parse(raw: Optional[str]) -> Optional[datetime]:
        if not raw:
            return None
        dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)

    dt_from = _dt_parse(date_from)
    dt_to = _dt_parse(date_to)

    def _bucket_key(dt: datetime) -> str:
        d = dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
        if granularity == "monthly":
            return d.strftime("%Y-%m")
        if granularity == "weekly":
            iso = d.isocalendar()
            return f"{iso.year}-W{iso.week:02d}"
        return d.strftime("%Y-%m-%d")

    def _scope_rows(model):
        q = db.query(model)
        if target_prison_id:
            clauses = []
            if rec_ids:
                clauses.append(model.recording_id.in_(rec_ids))
            if live_ids:
                clauses.append(model.live_session_id.in_(live_ids))
            if not clauses:
                return []
            q = q.filter(or_(*clauses))
        rows = q.all()
        if dt_from or dt_to:
            filtered = []
            for row in rows:
                c = row.created_at if row.created_at.tzinfo else row.created_at.replace(tzinfo=timezone.utc)
                if dt_from and c < dt_from:
                    continue
                if dt_to and c > dt_to:
                    continue
                filtered.append(row)
            return filtered
        return rows

    alerts = _scope_rows(Alert)
    detections = _scope_rows(Detection)
    incidents = _scope_rows(Incident)
    segments = _scope_rows(TranscriptSegment)

    trends: Dict[str, Dict[str, Any]] = {}
    for a in alerts:
        k = _bucket_key(a.created_at)
        b = trends.setdefault(k, {"period": k, "alerts": 0, "false_positives": 0, "confirmed": 0, "incidents": 0})
        b["alerts"] += 1
        if a.status == "FALSE_POSITIVE":
            b["false_positives"] += 1
        elif a.status in ("CONFIRMED", "RESOLVED", "ESCALATED"):
            b["confirmed"] += 1
    for inc in incidents:
        k = _bucket_key(inc.created_at)
        b = trends.setdefault(k, {"period": k, "alerts": 0, "false_positives": 0, "confirmed": 0, "incidents": 0})
        b["incidents"] += 1

    lang_dist: Dict[str, int] = {}
    code_mixed_count = 0
    for seg in segments:
        lbl = seg.language_label or seg.language_code or "Undetermined"
        lang_dist[lbl] = lang_dist.get(lbl, 0) + 1
        if getattr(seg, "is_code_mixed", False):
            code_mixed_count += 1

    review_breakdown = {
        "ai_observations_total": len(detections),
        "human_confirmed": sum(1 for d in detections if d.review_status == "CONFIRMED"),
        "false_positives": sum(1 for d in detections if d.review_status == "FALSE_POSITIVE"),
        "pending_human_review": sum(1 for d in detections if d.review_status == "PENDING_REVIEW"),
    }

    return {
        "granularity": granularity,
        "prison_id": target_prison_id,
        "totals": {
            "alerts": len(alerts),
            "incidents": len(incidents),
            "segments": len(segments),
            "code_mixed_segments": code_mixed_count,
        },
        "trends": [trends[k] for k in sorted(trends.keys())],
        "language_distribution": [{"language": k, "count": v} for k, v in sorted(lang_dist.items(), key=lambda x: x[1], reverse=True)],
        "explainable_review_breakdown": review_breakdown,
        "governance_note": "Analytics support human review; language switching alone never triggers alerts, and AI observations never establish guilt.",
    }


# ---------------------------------------------------------------------------
# Phase 34: PRISON360 AI Assistant (Read-Only, RBAC & Prison-Isolated)
# ---------------------------------------------------------------------------

@api_router.post("/assistant/query", tags=["AI Assistant"])
def query_prison360_assistant(
    payload: dict,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    from app.services.assistant import answer_assistant_query

    question = str(payload.get("question") or "")
    return answer_assistant_query(db=db, user=current_user, question=question)


# ---------------------------------------------------------------------------
# Extended Platform: Authorized Camera Registry, CCTV & Video Intelligence
# ---------------------------------------------------------------------------

def _serialize_camera(cam: CameraFeed) -> dict:
    from app.services.video_intelligence import redact_stream_uri

    return {
        "id": cam.id,
        "camera_code": cam.camera_code,
        "name": cam.name,
        "prison_id": cam.prison_id,
        "location_area": cam.location_area,
        "stream_type": cam.stream_type,
        "stream_uri_redacted": redact_stream_uri(cam.encrypted_stream_uri),
        "authorization_ref": cam.authorization_ref,
        "status": cam.status,
        "resolution": cam.resolution,
        "fps": cam.fps,
        "retention_days": cam.retention_days,
        "is_enabled": cam.is_enabled,
        "last_seen_at": cam.last_seen_at.isoformat() if cam.last_seen_at else None,
        "created_at": cam.created_at.isoformat() if cam.created_at else None,
    }


def _serialize_visual_event(ev: VisualEvent) -> dict:
    return {
        "id": ev.id,
        "event_code": ev.event_code,
        "prison_id": ev.prison_id,
        "camera_id": ev.camera_id,
        "recording_id": ev.recording_id,
        "event_category": ev.event_category,
        "severity": ev.severity,
        "start_time_sec": ev.start_time_sec,
        "end_time_sec": ev.end_time_sec,
        "model_name": ev.model_name,
        "model_version": ev.model_version,
        "confidence": ev.confidence,
        "evidence_frame_key": ev.evidence_frame_key,
        "explanation": ev.explanation,
        "review_status": ev.review_status,
        "reviewer_remarks": ev.reviewer_remarks,
        "reviewed_by_id": ev.reviewed_by_id,
        "reviewed_at": ev.reviewed_at.isoformat() if ev.reviewed_at else None,
        "incident_id": ev.incident_id,
        "created_at": ev.created_at.isoformat() if ev.created_at else None,
    }


@api_router.get("/cameras", tags=["CCTV & Video"])
def list_cameras(
    current_user: User = Depends(require_permissions("live:monitor")),
    db: Session = Depends(get_db),
):
    q = db.query(CameraFeed)
    if not _is_global_scope(current_user) and current_user.prison_id:
        q = q.filter(CameraFeed.prison_id == current_user.prison_id)
    return [_serialize_camera(c) for c in q.order_by(CameraFeed.camera_code.asc()).all()]


@api_router.post("/cameras", status_code=201, tags=["CCTV & Video"])
def register_camera(
    payload: dict,
    current_user: User = Depends(require_permissions("prisons:manage")),
    db: Session = Depends(get_db),
):
    from app.services.video_intelligence import encrypt_stream_uri

    auth_ref = str(payload.get("authorization_ref") or "").strip()
    if not auth_ref:
        raise HTTPException(status_code=400, detail="authorization_ref is required for authorized camera registration.")
    prison_id = payload.get("prison_id")
    if not _is_global_scope(current_user):
        prison_id = current_user.prison_id
    stream_type = str(payload.get("stream_type") or "TEST_FEED").upper()
    if stream_type not in {"RTSP", "WEBRTC", "BROWSER_TEST", "TEST_FEED", "UPLOADED"}:
        raise HTTPException(status_code=400, detail="Invalid stream_type.")

    cam = CameraFeed(
        camera_code=str(payload.get("camera_code") or f"CAM-{uuid.uuid4().hex[:6].upper()}").strip(),
        name=str(payload.get("name") or "Authorized Camera").strip()[:160],
        prison_id=prison_id,
        location_area=str(payload.get("location_area") or "").strip()[:160],
        stream_type=stream_type,
        encrypted_stream_uri=encrypt_stream_uri(str(payload.get("stream_uri") or "")),
        authorization_ref=auth_ref[:120],
        status="ONLINE" if stream_type in {"BROWSER_TEST", "TEST_FEED"} else "OFFLINE",
        resolution=str(payload.get("resolution") or "1280x720")[:32],
        fps=float(payload["fps"]) if payload.get("fps") is not None else 15.0,
        retention_days=max(1, int(payload.get("retention_days") or 90)),
        is_enabled=bool(payload.get("is_enabled", True)),
        created_by_id=current_user.id,
    )
    db.add(cam)
    db.flush()
    record_audit_event(
        db,
        action="CAMERA_REGISTERED",
        resource_type="CAMERA_FEED",
        resource_id=cam.id,
        actor=current_user,
        details={"camera_code": cam.camera_code, "stream_type": cam.stream_type, "authorization_ref": cam.authorization_ref},
    )
    db.commit()
    return _serialize_camera(cam)


@api_router.patch("/cameras/{camera_id}", tags=["CCTV & Video"])
def update_camera(
    camera_id: str,
    payload: dict,
    current_user: User = Depends(require_permissions("prisons:manage")),
    db: Session = Depends(get_db),
):
    cam = db.query(CameraFeed).filter(CameraFeed.id == camera_id).first()
    if not cam:
        raise HTTPException(status_code=404, detail="Camera not found.")
    if cam.prison_id:
        _assert_prison_scope(current_user, cam.prison_id)
    for fld in ("name", "location_area", "resolution"):
        if fld in payload and payload[fld] is not None:
            setattr(cam, fld, str(payload[fld]).strip())
    if "is_enabled" in payload and payload["is_enabled"] is not None:
        cam.is_enabled = bool(payload["is_enabled"])
        cam.status = "ONLINE" if cam.is_enabled and cam.stream_type in {"BROWSER_TEST", "TEST_FEED"} else ("DISABLED" if not cam.is_enabled else cam.status)
    if "retention_days" in payload and payload["retention_days"] is not None:
        cam.retention_days = max(1, int(payload["retention_days"]))
    record_audit_event(
        db,
        action="CAMERA_UPDATED",
        resource_type="CAMERA_FEED",
        resource_id=cam.id,
        actor=current_user,
        details={"is_enabled": cam.is_enabled, "status": cam.status},
    )
    db.commit()
    return _serialize_camera(cam)


@api_router.post("/cameras/{camera_id}/test-connection", tags=["CCTV & Video"])
def test_camera_connection(
    camera_id: str,
    current_user: User = Depends(require_permissions("live:monitor")),
    db: Session = Depends(get_db),
):
    cam = db.query(CameraFeed).filter(CameraFeed.id == camera_id).first()
    if not cam:
        raise HTTPException(status_code=404, detail="Camera not found.")
    if cam.prison_id:
        _assert_prison_scope(current_user, cam.prison_id)
    now = datetime.now(timezone.utc)
    if not cam.is_enabled:
        cam.status = "DISABLED"
    elif cam.stream_type in {"BROWSER_TEST", "TEST_FEED", "UPLOADED"}:
        cam.status = "ONLINE"
        cam.last_seen_at = now
    else:
        cam.status = "RECONNECTING"
        cam.last_seen_at = now
    db.commit()
    return _serialize_camera(cam)


@api_router.post("/video/recordings/{recording_id}/analyze-video", tags=["CCTV & Video"])
def analyze_recording_video_events(
    recording_id: str,
    current_user: User = Depends(require_permissions("recordings:upload")),
    db: Session = Depends(get_db),
):
    from app.services.video_intelligence import analyze_video_frames, inspect_video_metadata

    rec = db.query(Recording).filter(Recording.id == recording_id).first()
    if not rec:
        raise HTTPException(status_code=404, detail="Recording not found.")
    _assert_prison_scope(current_user, rec.prison_id)
    if not rec.storage_key:
        raise HTTPException(status_code=400, detail="Recording has no stored media file.")
    storage = get_storage_backend()
    media_path = storage.get_path(rec.storage_key)
    if not media_path or not media_path.exists():
        raise HTTPException(status_code=404, detail="Stored video file not found.")

    meta = inspect_video_metadata(media_path)
    if meta["duration_sec"] > 0 and rec.duration_seconds <= 0:
        rec.duration_seconds = meta["duration_sec"]

    detected = analyze_video_frames(media_path, recording_id=rec.id)
    created_events: List[dict] = []
    for item in detected:
        ev = VisualEvent(
            event_code=f"VEV-{uuid.uuid4().hex[:6].upper()}",
            prison_id=rec.prison_id,
            recording_id=rec.id,
            event_category=item["event_category"],
            severity=item["severity"],
            start_time_sec=item["start_time_sec"],
            end_time_sec=item["end_time_sec"],
            model_name=item["model_name"],
            model_version=item["model_version"],
            confidence=item["confidence"],
            evidence_frame_key=item["evidence_frame_key"],
            explanation=item["explanation"],
            review_status="PENDING_REVIEW",
        )
        db.add(ev)
        db.flush()
        created_events.append(_serialize_visual_event(ev))

    record_audit_event(
        db,
        action="VIDEO_ANALYZED",
        resource_type="RECORDING",
        resource_id=rec.id,
        actor=current_user,
        details={"resolution": meta["resolution"], "fps": meta["fps"], "events_created": len(created_events)},
    )
    db.commit()
    return {"recording_id": rec.id, "metadata": meta, "events": created_events}


@api_router.get("/video/events", tags=["CCTV & Video"])
def list_visual_events(
    camera_id: Optional[str] = Query(default=None),
    recording_id: Optional[str] = Query(default=None),
    review_status: Optional[str] = Query(default=None),
    current_user: User = Depends(require_permissions("alerts:view")),
    db: Session = Depends(get_db),
):
    q = db.query(VisualEvent)
    if not _is_global_scope(current_user) and current_user.prison_id:
        q = q.filter(VisualEvent.prison_id == current_user.prison_id)
    if camera_id:
        q = q.filter(VisualEvent.camera_id == camera_id)
    if recording_id:
        q = q.filter(VisualEvent.recording_id == recording_id)
    if review_status:
        q = q.filter(VisualEvent.review_status == review_status.upper())
    return [_serialize_visual_event(e) for e in q.order_by(VisualEvent.created_at.desc()).limit(100).all()]


@api_router.patch("/video/events/{event_id}/review", tags=["CCTV & Video"])
def review_visual_event(
    event_id: str,
    payload: dict,
    current_user: User = Depends(require_permissions("alerts:manage")),
    db: Session = Depends(get_db),
):
    ev = db.query(VisualEvent).filter(VisualEvent.id == event_id).first()
    if not ev:
        raise HTTPException(status_code=404, detail="Visual event not found.")
    if ev.prison_id:
        _assert_prison_scope(current_user, ev.prison_id)
    new_status = str(payload.get("review_status") or "").upper()
    if new_status not in {"CONFIRMED", "FALSE_POSITIVE", "ESCALATED"}:
        raise HTTPException(status_code=400, detail="review_status must be CONFIRMED, FALSE_POSITIVE, or ESCALATED.")
    ev.review_status = new_status
    ev.reviewer_remarks = str(payload.get("reviewer_remarks") or "").strip()
    ev.reviewed_by_id = current_user.id
    ev.reviewed_at = datetime.now(timezone.utc)
    record_audit_event(
        db,
        action="VISUAL_EVENT_REVIEWED",
        resource_type="VISUAL_EVENT",
        resource_id=ev.id,
        actor=current_user,
        details={"review_status": new_status},
    )
    db.commit()
    return _serialize_visual_event(ev)


# ---------------------------------------------------------------------------
# Synchronized Audio-Video Unified Intelligence
# ---------------------------------------------------------------------------

def _serialize_unified_event(ue: UnifiedEvent) -> dict:
    return {
        "id": ue.id,
        "event_code": ue.event_code,
        "prison_id": ue.prison_id,
        "camera_id": ue.camera_id,
        "recording_id": ue.recording_id,
        "audio_detection_id": ue.audio_detection_id,
        "visual_event_id": ue.visual_event_id,
        "audio_timestamp_sec": ue.audio_timestamp_sec,
        "video_timestamp_sec": ue.video_timestamp_sec,
        "window_sec": ue.window_sec,
        "audio_category": ue.audio_category,
        "visual_category": ue.visual_category,
        "audio_confidence": ue.audio_confidence,
        "visual_confidence": ue.visual_confidence,
        "correlation_explanation": ue.correlation_explanation,
        "review_status": ue.review_status,
        "reviewer_remarks": ue.reviewer_remarks,
        "reviewed_by_id": ue.reviewed_by_id,
        "reviewed_at": ue.reviewed_at.isoformat() if ue.reviewed_at else None,
        "created_at": ue.created_at.isoformat() if ue.created_at else None,
    }


@api_router.post("/unified-intelligence/analyze", tags=["Unified Intelligence"])
def analyze_unified_recording(
    payload: dict,
    current_user: User = Depends(require_permissions("recordings:upload")),
    db: Session = Depends(get_db),
):
    from app.services.video_intelligence import correlate_audio_video_events

    rec_id = str(payload.get("recording_id") or "").strip()
    window_sec = max(0.5, min(60.0, float(payload.get("window_sec") or 5.0)))
    rec = db.query(Recording).filter(Recording.id == rec_id).first()
    if not rec:
        raise HTTPException(status_code=404, detail="Recording not found.")
    _assert_prison_scope(current_user, rec.prison_id)

    audio_dets = db.query(Detection).filter(Detection.recording_id == rec.id).all()
    visual_evs = db.query(VisualEvent).filter(VisualEvent.recording_id == rec.id).all()
    matches = correlate_audio_video_events(audio_dets, visual_evs, window_sec=window_sec)

    existing_pairs = {
        (u.audio_detection_id, u.visual_event_id)
        for u in db.query(UnifiedEvent).filter(UnifiedEvent.recording_id == rec.id).all()
    }
    created: List[dict] = []
    for m in matches:
        pair = (m["audio_detection_id"], m["visual_event_id"])
        if pair in existing_pairs:
            continue
        ue = UnifiedEvent(
            event_code=f"UEV-{uuid.uuid4().hex[:6].upper()}",
            prison_id=rec.prison_id,
            camera_id=m["camera_id"],
            recording_id=rec.id,
            audio_detection_id=m["audio_detection_id"],
            visual_event_id=m["visual_event_id"],
            audio_timestamp_sec=m["audio_timestamp_sec"],
            video_timestamp_sec=m["video_timestamp_sec"],
            window_sec=m["window_sec"],
            audio_category=m["audio_category"],
            visual_category=m["visual_category"],
            audio_confidence=m["audio_confidence"],
            visual_confidence=m["visual_confidence"],
            correlation_explanation=m["correlation_explanation"],
            review_status="PENDING_REVIEW",
        )
        db.add(ue)
        db.flush()
        existing_pairs.add(pair)
        created.append(_serialize_unified_event(ue))

    record_audit_event(
        db,
        action="UNIFIED_INTELLIGENCE_ANALYZED",
        resource_type="RECORDING",
        resource_id=rec.id,
        actor=current_user,
        details={"window_sec": window_sec, "unified_events_created": len(created)},
    )
    db.commit()
    return {"recording_id": rec.id, "window_sec": window_sec, "events_created": len(created), "events": created}


@api_router.get("/unified-intelligence/events", tags=["Unified Intelligence"])
def list_unified_events(
    recording_id: Optional[str] = Query(default=None),
    review_status: Optional[str] = Query(default=None),
    current_user: User = Depends(require_permissions("alerts:view")),
    db: Session = Depends(get_db),
):
    q = db.query(UnifiedEvent)
    if not _is_global_scope(current_user) and current_user.prison_id:
        q = q.filter(UnifiedEvent.prison_id == current_user.prison_id)
    if recording_id:
        q = q.filter(UnifiedEvent.recording_id == recording_id)
    if review_status:
        q = q.filter(UnifiedEvent.review_status == review_status.upper())
    return [_serialize_unified_event(e) for e in q.order_by(UnifiedEvent.created_at.desc()).limit(100).all()]


@api_router.get("/unified-intelligence/timeline/{recording_id}", tags=["Unified Intelligence"])
def get_unified_media_timeline(
    recording_id: str,
    current_user: User = Depends(require_permissions("alerts:view")),
    db: Session = Depends(get_db),
):
    rec = db.query(Recording).filter(Recording.id == recording_id).first()
    if not rec:
        raise HTTPException(status_code=404, detail="Recording not found.")
    _assert_prison_scope(current_user, rec.prison_id)

    segs = db.query(TranscriptSegment).filter(TranscriptSegment.recording_id == rec.id).order_by(TranscriptSegment.start_time_sec.asc()).all()
    dets = db.query(Detection).filter(Detection.recording_id == rec.id, Detection.category_code != "ROUTINE").order_by(Detection.start_time_sec.asc()).all()
    vevs = db.query(VisualEvent).filter(VisualEvent.recording_id == rec.id).order_by(VisualEvent.start_time_sec.asc()).all()
    uevs = db.query(UnifiedEvent).filter(UnifiedEvent.recording_id == rec.id).order_by(UnifiedEvent.audio_timestamp_sec.asc()).all()

    return {
        "recording_id": rec.id,
        "reference_code": rec.reference_code,
        "duration_seconds": rec.duration_seconds,
        "transcript_segments": [TranscriptSegmentOut.model_validate(s).model_dump(mode="json") for s in segs],
        "audio_detections": [DetectionOut.model_validate(d).model_dump(mode="json") for d in dets],
        "visual_events": [_serialize_visual_event(v) for v in vevs],
        "unified_events": [_serialize_unified_event(u) for u in uevs],
    }


@api_router.patch("/unified-intelligence/events/{event_id}/review", tags=["Unified Intelligence"])
def review_unified_event(
    event_id: str,
    payload: dict,
    current_user: User = Depends(require_permissions("alerts:manage")),
    db: Session = Depends(get_db),
):
    ue = db.query(UnifiedEvent).filter(UnifiedEvent.id == event_id).first()
    if not ue:
        raise HTTPException(status_code=404, detail="Unified event not found.")
    if ue.prison_id:
        _assert_prison_scope(current_user, ue.prison_id)
    new_status = str(payload.get("review_status") or "").upper()
    if new_status not in {"CONFIRMED", "FALSE_POSITIVE", "ESCALATED"}:
        raise HTTPException(status_code=400, detail="review_status must be CONFIRMED, FALSE_POSITIVE, or ESCALATED.")
    ue.review_status = new_status
    ue.reviewer_remarks = str(payload.get("reviewer_remarks") or "").strip()
    ue.reviewed_by_id = current_user.id
    ue.reviewed_at = datetime.now(timezone.utc)
    record_audit_event(
        db,
        action="UNIFIED_EVENT_REVIEWED",
        resource_type="UNIFIED_EVENT",
        resource_id=ue.id,
        actor=current_user,
        details={"review_status": new_status},
    )
    db.commit()
    return _serialize_unified_event(ue)



@api_router.post("/participants/external/{participant_id}/verify", tags=["Participants"])
def verify_external_participant(
    participant_id: str,
    payload: Dict[str, Any],
    request: Request,
    current_user: User = Depends(require_permissions("recordings:view")),
    db: Session = Depends(get_db),
):
    _assert_not_auditor(current_user)
    row = db.query(ExternalParticipant).filter(ExternalParticipant.id == participant_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Participant record not found.")
    _assert_prison_scope(current_user, row.prison_id)

    new_status = str(payload.get("verification_status", "VERIFIED")).upper()
    if new_status not in {"VERIFIED", "REJECTED", "UNVERIFIED"}:
        raise HTTPException(status_code=400, detail="Invalid verification_status.")
    notes = str(payload.get("verification_notes", "")).strip()
    if len(notes) < 3:
        raise HTTPException(status_code=400, detail="Documented verification_notes are required.")

    if payload.get("display_name"):
        row.display_name = str(payload["display_name"]).strip()[:160]
    row.verification_status = new_status
    row.verification_notes = notes
    row.verified_by_id = current_user.id
    row.verified_by_name = current_user.full_name
    row.verified_at = datetime.now(timezone.utc)
    row.voice_identification_used = False

    record_audit_event(
        db,
        action="EXTERNAL_PARTICIPANT_VERIFIED",
        resource_type="EXTERNAL_PARTICIPANT",
        resource_id=row.id,
        actor=current_user,
        details={"participant_code": row.participant_code, "status": new_status, "notes": notes},
        ip_address=request.client.host if request.client else None,
    )
    db.commit()
    db.refresh(row)
    return _serialize_external_participant(row)


# =====================================================================
# Admin Data Export (ZIP) & Safe Operational Data Reset
# =====================================================================


@api_router.get("/admin/export-all.zip", tags=["Administration"])
def export_all_data_zip(
    request: Request,
    current_user: User = Depends(require_permissions("*")),
    db: Session = Depends(get_db),
):
    """Export all sanitized operational records and protected media files as a ZIP archive (secrets excluded)."""
    import zipfile

    storage = get_storage_backend()
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        recordings_data = [
            {
                "id": r.id,
                "reference_code": r.reference_code,
                "title": r.title,
                "processing_status": r.processing_status,
                "duration_seconds": r.duration_seconds,
                "integrity_hash_sha256": r.integrity_hash_sha256,
                "created_at": r.created_at.isoformat(),
            }
            for r in db.query(Recording).all()
        ]
        alerts_data = [
            {
                "id": a.id,
                "alert_code": a.alert_code,
                "category_code": a.category_code,
                "priority": a.priority,
                "status": a.status,
                "title": a.title,
                "created_at": a.created_at.isoformat(),
            }
            for a in db.query(Alert).all()
        ]
        incidents_data = [
            {
                "id": i.id,
                "reference_code": i.reference_code,
                "category_code": i.category_code,
                "status": i.status,
                "title": i.title,
                "created_at": i.created_at.isoformat(),
            }
            for i in db.query(Incident).all()
        ]
        zf.writestr("data/recordings.json", json.dumps(recordings_data, indent=2))
        zf.writestr("data/alerts.json", json.dumps(alerts_data, indent=2))
        zf.writestr("data/incidents.json", json.dumps(incidents_data, indent=2))

        for r in db.query(Recording).filter(Recording.storage_key.is_not(None)).all():
            p = storage.get_path(r.storage_key)
            if p.exists() and p.is_file():
                zf.write(p, arcname=f"media/{r.reference_code}_{Path(r.original_filename).name}")

    record_audit_event(
        db,
        action="ADMIN_EXPORT_ALL_ZIP",
        resource_type="SYSTEM",
        resource_id="export-all",
        actor=current_user,
        details={"recordings": len(recordings_data), "alerts": len(alerts_data)},
        ip_address=request.client.host if request.client else None,
    )
    db.commit()
    buf.seek(0)
    return StreamingResponse(
        buf,
        media_type="application/zip",
        headers={"Content-Disposition": 'attachment; filename="prison360_full_export.zip"'},
    )


@api_router.post("/admin/reset-operational-data", tags=["Administration"])
def reset_operational_data(
    payload: Dict[str, Any],
    request: Request,
    current_user: User = Depends(require_permissions("*")),
    db: Session = Depends(get_db),
):
    """Create a pre-reset backup snapshot, then clear non-held recordings, alerts, and closed incidents."""
    from app.services.backup_dr import create_backup

    if str(payload.get("confirm", "")).strip() != "RESET":
        raise HTTPException(status_code=400, detail="Explicit confirmation 'RESET' is required.")

    # Always create a backup snapshot first so data can be restored anytime
    backup_job, _ = create_backup(
        db,
        actor=current_user,
        backup_type="PRE_RESTORE",
        trigger_mode="MANUAL",
        ip_address=request.client.host if request.client else None,
    )

    held_rec_ids = {
        ev.recording_id
        for ev in db.query(EvidenceItem)
        .filter(EvidenceItem.recording_id.is_not(None), or_(EvidenceItem.legal_hold.is_(True), EvidenceItem.status == "LEGAL_HOLD"))
        .all()
    }
    open_inc_rec_ids = {
        inc.recording_id
        for inc in db.query(Incident).filter(Incident.recording_id.is_not(None), Incident.status != "CLOSED").all()
    }
    protected_rec_ids = held_rec_ids | open_inc_rec_ids

    deleted_alerts = db.query(Alert).filter(~Alert.recording_id.in_(protected_rec_ids) if protected_rec_ids else True).delete(synchronize_session=False)
    deleted_segs = db.query(TranscriptSegment).filter(~TranscriptSegment.recording_id.in_(protected_rec_ids) if protected_rec_ids else True).delete(synchronize_session=False)
    deleted_recs = db.query(Recording).filter(~Recording.id.in_(protected_rec_ids) if protected_rec_ids else True).delete(synchronize_session=False)

    record_audit_event(
        db,
        action="OPERATIONAL_DATA_RESET",
        resource_type="SYSTEM",
        resource_id="reset",
        actor=current_user,
        details={"backup_name": backup_job.backup_name, "deleted_recordings": deleted_recs, "preserved_protected": len(protected_rec_ids)},
        ip_address=request.client.host if request.client else None,
    )
    db.commit()
    return {
        "backup_name": backup_job.backup_name,
        "deleted_recordings": deleted_recs,
        "deleted_segments": deleted_segs,
        "deleted_alerts": deleted_alerts,
        "preserved_protected_recordings": len(protected_rec_ids),
    }

