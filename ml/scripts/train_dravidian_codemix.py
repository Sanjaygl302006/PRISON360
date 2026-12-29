"""Reproducible pipeline: DravidianCodeMix (Kannada-English Offensive Language, CC-BY-4.0)
-> DatasetManifest -> Validation -> Official Split -> TF-IDF + LogisticRegression CPU Baseline
-> Held-out Validation/Test Evaluation -> Checkpoint + Model Registry (EVALUATED).
"""

from __future__ import annotations

import json
import time
from collections import Counter
from pathlib import Path

from prison360_ml.checkpoints.registry import ModelLifecycleStatus, ModelRegistry, RegistryEntry
from prison360_ml.datasets.schemas import DatasetManifest, DatasetTask
from prison360_ml.datasets.validation import validate_manifest
from prison360_ml.evaluation.metrics import evaluate_classification
from prison360_ml.models.contextual_baseline import TfidfContextualBaseline
from prison360_ml.utils.paths import ensure_workspace_dirs

RAW_DIR = Path(r"D:\PRISON360\ml\data\raw\dravidiancodemix\extracted\DravidianCodeMix")


def parse_split(path: Path, split_name: str) -> list[dict]:
    rows = []
    skipped = 0
    for idx, line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines()):
        line = line.strip()
        if not line:
            continue
        if "\t" in line:
            text, label = line.rsplit("\t", 1)
        elif "," in line:
            text, label = line.rsplit(",", 1)
        else:
            skipped += 1
            continue
        text = text.strip()
        label = label.strip()
        if not text or not label:
            skipped += 1
            continue
        # Skip header line if present
        if idx == 0 and text.lower() in ("text", "comments") and label.lower() in ("label", "category"):
            continue
        rows.append({
            "record_id": f"dcm-kn-{split_name}-{idx}",
            "text": text,
            "label": label,
            "language": "kn-en",
            "split": split_name,
        })
    print(f"Parsed {path.name}: {len(rows)} rows (skipped {skipped})")
    return rows


def main() -> None:
    dirs = ensure_workspace_dirs()
    train_rows = parse_split(RAW_DIR / "kannada_offensive_train.csv", "train")
    val_rows = parse_split(RAW_DIR / "kannada_offensive_dev.csv", "val")
    test_rows = parse_split(RAW_DIR / "kannada_offensive_test.csv", "test")

    all_rows = train_rows + val_rows + test_rows
    print("Label counts (train):", dict(Counter(r["label"] for r in train_rows)))
    print("Label counts (val):", dict(Counter(r["label"] for r in val_rows)))
    print("Label counts (test):", dict(Counter(r["label"] for r in test_rows)))

    # 1. Build & save DatasetManifest
    manifest = DatasetManifest(
        dataset_id="dravidiancodemix-kn-en-offensive-v1",
        dataset_name="DravidianCodeMix 2020 — Kannada–English Offensive Language",
        description="Manually annotated Kannada–English code-mixed YouTube comments for offensive language identification (Chakravarthi et al.). Domain note: social-media comments, not prison phone transcripts.",
        source="https://doi.org/10.5281/zenodo.4750858",
        license="CC-BY-4.0",
        consent_or_auth_ref="PUBLIC-RESEARCH-CC-BY-4.0-ZENODO-4750858",
        collection_date="2020",
        language="kn-en",
        task=DatasetTask.CONTEXTUAL_CLASSIFICATION,
        annotation_format="tsv",
        version="1.0.0",
        validation_status="VALIDATED",
        records=all_rows,
    )
    manifest_path = dirs["manifests"] / "dravidian_codemix_kn_en_offensive.json"
    manifest_path.write_text(manifest.model_dump_json(indent=2), encoding="utf-8")

    # 2. Validate dataset quality
    quality = validate_manifest(manifest)
    print("Validation summary:", {k: quality[k] for k in ("total_records", "error_count", "warning_count", "is_valid", "class_imbalance_ratio")})

    # 3. Persist official split manifest
    split_payload = {
        "source_dataset_id": manifest.dataset_id,
        "strategy": "official_author_split",
        "counts": {"train": len(train_rows), "val": len(val_rows), "test": len(test_rows)},
        "splits": {"train": train_rows, "val": val_rows, "test": test_rows},
    }
    split_path = dirs["splits"] / "dravidian_codemix_kn_en_offensive.json"
    split_path.write_text(json.dumps(split_payload, indent=2, ensure_ascii=False), encoding="utf-8")

    # 4. Train TF-IDF + Logistic Regression baseline (CPU)
    t0 = time.perf_counter()
    model = TfidfContextualBaseline(max_features=20000, ngram_range=(1, 2), class_weight="balanced", max_iter=1000, random_state=42)
    model.fit([r["text"] for r in train_rows], [r["label"] for r in train_rows])
    train_sec = round(time.perf_counter() - t0, 2)

    # 5. Evaluate on validation & held-out test sets
    val_metrics = evaluate_classification([r["label"] for r in val_rows], model.predict([r["text"] for r in val_rows]))
    test_metrics = evaluate_classification([r["label"] for r in test_rows], model.predict([r["text"] for r in test_rows]))

    # 6. Save checkpoint & report
    experiment_id = "exp-dcm-kn-en-tfidf-v1"
    ckpt_dir = dirs["models"] / "dravidian_kn_en_tfidf_v1"
    model.save(
        ckpt_dir,
        metadata={
            "experiment_id": experiment_id,
            "dataset_id": manifest.dataset_id,
            "dataset_version": manifest.version,
            "license": manifest.license,
            "train_seconds": train_sec,
            "device": "cpu",
            "val_metrics_summary": {k: val_metrics[k] for k in ("accuracy", "precision_macro", "recall_macro", "f1_macro")},
            "test_metrics_summary": {k: test_metrics[k] for k in ("accuracy", "precision_macro", "recall_macro", "f1_macro")},
        },
    )

    report = {
        "experiment_id": experiment_id,
        "dataset_id": manifest.dataset_id,
        "source": manifest.source,
        "license": manifest.license,
        "domain_disclaimer": "Benchmark measured on DravidianCodeMix YouTube comments (offensive language). Does NOT represent prison threat-detection accuracy.",
        "training_time_sec": train_sec,
        "device": "cpu",
        "validation_quality": {k: quality[k] for k in ("total_records", "error_count", "warning_count", "is_valid", "class_imbalance_ratio")},
        "val_metrics": val_metrics,
        "test_metrics": test_metrics,
    }
    report_path = dirs["reports"] / f"{experiment_id}.json"
    report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    # 7. Register in ModelRegistry as EVALUATED (never auto-deployed)
    registry = ModelRegistry(root=dirs["models"])
    model_id = "dcm-kn-en-tfidf-v1"
    if not any(m.model_id == model_id for m in registry.list_models()):
        registry.register(
            RegistryEntry(
                model_id=model_id,
                model_name="dravidian_codemix_kn_en_offensive_tfidf",
                version="1.0.0",
                task="contextual_classification",
                architecture="tfidf_logreg",
                dataset_version=manifest.version,
                experiment_id=experiment_id,
                checkpoint_path=str(ckpt_dir),
                evaluation_metrics={
                    "val_accuracy": val_metrics["accuracy"],
                    "val_f1_macro": val_metrics["f1_macro"],
                    "test_accuracy": test_metrics["accuracy"],
                    "test_f1_macro": test_metrics["f1_macro"],
                    "test_precision_macro": test_metrics["precision_macro"],
                    "test_recall_macro": test_metrics["recall_macro"],
                },
                status=ModelLifecycleStatus.EVALUATED,
            )
        )

    print("\n=== TRAINING COMPLETE ===")
    print(f"Train time: {train_sec}s (CPU)")
    print("VAL:", {k: val_metrics[k] for k in ("accuracy", "precision_macro", "recall_macro", "f1_macro")})
    print("TEST:", {k: test_metrics[k] for k in ("accuracy", "precision_macro", "recall_macro", "f1_macro")})
    print(f"Checkpoint: {ckpt_dir}")
    print(f"Report: {report_path}")


if __name__ == "__main__":
    main()

