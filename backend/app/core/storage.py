"""Protected evidence storage abstraction.

Sensitive audio recordings are NEVER served from a public static directory.
All access is routed through authenticated API endpoints with audit logging.
"""

from __future__ import annotations

import hashlib
import re
import uuid
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Tuple

from app.core.config import get_settings

ALLOWED_AUDIO_EXTENSIONS = {".wav", ".mp3", ".m4a", ".ogg", ".webm", ".flac", ".mp4", ".mov", ".mkv", ".avi"}
ALLOWED_EVIDENCE_EXTENSIONS = ALLOWED_AUDIO_EXTENSIONS | {".pdf", ".txt", ".json", ".csv", ".png", ".jpg", ".jpeg"}


def validate_audio_signature(data: bytes, ext: str) -> bool:
    """Validate audio/video file magic-byte signatures against the declared extension."""
    if not data or len(data) < 4:
        return False
    ext = ext.lower()
    if ext in {".wav", ".avi"}:
        return data[:4] == b"RIFF"
    if ext == ".mp3":
        return data[:3] == b"ID3" or (data[0] == 0xFF and (data[1] & 0xE0) == 0xE0)
    if ext == ".ogg":
        return data[:4] == b"OggS"
    if ext == ".flac":
        return data[:4] == b"fLaC"
    if ext in {".webm", ".mkv"}:
        return data[:4] == b"\x1a\x45\xdf\xa3"
    if ext in {".m4a", ".mp4", ".mov"}:
        return len(data) >= 8 and data[4:8] == b"ftyp"
    return False


def validate_evidence_signature(data: bytes, ext: str) -> bool:
    """Validate evidence file magic-byte / content signature against declared extension."""
    if not data:
        return False
    ext = ext.lower()
    if ext in ALLOWED_AUDIO_EXTENSIONS:
        return validate_audio_signature(data, ext)
    if ext == ".pdf":
        return data[:5] == b"%PDF-"
    if ext == ".png":
        return data[:8] == b"\x89PNG\r\n\x1a\n"
    if ext in (".jpg", ".jpeg"):
        return data[:3] == b"\xff\xd8\xff"
    if ext in (".txt", ".json", ".csv"):
        if b"\x00" in data[:1024]:
            return False
        try:
            data[:4096].decode("utf-8")
            return True
        except UnicodeDecodeError:
            return False
    return False


def sanitize_filename(filename: str) -> str:
    base = Path(filename).name
    cleaned = re.sub(r"[^a-zA-Z0-9._-]", "_", base)
    return cleaned[:120] if cleaned else "audio_upload.wav"


def compute_sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class StorageBackend(ABC):
    """Abstract storage interface allowing swap to S3/MinIO/GCS in production."""

    @abstractmethod
    def save_bytes(self, data: bytes, original_filename: str, prefix: str = "recordings") -> Tuple[str, str, int]:
        """Save bytes and return (storage_key, sha256_hex, size_bytes)."""

    @abstractmethod
    def get_path(self, storage_key: str) -> Path:
        """Resolve a local path for streaming (local backend)."""

    @abstractmethod
    def exists(self, storage_key: str) -> bool:
        """Check whether the object exists in protected storage."""

    @abstractmethod
    def verify_integrity(self, storage_key: str, expected_sha256: str) -> bool:
        """Recompute SHA-256 hash and compare to stored integrity hash."""

    def compute_sha256(self, storage_key: str) -> Optional[str]:
        """Compute current SHA-256 hex digest of stored object, or None if missing."""
        return None

    @abstractmethod
    def delete(self, storage_key: str) -> None:
        """Delete an object from storage."""


class LocalProtectedStorage(StorageBackend):
    """Local protected filesystem vault outside web roots."""

    def __init__(self, root: Path):
        self.root = root.resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def _safe_resolve(self, storage_key: str) -> Path:
        candidate = (self.root / storage_key).resolve()
        if not str(candidate).startswith(str(self.root)):
            raise ValueError("Invalid storage key: path traversal blocked")
        return candidate

    def save_bytes(self, data: bytes, original_filename: str, prefix: str = "recordings") -> Tuple[str, str, int]:
        safe_name = sanitize_filename(original_filename)
        ext = Path(safe_name).suffix.lower() or ".wav"
        unique_name = f"{uuid.uuid4().hex}{ext}"
        storage_key = f"{prefix}/{unique_name}"
        target = self._safe_resolve(storage_key)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        digest = compute_sha256_bytes(data)
        return storage_key, digest, len(data)

    def get_path(self, storage_key: str) -> Path:
        return self._safe_resolve(storage_key)

    def exists(self, storage_key: str) -> bool:
        try:
            return self._safe_resolve(storage_key).is_file()
        except ValueError:
            return False

    def compute_sha256(self, storage_key: str) -> Optional[str]:
        path = self._safe_resolve(storage_key)
        if not path.is_file():
            return None
        hasher = hashlib.sha256()
        with path.open("rb") as f:
            for chunk in iter(lambda: f.read(65536), b""):
                hasher.update(chunk)
        return hasher.hexdigest()

    def verify_integrity(self, storage_key: str, expected_sha256: str) -> bool:
        digest = self.compute_sha256(storage_key)
        if digest is None:
            return False
        return digest.lower() == expected_sha256.lower()

    def delete(self, storage_key: str) -> None:
        path = self._safe_resolve(storage_key)
        if path.is_file():
            path.unlink()


def get_storage_backend() -> StorageBackend:
    settings = get_settings()
    return LocalProtectedStorage(settings.storage_dir)

