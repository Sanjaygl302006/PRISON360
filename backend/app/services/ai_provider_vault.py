"""Encrypted-at-rest AI & Translation Provider API Key Vault (Admin-only)."""

from __future__ import annotations

import base64
import hashlib
import os
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.entities import SystemSetting, User
from app.services.audit import record_audit_event

VAULT_SETTING_KEY = "ai_provider_vault"

SUPPORTED_PROVIDERS: Dict[str, Dict[str, str]] = {
    "gemini": {"label": "Google Gemini", "default_model": "gemini-2.0-flash"},
    "openai": {"label": "ChatGPT / OpenAI", "default_model": "gpt-4o-mini"},
    "claude": {"label": "Anthropic Claude", "default_model": "claude-3-5-sonnet-latest"},
    "groq": {"label": "Groq Cloud", "default_model": "llama-3.3-70b-versatile"},
    "sarvam": {"label": "Sarvam AI (Indic)", "default_model": "saaras:v2"},
    "custom": {"label": "Other / Custom API", "default_model": "custom-model"},
}


def _vault_key() -> bytes:
    secret = get_settings().secret_key or "prison360-vault-fallback"
    return hashlib.sha256(f"AI-VAULT:{secret}".encode("utf-8")).digest()


def _encrypt_key(raw_key: str) -> str:
    nonce = os.urandom(12)
    ct = AESGCM(_vault_key()).encrypt(nonce, raw_key.encode("utf-8"), b"PRISON360-AI-KEY")
    return base64.b64encode(nonce + ct).decode("ascii")


def _decrypt_key(token: str) -> str:
    blob = base64.b64decode(token.encode("ascii"))
    nonce, ct = blob[:12], blob[12:]
    return AESGCM(_vault_key()).decrypt(nonce, ct, b"PRISON360-AI-KEY").decode("utf-8")


def _mask_key(raw_key: str) -> str:
    if len(raw_key) <= 8:
        return "****"
    return f"{raw_key[:4]}...{raw_key[-4:]}"


def _load_raw_vault(db: Session) -> Dict[str, Dict[str, Any]]:
    row = db.query(SystemSetting).filter(SystemSetting.key == VAULT_SETTING_KEY).first()
    return dict(row.value or {}) if row else {}


def list_provider_configs(db: Session) -> List[Dict[str, Any]]:
    raw = _load_raw_vault(db)
    out: List[Dict[str, Any]] = []
    for code, meta in SUPPORTED_PROVIDERS.items():
        cfg = raw.get(code) or {}
        out.append(
            {
                "provider": code,
                "label": meta["label"],
                "configured": bool(cfg.get("encrypted_api_key")),
                "masked_key": cfg.get("masked_key", ""),
                "enabled": bool(cfg.get("enabled", False)),
                "model": cfg.get("model") or meta["default_model"],
                "use_for_translation": bool(cfg.get("use_for_translation", True)),
                "use_for_detection": bool(cfg.get("use_for_detection", False)),
                "endpoint_url": cfg.get("endpoint_url", ""),
                "updated_at": cfg.get("updated_at"),
            }
        )
    return out


def upsert_provider_config(
    db: Session,
    *,
    actor: User,
    provider: str,
    api_key: Optional[str] = None,
    model: Optional[str] = None,
    enabled: Optional[bool] = None,
    use_for_translation: Optional[bool] = None,
    use_for_detection: Optional[bool] = None,
    endpoint_url: Optional[str] = None,
    clear_key: bool = False,
    ip_address: Optional[str] = None,
) -> List[Dict[str, Any]]:
    code = (provider or "").strip().lower()
    if code not in SUPPORTED_PROVIDERS:
        raise HTTPException(status_code=400, detail=f"Unsupported AI provider: {provider}")

    row = db.query(SystemSetting).filter(SystemSetting.key == VAULT_SETTING_KEY).first()
    if not row:
        row = SystemSetting(
            key=VAULT_SETTING_KEY,
            value={},
            description="Encrypted AI & Translation provider API key vault (secrets never returned in plaintext).",
        )
        db.add(row)
        db.flush()

    vault = dict(row.value or {})
    entry = dict(vault.get(code) or {})

    if clear_key:
        entry.pop("encrypted_api_key", None)
        entry["masked_key"] = ""
        entry["enabled"] = False
    elif api_key is not None and api_key.strip():
        clean_key = api_key.strip()
        entry["encrypted_api_key"] = _encrypt_key(clean_key)
        entry["masked_key"] = _mask_key(clean_key)
        if enabled is None:
            entry["enabled"] = True

    if model is not None:
        entry["model"] = model.strip() or SUPPORTED_PROVIDERS[code]["default_model"]
    if enabled is not None and not clear_key:
        entry["enabled"] = bool(enabled)
    if use_for_translation is not None:
        entry["use_for_translation"] = bool(use_for_translation)
    if use_for_detection is not None:
        entry["use_for_detection"] = bool(use_for_detection)
    if endpoint_url is not None:
        entry["endpoint_url"] = endpoint_url.strip()
    entry["updated_at"] = datetime.now(timezone.utc).isoformat()

    vault[code] = entry
    row.value = vault
    record_audit_event(
        db,
        action="AI_PROVIDER_CONFIG_UPDATED",
        resource_type="AI_PROVIDER",
        resource_id=code,
        actor=actor,
        details={
            "provider": code,
            "configured": bool(entry.get("encrypted_api_key")),
            "enabled": bool(entry.get("enabled", False)),
            "use_for_translation": bool(entry.get("use_for_translation", True)),
            "use_for_detection": bool(entry.get("use_for_detection", False)),
        },
        ip_address=ip_address,
    )
    db.commit()
    return list_provider_configs(db)


def get_active_provider_secret(db: Session, *, task: str = "translation") -> Optional[Dict[str, str]]:
    """Internal helper returning decrypted key for enabled provider (never exposed over HTTP)."""
    raw = _load_raw_vault(db)
    flag = "use_for_translation" if task == "translation" else "use_for_detection"
    for code, cfg in raw.items():
        if cfg.get("enabled") and cfg.get(flag) and cfg.get("encrypted_api_key"):
            try:
                return {
                    "provider": code,
                    "model": cfg.get("model") or SUPPORTED_PROVIDERS.get(code, {}).get("default_model", ""),
                    "api_key": _decrypt_key(cfg["encrypted_api_key"]),
                    "endpoint_url": cfg.get("endpoint_url", ""),
                }
            except Exception:
                continue
    return None
