"""Dataset validation & quality report generation (duplicates, missing files, invalid timestamps, balance)."""

from __future__ import annotations

import hashlib
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional

from prison360_ml.datasets.schemas import DatasetManifest, DatasetTask


def _file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def validate_manifest(manifest: DatasetManifest, base_dir: Optional[Path] = None) -> Dict[str, Any]:
    """Return a structured dataset quality & validation report."""
    issues: List[Dict[str, Any]] = []
    seen_text: set[str] = set()
    seen_audio_hashes: set[str] = set()
    label_counts: Counter = Counter()
    lang_counts: Counter = Counter()

    for idx, rec in enumerate(manifest.records):
        rid = str(rec.get("record_id", f"row-{idx}"))

        # Language distribution
        lang = str(rec.get("language", "unknown"))
        lang_counts[lang] += 1

        # Audio file existence & duplicate check
        audio_path_str = rec.get("audio_path")
        if audio_path_str:
            p = Path(audio_path_str)
            if not p.is_absolute() and base_dir:
                p = base_dir / p
            if not p.is_file():
                issues.append({"severity": "ERROR", "record_id": rid, "code": "MISSING_AUDIO_FILE", "detail": str(p)})
            else:
                if p.stat().st_size == 0:
                    issues.append({"severity": "ERROR", "record_id": rid, "code": "EMPTY_AUDIO_FILE", "detail": str(p)})
                else:
                    digest = _file_sha256(p)
                    if digest in seen_audio_hashes:
                        issues.append({"severity": "WARNING", "record_id": rid, "code": "DUPLICATE_AUDIO", "detail": digest[:12]})
                    seen_audio_hashes.add(digest)

        # Timestamps
        start = rec.get("start_time_sec")
        end = rec.get("end_time_sec")
        if start is not None and end is not None:
            if float(start) < 0 or float(end) <= float(start):
                issues.append({"severity": "ERROR", "record_id": rid, "code": "INVALID_TIMESTAMPS", "detail": f"{start}..{end}"})

        # Text / transcript duplicates
        text = str(rec.get("text") or rec.get("transcript") or "").strip()
        if manifest.task in (DatasetTask.ASR, DatasetTask.CONTEXTUAL_CLASSIFICATION) and not text:
            issues.append({"severity": "ERROR", "record_id": rid, "code": "MISSING_TEXT", "detail": "Empty text/transcript"})
        elif text:
            norm = " ".join(text.lower().split())
            if norm in seen_text:
                issues.append({"severity": "WARNING", "record_id": rid, "code": "DUPLICATE_TEXT", "detail": rid})
            seen_text.add(norm)

        # Label check
        label = rec.get("label")
        if manifest.task in (DatasetTask.CONTEXTUAL_CLASSIFICATION, DatasetTask.LANGUAGE_ID):
            if not label:
                issues.append({"severity": "ERROR", "record_id": rid, "code": "MISSING_LABEL", "detail": "Missing label"})
            else:
                label_counts[str(label)] += 1

    error_count = sum(1 for i in issues if i["severity"] == "ERROR")
    warning_count = sum(1 for i in issues if i["severity"] == "WARNING")

    # Class imbalance hint
    imbalance_ratio = None
    if len(label_counts) >= 2:
        counts = list(label_counts.values())
        imbalance_ratio = round(max(counts) / max(1, min(counts)), 2)

    return {
        "dataset_id": manifest.dataset_id,
        "dataset_name": manifest.dataset_name,
        "version": manifest.version,
        "task": manifest.task.value,
        "total_records": len(manifest.records),
        "error_count": error_count,
        "warning_count": warning_count,
        "is_valid": len(manifest.records) > 0 and error_count == 0,
        "language_distribution": dict(lang_counts),
        "label_distribution": dict(label_counts),
        "class_imbalance_ratio": imbalance_ratio,
        "issues": issues,
    }

