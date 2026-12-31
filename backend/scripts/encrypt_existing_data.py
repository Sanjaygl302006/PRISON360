"""Controlled at-rest encryption migration script for existing audio and transcripts.

Defaults to --dry-run so existing data is NEVER modified without explicit --apply.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.core.database import SessionLocal  # noqa: E402
from app.core.encryption import (  # noqa: E402
    AUDIO_MAGIC,
    TEXT_PREFIX,
    encrypt_audio_bytes,
    encrypt_transcript_text,
    is_encryption_enabled,
)
from app.core.storage import get_storage_backend  # noqa: E402
from app.models.entities import Recording, TranscriptSegment  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Encrypt existing PRISON360 audio and transcripts.")
    parser.add_argument("--dry-run", action="store_true", help="Inspect unencrypted records without modifying data (default).")
    parser.add_argument("--apply", action="store_true", help="Actually encrypt records in-place (default is dry-run).")
    args = parser.parse_args()

    if args.apply and not is_encryption_enabled():
        print("ERROR: DATA_ENCRYPTION_KEY must be set before running --apply.", file=sys.stderr)
        return 2

    db = SessionLocal()
    storage = get_storage_backend()
    try:
        unencrypted_audio = 0
        for rec in db.query(Recording).filter(Recording.storage_key.is_not(None)).all():
            p = storage.get_path(rec.storage_key)
            if p.exists():
                raw = p.read_bytes()
                if not raw.startswith(AUDIO_MAGIC):
                    unencrypted_audio += 1
                    if args.apply:
                        p.write_bytes(encrypt_audio_bytes(raw))

        unencrypted_segs = 0
        for seg in db.query(TranscriptSegment).all():
            if seg.text and not seg.text.startswith(TEXT_PREFIX):
                unencrypted_segs += 1
                if args.apply:
                    seg.text = encrypt_transcript_text(seg.text)

        if args.apply:
            db.commit()
            print(f"APPLIED: Encrypted {unencrypted_audio} audio file(s) and {unencrypted_segs} transcript segment(s).")
        else:
            print(f"DRY-RUN: Found {unencrypted_audio} unencrypted audio file(s) and {unencrypted_segs} plaintext segment(s). No data modified.")
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
