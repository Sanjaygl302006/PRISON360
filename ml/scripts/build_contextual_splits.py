"""Generate reproducible conversation-grouped train/val/test split manifests."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from prison360_ml.datasets.annotation_quality import create_conversation_grouped_splits
from prison360_ml.datasets.contextual_schema import ContextualDatasetRecord


def main() -> int:
    p = argparse.ArgumentParser(description="Build leak-free conversation-grouped train/val/test splits.")
    p.add_argument("--input", required=True, help="Validated JSONL input.")
    p.add_argument("--output", required=True, help="Output split JSON manifest path.")
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--overwrite", action="store_true")
    p.add_argument("--allow-synthetic-dev", action="store_true", help="Explicit opt-in for dev-only synthetic fixtures.")
    args = p.parse_args()

    records = [
        ContextualDatasetRecord.model_validate_json(line)
        for line in Path(args.input).read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    manifest = create_conversation_grouped_splits(
        records=records,
        output_path=Path(args.output),
        seed=args.seed,
        overwrite=args.overwrite,
        allow_synthetic_dev=args.allow_synthetic_dev,
    )
    print(json.dumps({
        "counts": manifest["counts"],
        "conversation_counts": manifest["conversation_counts"],
        "conversation_overlaps": manifest["conversation_overlaps"],
        "exact_text_overlaps": manifest["exact_text_overlaps"],
        "output": args.output,
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

