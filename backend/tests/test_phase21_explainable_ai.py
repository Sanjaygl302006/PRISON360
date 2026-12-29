"""Phase 21 automated tests: Explainable AI Alert Engine, provenance, RBAC, and isolation."""

from __future__ import annotations

import os

import pytest
from fastapi.testclient import TestClient

os.environ["DATABASE_URL"] = "sqlite:///./data/test_phase21_prison360.db"
os.environ["ASR_PROVIDER"] = "unavailable"
os.environ.pop("BOOTSTRAP_ADMIN_EMAIL", None)
os.environ.pop("BOOTSTRAP_ADMIN_PASSWORD", None)

from app.core.database import Base, SessionLocal, engine  # noqa: E402
from app.core.security import create_access_token, hash_password  # noqa: E402
from app.main import app  # noqa: E402
from app.models.entities import (  # noqa: E402
    AuditLog,
    Detection,
    DetectionConfigVersion,
    Prison,
    Recording,
    Role,
    TranscriptCorrection,
    User,
)
from app.services.contextual_classifier import get_contextual_classifier  # noqa: E402
from app.services.pipeline import analyze_and_persist_segment  # noqa: E402


@pytest.fixture(scope="module")
def client():
    Base.metadata.drop_all(bind=engine)
    with TestClient(app) as c:
        yield c


def _tok(u: User) -> str:
    return create_access_token(u.id, u.role.code)


@pytest.fixture(scope="module")
def p21_data(client):
    db = SessionLocal()
    try:
        p1 = Prison(code="P21-A", name="P21 Prison A", location="BLR")
        p2 = Prison(code="P21-B", name="P21 Prison B", location="MYS")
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

        officer_p1 = _u("p21_off1@prison360.local", "P21 Officer 1", "OFFICER", p1.id)
        officer_p2 = _u("p21_off2@prison360.local", "P21 Officer 2", "OFFICER", p2.id)
        records_p1 = _u("p21_rec1@prison360.local", "P21 Records 1", "RECORDS_OFFICER", p1.id)
        auditor_p1 = _u("p21_aud1@prison360.local", "P21 Auditor 1", "AUDITOR", p1.id)

        rec1 = Recording(
            reference_code="REC-P21-001",
            title="P21 Synthetic Call",
            original_filename="p21.wav",
            content_type="audio/wav",
            file_size_bytes=1024,
            duration_seconds=12.0,
            integrity_hash_sha256="a" * 64,
            prison_id=p1.id,
            consent_status="RECORDED_NOTICE",
            processing_status="COMPLETED",
        )
        db.add(rec1)
        db.flush()

        seg, det_direct, alert_direct, _ = analyze_and_persist_segment(
            db,
            text="I will kill him tonight with a knife near the gate",
            start_time_sec=2.0,
            end_time_sec=7.5,
            speaker_label="Speaker 1",
            recording=rec1,
            neighbor_context="Keep quiet and don't tell anyone.",
        )

        # Add a manual correction separately; original transcript must stay untouched
        corr = TranscriptCorrection(
            segment_id=seg.id,
            version_number=1,
            original_text=seg.text,
            corrected_text="I will kill him tonight near the main gate",
            reason="Clarified gate wording",
            editor_id=officer_p1.id,
            editor_name=officer_p1.full_name,
        )
        db.add(corr)

        # Detection with missing segment & missing model metadata
        det_minimal = Detection(
            recording_id=rec1.id,
            segment_id=None,
            category_code="THREAT",
            category_name="Threatening Communication",
            priority="MEDIUM",
            context_classification="DIRECT_INDICATOR",
            transcript_excerpt="Legacy excerpt without segment",
            surrounding_context="",
            language_code="en",
            confidence=None,
            evidence_strength="RULE_BASED_SCORE",
            explanation="",
            matched_signals=[],
            matched_rule_ids=[],
            model_name="",
            model_version="",
            config_version=1,
            review_status="PENDING_REVIEW",
        )
        db.add(det_minimal)
        db.commit()

        return {
            "officer_p1_tok": _tok(officer_p1),
            "officer_p2_tok": _tok(officer_p2),
            "records_p1_tok": _tok(records_p1),
            "auditor_p1_tok": _tok(auditor_p1),
            "det_direct_id": det_direct.id,
            "alert_direct_id": alert_direct.id if alert_direct else None,
            "det_minimal_id": det_minimal.id,
            "original_text": seg.text,
        }
    finally:
        db.close()


def test_contextual_explanations_all_four_categories(p21_data):
    db = SessionLocal()
    try:
        clf = get_contextual_classifier()

        direct = clf.classify_segment("I will kill him tonight with a knife", "en", db)
        assert direct.context_classification == "DIRECT_INDICATOR"
        assert direct.should_alert is True
        assert direct.rule_match_strength is not None
        assert len(direct.matched_rules) >= 1
        assert direct.explanation_details.get("suppressed") is False

        reported = clf.classify_segment("He said I will kill him with a knife in the news report", "en", db)
        assert reported.context_classification == "REPORTED_SPEECH"
        assert reported.should_alert is False
        assert reported.explanation_details.get("suppressed") is True
        assert "another speaker" in reported.explanation_details.get("context_reason", "").lower()

        hypo = clf.classify_segment("In the movie he said kill him with a knife as a joke", "en", db)
        assert hypo.context_classification == "HYPOTHETICAL"
        assert hypo.should_alert is False
        assert hypo.explanation_details.get("suppressed") is True

        routine = clf.classify_segment("Please send food and clothes tomorrow morning", "en", db)
        assert routine.context_classification == "ROUTINE_CONTEXT"
        assert routine.should_alert is False
        assert routine.confidence is None
        assert routine.rule_match_strength is None
    finally:
        db.close()


def test_explanation_endpoint_and_traceability(client, p21_data):
    r = client.get(
        f"/api/v1/intelligence/detections/{p21_data['det_direct_id']}/explanation",
        headers={"Authorization": f"Bearer {p21_data['officer_p1_tok']}"},
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["detection_id"] == p21_data["det_direct_id"]
    assert body["context_classification"] == "DIRECT_INDICATOR"
    assert body["model_info"]["rule_match_strength"] is not None
    assert body["model_info"]["model_confidence"] is None  # Rule-based score not fabricated as ML confidence
    assert body["evidence"]["recording_reference"] == "REC-P21-001"
    assert body["evidence"]["original_transcript"] == p21_data["original_text"]
    assert body["evidence"]["manual_corrections_count"] == 1
    assert len(body["matched_rules"]) >= 1
    assert body["human_review"]["alert_id"] == p21_data["alert_direct_id"]
    assert any(a["action"] == "DETECTION_EXPLANATION_VIEWED" for a in body["audit_references"])


def test_missing_evidence_and_invalid_id(client, p21_data):
    r_min = client.get(
        f"/api/v1/intelligence/detections/{p21_data['det_minimal_id']}/explanation",
        headers={"Authorization": f"Bearer {p21_data['officer_p1_tok']}"},
    )
    assert r_min.status_code == 200
    b = r_min.json()
    assert b["evidence"]["original_transcript"] == "Legacy excerpt without segment"
    assert b["model_info"]["model_confidence"] is None
    assert b["model_info"]["rule_match_strength"] is None

    r_404 = client.get(
        "/api/v1/intelligence/detections/nonexistent-detection-id/explanation",
        headers={"Authorization": f"Bearer {p21_data['officer_p1_tok']}"},
    )
    assert r_404.status_code == 404


def test_explanation_rbac_and_cross_prison_isolation(client, p21_data):
    det_id = p21_data["det_direct_id"]
    assert client.get(f"/api/v1/intelligence/detections/{det_id}/explanation").status_code == 401
    assert (
        client.get(
            f"/api/v1/intelligence/detections/{det_id}/explanation",
            headers={"Authorization": f"Bearer {p21_data['records_p1_tok']}"},
        ).status_code
        == 403
    )
    assert (
        client.get(
            f"/api/v1/intelligence/detections/{det_id}/explanation",
            headers={"Authorization": f"Bearer {p21_data['officer_p2_tok']}"},
        ).status_code
        == 403
    )
    assert (
        client.get(
            f"/api/v1/intelligence/detections/{det_id}/explanation",
            headers={"Authorization": f"Bearer {p21_data['auditor_p1_tok']}"},
        ).status_code
        == 200
    )


def test_historical_rule_version_preserved_and_review_history(client, p21_data):
    db = SessionLocal()
    try:
        v2 = DetectionConfigVersion(version_number=99, summary="Future rule update")
        db.add(v2)
        db.commit()
    finally:
        db.close()

    # Existing detection must retain config_version=1 (not reinterpreted as v99)
    r = client.get(
        f"/api/v1/intelligence/detections/{p21_data['det_direct_id']}/explanation",
        headers={"Authorization": f"Bearer {p21_data['officer_p1_tok']}"},
    )
    assert r.status_code == 200
    assert r.json()["model_info"]["rule_config_version"] == 1

    # Human review action updates review history cleanly
    aid = p21_data["alert_direct_id"]
    p = client.patch(
        f"/api/v1/alerts/{aid}",
        headers={"Authorization": f"Bearer {p21_data['officer_p1_tok']}"},
        json={"status": "UNDER_REVIEW", "officer_remarks": "Checking surrounding call context."},
    )
    assert p.status_code == 200
    assert p.json()["status"] == "UNDER_REVIEW"
    assert len(p.json()["history"]) >= 2
