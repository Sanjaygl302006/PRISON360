"""Phase 12 automated tests: transcript search, prison isolation, manual corrections, and translation."""

from __future__ import annotations

import io
import json
import os

import pytest
from fastapi.testclient import TestClient

os.environ["DATABASE_URL"] = "sqlite:///./data/test_phase12_prison360.db"
os.environ["ASR_PROVIDER"] = "unavailable"
os.environ.pop("BOOTSTRAP_ADMIN_EMAIL", None)
os.environ.pop("BOOTSTRAP_ADMIN_PASSWORD", None)

from app.core.database import Base, SessionLocal, engine  # noqa: E402
from app.core.security import create_access_token, hash_password  # noqa: E402
from app.main import app  # noqa: E402
from app.models.entities import AuditLog, Prison, Recording, Role, TranscriptSegment, User  # noqa: E402
from app.services.pipeline import analyze_and_persist_segment  # noqa: E402


@pytest.fixture(scope="module")
def client():
    Base.metadata.drop_all(bind=engine)
    with TestClient(app) as c:
        yield c


def _tok(u: User) -> str:
    return create_access_token(u.id, u.role.code)


@pytest.fixture(scope="module")
def p12_data(client):
    db = SessionLocal()
    try:
        p1 = db.query(Prison).filter(Prison.code == "P12-A").first() or Prison(code="P12-A", name="P12 Prison A", location="BLR")
        p2 = db.query(Prison).filter(Prison.code == "P12-B").first() or Prison(code="P12-B", name="P12 Prison B", location="MYS")
        db.add_all([p1, p2])
        db.flush()

        def _u(email: str, name: str, role_code: str, prison_id: str | None) -> User:
            ex = db.query(User).filter(User.email == email).first()
            if ex:
                return ex
            role = db.query(Role).filter(Role.code == role_code).first()
            assert role is not None
            u = User(
                email=email,
                full_name=name,
                password_hash=hash_password("Phase12Pass@2026"),
                role_id=role.id,
                prison_id=prison_id,
                is_active=True,
            )
            db.add(u)
            db.flush()
            return u

        off_a = _u("p12_off_a@prison360.local", "P12 Officer A", "OFFICER", p1.id)
        off_b = _u("p12_off_b@prison360.local", "P12 Officer B", "OFFICER", p2.id)
        aud_a = _u("p12_aud_a@prison360.local", "P12 Auditor A", "AUDITOR", p1.id)
        rec_a = _u("p12_rec_a@prison360.local", "P12 Records A", "RECORDS_OFFICER", p1.id)

        r1 = Recording(
            reference_code="REC-P12-A1",
            title="P12 Kannada Call",
            original_filename="p12_kn.wav",
            prison_id=p1.id,
            processing_status="COMPLETED",
        )
        r2 = Recording(
            reference_code="REC-P12-B1",
            title="P12 Prison B Call",
            original_filename="p12_b.wav",
            prison_id=p2.id,
            processing_status="COMPLETED",
        )
        db.add_all([r1, r2])
        db.flush()

        s1, _, _, _ = analyze_and_persist_segment(
            db=db,
            text="ನಮಸ್ಕಾರ ನಾಳೆ ಮನೆಗೆ ಬನ್ನಿ",
            start_time_sec=1.0,
            end_time_sec=4.0,
            speaker_label="Speaker 1",
            recording=r1,
            segment_index=0,
        )
        s2, _, _, _ = analyze_and_persist_segment(
            db=db,
            text="Prison B secret segment",
            start_time_sec=2.0,
            end_time_sec=5.0,
            speaker_label="Speaker 2",
            recording=r2,
            segment_index=0,
        )
        db.commit()
        return {
            "off_a": {"Authorization": f"Bearer {_tok(off_a)}"},
            "off_b": {"Authorization": f"Bearer {_tok(off_b)}"},
            "aud_a": {"Authorization": f"Bearer {_tok(aud_a)}"},
            "rec_a": {"Authorization": f"Bearer {_tok(rec_a)}"},
            "s1_id": s1.id,
            "s2_id": s2.id,
            "r1_id": r1.id,
        }
    finally:
        db.close()


def test_transcript_search_rbac_pagination_and_isolation(client, p12_data):
    # RECORDS_OFFICER without recordings:view -> 403
    assert client.get("/api/v1/transcripts/search", headers=p12_data["rec_a"]).status_code == 403

    # Prison A officer sees Prison A segment, NOT Prison B segment
    res_a = client.get("/api/v1/transcripts/search?q=ಮನೆಗೆ", headers=p12_data["off_a"])
    assert res_a.status_code == 200
    rows_a = res_a.json()
    assert len(rows_a) == 1
    assert rows_a[0]["id"] == p12_data["s1_id"]
    assert rows_a[0]["speaker_label"] == "Speaker 1"

    # Prison B officer cannot search Prison A segment
    res_b = client.get("/api/v1/transcripts/search?q=ಮನೆಗೆ", headers=p12_data["off_b"])
    assert res_b.status_code == 200
    assert res_b.json() == []

    # Pagination
    paged = client.get("/api/v1/transcripts/search?limit=1&offset=0", headers=p12_data["off_a"])
    assert paged.status_code == 200
    assert len(paged.json()) <= 1


def test_manual_correction_preserves_original_and_versions(client, p12_data):
    s1_id = p12_data["s1_id"]

    # Auditor cannot create correction (403)
    assert client.post(
        f"/api/v1/transcripts/segments/{s1_id}/corrections",
        headers=p12_data["aud_a"],
        json={"corrected_text": "Attempt", "reason": "Auditor test"},
    ).status_code == 403

    # Cross-prison officer cannot correct (403)
    assert client.post(
        f"/api/v1/transcripts/segments/{s1_id}/corrections",
        headers=p12_data["off_b"],
        json={"corrected_text": "Cross prison", "reason": "Cross prison test"},
    ).status_code == 403

    # Officer A submits v1 and v2 corrections
    c1 = client.post(
        f"/api/v1/transcripts/segments/{s1_id}/corrections",
        headers=p12_data["off_a"],
        json={"corrected_text": "ನಮಸ್ಕಾರ ನಾಳೆ ಬೆಳಿಗ್ಗೆ ಬನ್ನಿ", "reason": "Clarified morning word"},
    )
    assert c1.status_code == 201
    assert c1.json()["version_number"] == 1
    assert c1.json()["original_text"] == "ನಮಸ್ಕಾರ ನಾಳೆ ಮನೆಗೆ ಬನ್ನಿ"

    c2 = client.post(
        f"/api/v1/transcripts/segments/{s1_id}/corrections",
        headers=p12_data["off_a"],
        json={"corrected_text": "ನಮಸ್ಕಾರ ನಾಳೆ ಬೆಳಿಗ್ಗೆ ಮನೆಗೆ ಬನ್ನಿ", "reason": "Added home reference"},
    )
    assert c2.status_code == 201
    assert c2.json()["version_number"] == 2

    # Original segment text remains untouched in DB
    db = SessionLocal()
    try:
        seg = db.query(TranscriptSegment).filter(TranscriptSegment.id == s1_id).first()
        assert seg.text == "ನಮಸ್ಕಾರ ನಾಳೆ ಮನೆಗೆ ಬನ್ನಿ"
        assert "TRANSCRIPT_CORRECTED" in {a.action for a in db.query(AuditLog).all()}
    finally:
        db.close()

    # Version history returned in order
    hist = client.get(f"/api/v1/transcripts/segments/{s1_id}/corrections", headers=p12_data["off_a"])
    assert hist.status_code == 200
    assert [v["version_number"] for v in hist.json()] == [1, 2]


def test_translation_targets_and_unavailable_503(client, p12_data, monkeypatch):
    headers = p12_data["off_a"]

    # Unsupported target language -> 400 / 422
    bad = client.post("/api/v1/translate", headers=headers, json={"text": "hello", "target_lang": "fr"})
    assert bad.status_code in (400, 422)

    # Mocked translation for all 5 supported target languages
    class FakeResp:
        def __init__(self, body: bytes):
            self._body = body

        def read(self):
            return self._body

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    for lang in ("en", "hi", "ta", "te"):
        monkeypatch.setattr(
            "urllib.request.urlopen",
            lambda req, timeout=8, _l=lang: FakeResp(json.dumps([[ [f"translated_{_l}", "orig"] ]]).encode("utf-8")),
        )
        ok = client.post("/api/v1/translate", headers=headers, json={"text": "ನಮಸ್ಕಾರ", "target_lang": lang})
        assert ok.status_code == 200
        assert ok.json()["translated_text"] == f"translated_{lang}"
        assert ok.json()["source_language"] == "kn"
        assert ok.json()["text_mode"] == "MACHINE_TRANSLATION"

    # Same-language target ("kn" -> "kn") safely returns original text without external call
    same = client.post("/api/v1/translate", headers=headers, json={"text": "ನಮಸ್ಕಾರ", "target_lang": "kn"})
    assert same.status_code == 200
    assert same.json()["translated_text"] == "ನಮಸ್ಕಾರ"
    assert same.json()["source_language"] == "kn"

    # Service failure returns 503 (never silently returns original text)
    def _fail(*args, **kwargs):
        raise OSError("network offline")

    monkeypatch.setattr("urllib.request.urlopen", _fail)
    down = client.post("/api/v1/translate", headers=headers, json={"text": "ನಮಸ್ಕಾರ", "target_lang": "en"})
    assert down.status_code == 503
