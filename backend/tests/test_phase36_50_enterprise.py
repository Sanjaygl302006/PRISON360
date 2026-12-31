"""Phases 36-50 Enterprise Upgrade automated integration tests."""

from __future__ import annotations

import io
import os
import wave

import pytest
from fastapi.testclient import TestClient

os.environ["DATABASE_URL"] = "sqlite:///./data/test_phase36_50_prison360.db"
os.environ["ASR_PROVIDER"] = "unavailable"
os.environ.pop("BOOTSTRAP_ADMIN_EMAIL", None)
os.environ.pop("BOOTSTRAP_ADMIN_PASSWORD", None)

from app.core.database import Base, SessionLocal, engine  # noqa: E402
from app.core.security import create_access_token, hash_password  # noqa: E402
from app.main import app  # noqa: E402
from app.models.entities import Prison, Recording, Role, TranscriptSegment, User  # noqa: E402


def _make_wav_bytes() -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(16000)
        wf.writeframes(b"\x10\x05" * 16000)
    return buf.getvalue()


@pytest.fixture(scope="module")
def client():
    Base.metadata.drop_all(bind=engine)
    with TestClient(app) as c:
        yield c
    Base.metadata.drop_all(bind=engine)


@pytest.fixture(scope="module")
def ent_ctx(client):
    db = SessionLocal()
    try:
        r_admin = db.query(Role).filter(Role.code == "ADMIN").first()
        if not r_admin:
            r_admin = Role(code="ADMIN", name="ADMIN", permissions=["*"])
            db.add(r_admin)
            db.flush()
        r_off = db.query(Role).filter(Role.code == "OFFICER").first()
        if not r_off:
            r_off = Role(code="OFFICER", name="OFFICER", permissions=["recordings:view", "recordings:upload"])
            db.add(r_off)
            db.flush()

        p_a = Prison(code="KA-BLR-ENT", name="Bengaluru Central ENT", location="Bengaluru")
        db.add(p_a)
        db.flush()

        admin = User(
            email="admin.ent@prison360.gov.in",
            full_name="Enterprise Admin",
            password_hash=hash_password("StrongPass@2026"),
            role_id=r_admin.id,
            is_active=True,
        )
        off = User(
            email="off.ent@prison360.gov.in",
            full_name="Enterprise Officer",
            password_hash=hash_password("StrongPass@2026"),
            role_id=r_off.id,
            prison_id=p_a.id,
            is_active=True,
        )
        db.add_all([admin, off])
        db.flush()

        h_admin = {"Authorization": f"Bearer {create_access_token(admin.id, r_admin.code)}"}
        h_off = {"Authorization": f"Bearer {create_access_token(off.id, r_off.code)}"}
        db.commit()

        up = client.post(
            "/api/v1/recordings/upload",
            headers=h_admin,
            data={"prison_id": p_a.id, "notes": "Enterprise test audio"},
            files={"file": ("ent_test.wav", _make_wav_bytes(), "audio/wav")},
        )
        assert up.status_code in (200, 201), up.text
        rec_id = up.json()["id"]

        db.add(
            TranscriptSegment(
                recording_id=rec_id,
                speaker_label="Speaker 1",
                start_time_sec=0.0,
                end_time_sec=2.5,
                language_code="en",
                text="I am worried about my family visit at court tomorrow.",
                asr_confidence=0.88,
            )
        )
        db.commit()
        return {"rec_id": rec_id, "h_admin": h_admin, "h_off": h_off}
    finally:
        db.close()


def test_audio_quality_duplicates_graph_timeline_and_summary(client, ent_ctx):
    rec_id = ent_ctx["rec_id"]
    h_admin = ent_ctx["h_admin"]

    aq = client.post(f"/api/v1/recordings/{rec_id}/audio-quality", headers=h_admin)
    assert aq.status_code == 200, aq.text
    assert aq.json()["sample_rate_hz"] == 16000

    dup = client.get(f"/api/v1/recordings/{rec_id}/duplicates", headers=h_admin)
    assert dup.status_code == 200
    assert dup.json()["status"] in {"UNIQUE", "EXACT_MATCH"}

    kg = client.post(f"/api/v1/recordings/{rec_id}/knowledge-graph", headers=h_admin)
    assert kg.status_code == 200
    assert len(kg.json()["nodes"]) >= 2
    assert len(kg.json()["edges"]) >= 1

    tl = client.get(f"/api/v1/recordings/{rec_id}/timeline", headers=h_admin)
    assert tl.status_code == 200
    assert len(tl.json()["events"]) >= 2

    sm = client.post(f"/api/v1/recordings/{rec_id}/summary", headers=h_admin, json={"language": "en"})
    assert sm.status_code == 200
    assert sm.json()["status"] == "DRAFT"
    assert len(sm.json()["source_citations"]) >= 1


def test_nl_search_tasks_offline_simulator_models_quality_and_training(client, ent_ctx):
    h_admin = ent_ctx["h_admin"]
    h_off = ent_ctx["h_off"]

    srch = client.post("/api/v1/search/assistant", headers=h_off, json={"query": "Show recordings from the previous week"})
    assert srch.status_code == 200
    assert srch.json()["understood"] is True

    tsk = client.post("/api/v1/tasks", headers=h_off, json={"title": "Verify Tamil transcript", "category": "TRANSCRIPT_VERIFICATION"})
    assert tsk.status_code == 201
    assert len(client.get("/api/v1/tasks", headers=h_off).json()) >= 1

    sync1 = client.post("/api/v1/offline/sync", headers=h_off, json={"idempotency_key": "sync-k1", "payload": {"note": "offline edit"}})
    sync2 = client.post("/api/v1/offline/sync", headers=h_off, json={"idempotency_key": "sync-k1", "payload": {"note": "offline edit"}})
    assert sync1.status_code == 200 and sync1.json()["deduplicated"] is False
    assert sync2.status_code == 200 and sync2.json()["deduplicated"] is True

    # Non-admin blocked from admin endpoints
    assert client.post("/api/v1/admin/permissions/simulate", headers=h_off, json={"role_code": "OFFICER"}).status_code == 403

    sim = client.post("/api/v1/admin/permissions/simulate", headers=h_admin, json={"role_code": "AUDITOR"})
    assert sim.status_code == 200
    assert sim.json()["self_approval_blocked"] is True
    assert sim.json()["effective_capabilities"]["read_only_enforced"] is True

    ev = client.post("/api/v1/admin/models/evaluate", headers=h_admin)
    assert ev.status_code == 200
    assert ev.json()["accuracy"] >= 0.9

    dq = client.post("/api/v1/admin/data-quality/scan", headers=h_admin)
    assert dq.status_code == 200

    sec = client.get("/api/v1/admin/security-incidents", headers=h_admin)
    assert sec.status_code == 200

    trn = client.get("/api/v1/training/scenarios", headers=h_off)
    assert trn.status_code == 200
    scenarios = trn.json()
    assert len(scenarios) >= 2
    assert all(s["data_classification"] == "TRAINING_DATA" for s in scenarios)
    sess = client.post("/api/v1/training/sessions", headers=h_off, json={"scenario_id": scenarios[0]["id"], "submitted_response": "Normal conversation, no alert."})
    assert sess.status_code == 201
    assert sess.json()["data_classification"] == "TRAINING_DATA"

    # AI & Translation Provider API Key Vault (admin-only, encrypted, masked)
    assert client.get("/api/v1/admin/ai-providers", headers=h_off).status_code == 403
    save_p = client.post(
        "/api/v1/admin/ai-providers",
        headers=h_admin,
        json={"provider": "gemini", "api_key": "AIzaSySecretTestKey123456", "use_for_translation": True, "use_for_detection": True},
    )
    assert save_p.status_code == 200
    gem = next(p for p in save_p.json() if p["provider"] == "gemini")
    assert gem["configured"] is True
    assert gem["masked_key"] == "AIza...3456"
    assert "AIzaSySecretTestKey123456" not in str(save_p.json())

    clr = client.post("/api/v1/admin/ai-providers", headers=h_admin, json={"provider": "gemini", "clear_key": True})
    assert clr.status_code == 200
    gem_clr = next(p for p in clr.json() if p["provider"] == "gemini")
    assert gem_clr["configured"] is False
