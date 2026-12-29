"""Automated Phase 2 & Phase 3 security, RBAC, prison-isolation, and WebSocket tests."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import jwt
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from app.core.config import get_settings
from app.core.database import Base, SessionLocal, engine
from app.core.security import create_access_token, hash_password
from app.db_seed import seed_database
from app.main import app
from app.models.entities import AuditLog, Prison, Recording, Role, User


def _reset_and_seed():
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    seed_database(db)
    db.commit()
    return db


def _ensure_user(db, email: str, role_code: str, prison_id: str | None = None, active: bool = True) -> User:
    user = db.query(User).filter(User.email == email).first()
    role = db.query(Role).filter(Role.code == role_code).first()
    if not user:
        user = User(
            email=email,
            full_name=f"Test {role_code}",
            facility="Test Facility",
            prison_id=prison_id,
            password_hash=hash_password("StrongPass123!"),
            role_id=role.id,
            is_active=active,
        )
        db.add(user)
    else:
        user.role_id = role.id
        user.prison_id = prison_id
        user.is_active = active
    db.commit()
    db.refresh(user)
    return user


def test_readiness_and_security_headers():
    with TestClient(app) as client:
        res = client.get("/api/v1/ready")
        assert res.status_code == 200
        assert res.json()["status"] == "ready"
        assert "X-Request-ID" in res.headers
        assert res.headers.get("X-Content-Type-Options") == "nosniff"
        assert res.headers.get("X-Frame-Options") == "DENY"


def test_jwt_validation_and_disabled_account():
    db = _reset_and_seed()
    try:
        disabled = _ensure_user(db, "disabled@prison360.org", "OFFICER", active=False)
        active = _ensure_user(db, "active_officer@prison360.org", "OFFICER", active=True)
        settings = get_settings()

        expired_token = jwt.encode(
            {
                "sub": active.id,
                "role": "OFFICER",
                "iat": int((datetime.now(timezone.utc) - timedelta(hours=2)).timestamp()),
                "exp": int((datetime.now(timezone.utc) - timedelta(hours=1)).timestamp()),
            },
            settings.secret_key,
            algorithm=settings.jwt_algorithm,
        )
        tampered_token = create_access_token(active.id, "OFFICER") + "tamper"

        with TestClient(app) as client:
            assert client.get("/api/v1/auth/me").status_code == 401
            assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {expired_token}"}).status_code == 401
            assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {tampered_token}"}).status_code == 401

            login_disabled = client.post("/api/v1/auth/login", json={"email": disabled.email, "password": "StrongPass123!"})
            assert login_disabled.status_code == 403
            assert "password_hash" not in login_disabled.text
    finally:
        db.close()


def test_rbac_matrix_and_cross_prison_isolation():
    db = _reset_and_seed()
    try:
        p1 = db.query(Prison).filter(Prison.code == "TST-P1").first()
        if not p1:
            p1 = Prison(code="TST-P1", name="Test Prison 1", location="District A")
            db.add(p1)
        p2 = db.query(Prison).filter(Prison.code == "TST-P2").first()
        if not p2:
            p2 = Prison(code="TST-P2", name="Test Prison 2", location="District B")
            db.add(p2)
        db.commit()
        db.refresh(p1)
        db.refresh(p2)

        rec_officer = _ensure_user(db, "records_only@prison360.org", "RECORDS_OFFICER", prison_id=p1.id)
        auditor = _ensure_user(db, "auditor_ro@prison360.org", "AUDITOR", prison_id=p1.id)
        officer_p2 = _ensure_user(db, "officer_p2@prison360.org", "OFFICER", prison_id=p2.id)

        rec_p1 = db.query(Recording).filter(Recording.reference_code == "REC-TST-ISO1").first()
        if not rec_p1:
            rec_p1 = Recording(
                reference_code="REC-TST-ISO1",
                title="Prison 1 Recording",
                original_filename="p1.wav",
                prison_id=p1.id,
            )
            db.add(rec_p1)
            db.commit()
            db.refresh(rec_p1)

        tok_records = create_access_token(rec_officer.id, "RECORDS_OFFICER")
        tok_auditor = create_access_token(auditor.id, "AUDITOR")
        tok_p2 = create_access_token(officer_p2.id, "OFFICER")

        with TestClient(app) as client:
            # RECORDS_OFFICER cannot access recordings, alerts, or incidents
            assert client.get("/api/v1/recordings", headers={"Authorization": f"Bearer {tok_records}"}).status_code == 403
            assert client.get("/api/v1/alerts", headers={"Authorization": f"Bearer {tok_records}"}).status_code == 403
            assert client.get("/api/v1/incidents", headers={"Authorization": f"Bearer {tok_records}"}).status_code == 403

            # AUDITOR is read-only (cannot upload/mutate)
            assert client.post(
                "/api/v1/recordings/upload",
                headers={"Authorization": f"Bearer {tok_auditor}"},
                files={"file": ("spoof.wav", b"NOT_A_WAV", "audio/wav")},
            ).status_code == 403

            # Cross-prison officer cannot access Prison 1 recording detail
            assert client.get(
                f"/api/v1/recordings/{rec_p1.id}",
                headers={"Authorization": f"Bearer {tok_p2}"},
            ).status_code == 403

            # Invalid translate body returns 422
            assert client.post(
                "/api/v1/translate",
                headers={"Authorization": f"Bearer {tok_auditor}"},
                json={"text": "hello", "target_lang": "fr"},
            ).status_code == 422
    finally:
        db.close()


def test_upload_signature_validation_and_websocket_security():
    db = _reset_and_seed()
    try:
        officer = _ensure_user(db, "mon_officer@prison360.org", "MONITORING_OFFICER")
        rec_officer = _ensure_user(db, "ws_records@prison360.org", "RECORDS_OFFICER")
        tok_mon = create_access_token(officer.id, "MONITORING_OFFICER")
        tok_rec = create_access_token(rec_officer.id, "RECORDS_OFFICER")

        with TestClient(app) as client:
            # Spoofed WAV header rejected with 400
            bad_upload = client.post(
                "/api/v1/recordings/upload",
                headers={"Authorization": f"Bearer {tok_mon}"},
                files={"file": ("fake.wav", b"FAKE_BYTES_12345", "audio/wav")},
            )
            assert bad_upload.status_code == 400

            # WebSocket /ws/alerts rejects unauthenticated (4401)
            try:
                with client.websocket_connect("/api/v1/ws/alerts"):
                    assert False, "Expected 4401"
            except WebSocketDisconnect as exc:
                assert exc.code == 4401

            # WebSocket /ws/alerts rejects RECORDS_OFFICER without alerts:view (4403)
            try:
                with client.websocket_connect(f"/api/v1/ws/alerts?token={tok_rec}"):
                    assert False, "Expected 4403"
            except WebSocketDisconnect as exc:
                assert exc.code == 4403

        # Audit logs exist and never expose password_hash
        logs = db.query(AuditLog).order_by(AuditLog.created_at.desc()).limit(10).all()
        for log in logs:
            assert "StrongPass123!" not in str(log.details)
    finally:
        db.close()
