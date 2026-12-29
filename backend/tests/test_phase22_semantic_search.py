"""Phase 22 automated tests: Multilingual Semantic Intelligence Search, indexing, RBAC, and isolation."""

from __future__ import annotations

import os

import pytest
from fastapi.testclient import TestClient

os.environ["DATABASE_URL"] = "sqlite:///./data/test_phase22_prison360.db"
os.environ["ASR_PROVIDER"] = "unavailable"
os.environ.pop("BOOTSTRAP_ADMIN_EMAIL", None)
os.environ.pop("BOOTSTRAP_ADMIN_PASSWORD", None)

from app.core.config import get_settings  # noqa: E402
from app.core.database import Base, SessionLocal, engine  # noqa: E402
from app.core.security import create_access_token, hash_password  # noqa: E402
from app.main import app  # noqa: E402
from app.models.entities import (  # noqa: E402
    AuditLog,
    Prison,
    Recording,
    Role,
    TranscriptEmbedding,
    User,
)
from app.services.pipeline import analyze_and_persist_segment  # noqa: E402
from app.services.semantic_search import (  # noqa: E402
    index_segments_batch,
    reset_embedding_provider_cache,
)


@pytest.fixture(scope="module")
def client():
    Base.metadata.drop_all(bind=engine)
    with TestClient(app) as c:
        yield c


def _tok(u: User) -> str:
    return create_access_token(u.id, u.role.code)


@pytest.fixture(scope="module")
def p22_data(client):
    db = SessionLocal()
    try:
        p1 = Prison(code="P22-A", name="P22 Prison A", location="BLR")
        p2 = Prison(code="P22-B", name="P22 Prison B", location="MYS")
        db.add_all([p1, p2])
        db.flush()

        def _u(email: str, name: str, role_code: str, prison_id: str | None) -> User:
            role = db.query(Role).filter(Role.code == role_code).first()
            u = User(
                email=email,
                full_name=name,
                password_hash=hash_password("StrongPass@2026"),
                role_id=role.id,
                prison_id=prison_id,
                is_active=True,
            )
            db.add(u)
            db.flush()
            return u

        officer_p1 = _u("p22_off1@prison360.local", "P22 Officer 1", "OFFICER", p1.id)
        officer_p2 = _u("p22_off2@prison360.local", "P22 Officer 2", "OFFICER", p2.id)
        records_p1 = _u("p22_rec1@prison360.local", "P22 Records 1", "RECORDS_OFFICER", p1.id)
        admin_u = _u("p22_adm@prison360.local", "P22 Admin", "ADMIN", None)

        rec1 = Recording(
            reference_code="REC-P22-001",
            title="P22 Multilingual Call A",
            original_filename="p22_a.wav",
            content_type="audio/wav",
            file_size_bytes=1024,
            duration_seconds=15.0,
            integrity_hash_sha256="b" * 64,
            prison_id=p1.id,
            consent_status="RECORDED_NOTICE",
            processing_status="COMPLETED",
        )
        rec2 = Recording(
            reference_code="REC-P22-002",
            title="P22 Prison B Call",
            original_filename="p22_b.wav",
            content_type="audio/wav",
            file_size_bytes=1024,
            duration_seconds=10.0,
            integrity_hash_sha256="c" * 64,
            prison_id=p2.id,
            consent_status="RECORDED_NOTICE",
            processing_status="COMPLETED",
        )
        db.add_all([rec1, rec2])
        db.flush()

        s_kn, _, _, _ = analyze_and_persist_segment(
            db,
            text="ಜೈಲಿನಿಂದ ತಪ್ಪಿಸಿಕೊಳ್ಳಲು ರಾತ್ರಿ ಗೇಟ್ ಬಳಿ ಬಾ",
            start_time_sec=0.0,
            end_time_sec=5.0,
            speaker_label="Speaker 1",
            recording=rec1,
        )
        s_hi, _, _, _ = analyze_and_persist_segment(
            db,
            text="दीवार के पास मोबाइल फोन छुपा कर अंदर लाओ",
            start_time_sec=5.0,
            end_time_sec=10.0,
            speaker_label="Speaker 2",
            recording=rec1,
        )
        s_en_p2, _, _, _ = analyze_and_persist_segment(
            db,
            text="We will escape tonight over the back wall",
            start_time_sec=0.0,
            end_time_sec=5.0,
            speaker_label="Speaker 1",
            recording=rec2,
        )
        db.commit()

        return {
            "officer_p1_tok": _tok(officer_p1),
            "officer_p2_tok": _tok(officer_p2),
            "records_p1_tok": _tok(records_p1),
            "admin_tok": _tok(admin_u),
            "rec1_id": rec1.id,
            "rec2_id": rec2.id,
            "p1_id": p1.id,
            "p2_id": p2.id,
            "s_kn_id": s_kn.id,
            "s_hi_id": s_hi.id,
            "s_en_p2_id": s_en_p2.id,
        }
    finally:
        db.close()


def test_embedding_generation_and_deduplication(client, p22_data):
    r = client.post(
        "/api/v1/search/reindex",
        headers={"Authorization": f"Bearer {p22_data['admin_tok']}"},
        json={"reindex": False},
    )
    assert r.status_code == 200, r.text
    job = r.json()
    assert job["status"] == "COMPLETED"
    assert job["processed_segments"] >= 3
    assert job["failed_segments"] == 0

    # Running index again without reindex=True must skip unchanged segments (processed=0)
    r2 = client.post(
        "/api/v1/search/reindex",
        headers={"Authorization": f"Bearer {p22_data['admin_tok']}"},
        json={"reindex": False},
    )
    assert r2.status_code == 200
    assert r2.json()["processed_segments"] == 0

    st = client.get("/api/v1/search/status", headers={"Authorization": f"Bearer {p22_data['officer_p1_tok']}"})
    assert st.status_code == 200
    assert st.json()["indexed_segments"] >= 3


def test_multilingual_semantic_and_hybrid_search(client, p22_data):
    # English query retrieving Kannada escape passage via cross-lingual concept embeddings
    r = client.post(
        "/api/v1/search/semantic",
        headers={"Authorization": f"Bearer {p22_data['officer_p1_tok']}"},
        json={"query": "escape plan gate", "mode": "semantic", "similarity_threshold": 0.2},
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["total"] >= 1
    seg_ids = [item["segment_id"] for item in body["results"]]
    assert p22_data["s_kn_id"] in seg_ids
    # Prison B segment must NOT appear for Prison A officer
    assert p22_data["s_en_p2_id"] not in seg_ids

    # Language filter + hybrid mode
    r_hi = client.post(
        "/api/v1/search/semantic",
        headers={"Authorization": f"Bearer {p22_data['officer_p1_tok']}"},
        json={"query": "smuggle mobile phone", "mode": "hybrid", "language_filter": "hi", "similarity_threshold": 0.15},
    )
    assert r_hi.status_code == 200
    hi_ids = [item["segment_id"] for item in r_hi.json()["results"]]
    assert p22_data["s_hi_id"] in hi_ids
    assert p22_data["s_kn_id"] not in hi_ids


def test_search_rbac_cross_prison_and_privacy_audit(client, p22_data):
    # Unauthenticated -> 401
    assert client.post("/api/v1/search/semantic", json={"query": "escape"}).status_code == 401
    # RECORDS_OFFICER lacks recordings:view -> 403
    assert (
        client.post(
            "/api/v1/search/semantic",
            headers={"Authorization": f"Bearer {p22_data['records_p1_tok']}"},
            json={"query": "escape"},
        ).status_code
        == 403
    )
    # Cross-prison prison_id override attempt -> 403
    assert (
        client.post(
            "/api/v1/search/semantic",
            headers={"Authorization": f"Bearer {p22_data['officer_p1_tok']}"},
            json={"query": "escape", "prison_id": p22_data["p2_id"]},
        ).status_code
        == 403
    )
    # Audit log must NOT store raw free-text query string
    db = SessionLocal()
    try:
        secret_phrase = "unique_sensitive_query_phrase_991"
        client.post(
            "/api/v1/search/semantic",
            headers={"Authorization": f"Bearer {p22_data['officer_p1_tok']}"},
            json={"query": secret_phrase, "mode": "keyword"},
        )
        last_audit = (
            db.query(AuditLog)
            .filter(AuditLog.action == "SEMANTIC_SEARCH_EXECUTED")
            .order_by(AuditLog.created_at.desc())
            .first()
        )
        assert last_audit is not None
        assert secret_phrase not in str(last_audit.details)
    finally:
        db.close()


def test_disabled_search_missing_model_and_failed_recovery(client, p22_data):
    settings = get_settings()
    orig_enabled = settings.semantic_search_enabled
    orig_model = settings.embedding_model
    try:
        # 1. Disabled search -> 503
        settings.semantic_search_enabled = False
        r_dis = client.post(
            "/api/v1/search/semantic",
            headers={"Authorization": f"Bearer {p22_data['officer_p1_tok']}"},
            json={"query": "escape", "mode": "semantic"},
        )
        assert r_dis.status_code == 503

        # 2. Missing uncached HF model -> 503 (never auto-downloads)
        settings.semantic_search_enabled = True
        settings.embedding_model = "nonexistent/uncached-hf-model-xyz"
        reset_embedding_provider_cache()
        r_miss = client.post(
            "/api/v1/search/semantic",
            headers={"Authorization": f"Bearer {p22_data['officer_p1_tok']}"},
            json={"query": "escape", "mode": "semantic"},
        )
        assert r_miss.status_code == 503
    finally:
        settings.semantic_search_enabled = orig_enabled
        settings.embedding_model = orig_model
        reset_embedding_provider_cache()

    # 3. Failed embedding recovery: mark one FAILED then re-index
    db = SessionLocal()
    try:
        emb = db.query(TranscriptEmbedding).filter(TranscriptEmbedding.segment_id == p22_data["s_kn_id"]).first()
        emb.status = "FAILED"
        emb.embedding_vector = None
        db.commit()
        job = index_segments_batch(db, reindex=False)
        assert job.status == "COMPLETED"
        db.refresh(emb)
        assert emb.status == "COMPLETED"
        assert emb.embedding_vector is not None
    finally:
        db.close()
