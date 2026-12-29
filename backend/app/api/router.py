"""PRISON360 unified REST and WebSocket API routers."""

from __future__ import annotations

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
    AudioSource,
    AuditLog,
    Detection,
    DetectionCategory,
    DetectionConfigVersion,
    DetectionRule,
    EvidenceCustodyEvent,
    EvidenceItem,
    EvidenceNote,
    Incident,
    LiveSession,
    Recording,
    Role,
    SystemSetting,
    TranscriptCorrection,
    TranscriptSegment,
    User,
)
from app.schemas.api import (
    AlertOut,
    AlertUpdateRequest,
    AnalyzeTextRequest,
    AudioSourceCreate,
    AudioSourceOut,
    AuditLogOut,
    DetectionCategoryOut,
    DetectionCategoryUpdate,
    DetectionExplanationOut,
    DetectionOut,
    EmbeddingJobOut,
    DetectionRuleCreate,
    DetectionRuleOut,
    DetectionRuleUpdate,
    EvidenceCustodyCreate,
    EvidenceCustodyEventOut,
    EvidenceDetailOut,
    EvidenceItemOut,
    EvidenceNoteCreate,
    EvidenceNoteOut,
    IncidentOut,
    IncidentUpdateRequest,
    LiveSessionCreate,
    LiveSessionOut,
    LoginRequest,
    PasswordResetRequest,
    RecordingDetailOut,
    RecordingOut,
    RoleSummary,
    SemanticSearchRequest,
    SemanticSearchResponseOut,
    ReindexRequest,
    TranscriptCorrectionCreate,
    TranscriptCorrectionOut,
    SystemSettingOut,
    SystemSettingUpdate,
    TokenResponse,
    TranscriptSegmentOut,
    TranslateRequest,
    UserCreateRequest,
    UserSummary,
    UserUpdateRequest,
)
from app.services.asr_adapter import get_asr_adapter
from app.services.audio_utils import inspect_audio_metadata
from app.services.audit import record_audit_event
from app.services.contextual_classifier import get_contextual_classifier
from app.services.language_id import LANGUAGE_LABELS, identify_segment_language
from app.services.live_hub import alert_hub
from app.services.pipeline import analyze_and_persist_segment
from app.services.semantic_search import (
    EmbeddingModelUnavailableError,
    SemanticSearchDisabledError,
    index_segments_batch,
    run_semantic_search,
)

api_router = APIRouter()
ws_router = APIRouter()
_setup_lock = threading.Lock()
_login_failures: Dict[str, List[float]] = {}
_login_lock = threading.Lock()
LOGIN_MAX_FAILURES = 10
LOGIN_WINDOW_SEC = 300.0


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
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)):
    ip = request.client.host if request.client else "unknown"
    rate_key = f"{ip}:{payload.email.lower().strip()}"
    _check_login_rate_limit(rate_key)
    user = db.query(User).filter(User.email == payload.email.lower().strip()).first()
    if not user or not verify_password(payload.password, user.password_hash):
        _record_login_failure(rate_key)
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

    user.last_login_at = datetime.now(timezone.utc)
    record_audit_event(
        db,
        action="LOGIN_SUCCESS",
        resource_type="AUTH",
        resource_id=user.id,
        actor=user,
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


@api_router.get("/auth/me", response_model=UserSummary, tags=["Auth"])
def get_me(current_user: User = Depends(get_current_user)):
    return UserSummary.model_validate(current_user)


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
        asr_result = get_asr_adapter().transcribe_file(saved_path, language=lang_arg)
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
        asr_result = get_asr_adapter().transcribe_file(saved_path, language=lang_arg)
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

    if rec.storage_key:
        try:
            get_storage_backend().delete(rec.storage_key)
        except Exception:
            pass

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
    storage = get_storage_backend()
    current_sha256 = storage.compute_sha256(item.storage_key)
    verified = bool(current_sha256 and current_sha256.lower() == item.sha256_checksum.lower())
    db.add(
        EvidenceCustodyEvent(
            evidence_id=item.id,
            actor_id=current_user.id,
            actor_name=current_user.full_name,
            action="CHECKSUM_VERIFIED",
            purpose=f"SHA-256 verification {'passed' if verified else 'FAILED'}.",
            source_or_destination="Evidence Vault",
            checksum_sha256=current_sha256,
        )
    )
    record_audit_event(
        db,
        action="EVIDENCE_VERIFIED",
        resource_type="EVIDENCE",
        resource_id=item.id,
        actor=current_user,
        details={"evidence_code": item.evidence_code, "verified": verified},
        ip_address=request.client.host if request.client else None,
    )
    db.commit()
    return {
        "verified": verified,
        "expected_sha256": item.sha256_checksum,
        "current_sha256": current_sha256,
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "note": (
            "A checksum match establishes file integrity against the recorded checksum; "
            "it does not independently prove authenticity or chain of custody."
        ),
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
    current_user: User = Depends(require_permissions("recordings:view")),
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
):
    """Translate transcript text into English, Kannada, Hindi, Tamil, or Telugu."""
    import json as _json
    import urllib.parse
    import urllib.request

    text = payload.text.strip()
    target = payload.target_lang.strip().lower()
    if target not in SUPPORTED_TRANSLATION_TARGETS:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported target language '{target}'. Supported: {', '.join(sorted(SUPPORTED_TRANSLATION_TARGETS))}",
        )
    if not text:
        return {"translated_text": "", "target_lang": target, "source_language": "und", "text_mode": "TRANSLATION"}

    src_lang = identify_segment_language(text).code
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
            "text_mode": "TRANSLATION",
        }
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Translation service unavailable: {exc}") from exc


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
        asr_res = get_asr_adapter().transcribe_file(tmp_path, language=lang_arg)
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

