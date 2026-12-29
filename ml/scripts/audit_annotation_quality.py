"""Run annotation quality audit: distributions, duplicates, near-duplicates,
optional double-annotation IAA (Cohen's Kappa), and training-readiness verdict.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from prison360_ml.datasets.annotation_quality import (
    compute_distributions,
    detect_disagreements_and_iaa,
    evaluate_training_readiness,
    find_duplicates_and_near_duplicates,
)
from prison360_ml.datasets.contextual_schema import ContextualDatasetRecord


def _load(path: Path) -> list[ContextualDatasetRecord]:
    return [
        ContextualDatasetRecord.model_validate_json(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def main() -> int:
    p = argparse.ArgumentParser(description="Audit PRISON360 contextual annotation quality.")
    p.add_argument("--pass1", required=True, help="Validated JSONL (primary annotation pass).")
    p.add_argument("--pass2", default=None, help="Optional independent second-pass JSONL for IAA & disagreement detection.")
    p.add_argument("--output-json", default=None, help="Optional path to save audit JSON report.")
    args = p.parse_args()

    r1 = _load(Path(args.pass1))
    report = {
        "distributions": compute_distributions(r1),
        "duplicates": find_duplicates_and_near_duplicates(r1),
        "training_readiness": evaluate_training_readiness(r1),
        "inter_annotator_agreement": None,
    }
    if args.pass2:
        r2 = _load(Path(args.pass2))
        report["inter_annotator_agreement"] = detect_disagreements_and_iaa(r1, r2)

    txt = json.dumps(report, indent=2, ensure_ascii=False)
    if args.output_json:
        out = Path(args.output_json)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(txt, encoding="utf-8")
    print(txt)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

