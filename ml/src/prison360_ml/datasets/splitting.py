"""Deterministic, leakage-free train/validation/test splitting.

Groups records by speaker ID or conversation ID so the same speaker or
conversation never crosses split boundaries. Refuses to silently overwrite
an existing split manifest.
"""

from __future__ import annotations

import json
import random
from pathlib import Path
from typing import Any, Dict, List


def create_grouped_splits(
    records: List[Dict[str, Any]],
    output_path: Path,
    train_ratio: float = 0.70,
    val_ratio: float = 0.15,
    seed: int = 42,
    group_keys: tuple[str, ...] = ("anonymous_speaker_id", "conversation_id"),
    overwrite: bool = False,
) -> Dict[str, Any]:
    """Create deterministic train/val/test split manifests grouped by speaker/conversation."""
    if output_path.exists() and not overwrite:
        raise FileExistsError(
            f"Split manifest already exists at {output_path}. "
            "Pass overwrite=True explicitly to regenerate (never silently overwrite splits)."
        )
    if not records:
        raise ValueError("Cannot split an empty dataset.")
    if not (0.0 < train_ratio < 1.0 and 0.0 <= val_ratio < 1.0 and train_ratio + val_ratio < 1.0):
        raise ValueError("Invalid split ratios: train_ratio + val_ratio must be < 1.0.")

    # Assign each record to a leakage-safe group key
    groups: Dict[str, List[Dict[str, Any]]] = {}
    for idx, rec in enumerate(records):
        gkey = None
        for k in group_keys:
            val = rec.get(k)
            if val:
                gkey = f"{k}:{val}"
                break
        if gkey is None:
            gkey = f"record:{rec.get('record_id', idx)}"
        groups.setdefault(gkey, []).append(rec)

    group_names = sorted(groups.keys())
    rng = random.Random(seed)
    rng.shuffle(group_names)

    n_total = len(group_names)
    n_train = max(1, int(round(n_total * train_ratio)))
    n_val = max(1, int(round(n_total * val_ratio))) if n_total >= 3 else 0
    if n_train + n_val >= n_total and n_total >= 3:
        n_train = max(1, n_total - 2)
        n_val = 1

    train_groups = set(group_names[:n_train])
    val_groups = set(group_names[n_train : n_train + n_val])

    splits: Dict[str, List[Dict[str, Any]]] = {"train": [], "val": [], "test": []}
    for gname, rows in groups.items():
        if gname in train_groups:
            splits["train"].extend(rows)
        elif gname in val_groups:
            splits["val"].extend(rows)
        else:
            splits["test"].extend(rows)

    manifest = {
        "seed": seed,
        "group_keys": list(group_keys),
        "counts": {k: len(v) for k, v in splits.items()},
        "group_counts": {
            "train": len(train_groups),
            "val": len(val_groups),
            "test": len(group_names) - len(train_groups) - len(val_groups),
        },
        "splits": splits,
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    return manifest

