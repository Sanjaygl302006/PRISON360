"""Export annotation-ready CSV/JSONL packs for blind first/second-pass annotation."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from typing import List

from prison360_ml.datasets.contextual_schema import ContextualDatasetRecord, REQUIRED_ANNOTATION_FIELDS


def load_jsonl_records(path: Path) -> List[ContextualDatasetRecord]:
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        s = line.strip()
        if s:
            rows.append(ContextualDatasetRecord.model_validate_json(s))
    return rows


def export_pack(input_jsonl: Path, output_path: Path, blind: bool = False) -> int:
    records = load_jsonl_records(input_jsonl)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    suffix = output_path.suffix.lower()

    export_rows = []
    for r in records:
        d = r.model_dump(mode="json")
        d["secondary_labels"] = ";".join(d.get("secondary_labels") or [])
        if blind:
            d["primary_label"] = ""
            d["secondary_labels"] = ""
            d["context_type"] = ""
            d["annotator_id"] = ""
            d["annotation_status"] = "DRAFT"
            d["confidence"] = ""
            d["evidence_span"] = ""
        export_rows.append(d)

    fields = REQUIRED_ANNOTATION_FIELDS + ["license", "provenance_ref"]
    if suffix == ".csv":
        with output_path.open("w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(export_rows)
    elif suffix == ".jsonl":
        with output_path.open("w", encoding="utf-8") as f:
            for d in export_rows:
                f.write(json.dumps(d, ensure_ascii=False) + "\n")
    else:
        raise ValueError("Output must be .csv or .jsonl.")
    return len(export_rows)


def main() -> int:
    p = argparse.ArgumentParser(description="Export annotation-ready CSV/JSONL pack.")
    p.add_argument("--input", required=True, help="Validated JSONL input.")
    p.add_argument("--output", required=True, help="Output .csv or .jsonl path.")
    p.add_argument("--blind", action="store_true", help="Strip existing labels for independent second-pass annotation.")
    args = p.parse_args()
    n = export_pack(Path(args.input), Path(args.output), blind=args.blind)
    print(f"Exported {n} record(s) to {args.output} (blind={args.blind})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

