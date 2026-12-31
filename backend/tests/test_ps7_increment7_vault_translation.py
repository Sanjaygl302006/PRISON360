"""PS 7 Increment 7 tests: Vault-backed Gemini translation (off by default, synthetic data only)."""

from __future__ import annotations

import json
import os
import urllib.request

import pytest
from fastapi.testclient import TestClient

os.environ["DATABASE_URL"] = "sqlite:///./data/test_ps7_inc7_prison360.db"
os.environ["ASR_PROVIDER"] = "unavailable"
os.environ.pop("BOOTSTRAP_ADMIN_EMAIL", None)
os.environ.pop("BOOTSTRAP_ADMIN_PASSWORD", None)

from app.core.database import Base, SessionLocal, engine  # noqa: E402
from app.core.security import create_access_token, hash_password  # noqa:                      
from app.main import app  # noqa: E402
from app.models.entities import Role, User  # noqa: E402
from app.services.ai_provider_vault import get_active_provider_secret  # noqa: E402


@pytest.fixture(scope="module")
def client():
    Base.metadata.drop_all(bind=engine)
    with TestClient(app) as c:
        yield c
    Base.metadata.drop_all(bind=engine)


def test_vault_gemini_translation_off_by_default_and_works_when_enabled(client, monkeypatch):
    db = SessionLocal()
    try:
        assert get_active_provider_secret(db, task="translation") is None
        r_admin = db.query(Role).filter(Role.code == "ADMIN").first()
        u = User(
            email="admin.inc7@prison360.gov.in",
            full_name="Admin INC7",
            password_hash=hash_password("StrongPass@2026"),
            role_id=r_admin.id,
            is_active=True,
        )
        db.add(u)
        db.commit()
        headers = {"Authorization": f"Bearer {create_access_token(u.id, r_admin.code)}"}
    finally:
        db.close()

    # Configure synthetic Gemini key in vault
    save = client.post(
        "/api/v1/admin/ai-providers",
        headers=headers,
        json={
            "provider": "gemini",
            "api_key": "AIzaSyntheticTestKey9999",
            "enabled": True,
            "use_for_translation": True,
        },
    )
    assert save.status_code == 200

    class FakeGeminiResp:
        def read(self) -> bytes:
            return json.dumps(
                {"candidates": [{"content": {"parts": [{"text": "I am happy today."}]}}]}
            ).encode("utf-8")

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    seen_urls = []

    def fake_urlopen(req, timeout=10):
        seen_urls.append(req.full_url)
        return FakeGeminiResp()

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)

    res = client.post(
        "/api/v1/translate",
        headers=headers,
        json={"text": "ನನಗೆ ಇಂದು ತುಂಬಾ ಸಂತೋಷವಾಗಿದೆ.", "target_lang": "en"},
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["provider"] == "gemini (vault)"
    assert body["source_language"] == "kn"
    assert body["is_machine_translation"] is True
    assert body["translation_label"] == "Machine Translation"
    assert "AIzaSyntheticTestKey9999" not in str(body)
    assert any("generativelanguage.googleapis.com" in u for u in seen_urls)
