"""Automated tests for YAML custom keywords, Gemini optional analyzer fallback, and detection APIs."""

from __future__ import annotations

import os
from unittest.mock import MagicMock, patch

import httpx
import pytest
from fastapi.testclient import TestClient

os.environ["DATABASE_URL"] = "sqlite:///./data/test_detection_kw_gemini.db"
os.environ["ASR_PROVIDER"] = "unavailable"
os.environ.pop("BOOTSTRAP_ADMIN_EMAIL", None)
os.environ.pop("BOOTSTRAP_ADMIN_PASSWORD", None)

from app.core.config import get_settings  # noqa: E402
from app.core.database import Base, SessionLocal, engine  # noqa: E402
from app.core.security import hash_password  # noqa: E402
from app.main import app  # noqa: E402
from app.models.entities import Prison, Role, User  # noqa: E402
from app.services.custom_keywords import validate_custom_keywords_config  # noqa: E402
from app.services.gemini_analyzer import analyze_context_with_gemini  # noqa: E402


@pytest.fixture(scope="module")
def client():
    Base.metadata.drop_all(bind=engine)
    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="module")
def users_data(client):
    db = SessionLocal()
    try:
        p1 = Prison(code="DET-P1", name="Detection Prison 1", location="Bengaluru")
        db.add(p1)
        db.flush()
        adm_role = db.query(Role).filter(Role.code == "ADMIN").first()
        off_role = db.query(Role).filter(Role.code == "OFFICER").first()
        adm = User(
            email="det_admin@prison360.gov.in",
            full_name="Det Admin",
            password_hash=hash_password("StrongPass@2026"),
            role_id=adm_role.id,
            prison_id=None,
            is_active=True,
        )
        off = User(
            email="det_off@prison360.gov.in",
            full_name="Det Officer",
            password_hash=hash_password("StrongPass@2026"),
            role_id=off_role.id,
            prison_id=p1.id,
            is_active=True,
        )
        db.add_all([adm, off])
        db.commit()
        return {"adm_email": adm.email, "off_email": off.email}
    finally:
        db.close()


def _login(client: TestClient, email: str) -> str:
    r = client.post("/api/v1/auth/login", json={"email": email, "password": "StrongPass@2026"})
    assert r.status_code == 200, r.text
    return r.json()["access_token"]


def test_yaml_validation_rejects_empty_duplicates_and_bad_categories():
    with pytest.raises(ValueError, match="Unsupported keyword category"):
        validate_custom_keywords_config({"categories": {"UNKNOWN_CAT": {"enabled": True, "keywords": ["abc"]}}})

    with pytest.raises(ValueError, match="Empty"):
        validate_custom_keywords_config({"categories": {"HIGH_PRIORITY": {"enabled": True, "keywords": ["   "]}}})

    with pytest.raises(ValueError, match="Duplicate"):
        validate_custom_keywords_config(
            {
                "categories": {
                    "HIGH_PRIORITY": {"enabled": True, "keywords": ["secret phrase"]},
                    "GENERAL_REVIEW": {"enabled": True, "keywords": ["Secret Phrase"]},
                }
            }
        )


def test_custom_keywords_api_rbac_and_test_detection(client, users_data, tmp_path):
    yaml_file = tmp_path / "custom_kw.yaml"
    yaml_file.write_text(
        "categories:\n  HIGH_PRIORITY:\n    enabled: true\n    keywords:\n      - 'night tunnel'\nsettings:\n  case_insensitive: true\n",
        encoding="utf-8",
    )
    settings = get_settings()
    orig_path = settings.custom_keywords_path
    settings.custom_keywords_path = str(yaml_file)
    try:
        adm_tok = _login(client, users_data["adm_email"])
        off_tok = _login(client, users_data["off_email"])

        # Officer cannot add custom keyword
        r_forbid = client.post(
            "/api/v1/intelligence/keywords",
            headers={"Authorization": f"Bearer {off_tok}"},
            json={"category": "HIGH_PRIORITY", "keyword": "forbidden kw"},
        )
        assert r_forbid.status_code == 403

        # Admin can add, list, test, update, and delete
        r_add = client.post(
            "/api/v1/intelligence/keywords",
            headers={"Authorization": f"Bearer {adm_tok}"},
            json={"category": "HIGH_PRIORITY", "keyword": "custom escape phrase"},
        )
        assert r_add.status_code == 201, r_add.text
        entry_id = r_add.json()["id"]

        r_test = client.post(
            "/api/v1/intelligence/test-detection",
            headers={"Authorization": f"Bearer {adm_tok}"},
            json={"text": "We will use the custom escape phrase tonight"},
        )
        assert r_test.status_code == 200
        body = r_test.json()
        assert len(body["custom_keyword_hits"]) >= 1
        assert body["classification"]["should_alert"] is True

        r_del = client.delete(
            f"/api/v1/intelligence/keywords/{entry_id}",
            headers={"Authorization": f"Bearer {adm_tok}"},
        )
        assert r_del.status_code == 200
    finally:
        settings.custom_keywords_path = orig_path


def test_gemini_disabled_and_fallback_on_quota_or_invalid_json():
    settings = get_settings()
    orig_enabled = settings.gemini_enabled
    orig_key = settings.gemini_api_key
    try:
        # Disabled by default -> returns None without network call
        settings.gemini_enabled = False
        assert analyze_context_with_gemini("test threat") is None

        # Enabled with quota 429 -> returns None gracefully
        settings.gemini_enabled = True
        settings.gemini_api_key = "dummy-test-key"
        mock_429 = MagicMock(status_code=429)
        with patch("app.services.gemini_analyzer.httpx.Client") as m_client:
            m_client.return_value.__enter__.return_value.post.return_value = mock_429
            assert analyze_context_with_gemini("unique quota test text 123") is None

        # Enabled with invalid JSON -> returns None gracefully
        mock_bad_json = MagicMock(status_code=200)
        mock_bad_json.json.return_value = {"candidates": [{"content": {"parts": [{"text": "NOT_JSON"}]}}]}
        with patch("app.services.gemini_analyzer.httpx.Client") as m_client:
            m_client.return_value.__enter__.return_value.post.return_value = mock_bad_json
            assert analyze_context_with_gemini("unique invalid json text 456") is None

        # Enabled with valid JSON -> returns validated GeminiContextOut
        mock_ok = MagicMock(status_code=200)
        mock_ok.json.return_value = {
            "candidates": [
                {
                    "content": {
                        "parts": [
                            {
                                "text": '{"category":"HIGH_PRIORITY","matched_terms":["escape"],"context_class":"DIRECT_INDICATOR","explanation":"Synthetic test match","requires_human_review":true,"source_segment_ids":[],"confidence":0.75}'
                            }
                        ]
                    }
                }
            ]
        }
        with patch("app.services.gemini_analyzer.httpx.Client") as m_client:
            m_client.return_value.__enter__.return_value.post.return_value = mock_ok
            out = analyze_context_with_gemini("unique valid json text 789", segment_id="seg-1")
            assert out is not None
            assert out.requires_human_review is True
            assert "seg-1" in out.source_segment_ids
    finally:
        settings.gemini_enabled = orig_enabled
        settings.gemini_api_key = orig_key
