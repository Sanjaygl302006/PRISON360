"""PS 7 Increment 2 tests: Preserve Kannada/Hindi source language & label machine translations."""

from __future__ import annotations

import json
import os
import urllib.request

import pytest
from fastapi.testclient import TestClient

os.environ["DATABASE_URL"] = "sqlite:///./data/test_ps7_inc2_prison360.db"
os.environ["ASR_PROVIDER"] = "unavailable"
os.environ.pop("BOOTSTRAP_ADMIN_EMAIL", None)
os.environ.pop("BOOTSTRAP_ADMIN_PASSWORD", None)

from app.core.database import Base, SessionLocal, engine  # noqa: E402
from app.core.security import create_access_token, hash_password  # noqa: E402
from app.main import app  # noqa: E402
from app.models.entities import Role, User  # noqa: E402
from app.services.pipeline import analyze_and_persist_segment  # noqa: E402


@pytest.fixture(scope="module")
def client():
    Base.metadata.drop_all(bind=engine)
    with TestClient(app) as c:
        yield c
    Base.metadata.drop_all(bind=engine)


def test_kannada_and_hindi_source_language_preserved_and_machine_translation_labeled(client, monkeypatch):
    db = SessionLocal()
    try:
        r_admin = db.query(Role).filter(Role.code == "ADMIN").first()
        if not r_admin:
            r_admin = Role(code="ADMIN", name="ADMIN", permissions=["*"])
            db.add(r_admin)
            db.flush()
        user = User(
            email="admin.inc2@prison360.gov.in",
            full_name="Admin INC2",
            password_hash=hash_password("StrongPass@2026"),
            role_id=r_admin.id,
            is_active=True,
        )
        db.add(user)
        db.flush()

        # 1. Pipeline preserves Kannada & Hindi source_language_code even when text_mode='ENGLISH_TRANSLATION'
        seg_kn, det_kn, _, _ = analyze_and_persist_segment(
            db=db,
            text="I am happy today.",
            start_time_sec=0.0,
            end_time_sec=2.0,
            source_language_code="kn",
            text_mode="ENGLISH_TRANSLATION",
            translated_text="I am happy today.",
        )
        seg_hi, det_hi, _, _ = analyze_and_persist_segment(
            db=db,
            text="Tomorrow I will visit.",
            start_time_sec=2.0,
            end_time_sec=4.0,
            source_language_code="hi",
            text_mode="ENGLISH_TRANSLATION",
            translated_text="Tomorrow I will visit.",
        )
        db.commit()
        assert seg_kn.language_code == "kn"
        assert seg_kn.source_language_code == "kn"
        assert det_kn.language_code == "kn"
        assert seg_hi.language_code == "hi"
        assert seg_hi.source_language_code == "hi"
        assert det_hi.language_code == "hi"

        headers = {"Authorization": f"Bearer {create_access_token(user.id, r_admin.code)}"}
    finally:
        db.close()

    # 2. /translate preserves source_language & returns explicit Machine Translation labels
    class FakeResp:
        def __init__(self, payload: str):
            self._payload = payload

        def read(self) -> bytes:
            return self._payload.encode("utf-8")

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    monkeypatch.setattr(
        urllib.request,
        "urlopen",
        lambda req, timeout=8: FakeResp(json.dumps([[["I am very happy today.", "source"]]])),
    )

    res_kn = client.post(
        "/api/v1/translate",
        headers=headers,
        json={"text": "ನನಗೆ ಇಂದು ತುಂಬಾ ಸಂತೋಷವಾಗಿದೆ.", "target_lang": "en"},
    )
    assert res_kn.status_code == 200, res_kn.text
    b_kn = res_kn.json()
    assert b_kn["source_language"] == "kn"
    assert b_kn["text_mode"] == "MACHINE_TRANSLATION"
    assert b_kn["is_machine_translation"] is True
    assert b_kn["translation_label"] == "Machine Translation"

    res_hi = client.post(
        "/api/v1/translate",
        headers=headers,
        json={"text": "मैं आज बहुत खुश हूँ।", "target_lang": "en"},
    )
    assert res_hi.status_code == 200, res_hi.text
    b_hi = res_hi.json()
    assert b_hi["source_language"] == "hi"
    assert b_hi["text_mode"] == "MACHINE_TRANSLATION"
    assert b_hi["is_machine_translation"] is True
    assert b_hi["translation_label"] == "Machine Translation"
