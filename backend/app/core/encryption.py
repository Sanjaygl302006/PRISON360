"""At-rest AES-256-GCM encryption for stored audio binaries and transcript text.

Key Management Rules:
- Encryption key is read ONLY from `Settings.data_encryption_key` (`DATA_ENCRYPTION_KEY` env var).
- Never hardcode keys, never store keys in the database, and never log key material.
- Legacy unencrypted audio/transcripts remain readable until explicitly migrated.
"""

from __future__ import annotations

import base64
import hashlib
import os
from typing import Optional

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.core.config import get_settings

AUDIO_MAGIC = b"P360AUD1"
TEXT_PREFIX = "ENC1:"


def _resolve_key(override_key: Optional[str] = None) -> Optional[bytes]:
    raw = override_key if override_key is not None else get_settings().data_encryption_key
    if not raw or not raw.strip():
        return None
    return hashlib.sha256(f"PRISON360-DATA-KEY:{raw.strip()}".encode("utf-8")).digest()


def is_encryption_enabled(override_key: Optional[str] = None) -> bool:
    return _resolve_key(override_key) is not None


def encrypt_audio_bytes(plaintext: bytes, *, aad: bytes = b"audio", key_override: Optional[str] = None) -> bytes:
    key = _resolve_key(key_override)
    if key is None:
        return plaintext
    nonce = os.urandom(12)
    ct = AESGCM(key).encrypt(nonce, plaintext, aad)
    return AUDIO_MAGIC + nonce + ct


def decrypt_audio_bytes(blob: bytes, *, aad: bytes = b"audio", key_override: Optional[str] = None) -> bytes:
    if not blob.startswith(AUDIO_MAGIC):
        return blob  # Legacy unencrypted audio
    key = _resolve_key(key_override)
    if key is None:
        raise ValueError("DATA_ENCRYPTION_KEY is required to decrypt protected audio.")
    nonce = blob[len(AUDIO_MAGIC) : len(AUDIO_MAGIC) + 12]
    ct = blob[len(AUDIO_MAGIC) + 12 :]
    return AESGCM(key).decrypt(nonce, ct, aad)


def encrypt_transcript_text(text: str, *, key_override: Optional[str] = None) -> str:
    if not text or text.startswith(TEXT_PREFIX):
        return text
    key = _resolve_key(key_override)
    if key is None:
        return text
    nonce = os.urandom(12)
    ct = AESGCM(key).encrypt(nonce, text.encode("utf-8"), b"transcript")
    return TEXT_PREFIX + base64.b64encode(nonce + ct).decode("ascii")


def decrypt_transcript_text(value: str, *, key_override: Optional[str] = None) -> str:
    if not value or not value.startswith(TEXT_PREFIX):
        return value  # Legacy plaintext transcript
    key = _resolve_key(key_override)
    if key is None:
        raise ValueError("DATA_ENCRYPTION_KEY is required to decrypt protected transcript.")
    raw = base64.b64decode(value[len(TEXT_PREFIX) :].encode("ascii"))
    nonce, ct = raw[:12], raw[12:]
    return AESGCM(key).decrypt(nonce, ct, b"transcript").decode("utf-8")
