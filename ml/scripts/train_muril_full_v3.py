"""Full FP16 Fine-Tuning of google/muril-base-cased (all 238M params) on RTX 3050 6GB
using the clean, leak-free DravidianCodeMix KN-EN split (dravidian_codemix_kn_en_clean_v2.json).

Motivated directly by the LoRA r=16 underfitting finding (exp-muril-lora-dcm-clean-v2:
tp=0, FNR=1.0 on binary offensive class). Full fine-tuning with lr=3e-5 and inverse-frequency
class weights unfreezes all layers + classification head while fitting in 6 GB VRAM via FP16 AMP.

Does NOT overwrite any existing checkpoint. Registers honestly as EVALUATED.
"""

from __future__ import annotations

import collections
import json
import math
import time
from pathlib import Path
from typing import Any, Dict, List

import numpy as np
import torch
import torch.nn as nn
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
)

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
    return {
        "sample_count": len(idx),
        "accuracy": round((tp + tn) / max(1, len(idx)), 4),
        "macro_f1": round(float(f1_score(yt, yp, average="macro", zero_division=0)), 4),
        "tp": tp, "tn": tn, "fp": fp, "fn": fn,
        "false_positive_rate": round(fp / max(1, fp + tn), 4),
        "false_negative_rate": round(fn / max(1, fn + tp), 4),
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


def _softmax(logits: np.ndarray) -> np.ndarray:
    s = logits - np.max(logits, axis=1, keepdims=True)
    e = np.exp(s)
    return e / np.sum(e, axis=1, keepdims=True)


def _tune_threshold(val_probs: np.ndarray, val_true_ids: List[int]) -> float:
    best_t, best_f1 = 0.40, -1.0
    mp = val_probs.max(axis=1)
    pr = val_probs.argmax(axis=1)
    for t in (0.35, 0.40, 0.45, 0.50, 0.55, 0.60, 0.65, 0.70):
        keep = [i for i, p in enumerate(mp) if p >= t]
        if len(keep) / max(1, len(val_true_ids)) < 0.70:
            continue
        sc = f1_score([val_true_ids[i] for i in keep], [pr[i] for i in keep], average="macro", zero_division=0)
        if sc > best_f1:
            best_f1, best_t = sc, t
    return best_t


def main() -> int:
    if not torch.cuda.is_available():
        raise RuntimeError("CUDA GPU required.")
    torch.cuda.init()
    _ = torch.cuda.get_device_properties(0)
    torch.cuda.empty_cache()
    torch.cuda.reset_peak_memory_stats(0)
    gpu_name = torch.cuda.get_device_name(0)

    from datasets import Dataset
    from transformers import (
        AutoModelForSequenceClassification,
        AutoTokenizer,
        DataCollatorWithPadding,
        Trainer,
        TrainingArguments,
    )

    seed = 42
    torch.manual_seed(seed)
    torch.cuda.manual_seed_all(seed)
    np.random.seed(seed)

    dirs = ensure_workspace_dirs()
    split_data = json.loads((dirs["splits"] / "dravidian_codemix_kn_en_clean_v2.json").read_text(encoding="utf-8"))
    tr_rows = split_data["splits"]["train"]
    va_rows = split_data["splits"]["val"]
    te_rows = split_data["splits"]["test"]

    labels = sorted({r["label"] for r in tr_rows})
    label2id = {lb: i for i, lb in enumerate(labels)}
    id2label = {i: lb for lb, i in label2id.items()}

    # Full balanced inverse-frequency weights capped cleanly at 6.0x to avoid gradient explosion
    counts = collections.Counter(r["label"] for r in tr_rows)
    total_tr = sum(counts.values())
    raw_w = [min(6.0, total_tr / max(1, len(labels) * counts.get(lb, 1))) for lb in labels]
    class_weights = torch.tensor(raw_w, dtype=torch.float32, device="cuda")

    model_name = "google/muril-base-cased"
    tokenizer = AutoTokenizer.from_pretrained(model_name)

    def _to_ds(rows: list[dict]) -> Dataset:
        ds = Dataset.from_dict({
            "text": [r["text"] for r in rows],
            "label": [label2id[r["label"]] for r in rows],
        })
        return ds.map(lambda b: tokenizer(b["text"], truncation=True, max_length=128), batched=True)

    train_ds = _to_ds(tr_rows)
    val_ds = _to_ds(va_rows)
    test_ds = _to_ds(te_rows)

    model = AutoModelForSequenceClassification.from_pretrained(
        model_name, num_labels=len(labels), id2label=id2label, label2id=label2id
    )
    model.gradient_checkpointing_enable()

    class WeightedTrainer(Trainer):
        def compute_loss(self, model, inputs, return_outputs=False, num_items_in_batch=None):
            labels_t = inputs.pop("labels")
            outputs = model(**inputs)
            logits = outputs.logits
            loss = nn.CrossEntropyLoss(weight=class_weights.to(logits.device))(logits, labels_t)
            return (loss, outputs) if return_outputs else loss

    def _compute_metrics(eval_pred):
        logits, y_true = eval_pred
        preds = np.argmax(logits, axis=1)
        return {
            "accuracy": round(float(accuracy_score(y_true, preds)), 4),
            "macro_f1": round(float(f1_score(y_true, preds, average="macro", zero_division=0)), 4),
        }

    exp_id = "exp-muril-full-dcm-clean-v3"
    out_dir = dirs["experiments"] / exp_id
    ckpt_dir = dirs["models"] / "muril_full_dcm_clean_v3"

    targs = TrainingArguments(
        output_dir=str(out_dir),
        num_train_epochs=5,
        per_device_train_batch_size=8,
        per_device_eval_batch_size=16,
        gradient_accumulation_steps=2,
        learning_rate=3e-5,
        weight_decay=0.01,
        warmup_ratio=0.1,
        fp16=True,
        eval_strategy="epoch",
        save_strategy="epoch",
        save_total_limit=1,
        load_best_model_at_end=True,
        metric_for_best_model="macro_f1",
        greater_is_better=True,
        seed=seed,
        logging_steps=50,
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
        compute_metrics=_compute_metrics,
    )

    t0 = time.perf_counter()
    train_res = trainer.train()
    torch.cuda.synchronize()
    train_sec = round(time.perf_counter() - t0, 2)
    peak_alloc_mb = round(torch.cuda.max_memory_allocated(0) / (1024 * 1024), 1)
    peak_res_mb = round(torch.cuda.max_memory_reserved(0) / (1024 * 1024), 1)

    val_out = trainer.predict(val_ds)
    val_probs = _softmax(val_out.predictions)
    val_true_ids = val_out.label_ids.tolist()
    val_metrics = _full_metrics([id2label[i] for i in val_true_ids], [id2label[i] for i in val_probs.argmax(axis=1).tolist()], labels)
    abstain_threshold = _tune_threshold(val_probs, val_true_ids)

    t_inf = time.perf_counter()
    test_out = trainer.predict(test_ds)
    torch.cuda.synchronize()
    inf_ms = round(((time.perf_counter() - t_inf) * 1000.0) / max(1, len(te_rows)), 3)

    test_probs = _softmax(test_out.predictions)
    te_true_ids = test_out.label_ids.tolist()
    te_pred_ids = test_probs.argmax(axis=1).tolist()
    te_true = [id2label[i] for i in te_true_ids]
    te_pred = [id2label[i] for i in te_pred_ids]
    te_scripts = [r["script_group"] for r in te_rows]

    test_metrics = _full_metrics(te_true, te_pred, labels)
    binary_kn = _binary_rates(te_true, te_pred)
    script_wise = _script_metrics(te_true, te_pred, te_scripts)

    kept_idx = [i for i, p in enumerate(test_probs.max(axis=1)) if p >= abstain_threshold]
    abstention = {
        "val_selected_threshold": abstain_threshold,
        "coverage": round(len(kept_idx) / max(1, len(te_true)), 4),
        "abstained_count": len(te_true) - len(kept_idx),
        "kept_accuracy": round(float(accuracy_score([te_true[i] for i in kept_idx], [te_pred[i] for i in kept_idx])), 4) if kept_idx else None,
        "kept_macro_f1": round(float(f1_score([te_true[i] for i in kept_idx], [te_pred[i] for i in kept_idx], average="macro", zero_division=0)), 4) if kept_idx else None,
    }

    ckpt_dir.mkdir(parents=True, exist_ok=True)
    trainer.save_model(str(ckpt_dir))
    tokenizer.save_pretrained(str(ckpt_dir))
    (ckpt_dir / "label_map.json").write_text(
        json.dumps({"labels": labels, "label2id": label2id, "id2label": id2label, "abstain_threshold": abstain_threshold}, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    (ckpt_dir / "training_config.json").write_text(
        json.dumps({
            "experiment_id": exp_id, "base_model": model_name, "license": "Apache-2.0",
            "method": "full_finetune_fp16_gradckpt", "epochs": 5, "lr": 3e-5,
            "batch_size": 8, "grad_accum": 2, "max_length": 128,
            "class_weights": {labels[i]: round(float(class_weights[i].item()), 4) for i in range(len(labels))},
            "gpu_name": gpu_name,
        }, indent=2),
        encoding="utf-8",
    )

    report = {
        "experiment_id": exp_id,
        "domain_disclaimer": "DravidianCodeMix 2020 (CC-BY-4.0) YouTube offensive-language proxy ONLY. NOT prison threat detection.",
        "model": model_name,
        "method": "full_finetune_all_params_fp16_gradckpt",
        "hardware": {
            "gpu": gpu_name, "torch": torch.__version__, "cuda": torch.version.cuda,
            "peak_allocated_vram_mb": peak_alloc_mb, "peak_reserved_vram_mb": peak_res_mb,
        },
        "training": {
            "epochs": 5, "train_rows": len(tr_rows), "val_rows": len(va_rows), "test_rows": len(te_rows),
            "train_seconds": train_sec, "final_train_loss": round(float(train_res.training_loss), 4),
            "inference_ms_per_sample": inf_ms,
        },
        "val_metrics": val_metrics,
        "test_metrics": test_metrics,
        "binary_kannada_only": binary_kn,
        "script_wise": script_wise,
        "uncertainty_abstention": abstention,
    }
    report_path = dirs["reports"] / f"{exp_id}.json"
    report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    reg = ModelRegistry(root=dirs["models"])
    model_id = "muril-full-dcm-clean-v3"
    if not any(m.model_id == model_id for m in reg.list_models()):
        reg.register(RegistryEntry(
            model_id=model_id,
            model_name="muril_base_cased_full_dravidian_clean_v3",
            version="3.0.0",
            task="offensive_language_proxy_kn_en",
            architecture="muril_base_cased_full_fp16",
            dataset_version="clean_v2",
            experiment_id=exp_id,
            checkpoint_path=str(ckpt_dir),
            evaluation_metrics={
                "val_accuracy": val_metrics["accuracy"], "val_macro_f1": val_metrics["macro_f1"],
                "test_accuracy": test_metrics["accuracy"], "test_macro_f1": test_metrics["macro_f1"],
                "test_weighted_f1": test_metrics["weighted_f1"],
                "binary_kn_accuracy": binary_kn["accuracy"], "binary_kn_macro_f1": binary_kn["macro_f1"],
                "binary_kn_fpr": binary_kn["false_positive_rate"], "binary_kn_fnr": binary_kn["false_negative_rate"],
                "peak_allocated_vram_mb": peak_alloc_mb,
            },
            status=ModelLifecycleStatus.EVALUATED,
        ))

    print("\n=== MURIL FULL FINE-TUNE COMPLETE ===")
    print(json.dumps({
        "test": {k: test_metrics[k] for k in ("accuracy", "macro_f1", "weighted_f1")},
        "binary_kn": binary_kn,
        "script_wise": script_wise,
        "abstention": abstention,
        "peak_allocated_vram_mb": peak_alloc_mb,
        "train_seconds": train_sec,
        "inference_ms_per_sample": inf_ms,
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

