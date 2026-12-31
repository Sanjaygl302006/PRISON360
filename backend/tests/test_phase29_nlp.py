"""Phase 29 automated tests: Advanced NLP, Normal Language Understanding & Multilingual Sentiment."""

from __future__ import annotations

import os

import pytest
from fastapi.testclient import TestClient

os.environ["DATABASE_URL"] = "sqlite:///./data/test_phase29_prison360.db"
os.environ["ASR_PROVIDER"] = "unavailable"
os.environ.pop("BOOTSTRAP_ADMIN_EMAIL", None)
os.environ.pop("BOOTSTRAP_ADMIN_PASSWORD", None)

from app.core.database import Base, SessionLocal, engine  # noqa: E402
from app.core.security import create_access_token, hash_password  # noqa: E402
from app.main import app  # noqa: E402
from app.models.entities import Alert, Prison, Role, User  # noqa: E402
from app.services.nlp.nlp_engine import analyze_text  # noqa: E402
from app.services.nlp.nlp_evaluation import evaluate_nlp_engine  # noqa: E402


@pytest.fixture(scope="module")
def client():
    Base.metadata.drop_all(bind=engine)
    with TestClient(app) as c:
        yield c
    Base.metadata.drop_all(bind=engine)


@pytest.fixture(scope="module")
def p29_headers(client):
    db = SessionLocal()
    try:
        r_off = db.query(Role).filter(Role.code == "OFFICER").first()
        if not r_off:
            r_off = Role(code="OFFICER", name="OFFICER", permissions=["recordings:view"])
            db.add(r_off)
            db.flush()
        p_a = Prison(code="KA-BLR-P29", name="Bengaluru Central P29", location="Bengaluru")
        db.add(p_a)
        db.flush()
        u = User(
            email="off.p29@prison360.gov.in",
            full_name="Officer P29",
            password_hash=hash_password("StrongPass@2026"),
            role_id=r_off.id,
            prison_id=p_a.id,
            is_active=True,
        )
        db.add(u)
        db.commit()
        return {"Authorization": f"Bearer {create_access_token(u.id, r_off.code)}"}
    finally:
        db.close()


def test_normal_emotional_words_never_trigger_alerts():
    for text, expected_sent in [
        ("I am happy today.", "POSITIVE"),
        ("I am angry today.", "NEGATIVE"),
        ("I am worried about my family.", "NEGATIVE"),
        ("I am tired of waiting.", "NEGATIVE"),
    ]:
        res = analyze_text(text)
        assert res.sentiment == expected_sent
        assert res.normal_language is True
        assert res.security_interpretation == "NO_AUTOMATIC_ALERT"


def test_negation_reported_speech_and_hypothetical():
    neg = analyze_text("I am not angry.")
    assert neg.negation_detected is True
    assert neg.sentiment == "NEUTRAL"

    neg2 = analyze_text("I do not hate anyone.")
    assert neg2.negation_detected is True
    assert neg2.sentiment == "NEUTRAL"

    rep = analyze_text("My brother said he was angry.")
    assert rep.reported_speech is True
    assert rep.intent == "REPORTED_SPEECH"

    hyp = analyze_text("What if someone became angry?")
    assert hyp.hypothetical_expression is True
    assert hyp.intent == "HYPOTHETICAL_DISCUSSION"


def test_multilingual_and_code_mixed_and_uncertainty():
    assert analyze_text("ನನಗೆ ಇಂದು ತುಂಬಾ ಸಂತೋಷವಾಗಿದೆ.").sentiment == "POSITIVE"
    assert analyze_text("मैं आज बहुत खुश हूँ।").sentiment == "POSITIVE"
    assert analyze_text("நான் இன்று மிகவும் மகிழ்ச்சியாக இருக்கிறேன்.").sentiment == "POSITIVE"
    assert analyze_text("నేను ఈరోజు చాలా సంతోషంగా ఉన్నాను.").sentiment == "POSITIVE"
    assert analyze_text("എനിക്ക് ഇന്ന് വളരെ സന്തോഷമുണ്ട്.").sentiment == "POSITIVE"

    cm = analyze_text("ನನಗೆ today ತುಂಬಾ happy ಇದೆ.")
    assert cm.language_type == "CODE_MIXED"
    assert cm.sentiment == "POSITIVE"
    assert cm.security_interpretation == "NO_AUTOMATIC_ALERT"

    short = analyze_text("ok")
    assert short.sentiment == "UNCERTAIN"


def test_nlp_api_and_no_alert_creation(client, p29_headers):
    db = SessionLocal()
    try:
        alerts_before = db.query(Alert).count()
    finally:
        db.close()

    res = client.post(
        "/api/v1/nlp/analyze",
        headers=p29_headers,
        json={"text": "I am very sad and worried about my mother.", "persist": True},
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["sentiment"] == "NEGATIVE"
    assert body["normal_language"] is True
    assert body["security_interpretation"] == "NO_AUTOMATIC_ALERT"

    db = SessionLocal()
    try:
        assert db.query(Alert).count() == alerts_before
    finally:
        db.close()

    status_res = client.get("/api/v1/nlp/models/status", headers=p29_headers)
    assert status_res.status_code == 200
    assert status_res.json()["offline_ready"] is True

    analytics_res = client.get("/api/v1/nlp/analytics", headers=p29_headers)
    assert analytics_res.status_code == 200
    assert analytics_res.json()["total_analyzed_segments"] >= 1


def test_evaluation_pipeline():
    report = evaluate_nlp_engine()
    assert report["total_samples"] >= 10
    assert report["accuracy"] >= 0.9
