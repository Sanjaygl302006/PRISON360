"""Import & validate CSV/JSONL contextual dataset records for PRISON360.

Rejects invalid schema, missing provenance, unconsented/denied/unknown records,
and PII inside anonymous ID fields. Emits a clean versioned JSONL + rejection report.
"""

from __future__ import annotations

import argparse
import csv
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

from pydantic import ValidationError

from prison360_ml.datasets.contextual_schema import ContextualDatasetRecord


def _read_rows(input_path: Path) -> List[Dict[str, Any]]:
    suffix = input_path.suffix.lower()
    if suffix == ".jsonl":
        rows = []
        for line in input_path.read_text(encoding="utf-8").splitlines():
            s = line.strip()
            if s:
                rows.append(json.loads(s))
        return rows
    if suffix == ".csv":
        with input_path.open("r", encoding="utf-8", newline="") as f:
            reader = csv.DictReader(f)
            rows = []
            for raw in reader:
                row = dict(raw)
                # Parse secondary_labels semicolon/comma list
                sec = (row.get("secondary_labels") or "").strip()
                row["secondary_labels"] = [x.strip() for x in sec.replace(";", ",").split(",") if x.strip()] if sec else []
                conf = (row.get("confidence") or "").strip()
                row["confidence"] = float(conf) if conf else None
                for opt in ("translated_text", "evidence_span", "license", "provenance_ref", "adjudicator_id", "adjudication_note"):
                    if opt in row and (row[opt] is None or str(row[opt]).strip() == ""):
                        row[opt] = None
                rows.append(row)
            return rows
    raise ValueError(f"Unsupported input format '{suffix}'. Use .csv or .jsonl.")


def import_and_validate(
    input_path: Path,
    output_jsonl: Path,
    dataset_version: str,
    rejections_json: Path | None = None,
) -> Dict[str, Any]:
    raw_rows = _read_rows(input_path)
    accepted: List[ContextualDatasetRecord] = []
    rejected: List[Dict[str, Any]] = []

    for idx, row in enumerate(raw_rows, start=1):
        row = dict(row)
        row.setdefault("dataset_version", dataset_version)
        try:
            rec = ContextualDatasetRecord.model_validate(row)
            accepted.append(rec)
        except (ValidationError, ValueError) as exc:
            rejected.append({
                "row_number": idx,
                "sample_id": row.get("sample_id"),
                "reason": str(exc).splitlines()[0:3],
            })

    output_jsonl.parent.mkdir(parents=True, exist_ok=True)
    with output_jsonl.open("w", encoding="utf-8") as f:
        for rec in accepted:
            f.write(rec.model_dump_json() + "\n")

    summary = {
        "imported_at": datetime.now(timezone.utc).isoformat(),
        "input_file": str(input_path),
        "output_jsonl": str(output_jsonl),
        "dataset_version": dataset_version,
        "total_rows": len(raw_rows),
        "accepted_count": len(accepted),
        "rejected_count": len(rejected),
        "rejections": rejected,
    }
    if rejections_json:
        rejections_json.parent.mkdir(parents=True, exist_ok=True)
        rejections_json.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    return summary


def main() -> int:
    p = argparse.ArgumentParser(description="Import and validate PRISON360 CSV/JSONL contextual annotations.")
    p.add_argument("--input", required=True, help="Path to source .csv or .jsonl file.")
    p.add_argument("--output", required=True, help="Path to write validated .jsonl output.")
    p.add_argument("--version", default="1.0.0", help="Dataset version tag.")
    p.add_argument("--rejections", default=None, help="Optional JSON path for rejected rows report.")
    args = p.parse_args()

    res = import_and_validate(
        Path(args.input),
        Path(args.output),
        dataset_version=args.version,
        rejections_json=Path(args.rejections) if args.rejections else None,
    )
    print(json.dumps({k: res[k] for k in ("total_rows", "accepted_count", "rejected_count", "output_jsonl")}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

