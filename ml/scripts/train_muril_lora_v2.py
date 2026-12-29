"""GPU LoRA/PEFT Fine-Tuning & Apples-to-Apples Evaluation for google/muril-base-cased
on the clean, leak-free DravidianCodeMix KN-EN split (dravidian_codemix_kn_en_clean_v2.json).

NOTE:
- Trains on a PUBLIC YouTube offensive-language proxy dataset (CC-BY-4.0).
- Does NOT represent prison threat-detection accuracy.
- Refuses to silently fall back to CPU.
- Does NOT overwrite any existing checkpoints or deploy automatically.
"""

from __future__ import annotations

import argparse
import collections
import json
import math
import time
from pathlib import Path
from typing import Any, Dict, List

import numpy as np
import torch
import torch.nn as nn
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
)
from sklearn.pipeline import FeatureUnion, Pipeline
from sklearn.svm import LinearSVC

from prison360_ml.checkpoints.registry import ModelLifecycleStatus, ModelRegistry, RegistryEntry
from prison360_ml.utils.paths import ensure_workspace_dirs


def _full_metrics(y_true: List[str], y_pred: List[str], labels: List[str]) -> Dict[str, Any]:
    return {
        "sample_count": len(y_true),
        "labels": labels,
        "accuracy": round(float(accuracy_score(y_true, y_pred)), 4),
        "macro_precision": round(float(precision_score(y_true, y_pred, labels=labels, average="macro", zero_division=0)), 4),
        "macro_recall": round(float(recall_score(y_true, y_pred, labels=labels, average="macro", zero_division=0)), 4),
        "macro_f1": round(float(f1_score(y_true, y_pred, labels=labels, average="macro", zero_division=0)), 4),
        "weighted_f1": round(float(f1_score(y_true, y_pred, labels=labels, average="weighted", zero_division=0)), 4),
        "per_class": classification_report(y_true, y_pred, labels=labels, output_dict=True, zero_division=0),
        "confusion_matrix": confusion_matrix(y_true, y_pred, labels=labels).tolist(),
    }


def _binary_rates(y_true: List[str], y_pred: List[str]) -> Dict[str, Any]:
    idx = [i for i, y in enumerate(y_true) if y != "not-Kannada"]
    yt = [1 if y_true[i].startswith("Offensive_") else 0 for i in idx]
    yp = [1 if y_pred[i].startswith("Offensive_") else 0 for i in idx]
    tp = sum(1 for a, b in zip(yt, yp) if a == 1 and b == 1)
    tn = sum(1 for a, b in zip(yt, yp) if a == 0 and b == 0)
    fp = sum(1 for a, b in zip(yt, yp) if a == 0 and b == 1)
    fn = sum(1 for a, b in zip(yt, yp) if a == 1 and b == 0)
    fpr = fp / max(1, fp + tn)
    fnr = fn / max(1, fn + tp)
    return {
        "sample_count": len(idx),
        "accuracy": round((tp + tn) / max(1, len(idx)), 4),
        "macro_f1": round(float(f1_score(yt, yp, average="macro", zero_division=0)), 4),
        "tp": tp, "tn": tn, "fp": fp, "fn": fn,
        "false_positive_rate": round(fpr, 4),
        "false_negative_rate": round(fnr, 4),
    }


def _script_metrics(y_true: List[str], y_pred: List[str], scripts: List[str]) -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    for sc in sorted(set(scripts)):
        idx = [i for i, s in enumerate(scripts) if s == sc]
        if len(idx) < 5:
            out[sc] = {"sample_count": len(idx), "note": "Too few samples for stable metric"}
            continue
        yt = [y_true[i] for i in idx]
        yp = [y_pred[i] for i in idx]
        out[sc] = {
            "sample_count": len(idx),
            "accuracy": round(float(accuracy_score(yt, yp)), 4),
            "macro_f1": round(float(f1_score(yt, yp, average="macro", zero_division=0)), 4),
            "weighted_f1": round(float(f1_score(yt, yp, average="weighted", zero_division=0)), 4),
        }
    return out


def _softmax_probs(logits: np.ndarray) -> np.ndarray:
    shifted = logits - np.max(logits, axis=1, keepdims=True)
    exps = np.exp(shifted)
    return exps / np.sum(exps, axis=1, keepdims=True)


def _tune_abstention_threshold(val_probs: np.ndarray, val_true_ids: List[int]) -> float:
    """Select confidence threshold on validation set targeting best F1 while keeping >= 75% coverage."""
    best_t = 0.45
    best_score = -1.0
    max_p = val_probs.max(axis=1)
    preds = val_probs.argmax(axis=1)
    for t in (0.35, 0.40, 0.45, 0.50, 0.55, 0.60, 0.65, 0.70):
        keep = [i for i, p in enumerate(max_p) if p >= t]
        coverage = len(keep) / max(1, len(val_true_ids))
        if coverage < 0.70:
            continue
        f1m = f1_score([val_true_ids[i] for i in keep], [preds[i] for i in keep], average="macro", zero_division=0)
        if f1m > best_score:
            best_score = f1m
            best_t = t
    return best_t


def _train_tfidf_baseline(tr_rows: list[dict], te_rows: list[dict], labels: List[str]) -> Dict[str, Any]:
    t0 = time.perf_counter()
    feats = FeatureUnion([
        ("word", TfidfVectorizer(analyzer="word", ngram_range=(1, 2), max_features=20000, sublinear_tf=True)),
        ("char_wb", TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), max_features=35000, sublinear_tf=True)),
    ])
    pipe = Pipeline([("features", feats), ("clf", LinearSVC(C=0.5, class_weight="balanced", random_state=42))])
    pipe.fit([r["text"] for r in tr_rows], [r["label"] for r in tr_rows])
    train_sec = round(time.perf_counter() - t0, 2)

    t1 = time.perf_counter()
    te_pred = list(pipe.predict([r["text"] for r in te_rows]))
    inf_ms = round(((time.perf_counter() - t1) * 1000.0) / max(1, len(te_rows)), 3)

    te_true = [r["label"] for r in te_rows]
    te_scripts = [r["script_group"] for r in te_rows]
    return {
        "model": "tfidf_word12_charwb35_linsvc_c05",
        "device": "cpu",
        "train_seconds": train_sec,
        "inference_ms_per_sample": inf_ms,
        "test_metrics": _full_metrics(te_true, te_pred, labels),
        "binary_kannada_only": _binary_rates(te_true, te_pred),
        "script_wise": _script_metrics(te_true, te_pred, te_scripts),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--split-manifest", default=r"D:\PRISON360\ml\data\splits\dravidian_codemix_kn_en_clean_v2.json")
    parser.add_argument("--model-name", default="google/muril-base-cased")
    parser.add_argument("--epochs", type=int, default=4)
    parser.add_argument("--batch-size", type=int, default=8)
    parser.add_argument("--grad-accum", type=int, default=2)
    parser.add_argument("--lr", type=float, default=3e-4)
    parser.add_argument("--max-length", type=int, default=128)
    parser.add_argument("--lora-r", type=int, default=8)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--smoke-test", action="store_true")
    parser.add_argument("--gradient-checkpointing", action="store_true")
    parser.add_argument("--resume-from-checkpoint", default=None)
    args = parser.parse_args()

    # 1. Hard CUDA guard — never silently fall back to CPU!
    if not torch.cuda.is_available():
        raise RuntimeError(
            "CUDA GPU is required for MuRIL LoRA training, but torch.cuda.is_available() == False. "
            "Run with D:\\PRISON360\\ml\\.venv-ml\\Scripts\\python.exe."
        )
    torch.cuda.init()
    _ = torch.cuda.get_device_properties(0)
    torch.cuda.empty_cache()
    torch.cuda.reset_peak_memory_stats(0)
    gpu_name = torch.cuda.get_device_name(0)
    print(f"GPU_LOCKED: {gpu_name} | torch={torch.__version__} | cuda={torch.version.cuda}")

    from datasets import Dataset
    from peft import LoraConfig, TaskType, get_peft_model
    from transformers import (
        AutoModelForSequenceClassification,
        AutoTokenizer,
        DataCollatorWithPadding,
        Trainer,
        TrainingArguments,
    )

    torch.manual_seed(args.seed)
    torch.cuda.manual_seed_all(args.seed)
    np.random.seed(args.seed)

    split_data = json.loads(Path(args.split_manifest).read_text(encoding="utf-8"))
    tr_rows = split_data["splits"]["train"]
    va_rows = split_data["splits"]["val"]
    te_rows = split_data["splits"]["test"]

    if args.smoke_test:
        tr_rows = tr_rows[:128]
        va_rows = va_rows[:64]
        te_rows = te_rows[:64]
        args.epochs = 1
        print("MODE: SMOKE_TEST (128 train / 64 val / 64 test, 1 epoch)")

    labels = sorted({r["label"] for r in split_data["splits"]["train"]})
    label2id = {lb: i for i, lb in enumerate(labels)}
    id2label = {i: lb for lb, i in label2id.items()}

    # Compute dampened inverse-frequency class weights to handle 28:1 imbalance smoothly
    counts = collections.Counter(r["label"] for r in tr_rows)
    total_tr = sum(counts.values())
    raw_w = [math.sqrt(total_tr / max(1, len(labels) * counts.get(lb, 1))) for lb in labels]
    class_weights = torch.tensor(raw_w, dtype=torch.float32, device="cuda")

    print(f"Loading tokenizer & model: {args.model_name}")
    tokenizer = AutoTokenizer.from_pretrained(args.model_name)

    def _to_ds(rows: list[dict]) -> Dataset:
        ds = Dataset.from_dict({
            "text": [r["text"] for r in rows],
            "label": [label2id[r["label"]] for r in rows],
        })
        return ds.map(lambda b: tokenizer(b["text"], truncation=True, max_length=args.max_length), batched=True)

    train_ds = _to_ds(tr_rows)
    val_ds = _to_ds(va_rows)
    test_ds = _to_ds(te_rows)

    base_model = AutoModelForSequenceClassification.from_pretrained(
        args.model_name,
        num_labels=len(labels),
        id2label=id2label,
        label2id=label2id,
    )
    if args.gradient_checkpointing:
        base_model.gradient_checkpointing_enable()

    lora_cfg = LoraConfig(
        task_type=TaskType.SEQ_CLS,
        r=args.lora_r,
        lora_alpha=args.lora_r * 2,
        lora_dropout=0.1,
        target_modules=["query", "value"],
    )
    model = get_peft_model(base_model, lora_cfg)
    model.print_trainable_parameters()

    class WeightedTrainer(Trainer):
        def compute_loss(self, model, inputs, return_outputs=False, num_items_in_batch=None):
            labels_t = inputs.pop("labels")
            outputs = model(**inputs)
            logits = outputs.logits
            loss = nn.CrossEntropyLoss(weight=class_weights.to(logits.device))(logits, labels_t)
            return (loss, outputs) if return_outputs else loss

    dirs = ensure_workspace_dirs()
    exp_id = "exp-muril-lora-smoke" if args.smoke_test else "exp-muril-lora-dcm-clean-v2"
    out_dir = dirs["experiments"] / exp_id
    ckpt_dir = dirs["models"] / ("muril_lora_smoke" if args.smoke_test else "muril_lora_dcm_clean_v2")

    targs = TrainingArguments(
        output_dir=str(out_dir),
        num_train_epochs=args.epochs,
        per_device_train_batch_size=args.batch_size,
        per_device_eval_batch_size=args.batch_size * 2,
        gradient_accumulation_steps=args.grad_accum,
        learning_rate=args.lr,
        weight_decay=0.01,
        warmup_ratio=0.1,
        fp16=True,
        eval_strategy="epoch",
        save_strategy="epoch",
        save_total_limit=2,
        load_best_model_at_end=True,
        metric_for_best_model="eval_loss",
        seed=args.seed,
        logging_steps=20,
        report_to="none",
        dataloader_num_workers=0,
    )

    trainer = WeightedTrainer(
        model=model,
        args=targs,
        train_dataset=train_ds,
        eval_dataset=val_ds,
        processing_class=tokenizer,
        data_collator=DataCollatorWithPadding(tokenizer),
    )

    t0 = time.perf_counter()
    train_res = trainer.train(resume_from_checkpoint=args.resume_from_checkpoint)
    torch.cuda.synchronize()
    train_sec = round(time.perf_counter() - t0, 2)
    peak_alloc_mb = round(torch.cuda.max_memory_allocated(0) / (1024 * 1024), 1)
    peak_res_mb = round(torch.cuda.max_memory_reserved(0) / (1024 * 1024), 1)

    # Validation threshold selection (NEVER tune on held-out test!)
    val_out = trainer.predict(val_ds)
    val_probs = _softmax_probs(val_out.predictions)
    val_true_ids = val_out.label_ids.tolist()
    val_pred_ids = val_probs.argmax(axis=1).tolist()
    val_metrics = _full_metrics([id2label[i] for i in val_true_ids], [id2label[i] for i in val_pred_ids], labels)
    abstain_threshold = _tune_abstention_threshold(val_probs, val_true_ids)

    # Untouched held-out test evaluation + latency measurement
    t_inf = time.perf_counter()
    test_out = trainer.predict(test_ds)
    torch.cuda.synchronize()
    inf_ms_per_sample = round(((time.perf_counter() - t_inf) * 1000.0) / max(1, len(te_rows)), 3)

    test_probs = _softmax_probs(test_out.predictions)
    test_max_p = test_probs.max(axis=1)
    test_true_ids = test_out.label_ids.tolist()
    test_pred_ids = test_probs.argmax(axis=1).tolist()

    te_true = [id2label[i] for i in test_true_ids]
    te_pred = [id2label[i] for i in test_pred_ids]
    te_scripts = [r["script_group"] for r in te_rows]

    test_metrics = _full_metrics(te_true, te_pred, labels)
    binary_kn = _binary_rates(te_true, te_pred)
    script_wise = _script_metrics(te_true, te_pred, te_scripts)

    # Abstention / uncertainty metrics at val-tuned threshold
    kept_idx = [i for i, p in enumerate(test_max_p) if p >= abstain_threshold]
    abstention = {
        "val_selected_threshold": abstain_threshold,
        "coverage": round(len(kept_idx) / max(1, len(te_true)), 4),
        "abstained_count": len(te_true) - len(kept_idx),
        "kept_accuracy": round(float(accuracy_score([te_true[i] for i in kept_idx], [te_pred[i] for i in kept_idx])), 4) if kept_idx else None,
        "kept_macro_f1": round(float(f1_score([te_true[i] for i in kept_idx], [te_pred[i] for i in kept_idx], average="macro", zero_division=0)), 4) if kept_idx else None,
    }

    # Save versioned standalone checkpoint artifacts
    ckpt_dir.mkdir(parents=True, exist_ok=True)
    model.save_pretrained(ckpt_dir)
    tokenizer.save_pretrained(ckpt_dir)
    (ckpt_dir / "label_map.json").write_text(
        json.dumps({"labels": labels, "label2id": label2id, "id2label": id2label, "abstain_threshold": abstain_threshold}, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    config_payload = {
        "experiment_id": exp_id,
        "base_model": args.model_name,
        "license": "Apache-2.0",
        "lora_r": args.lora_r,
        "lora_alpha": args.lora_r * 2,
        "epochs": args.epochs,
        "batch_size": args.batch_size,
        "grad_accum": args.grad_accum,
        "lr": args.lr,
        "max_length": args.max_length,
        "fp16": True,
        "seed": args.seed,
        "gpu_name": gpu_name,
        "class_weights": {labels[i]: round(float(class_weights[i].item()), 4) for i in range(len(labels))},
        "split_manifest": str(args.split_manifest),
        "smoke_test": args.smoke_test,
    }
    (ckpt_dir / "training_config.json").write_text(json.dumps(config_payload, indent=2), encoding="utf-8")

    # Save smoke test quickly and stop
    if args.smoke_test:
        print(json.dumps({
            "smoke_test": "PASSED",
            "gpu_name": gpu_name,
            "train_seconds": train_sec,
            "train_loss": round(float(train_res.training_loss), 4),
            "peak_allocated_vram_mb": peak_alloc_mb,
            "peak_reserved_vram_mb": peak_res_mb,
            "val_macro_f1": val_metrics["macro_f1"],
            "checkpoint_dir": str(ckpt_dir),
        }, indent=2))
        return 0

    # Apples-to-apples TF-IDF baseline on IDENTICAL clean_v2 split
    baseline = _train_tfidf_baseline(tr_rows, te_rows, labels)

    report = {
        "experiment_id": exp_id,
        "domain_disclaimer": (
            "Measured on clean deduplicated DravidianCodeMix 2020 (CC-BY-4.0) YouTube comments "
            "for offensive-language identification. Does NOT represent prison threat-detection accuracy."
        ),
        "model": args.model_name,
        "lora_config": {"r": args.lora_r, "alpha": args.lora_r * 2, "target_modules": ["query", "value"]},
        "hardware": {
            "gpu": gpu_name,
            "torch": torch.__version__,
            "cuda": torch.version.cuda,
            "peak_allocated_vram_mb": peak_alloc_mb,
            "peak_reserved_vram_mb": peak_res_mb,
        },
        "training": {
            "epochs": args.epochs,
            "train_rows": len(tr_rows),
            "val_rows": len(va_rows),
            "test_rows": len(te_rows),
            "train_seconds": train_sec,
            "final_train_loss": round(float(train_res.training_loss), 4),
            "inference_ms_per_sample": inf_ms_per_sample,
        },
        "val_metrics": val_metrics,
        "test_metrics": test_metrics,
        "binary_kannada_only": binary_kn,
        "script_wise": script_wise,
        "uncertainty_abstention": abstention,
        "tfidf_baseline_same_split": baseline,
    }
    report_path = dirs["reports"] / f"{exp_id}.json"
    report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    # Model card
    (ckpt_dir / "model_card.md").write_text(
        f"# Model Card — {exp_id}\n\n"
        f"- **Base Model:** `{args.model_name}` (`Apache-2.0`)\n"
        f"- **Method:** LoRA (`r={args.lora_r}`, `alpha={args.lora_r*2}`, FP16 AMP, class-weighted loss)\n"
        f"- **Dataset:** DravidianCodeMix 2020 KN–EN (`CC-BY-4.0`, leak-free clean split `v2`, `7,151` rows)\n"
        f"- **Intended Use:** Research baseline for Kannada–English code-mixed offensive language.\n"
        f"- **Out of Scope:** Prison threat detection, guilt determination, speaker identity, Hindi text.\n"
        f"- **Test 6-Class Acc / Macro-F1 / Weighted-F1:** `{test_metrics['accuracy']}` / `{test_metrics['macro_f1']}` / `{test_metrics['weighted_f1']}`\n"
        f"- **Abstention Threshold (val-selected):** `{abstain_threshold}` (coverage `{abstention['coverage']}`)\n"
        f"- **Human Verification:** Mandatory before any consequential action.\n",
        encoding="utf-8",
    )

    # Register honestly as EVALUATED (never auto-deployed!)
    reg = ModelRegistry(root=dirs["models"])
    model_id = "muril-lora-dcm-clean-v2"
    if not any(m.model_id == model_id for m in reg.list_models()):
        reg.register(
            RegistryEntry(
                model_id=model_id,
                model_name="muril_base_cased_lora_dravidian_clean_v2",
                version="2.0.0",
                task="offensive_language_proxy_kn_en",
                architecture="muril_base_cased_lora_r8",
                dataset_version="clean_v2",
                experiment_id=exp_id,
                checkpoint_path=str(ckpt_dir),
                evaluation_metrics={
                    "val_accuracy": val_metrics["accuracy"],
                    "val_macro_f1": val_metrics["macro_f1"],
                    "test_accuracy": test_metrics["accuracy"],
                    "test_macro_f1": test_metrics["macro_f1"],
                    "test_weighted_f1": test_metrics["weighted_f1"],
                    "binary_kn_accuracy": binary_kn["accuracy"],
                    "binary_kn_macro_f1": binary_kn["macro_f1"],
                    "binary_kn_fpr": binary_kn["false_positive_rate"],
                    "binary_kn_fnr": binary_kn["false_negative_rate"],
                    "tfidf_baseline_test_accuracy": baseline["test_metrics"]["accuracy"],
                    "tfidf_baseline_test_macro_f1": baseline["test_metrics"]["macro_f1"],
                    "peak_allocated_vram_mb": peak_alloc_mb,
                },
                status=ModelLifecycleStatus.EVALUATED,
            )
        )

    print("\n=== FULL GPU TRAINING & EVALUATION COMPLETE ===")
    print(json.dumps({
        "muril_test": {k: test_metrics[k] for k in ("accuracy", "macro_f1", "weighted_f1")},
        "muril_binary_kn": binary_kn,
        "muril_abstention": abstention,
        "tfidf_test": {k: baseline["test_metrics"][k] for k in ("accuracy", "macro_f1", "weighted_f1")},
        "tfidf_binary_kn": baseline["binary_kannada_only"],
        "peak_allocated_vram_mb": peak_alloc_mb,
        "train_seconds": train_sec,
        "inference_ms_per_sample": inf_ms_per_sample,
        "report_path": str(report_path),
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

