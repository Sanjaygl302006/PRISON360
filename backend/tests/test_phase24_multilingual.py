"""Phase 24 automated tests: Code-Mixed Multilingual Intelligence, LID, transitions, evaluation, and RBAC."""

from __future__ import annotations

import os
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

os.environ["DATABASE_URL"] = "sqlite:///./data/test_phase24_prison360.db"
os.environ["ASR_PROVIDER"] = "unavailable"
os.environ.pop("BOOTSTRAP_ADMIN_EMAIL", None)
os.environ.pop("BOOTSTRAP_ADMIN_PASSWORD", None)

from app.core.database import Base, SessionLocal, engine  # noqa: E402
from app.core.security import create_access_token, hash_password  # noqa: E402
from app.main import app  # noqa: E402
from app.models.entities import Prison, Recording, Role, User  # noqa: E402
from app.services.language_id import evaluate_language_quality, identify_segment_language  # noqa: E402
from app.services.pipeline import analyze_and_persist_segment  # noqa: E402


@pytest.fixture(scope="module")
def client():
    Base.metadata.drop_all(bind=engine)
    with TestClient(app) as c:
        yield c


def _tok(u: User) -> str:
    return create_access_token(u.id, u.role.code)


@pytest.fixture(scope="module")
def p24_data(client):
    db = SessionLocal()
    try:
        p1 = Prison(code="P24-A", name="P24 Prison A", location="BLR")
        p2 = Prison(code="P24-B", name="P24 Prison B", location="MYS")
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

        officer_p1 = _u("p24_off1@prison360.local", "P24 Officer 1", "OFFICER", p1.id)
        officer_p2 = _u("p24_off2@prison360.local", "P24 Officer 2", "OFFICER", p2.id)
        records_p1 = _u("p24_rec1@prison360.local", "P24 Records 1", "RECORDS_OFFICER", p1.id)

        rec1 = Recording(
            reference_code="REC-P24-001",
            title="P24 Multilingual Call",
            original_filename="p24.wav",
            content_type="audio/wav",
            file_size_bytes=1024,
            duration_seconds=20.0,
            integrity_hash_sha256="e" * 64,
            prison_id=p1.id,
            consent_status="RECORDED_NOTICE",
            processing_status="COMPLETED",
        )
        db.add(rec1)
        db.flush()

        s1, _, _, _ = analyze_and_persist_segment(
            db,
            text="ನಾನು ಮನೆಗೆ ಫೋನ್ ಮಾಡುತ್ತೇನೆ",
            start_time_sec=0.0,
            end_time_sec=4.0,
            recording=rec1,
            segment_index=0,
        )
        s2, _, _, _ = analyze_and_persist_segment(
            db,
            text="Please send the family papers tomorrow morning",
            start_time_sec=4.0,
            end_time_sec=8.0,
            recording=rec1,
            segment_index=1,
        )
        s3, _, _, _ = analyze_and_persist_segment(
            db,
            text="ನಾನು tomorrow morning ಬರುತ್ತೇನೆ please tell my brother",
            start_time_sec=8.0,
            end_time_sec=12.0,
            recording=rec1,
            segment_index=2,
        )
        db.commit()

        return {
            "officer_p1_tok": _tok(officer_p1),
            "officer_p2_tok": _tok(officer_p2),
            "records_p1_tok": _tok(records_p1),
            "rec1_id": rec1.id,
            "s1_id": s1.id,
        }
    finally:
        db.close()


def test_six_languages_codemix_and_loanword_safeguard():
    # Pure Kannada + single English loanword ("phone") must NOT falsely become kn-en
    r_kn_loan = identify_segment_language("ನಾನು ಮನೆಗೆ phone ಮಾಡುತ್ತೇನೆ")
    assert r_kn_loan.code == "kn"
    assert r_kn_loan.is_code_mixed is False

    # Genuine Kannada-English code-mixed
    r_kn_en = identify_segment_language("ನಾನು tomorrow morning ಬರುತ್ತೇನೆ please tell my brother")
    assert r_kn_en.code == "kn-en"
    assert r_kn_en.is_code_mixed is True

    # Hindi, Tamil, Telugu, Malayalam
    assert identify_segment_language("मैं कल घर जाऊँगा").code == "hi"
    assert identify_segment_language("நான் நாளை வீட்டுக்கு வருவேன்").code == "ta"
    assert identify_segment_language("నేను రేపు ఇంటికి వస్తాను").code == "te"
    assert identify_segment_language("ഞാൻ നാളെ വീട്ടിലേക്ക് വരും").code == "ml"

    # Single ambiguous word -> Undetermined
    assert identify_segment_language("hello").code == "und"


def test_language_apis_transitions_translation_and_eval(client, p24_data):
    # 1. POST /languages/identify
    r_id = client.post(
        "/api/v1/languages/identify",
        headers={"Authorization": f"Bearer {p24_data['officer_p1_tok']}"},
        json={"text": "నేను రేపు ఇంటికి వస్తాను"},
    )
    assert r_id.status_code == 200
    assert r_id.json()["code"] == "te"

    # 2. GET /recordings/{id}/language-analysis
    r_an = client.get(
        f"/api/v1/recordings/{p24_data['rec1_id']}/language-analysis",
        headers={"Authorization": f"Bearer {p24_data['officer_p1_tok']}"},
    )
    assert r_an.status_code == 200, r_an.text
    an = r_an.json()
    assert an["total_segments"] == 3
    assert an["mixed_segment_count"] >= 1
    assert len(an["transition_points"]) >= 1

    # 3. GET /transcripts/{id}/language-segments
    r_ls = client.get(
        f"/api/v1/transcripts/{p24_data['rec1_id']}/language-segments",
        headers={"Authorization": f"Bearer {p24_data['officer_p1_tok']}"},
    )
    assert r_ls.status_code == 200
    assert any(s["is_transition"] for s in r_ls.json()["segments"])

    # 4. POST /recordings/{id}/translate-segments (mock external translate)
    with patch("app.api.router.translate_text", return_value={"translated_text": "I will call home", "target_lang": "en", "source_language": "kn", "text_mode": "TRANSLATION"}):
        r_tr = client.post(
            f"/api/v1/recordings/{p24_data['rec1_id']}/translate-segments",
            headers={"Authorization": f"Bearer {p24_data['officer_p1_tok']}"},
            json={"target_lang": "en", "segment_ids": [p24_data["s1_id"]]},
        )
        assert r_tr.status_code == 200
        assert r_tr.json()["translated_count"] == 1
        assert r_tr.json()["segments"][0]["original_text"] == "ನಾನು ಮನೆಗೆ ಫೋನ್ ಮಾಡುತ್ತೇನೆ"

    # 5. Reproducible WER / CER / LID quality evaluation
    eval_res = evaluate_language_quality([
        {"reference_text": "ನಾನು ಮನೆಗೆ", "hypothesis_text": "ನಾನು ಮನೆಗೆ", "expected_language": "kn", "expected_code_mixed": False},
        {"reference_text": "ನಾನು tomorrow morning", "hypothesis_text": "ನಾನು tomorrow morning", "expected_language": "kn-en", "expected_code_mixed": True},
    ])
    assert eval_res["sample_count"] == 2
    assert eval_res["lid_accuracy"] == 1.0
    assert eval_res["by_language"]["kn"]["avg_wer"] == 0.0


def test_multilingual_rbac_and_cross_prison_isolation(client, p24_data):
    rec_id = p24_data["rec1_id"]
    assert client.get(f"/api/v1/recordings/{rec_id}/language-analysis").status_code == 401
    assert (
        client.get(
            f"/api/v1/recordings/{rec_id}/language-analysis",
            headers={"Authorization": f"Bearer {p24_data['records_p1_tok']}"},
        ).status_code
        == 403
    )
    assert (
        client.get(
            f"/api/v1/recordings/{rec_id}/language-analysis",
            headers={"Authorization": f"Bearer {p24_data['officer_p2_tok']}"},
        ).status_code
        == 403
    )

    h_p1 = {"Authorization": f"Bearer {p24_data['officer_p1_tok']}"}
    h_p2 = {"Authorization": f"Bearer {p24_data['officer_p2_tok']}"}

    langs = client.get(f"/api/v1/transcripts/{rec_id}/languages", headers=h_p1)
    assert langs.status_code == 200
    assert "language_distribution" in langs.json()

    # Cross-prison reanalyze blocked
    assert client.post(f"/api/v1/transcripts/{rec_id}/reanalyze-language", headers=h_p2).status_code == 403
    re_res = client.post(f"/api/v1/transcripts/{rec_id}/reanalyze-language", headers=h_p1)
    assert re_res.status_code == 200
    assert re_res.json()["segments_reanalyzed"] >= 1
