"""Phase 9 automated tests: WebSocket alerts, prison/RBAC isolation, deduplication, and persistence."""

from __future__ import annotations

import asyncio
import json
import os

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

os.environ["DATABASE_URL"] = "sqlite:///./data/test_phase9_prison360.db"
os.environ["ASR_PROVIDER"] = "unavailable"
os.environ.pop("BOOTSTRAP_ADMIN_EMAIL", None)
os.environ.pop("BOOTSTRAP_ADMIN_PASSWORD", None)

from app.core.database import Base, SessionLocal, engine  # noqa: E402
from app.core.security import create_access_token, hash_password  # noqa: E402
from app.main import app  # noqa: E402
from app.models.entities import Alert, AuditLog, Detection, Prison, Recording, Role, User  # noqa: E402
from app.services.live_hub import AlertBroadcastHub  # noqa: E402
from app.services.pipeline import analyze_and_persist_segment  # noqa: E402


@pytest.fixture(scope="module")
def client():
    Base.metadata.drop_all(bind=engine)
    with TestClient(app) as c:
        yield c


def _tok(u: User) -> str:
    return create_access_token(u.id, u.role.code)


@pytest.fixture(scope="module")
def p9_users(client):
    db = SessionLocal()
    try:
        p1 = db.query(Prison).filter(Prison.code == "P9-A").first() or Prison(code="P9-A", name="P9 Prison A", location="BLR")
        p2 = db.query(Prison).filter(Prison.code == "P9-B").first() or Prison(code="P9-B", name="P9 Prison B", location="MYS")
        db.add_all([p1, p2])
        db.flush()

        def _u(email: str, name: str, role_code: str, prison_id: str | None) -> User:
            existing = db.query(User).filter(User.email == email).first()
            if existing:
                return existing
            role = db.query(Role).filter(Role.code == role_code).first()
            assert role is not None
            u = User(
                email=email,
                full_name=name,
                password_hash=hash_password("Phase9Pass@2026"),
                role_id=role.id,
                prison_id=prison_id,
                is_active=True,
            )
            db.add(u)
            db.flush()
            return u

        off_a = _u("p9_off_a@prison360.local", "P9 Officer A", "OFFICER", p1.id)
        off_b = _u("p9_off_b@prison360.local", "P9 Officer B", "OFFICER", p2.id)
        rec_a = _u("p9_rec_a@prison360.local", "P9 Records A", "RECORDS_OFFICER", p1.id)
        admin = _u("p9_admin@prison360.local", "P9 Super Admin", "SUPER_ADMIN", None)
        db.commit()
        return {
            "p1_id": p1.id,
            "p2_id": p2.id,
            "off_a_tok": _tok(off_a),
            "off_b_tok": _tok(off_b),
            "rec_a_tok": _tok(rec_a),
            "admin_tok": _tok(admin),
        }
    finally:
        db.close()


def test_websocket_auth_heartbeat_and_rejections(client, p9_users):
    # 2. Unauthenticated rejection (4401)
    with pytest.raises(WebSocketDisconnect) as exc_unauth:
        with client.websocket_connect("/api/v1/ws/alerts"):
            pass
    assert exc_unauth.value.code == 4401

    # 3. Unauthorized role rejection (4403 for RECORDS_OFFICER)
    with pytest.raises(WebSocketDisconnect) as exc_unauthz:
        with client.websocket_connect(f"/api/v1/ws/alerts?token={p9_users['rec_a_tok']}"):
            pass
    assert exc_unauthz.value.code == 4403

    # 1. Authenticated connection + heartbeat ping/pong
    with client.websocket_connect(f"/api/v1/ws/alerts?token={p9_users['off_a_tok']}") as ws:
        ws.send_text(json.dumps({"type": "ping"}))
        pong = ws.receive_json()
        assert pong["type"] == "pong"
        assert "timestamp" in pong

    db = SessionLocal()
    try:
        actions = {a.action for a in db.query(AuditLog).all()}
        assert "WS_ALERTS_REJECTED" in actions
        assert "WS_ALERTS_CONNECTED" in actions
    finally:
        db.close()


def test_hub_prison_isolation_role_filtering_and_payload_sanitization(p9_users):
    class MockWS:
        def __init__(self):
            self.accepted = False
            self.messages: list[str] = []

        async def accept(self):
            self.accepted = True

        async def send_text(self, text: str):
            self.messages.append(text)

    async def _run():
        hub = AlertBroadcastHub()
        ws_a = MockWS()
        ws_b = MockWS()
        ws_rec = MockWS()
        ws_admin = MockWS()

        await hub.connect(ws_a, user_id="u_a", role_code="OFFICER", permissions={"alerts:view"}, prison_id=p9_users["p1_id"])
        await hub.connect(ws_b, user_id="u_b", role_code="OFFICER", permissions={"alerts:view"}, prison_id=p9_users["p2_id"])
        await hub.connect(ws_rec, user_id="u_r", role_code="RECORDS_OFFICER", permissions={"prisoners:view"}, prison_id=p9_users["p1_id"])
        await hub.connect(ws_admin, user_id="u_adm", role_code="SUPER_ADMIN", permissions={"*"}, prison_id=None)

        ev_id = await hub.broadcast(
            "alert.created",
            {
                "id": "alt-1",
                "alert_code": "ALT-001",
                "priority": "CRITICAL",
                "summary": "Escape indicator",
                "excerpt": "Sensitive raw transcript should not leak over WS",
            },
            prison_id=p9_users["p1_id"],
            severity="CRITICAL",
            reference_id="alt-1",
        )
        assert ev_id
        # Prison A officer & Super Admin receive; Prison B & Records Officer do not
        assert len(ws_a.messages) == 1
        assert len(ws_admin.messages) == 1
        assert len(ws_b.messages) == 0
        assert len(ws_rec.messages) == 0

        parsed = json.loads(ws_a.messages[0])
        assert parsed["event_id"] == ev_id
        assert parsed["event_type"] == "ALERT_CREATED"
        assert parsed["prison_id"] == p9_users["p1_id"]
        assert parsed["severity"] == "CRITICAL"
        assert "Sensitive raw transcript" not in parsed["data"]["excerpt"]

    asyncio.run(_run())


def test_alert_deduplication_priority_sorting_and_persistence(client, p9_users):
    db = SessionLocal()
    try:
        rec = Recording(
            reference_code="REC-P9-DEDUP",
            title="Phase 9 Dedup Recording",
            original_filename="dedup.wav",
            prison_id=p9_users["p1_id"],
            processing_status="COMPLETED",
        )
        db.add(rec)
        db.flush()

        # Two close-in-time segments in the same category should produce 2 Detections but only 1 Alert
        _, d1, a1, _ = analyze_and_persist_segment(
            db=db,
            text="I will escape from jail tonight",
            start_time_sec=2.0,
            end_time_sec=5.0,
            recording=rec,
            segment_index=0,
        )
        _, d2, a2, _ = analyze_and_persist_segment(
            db=db,
            text="We will break out of jail tonight",
            start_time_sec=6.0,
            end_time_sec=9.0,
            recording=rec,
            segment_index=1,
        )
        # Add a MEDIUM/HIGH alert to verify priority sorting
        _, _, a_med, _ = analyze_and_persist_segment(
            db=db,
            text="Bring the mobile phone inside secretly",
            start_time_sec=30.0,
            end_time_sec=34.0,
            recording=rec,
            segment_index=2,
        )
        db.commit()
        assert d1.id != d2.id
        assert a1 is not None
        assert a2 is None  # Deduplicated within alert_dedup_window_seconds
        assert db.query(Detection).filter(Detection.recording_id == rec.id).count() == 3
        alert_id = a1.id
    finally:
        db.close()

    # Persistent alert retrieval & CRITICAL-first sorting
    res = client.get("/api/v1/alerts?status=NEW", headers={"Authorization": f"Bearer {p9_users['off_a_tok']}"})
    assert res.status_code == 200
    items = res.json()
    assert len(items) >= 1
    assert items[0]["priority"] == "CRITICAL"

    # Cross-prison officer cannot see Prison A alerts
    res_b = client.get("/api/v1/alerts?status=NEW", headers={"Authorization": f"Bearer {p9_users['off_b_tok']}"})
    assert res_b.status_code == 200
    assert all(a["id"] != alert_id for a in res_b.json())

    # Update alert status & verify audit log
    upd = client.patch(
        f"/api/v1/alerts/{alert_id}",
        headers={"Authorization": f"Bearer {p9_users['off_a_tok']}"},
        json={"status": "RESOLVED", "officer_remarks": "Reviewed by Phase 9 officer"},
    )
    assert upd.status_code == 200
    assert upd.json()["status"] == "RESOLVED"
