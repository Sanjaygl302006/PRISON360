"""Automated tests for PRISON360 contextual dataset v2 schema, quality,
IAA (Cohen's Kappa), adjudication, import/export, splitting, and readiness checks.
"""

from __future__ import annotations

import csv
import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from prison360_ml.datasets.annotation_quality import (
    adjudicate_record,
    cohens_kappa,
    create_conversation_grouped_splits,
    detect_disagreements_and_iaa,
    evaluate_training_readiness,
    find_duplicates_and_near_duplicates,
)
from prison360_ml.datasets.contextual_schema import (
    AnnotationWorkflowStatus,
    ConsentStatus,
    ContextualDatasetRecord,
    DataSourceType,
    PrimaryContextLabel,
)

TEMPLATE_DIR = Path(__file__).resolve().parents[1] / "data" / "templates"


def _load_jsonl(path: Path) -> list[ContextualDatasetRecord]:
    return [
        ContextualDatasetRecord.model_validate_json(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def test_all_30_synthetic_examples_valid_and_marked():
    recs = _load_jsonl(TEMPLATE_DIR / "synthetic_contextual_examples_dev_only.jsonl")
    assert len(recs) == 30
    assert {r.language.value for r in recs} == {"kn", "en", "kn-en"}
    assert len({r.primary_label for r in recs}) == 10
    assert all(r.source_type == DataSourceType.SYNTHETIC_DEVELOPMENT_ONLY for r in recs)
    assert all(r.consent_status == ConsentStatus.NOT_APPLICABLE_SYNTHETIC for r in recs)


def test_rejects_unconsented_pii_bad_span_and_missing_license():
    base = {
        "sample_id": "T-1",
        "conversation_id": "C-1",
        "segment_id": "S-1",
        "language": "en",
        "original_text": "Please send clothes on Sunday.",
        "primary_label": "ROUTINE_CONVERSATION",
        "context_type": "ORDINARY",
        "annotator_id": "anon_01",
        "source_type": "MANUALLY_ANNOTATED_AUTHORISED",
        "consent_status": "PENDING",
        "dataset_version": "2.0.0",
    }
    # Unconsented rejected
    with pytest.raises(ValidationError):
        ContextualDatasetRecord.model_validate(base)

    # PII in annotator_id rejected
    with pytest.raises(ValidationError):
        ContextualDatasetRecord.model_validate({**base, "consent_status": "AUTHORISED_CONSENTED", "annotator_id": "john@example.org"})

    # Invalid phone in conversation_id rejected
    with pytest.raises(ValidationError):
        ContextualDatasetRecord.model_validate({**base, "consent_status": "AUTHORISED_CONSENTED", "conversation_id": "9876543210"})

    # evidence_span missing from text rejected
    with pytest.raises(ValidationError):
        ContextualDatasetRecord.model_validate({**base, "consent_status": "AUTHORISED_CONSENTED", "evidence_span": "nonexistent phrase"})

    # PUBLIC_DATASET missing license/provenance rejected
    with pytest.raises(ValidationError):
        ContextualDatasetRecord.model_validate({
            **base,
            "source_type": "PUBLIC_DATASET",
            "consent_status": "PUBLIC_LICENSE_VERIFIED",
        })


def test_iaa_disagreement_detection_and_adjudication():
    p1 = _load_jsonl(TEMPLATE_DIR / "synthetic_contextual_examples_dev_only.jsonl")
    p2 = _load_jsonl(TEMPLATE_DIR / "synthetic_pass2_examples_dev_only.jsonl")
    iaa = detect_disagreements_and_iaa(p1, p2)

    assert iaa["paired_independent_count"] == 10
    assert iaa["disagreement_count"] == 2
    assert iaa["primary_percent_agreement"] == 0.8
    assert iaa["primary_cohens_kappa"] is not None
    assert 0.5 < iaa["primary_cohens_kappa"] < 0.9

    # Self-adjudication rejected
    rec = p1[0]
    with pytest.raises(ValueError):
        adjudicate_record(rec, "anon_syn_01", PrimaryContextLabel.ROUTINE_CONVERSATION, "self")

    # Independent human adjudication succeeds
    adj = adjudicate_record(rec, "anon_adj_01", PrimaryContextLabel.ROUTINE_CONVERSATION, "Verified routine.")
    assert adj.annotation_status == AnnotationWorkflowStatus.ADJUDICATED
    assert adj.adjudicator_id == "anon_adj_01"

    assert cohens_kappa(["A", "B", "A"], ["A", "B", "A"]) == 1.0


def test_readiness_excludes_synthetic_and_splits_group_by_conversation(tmp_path: Path):
    recs = _load_jsonl(TEMPLATE_DIR / "synthetic_contextual_examples_dev_only.jsonl")
    readiness = evaluate_training_readiness(recs)
    assert readiness["overall_status"] == "NOT_READY_INSUFFICIENT_REAL_DATA"
    assert readiness["real_labelled_records"] == 0
    assert readiness["synthetic_dev_records_excluded"] == 30

    # Splits refuse synthetic by default
    out = tmp_path / "split.json"
    with pytest.raises(ValueError):
        create_conversation_grouped_splits(recs, out, allow_synthetic_dev=False)

    # Explicit opt-in builds leak-free grouped splits
    manifest = create_conversation_grouped_splits(recs, out, seed=42, allow_synthetic_dev=True)
    assert manifest["conversation_overlaps"] == {"train_val": 0, "train_test": 0, "val_test": 0}
    assert sum(manifest["counts"].values()) == 30

    # Never silently overwrites existing split
    with pytest.raises(FileExistsError):
        create_conversation_grouped_splits(recs, out, seed=42, allow_synthetic_dev=True)


def test_duplicates_and_import_export_roundtrip(tmp_path: Path):
    recs = _load_jsonl(TEMPLATE_DIR / "synthetic_contextual_examples_dev_only.jsonl")
    dup_res = find_duplicates_and_near_duplicates(recs + [recs[0]])
    assert dup_res["exact_duplicate_group_count"] >= 1

    # Import CSV with one bad row -> rejects cleanly without crashing
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
    from export_annotation_pack import export_pack
    from import_contextual_dataset import import_and_validate

    csv_path = tmp_path / "export.csv"
    export_pack(TEMPLATE_DIR / "synthetic_contextual_examples_dev_only.jsonl", csv_path, blind=False)
    assert csv_path.exists()

    # Append one unconsented row
    with csv_path.open("a", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["BAD-1", "C-99", "S-1", "en", "hello", "", "", "", "ROUTINE_CONVERSATION", "", "ORDINARY", "anon_01", "ANNOTATED", "", "", "MANUALLY_ANNOTATED_AUTHORISED", "DENIED", "2.0.0", "", ""])

    out_jsonl = tmp_path / "imported.jsonl"
    rej_json = tmp_path / "rej.json"
    summary = import_and_validate(csv_path, out_jsonl, dataset_version="2.0.0", rejections_json=rej_json)
    assert summary["accepted_count"] == 30
    assert summary["rejected_count"] == 1
    assert rej_json.exists()

    # Blind export strips labels
    blind_csv = tmp_path / "blind.csv"
    export_pack(out_jsonl, blind_csv, blind=True)
    rows = list(csv.DictReader(blind_csv.open("r", encoding="utf-8")))
    assert len(rows) == 30
    assert all(r["primary_label"] == "" and r["annotator_id"] == "" for r in rows)

