"""Experiment v2: Deduplicated train + Word & Char-wb TF-IDF FeatureUnion
for Kannada-English code-mixed offensive language classification.

Keeps val and held-out test sets IDENTICAL to v1 for an honest apples-to-apples comparison.
"""

from __future__ import annotations

import json
import pickle
import time
from pathlib import Path

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import FeatureUnion, Pipeline
from sklearn.svm import LinearSVC

from prison360_ml.checkpoints.registry import ModelLifecycleStatus, ModelRegistry, RegistryEntry
from prison360_ml.evaluation.metrics import evaluate_classification
from prison360_ml.utils.paths import ensure_workspace_dirs


def _build_features() -> FeatureUnion:
    return FeatureUnion(
        [
            (
                "word",
                TfidfVectorizer(
                    analyzer="word",
                    ngram_range=(1, 2),
                    max_features=20000,
                    sublinear_tf=True,
                ),
            ),
            (
                "char_wb",
                TfidfVectorizer(
                    analyzer="char_wb",
                    ngram_range=(3, 5),
                    max_features=35000,
                    sublinear_tf=True,
                ),
            ),
        ]
    )


def _deduplicate(rows: list[dict]) -> tuple[list[dict], int]:
    seen: set[str] = set()
    kept: list[dict] = []
    dropped = 0
    for r in rows:
        norm = " ".join(r["text"].lower().split())
        if norm in seen:
            dropped += 1
            continue
        seen.add(norm)
        kept.append(r)
    return kept, dropped


def _binary_collapse(labels: list[str]) -> list[str]:
    return ["OFFENSIVE" if lb.startswith("Offensive_") else lb for lb in labels]


def main() -> None:
    dirs = ensure_workspace_dirs()
    split_path = dirs["splits"] / "dravidian_codemix_kn_en_offensive.json"
    split_data = json.loads(split_path.read_text(encoding="utf-8"))

    raw_train = split_data["splits"]["train"]
    val_rows = split_data["splits"]["val"]
    test_rows = split_data["splits"]["test"]

    train_rows, dupes_removed = _deduplicate(raw_train)
    print(f"Train deduplication: {len(raw_train)} -> {len(train_rows)} (removed {dupes_removed} exact duplicates)")

    X_tr = [r["text"] for r in train_rows]
    y_tr = [r["label"] for r in train_rows]
    X_va = [r["text"] for r in val_rows]
    y_va = [r["label"] for r in val_rows]
    X_te = [r["text"] for r in test_rows]
    y_te = [r["label"] for r in test_rows]

    candidates = {
        "charword_logreg_c2": LogisticRegression(C=2.0, class_weight="balanced", max_iter=1000, random_state=42),
        "charword_linsvc_c05": LinearSVC(C=0.5, class_weight="balanced", random_state=42),
    }

    best_name = None
    best_pipe = None
    best_val_metrics = None
    best_train_sec = 0.0
    candidate_results: dict[str, dict] = {}

    for name, clf in candidates.items():
        t0 = time.perf_counter()
        pipe = Pipeline([("features", _build_features()), ("clf", clf)])
        pipe.fit(X_tr, y_tr)
        dur = round(time.perf_counter() - t0, 2)
        va_m = evaluate_classification(y_va, list(pipe.predict(X_va)))
        candidate_results[name] = {
            "train_seconds": dur,
            "val_accuracy": va_m["accuracy"],
            "val_f1_macro": va_m["f1_macro"],
            "val_precision_macro": va_m["precision_macro"],
            "val_recall_macro": va_m["recall_macro"],
        }
        print(f"Candidate {name}: val_f1_macro={va_m['f1_macro']}, val_acc={va_m['accuracy']} ({dur}s)")
        if best_val_metrics is None or va_m["f1_macro"] > best_val_metrics["f1_macro"]:
            best_name = name
            best_pipe = pipe
            best_val_metrics = va_m
            best_train_sec = dur

    assert best_pipe is not None and best_name is not None and best_val_metrics is not None

    # Evaluate selected winner ONCE on held-out test set
    test_preds = list(best_pipe.predict(X_te))
    test_metrics = evaluate_classification(y_te, test_preds)

    # Also compute binary offensive vs not-offensive on Kannada rows only (excluding not-Kannada)
    kn_idx = [i for i, y in enumerate(y_te) if y != "not-Kannada"]
    y_te_bin = ["OFFENSIVE" if y_te[i].startswith("Offensive_") else "NOT_OFFENSIVE" for i in kn_idx]
    p_te_bin = ["OFFENSIVE" if test_preds[i].startswith("Offensive_") else "NOT_OFFENSIVE" for i in kn_idx]
    bin_test_metrics = evaluate_classification(y_te_bin, p_te_bin)

    # Load v1 report for exact delta comparison
    v1_report_path = dirs["reports"] / "exp-dcm-kn-en-tfidf-v1.json"
    v1_test_f1 = None
    v1_test_acc = None
    if v1_report_path.is_file():
        v1 = json.loads(v1_report_path.read_text(encoding="utf-8"))
        v1_test_f1 = v1["test_metrics"]["f1_macro"]
        v1_test_acc = v1["test_metrics"]["accuracy"]

    # Save checkpoint
    experiment_id = "exp-dcm-kn-en-charword-v2"
    ckpt_dir = dirs["models"] / "dravidian_kn_en_charword_v2"
    ckpt_dir.mkdir(parents=True, exist_ok=True)
    with (ckpt_dir / "model.pkl").open("wb") as f:
        pickle.dump(best_pipe, f)
    (ckpt_dir / "metadata.json").write_text(
        json.dumps(
            {
                "experiment_id": experiment_id,
                "selected_candidate": best_name,
                "train_dupes_removed": dupes_removed,
                "train_seconds": best_train_sec,
                "val_f1_macro": best_val_metrics["f1_macro"],
                "test_f1_macro": test_metrics["f1_macro"],
                "test_accuracy": test_metrics["accuracy"],
            },
            indent=2,
        ),
        encoding="utf-8",
    )

    report = {
        "experiment_id": experiment_id,
        "selected_candidate": best_name,
        "train_dupes_removed": dupes_removed,
        "candidate_val_results": candidate_results,
        "val_metrics": best_val_metrics,
        "test_metrics": test_metrics,
        "binary_offensive_kannada_only_test": {
            "accuracy": bin_test_metrics["accuracy"],
            "precision_macro": bin_test_metrics["precision_macro"],
            "recall_macro": bin_test_metrics["recall_macro"],
            "f1_macro": bin_test_metrics["f1_macro"],
            "sample_count": bin_test_metrics["sample_count"],
        },
        "comparison_vs_v1": {
            "v1_test_accuracy": v1_test_acc,
            "v2_test_accuracy": test_metrics["accuracy"],
            "delta_accuracy": round(test_metrics["accuracy"] - v1_test_acc, 4) if v1_test_acc is not None else None,
            "v1_test_f1_macro": v1_test_f1,
            "v2_test_f1_macro": test_metrics["f1_macro"],
            "delta_f1_macro": round(test_metrics["f1_macro"] - v1_test_f1, 4) if v1_test_f1 is not None else None,
        },
        "domain_disclaimer": "Benchmark measured on DravidianCodeMix YouTube comments (offensive language). Does NOT represent prison threat-detection accuracy.",
    }
    report_path = dirs["reports"] / f"{experiment_id}.json"
    report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    registry = ModelRegistry(root=dirs["models"])
    model_id = "dcm-kn-en-charword-v2"
    if not any(m.model_id == model_id for m in registry.list_models()):
        registry.register(
            RegistryEntry(
                model_id=model_id,
                model_name=f"dravidian_codemix_kn_en_{best_name}",
                version="2.0.0",
                task="contextual_classification",
                architecture=best_name,
                dataset_version="1.0.0",
                experiment_id=experiment_id,
                checkpoint_path=str(ckpt_dir),
                evaluation_metrics={
                    "val_accuracy": best_val_metrics["accuracy"],
                    "val_f1_macro": best_val_metrics["f1_macro"],
                    "test_accuracy": test_metrics["accuracy"],
                    "test_f1_macro": test_metrics["f1_macro"],
                    "binary_kn_test_f1_macro": bin_test_metrics["f1_macro"],
                },
                status=ModelLifecycleStatus.EVALUATED,
            )
        )

    print("\n=== V2 COMPLETE ===")
    print("Winner (by val_f1_macro):", best_name)
    print("TEST (6-class):", {k: test_metrics[k] for k in ("accuracy", "precision_macro", "recall_macro", "f1_macro")})
    print("TEST (binary OFFENSIVE vs NOT_OFFENSIVE, Kannada rows only):", report["binary_offensive_kannada_only_test"])
    print("VS V1:", report["comparison_vs_v1"])


if __name__ == "__main__":
    main()

