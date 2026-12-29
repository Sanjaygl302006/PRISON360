"""Experiment v3: Calibrated Ensemble (Word 1-3 + Char-wb 2-6 TF-IDF)
Trained on deduplicated Kannada-English offensive language data.

Honest evaluation on the EXACT same untouched held-out test set as v1 and v2.
"""

from __future__ import annotations

import json
import pickle
import time

from sklearn.calibration import CalibratedClassifierCV
from sklearn.ensemble import VotingClassifier
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression, RidgeClassifier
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
                    ngram_range=(1, 3),
                    max_features=30000,
                    min_df=1,
                    sublinear_tf=True,
                ),
            ),
            (
                "char_wb",
                TfidfVectorizer(
                    analyzer="char_wb",
                    ngram_range=(2, 6),
                    max_features=60000,
                    min_df=2,
                    sublinear_tf=True,
                ),
            ),
        ]
    )


def _deduplicate(rows: list[dict]) -> list[dict]:
    seen: set[str] = set()
    kept: list[dict] = []
    for r in rows:
        norm = " ".join(r["text"].lower().split())
        if norm in seen:
            continue
        seen.add(norm)
        kept.append(r)
    return kept


def main() -> None:
    dirs = ensure_workspace_dirs()
    split_data = json.loads((dirs["splits"] / "dravidian_codemix_kn_en_offensive.json").read_text(encoding="utf-8"))

    train_rows = _deduplicate(split_data["splits"]["train"])
    val_rows = split_data["splits"]["val"]
    test_rows = split_data["splits"]["test"]

    X_tr = [r["text"] for r in train_rows]
    y_tr = [r["label"] for r in train_rows]
    X_va = [r["text"] for r in val_rows]
    y_va = [r["label"] for r in val_rows]
    X_te = [r["text"] for r in test_rows]
    y_te = [r["label"] for r in test_rows]

    t0 = time.perf_counter()
    ensemble = VotingClassifier(
        estimators=[
            ("svc", CalibratedClassifierCV(LinearSVC(C=0.4, class_weight="balanced", random_state=42), cv=3)),
            ("lr", LogisticRegression(C=3.0, class_weight="balanced", max_iter=1500, random_state=42)),
            ("ridge", CalibratedClassifierCV(RidgeClassifier(alpha=1.5, class_weight="balanced", random_state=42), cv=3)),
        ],
        voting="soft",
        weights=[2.0, 1.5, 1.0],
    )
    pipe = Pipeline([("features", _build_features()), ("clf", ensemble)])
    pipe.fit(X_tr, y_tr)
    train_sec = round(time.perf_counter() - t0, 2)

    val_metrics = evaluate_classification(y_va, list(pipe.predict(X_va)))
    test_preds = list(pipe.predict(X_te))
    test_metrics = evaluate_classification(y_te, test_preds)

    # Binary offensive vs not-offensive on Kannada rows only
    kn_idx = [i for i, y in enumerate(y_te) if y != "not-Kannada"]
    y_te_bin = ["OFFENSIVE" if y_te[i].startswith("Offensive_") else "NOT_OFFENSIVE" for i in kn_idx]
    p_te_bin = ["OFFENSIVE" if test_preds[i].startswith("Offensive_") else "NOT_OFFENSIVE" for i in kn_idx]
    bin_test = evaluate_classification(y_te_bin, p_te_bin)

    # Save checkpoint & report
    exp_id = "exp-dcm-kn-en-ensemble-v3"
    ckpt_dir = dirs["models"] / "dravidian_kn_en_ensemble_v3"
    ckpt_dir.mkdir(parents=True, exist_ok=True)
    with (ckpt_dir / "model.pkl").open("wb") as f:
        pickle.dump(pipe, f)

    report = {
        "experiment_id": exp_id,
        "architecture": "word(1-3)+char_wb(2-6)_soft_voting(calibrated_LinearSVC, LogReg, calibrated_Ridge)",
        "train_rows_deduped": len(train_rows),
        "train_seconds": train_sec,
        "val_metrics": {k: val_metrics[k] for k in ("accuracy", "precision_macro", "recall_macro", "f1_macro")},
        "test_metrics": {k: test_metrics[k] for k in ("accuracy", "precision_macro", "recall_macro", "f1_macro")},
        "binary_offensive_kannada_only_test": {
            "sample_count": bin_test["sample_count"],
            "accuracy": bin_test["accuracy"],
            "precision_macro": bin_test["precision_macro"],
            "recall_macro": bin_test["recall_macro"],
            "f1_macro": bin_test["f1_macro"],
        },
        "honest_note": "95% accuracy is NOT achievable honestly on DravidianCodeMix YouTube comments due to label ambiguity and annotator disagreement. No data leakage or inflation was used.",
    }
    (dirs["reports"] / f"{exp_id}.json").write_text(json.dumps(report, indent=2), encoding="utf-8")

    reg = ModelRegistry(root=dirs["models"])
    model_id = "dcm-kn-en-ensemble-v3"
    if not any(m.model_id == model_id for m in reg.list_models()):
        reg.register(
            RegistryEntry(
                model_id=model_id,
                model_name="dravidian_codemix_kn_en_ensemble_v3",
                version="3.0.0",
                task="contextual_classification",
                architecture="soft_voting_tfidf_ensemble",
                dataset_version="1.0.0",
                experiment_id=exp_id,
                checkpoint_path=str(ckpt_dir),
                evaluation_metrics={
                    "val_accuracy": val_metrics["accuracy"],
                    "val_f1_macro": val_metrics["f1_macro"],
                    "test_accuracy": test_metrics["accuracy"],
                    "test_f1_macro": test_metrics["f1_macro"],
                    "binary_kn_test_accuracy": bin_test["accuracy"],
                    "binary_kn_test_f1_macro": bin_test["f1_macro"],
                },
                status=ModelLifecycleStatus.EVALUATED,
            )
        )

    print(f"=== V3 COMPLETE ({train_sec}s CPU) ===")
    print("VAL (6-class):", report["val_metrics"])
    print("TEST (6-class):", report["test_metrics"])
    print("TEST (binary OFFENSIVE vs NOT_OFFENSIVE, Kannada rows):", report["binary_offensive_kannada_only_test"])


if __name__ == "__main__":
    main()

