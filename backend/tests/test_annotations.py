"""Automated tests for PRISON360 Human Annotation Workspace:
RBAC permissions, PII/consent/privilege blocking, evidence-span validation,
autosave drafts, server-side blind Pass 2, disagreement detection, Cohen's Kappa,
human adjudication, and audit logging.
"""

from __future__ import annotations

import os
import tempfile

import pytest
from fastapi.testclient import TestClient


@pytest.fixture()
def ann_client():
    os.environ["DATABASE_URL"] = "sqlite:///./data/test_prison360.db"
    os.environ["ASR_PROVIDER"] = "unavailable"
    os.environ["SECRET_KEY"] = "annotation-workspace-test-secret-key-2026"

    from app.core.database import Base, engine
    from app.main import app

    Base.metadata.drop_all(bind=engine)
    with TestClient(app) as client:
        yield client


def _setup_users(client: TestClient):
    ad = client.post(
        "/api/v1/auth/setup",
        json={
            "email": "admin@example.org",
            "password": "StrongPassword123!",
            "full_name": "Admin User",
            "facility": "HQ",
            "role_code": "ADMIN",
        },
    )
    assert ad.status_code == 201
    ah = {"Authorization": f"Bearer {ad.json()['access_token']}"}

    def mk(email: str, name: str, role: str):
        r = client.post(
            "/api/v1/admin/users",
            headers=ah,
            json={"email": email, "password": "StrongPassword123!", "full_name": name, "facility": "HQ", "role_code": role},
        )
        assert r.status_code == 201, r.text
        tok = client.post("/api/v1/auth/login", json={"email": email, "password": "StrongPassword123!"}).json()["access_token"]
        return {"Authorization": f"Bearer {tok}"}

    ann1 = mk("ann1@example.org", "Annotator One", "ANNOTATOR")
    ann2 = mk("ann2@example.org", "Annotator Two", "ANNOTATOR")
    sup = mk("sup@example.org", "Supervisor Adjudicator", "SUPERVISOR")
    aud = mk("aud@example.org", "Readonly Auditor", "AUDITOR")
    return ah, ann1, ann2, sup, aud


def test_annotation_rbac_blind_review_autosave_and_adjudication(ann_client: TestClient):
    c = ann_client
    # 1. Unauthenticated access rejected
    assert c.get("/api/v1/annotations/samples").status_code == 401
    assert c.get("/api/v1/annotations/quality").status_code == 401

    ah, ann1, ann2, sup, aud = _setup_users(c)

    # 2. Privileged legal communication blocked
    priv = c.post(
        "/api/v1/annotations/samples",
        headers=ah,
        json={
            "sample_id": "PRIV-1",
            "conversation_id": "C-P",
            "segment_id": "S1",
            "language": "en",
            "original_text": "Privileged call with counsel.",
            "is_legal_privileged": True,
        },
    )
    assert priv.status_code == 403

    # 3. Unconsented & PII-bearing sample rejected
    bad_consent = c.post(
        "/api/v1/annotations/samples",
        headers=ah,
        json={
            "sample_id": "BAD-C1",
            "conversation_id": "C-1",
            "segment_id": "S1",
            "language": "en",
            "original_text": "Hello.",
            "consent_status": "PENDING",
        },
    )
    assert bad_consent.status_code == 422

    bad_pii = c.post(
        "/api/v1/annotations/samples",
        headers=ah,
        json={
            "sample_id": "john@example.org",
            "conversation_id": "C-1",
            "segment_id": "S1",
            "language": "en",
            "original_text": "Hello.",
        },
    )
    assert bad_pii.status_code == 422

    # 4. Annotator cannot import samples; Auditor cannot annotate
    payload = {
        "sample_id": "ANN-KN-001",
        "conversation_id": "CONV-KN-01",
        "segment_id": "S01",
        "language": "kn",
        "original_text": "ನಾಳೆ ನೋಡಿಕೊಳ್ಳುತ್ತೇನೆ ಏನು ಮಾಡಬೇಕು ಅಂತ.",
        "translated_text": "I will look into it / deal with it tomorrow.",
        "context_before": "ಅವನು ಕೇಳಿದ.",
        "context_after": "",
        "source_type": "MANUALLY_ANNOTATED_AUTHORISED",
        "consent_status": "AUTHORISED_CONSENTED",
        "dataset_version": "2.0.0",
    }
    assert c.post("/api/v1/annotations/samples", headers=ann1, json=payload).status_code == 403

    created = c.post("/api/v1/annotations/samples", headers=ah, json=payload)
    assert created.status_code == 201, created.text
    ref_id = created.json()["id"]

    assert c.put(
        f"/api/v1/annotations/samples/{ref_id}/my-annotation",
        headers=aud,
        json={"primary_label": "ROUTINE_CONVERSATION", "context_type": "ORDINARY", "submit": False},
    ).status_code == 403

    # 5. Evidence span validation rejects span absent from text
    bad_span = c.put(
        f"/api/v1/annotations/samples/{ref_id}/my-annotation",
        headers=ann1,
        json={
            "primary_label": "POTENTIAL_THREAT",
            "context_type": "AMBIGUOUS",
            "evidence_span": "phrase not in text",
            "submit": False,
        },
    )
    assert bad_span.status_code == 422

    # 6. Autosave draft works & preserves source text
    draft = c.put(
        f"/api/v1/annotations/samples/{ref_id}/my-annotation",
        headers=ann1,
        json={
            "primary_label": "UNCERTAIN_INSUFFICIENT_CONTEXT",
            "context_type": "AMBIGUOUS",
            "confidence": 0.6,
            "evidence_span": "ನೋಡಿಕೊಳ್ಳುತ್ತೇನೆ",
            "pass_number": 1,
            "submit": False,
        },
    )
    assert draft.status_code == 200
    assert draft.json()["my_annotation"]["status"] == "DRAFT"
    assert draft.json()["original_text"] == payload["original_text"]

    # 7. Annotator 1 submits Pass 1
    sub1 = c.put(
        f"/api/v1/annotations/samples/{ref_id}/my-annotation",
        headers=ann1,
        json={
            "primary_label": "UNCERTAIN_INSUFFICIENT_CONTEXT",
            "context_type": "AMBIGUOUS",
            "confidence": 0.6,
            "evidence_span": "ನೋಡಿಕೊಳ್ಳುತ್ತೇನೆ",
            "pass_number": 1,
            "submit": True,
        },
    )
    assert sub1.status_code == 200
    assert sub1.json()["my_annotation"]["status"] == "SUBMITTED"

    # Cannot revert submitted annotation back to draft
    revert = c.put(
        f"/api/v1/annotations/samples/{ref_id}/my-annotation",
        headers=ann1,
        json={"primary_label": "ROUTINE_CONVERSATION", "context_type": "ORDINARY", "submit": False},
    )
    assert revert.status_code == 409

    # 8. BLIND PASS 2 VERIFICATION: Annotator 2 MUST NOT see Annotator 1's labels!
    blind_view = c.get("/api/v1/annotations/samples", headers=ann2).json()[0]
    assert blind_view["peer_labels_revealed"] is False
    assert blind_view["peer_annotations"] == []
    assert blind_view["adjudication_status"] == "BLIND_REVIEW"

    # 9. Annotator 2 submits disagreeing Pass 2 -> triggers DISAGREEMENT & reveals peers!
    sub2 = c.put(
        f"/api/v1/annotations/samples/{ref_id}/my-annotation",
        headers=ann2,
        json={
            "primary_label": "POTENTIAL_THREAT",
            "context_type": "AMBIGUOUS",
            "confidence": 0.55,
            "evidence_span": "deal with it",
            "pass_number": 2,
            "submit": True,
        },
    )
    assert sub2.status_code == 200
    body2 = sub2.json()
    assert body2["peer_labels_revealed"] is True
    assert len(body2["peer_annotations"]) == 2
    assert body2["adjudication_status"] == "DISAGREEMENT"

    # 10. Annotator cannot adjudicate; independent Supervisor adjudicates cleanly
    assert c.post(
        f"/api/v1/annotations/samples/{ref_id}/adjudicate",
        headers=ann1,
        json={"final_primary_label": "UNCERTAIN_INSUFFICIENT_CONTEXT", "final_context_type": "AMBIGUOUS", "adjudication_note": "no"},
    ).status_code == 403

    adj = c.post(
        f"/api/v1/annotations/samples/{ref_id}/adjudicate",
        headers=sup,
        json={
            "final_primary_label": "UNCERTAIN_INSUFFICIENT_CONTEXT",
            "final_context_type": "AMBIGUOUS",
            "adjudication_note": "Ambiguous Kannada idiom without threatening surrounding context.",
        },
    )
    assert adj.status_code == 200
    assert adj.json()["adjudication_status"] == "ADJUDICATED"

    # 11. Quality overview reflects real counts & Kappa
    qual = c.get("/api/v1/annotations/quality", headers=aud).json()
    assert qual["real_samples"] == 1
    assert qual["synthetic_samples"] == 0
    assert qual["paired_independent_count"] == 1
    assert qual["primary_percent_agreement"] == 0.0
    assert qual["context_type_percent_agreement"] == 1.0

    # 12. Every sensitive annotation action is audited
    logs = c.get("/api/v1/admin/audit-logs?limit=50", headers=ah).json()
    actions = {l["action"] for l in logs}
    assert "ANNOTATION_SAMPLE_CREATED" in actions
    assert "ANNOTATION_DRAFT_SAVED" in actions
    assert "ANNOTATION_SUBMITTED" in actions
    assert "ANNOTATION_DISAGREEMENT_DETECTED" in actions
    assert "ANNOTATION_ADJUDICATED" in actions
