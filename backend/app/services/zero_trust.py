"""Zero-Trust Security Layer: RFC 6238 TOTP MFA, Sessions, Refresh Rotation & Security Events."""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import struct
import time
import urllib.parse
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

from cryptography.fernet import Fernet
from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.entities import (
    AuthenticationAttempt,
    ReauthenticationRecord,
    RecoveryCode,
    RefreshTokenFamily,
    SecurityEvent,
    User,
    UserMfaSetting,
    UserSession,
)


def _fernet() -> Fernet:
    key_bytes = hashlib.sha256(get_settings().secret_key.encode("utf-8")).digest()
    return Fernet(base64.urlsafe_b64encode(key_bytes))


def encrypt_totp_secret(secret_b32: str) -> str:
    return _fernet().encrypt(secret_b32.encode("utf-8")).decode("utf-8")


def decrypt_totp_secret(encrypted: str) -> str:
    return _fernet().decrypt(encrypted.encode("utf-8")).decode("utf-8")


def generate_totp_secret() -> str:
    return base64.b32encode(secrets.token_bytes(20)).decode("ascii").rstrip("=")


def compute_totp(secret_b32: str, for_time: Optional[int] = None, step: int = 30, digits: int = 6) -> str:
    padded = secret_b32.upper() + "=" * ((8 - len(secret_b32) % 8) % 8)
    key = base64.b32decode(padded, casefold=True)
    counter = int((for_time if for_time is not None else time.time()) // step)
    msg = struct.pack(">Q", counter)
    digest = hmac.new(key, msg, hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    code_int = (struct.unpack(">I", digest[offset : offset + 4])[0] & 0x7FFFFFFF) % (10**digits)
    return str(code_int).zfill(digits)


def verify_totp_code(secret_b32: str, otp: str, window: int = 1) -> bool:
    clean = (otp or "").strip()
    if not clean.isdigit() or len(clean) != 6:
        return False
    now = int(time.time())
    for delta in range(-window, window + 1):
        if hmac.compare_digest(compute_totp(secret_b32, for_time=now + delta * 30), clean):
            return True
    return False


def build_otpauth_uri(email: str, secret_b32: str, issuer: str = "PRISON360") -> str:
    label = urllib.parse.quote(f"{issuer}:{email}")
    return f"otpauth://totp/{label}?secret={secret_b32}&issuer={urllib.parse.quote(issuer)}&algorithm=SHA1&digits=6&period=30"


def hash_token_or_code(value: str) -> str:
    return hashlib.sha256(value.strip().encode("utf-8")).hexdigest()


def generate_recovery_codes(db: Session, user_id: str, count: int = 8) -> List[str]:
    """Replace existing recovery codes with fresh single-use SHA-256 hashed codes."""
    db.query(RecoveryCode).filter(RecoveryCode.user_id == user_id).delete()
    plain_codes: List[str] = []
    for _ in range(count):
        raw = f"{secrets.token_hex(2).upper()}-{secrets.token_hex(2).upper()}-{secrets.token_hex(2).upper()}"
        plain_codes.append(raw)
        db.add(RecoveryCode(user_id=user_id, code_hash=hash_token_or_code(raw)))
    db.flush()
    return plain_codes


def consume_recovery_code(db: Session, user_id: str, code: str) -> bool:
    h = hash_token_or_code((code or "").upper())
    row = (
        db.query(RecoveryCode)
        .filter(RecoveryCode.user_id == user_id, RecoveryCode.code_hash == h, RecoveryCode.used_at.is_(None))
        .first()
    )
    if not row:
        return False
    row.used_at = datetime.now(timezone.utc)
    db.flush()
    return True


def coarse_ip(ip: Optional[str]) -> str:
    if not ip:
        return "unknown"
    if "." in ip:
        parts = ip.split(".")
        return ".".join(parts[:3]) + ".0/24" if len(parts) == 4 else ip
    return ip[:24]


def record_security_event(
    db: Session,
    *,
    event_type: str,
    severity: str = "MEDIUM",
    user_id: Optional[str] = None,
    ip: Optional[str] = None,
    details: Optional[Dict[str, Any]] = None,
) -> SecurityEvent:
    ev = SecurityEvent(
        event_type=event_type,
        severity=severity,
        user_id=user_id,
        coarse_network=coarse_ip(ip),
        details=details or {},
    )
    db.add(ev)
    db.flush()
    return ev


def record_auth_attempt(
    db: Session,
    *,
    email: str,
    ip: Optional[str],
    success: bool,
    failure_reason: str = "",
) -> None:
    db.add(
        AuthenticationAttempt(
            email_hash=hash_token_or_code(email.lower().strip()),
            coarse_network=coarse_ip(ip),
            success=success,
            failure_reason=failure_reason,
        )
    )
    db.flush()


def create_user_session_and_refresh(
    db: Session,
    *,
    user: User,
    device_summary: str,
    ip: Optional[str],
) -> Tuple[UserSession, str]:
    settings = get_settings()
    now = datetime.now(timezone.utc)
    sess = UserSession(
        user_id=user.id,
        status="ACTIVE",
        device_summary=(device_summary or "Web Browser")[:155],
        coarse_network=coarse_ip(ip),
        last_activity_at=now,
        expires_at=now + timedelta(days=settings.refresh_token_ttl_days),
    )
    db.add(sess)
    db.flush()

    raw_refresh = secrets.token_urlsafe(48)
    fam_id = str(uuid.uuid4())
    db.add(
        RefreshTokenFamily(
            family_id=fam_id,
            session_id=sess.id,
            user_id=user.id,
            token_hash=hash_token_or_code(raw_refresh),
            expires_at=sess.expires_at,
        )
    )
    db.flush()
    return sess, raw_refresh


def rotate_refresh_token(db: Session, raw_refresh: str, ip: Optional[str]) -> Tuple[User, UserSession, str]:
    """Rotate refresh token; revoke entire family & session on reuse detection."""
    tok_hash = hash_token_or_code(raw_refresh)
    rec = db.query(RefreshTokenFamily).filter(RefreshTokenFamily.token_hash == tok_hash).first()
    if not rec:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid refresh token.")

    now = datetime.now(timezone.utc)
    # Reuse or revoked token detection!
    if rec.used_at is not None or rec.is_revoked:
        db.query(RefreshTokenFamily).filter(RefreshTokenFamily.family_id == rec.family_id).update({"is_revoked": True})
        sess = db.query(UserSession).filter(UserSession.id == rec.session_id).first()
        if sess and sess.status == "ACTIVE":
            sess.status = "REVOKED"
            sess.revoked_at = now
            sess.revocation_reason = "REFRESH_TOKEN_REUSE_DETECTED"
        record_security_event(
            db,
            event_type="REFRESH_TOKEN_REUSE_DETECTED",
            severity="CRITICAL",
            user_id=rec.user_id,
            ip=ip,
            details={"family_id": rec.family_id, "session_id": rec.session_id},
        )
        db.commit()
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh token reuse detected; session revoked.")

    exp = rec.expires_at if rec.expires_at.tzinfo else rec.expires_at.replace(tzinfo=timezone.utc)
    if exp < now:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh token expired.")

    sess = db.query(UserSession).filter(UserSession.id == rec.session_id).first()
    if not sess or sess.status != "ACTIVE":
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Session is no longer active.")

    user = db.query(User).filter(User.id == rec.user_id, User.is_active == True).first()  # noqa: E712
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User account unavailable.")

    rec.used_at = now
    sess.last_activity_at = now
    new_raw = secrets.token_urlsafe(48)
    db.add(
        RefreshTokenFamily(
            family_id=rec.family_id,
            session_id=sess.id,
            user_id=user.id,
            token_hash=hash_token_or_code(new_raw),
            expires_at=sess.expires_at,
        )
    )
    db.flush()
    return user, sess, new_raw


def revoke_session(db: Session, sess: UserSession, reason: str) -> None:
    now = datetime.now(timezone.utc)
    sess.status = "REVOKED"
    sess.revoked_at = now
    sess.revocation_reason = reason
    db.query(RefreshTokenFamily).filter(RefreshTokenFamily.session_id == sess.id).update({"is_revoked": True})
    db.flush()


def record_reauthentication(db: Session, user_id: str, method: str) -> ReauthenticationRecord:
    settings = get_settings()
    now = datetime.now(timezone.utc)
    rec = ReauthenticationRecord(
        user_id=user_id,
        method=method,
        verified_at=now,
        expires_at=now + timedelta(minutes=settings.reauthentication_window_minutes),
    )
    db.add(rec)
    db.flush()
    return rec


def has_recent_reauthentication(db: Session, user_id: str) -> bool:
    now = datetime.now(timezone.utc)
    rec = (
        db.query(ReauthenticationRecord)
        .filter(ReauthenticationRecord.user_id == user_id)
        .order_by(ReauthenticationRecord.verified_at.desc())
        .first()
    )
    if not rec:
        return False
    exp = rec.expires_at if rec.expires_at.tzinfo else rec.expires_at.replace(tzinfo=timezone.utc)
    return exp >= now
