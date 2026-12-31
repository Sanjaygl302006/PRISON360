"""PS 7 Increment 5 tests: AES-256-GCM audio & transcript at-rest encryption + tamper/key checks."""

from __future__ import annotations

import pytest
from cryptography.exceptions import InvalidTag

from app.core.encryption import (
    AUDIO_MAGIC,
    TEXT_PREFIX,
    decrypt_audio_bytes,
    decrypt_transcript_text,
    encrypt_audio_bytes,
    encrypt_transcript_text,
)


def test_audio_encryption_roundtrip_and_tamper_detection():
    key = "test-strong-data-encryption-key-32b"
    plaintext = b"RIFF....WAVEfmt audio-bytes-here"

    enc = encrypt_audio_bytes(plaintext, key_override=key)
    assert enc.startswith(AUDIO_MAGIC)
    assert plaintext not in enc
    assert decrypt_audio_bytes(enc, key_override=key) == plaintext

    # Wrong key fails closed
    with pytest.raises(InvalidTag):
        decrypt_audio_bytes(enc, key_override="wrong-key")

    # Tampered ciphertext fails closed
    tampered = bytearray(enc)
    tampered[-1] ^= 0xFF
    with pytest.raises(InvalidTag):
        decrypt_audio_bytes(bytes(tampered), key_override=key)

    # Legacy unencrypted audio passes through cleanly
    assert decrypt_audio_bytes(plaintext, key_override=key) == plaintext


def test_transcript_encryption_roundtrip_and_legacy_passthrough():
    key = "test-strong-data-encryption-key-32b"
    sample = "ನನಗೆ ಇಂದು ತುಂಬಾ ಸಂತೋಷವಾಗಿದೆ."

    enc = encrypt_transcript_text(sample, key_override=key)
    assert enc.startswith(TEXT_PREFIX)
    assert sample not in enc
    assert decrypt_transcript_text(enc, key_override=key) == sample

    # Missing key fails closed on encrypted transcript
    with pytest.raises(ValueError):
        decrypt_transcript_text(enc, key_override="")

    # Legacy plaintext transcript passes through cleanly
    assert decrypt_transcript_text(sample, key_override=key) == sample
