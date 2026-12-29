"""GPU LoRA/PEFT Fine-Tuning Script for MuRIL / IndicBERT Contextual Classification.

Target hardware: NVIDIA RTX 3050 6 GB VRAM (fp16, batch_size=4, grad_accum=4).
Refuses to silently run on CPU when --require-gpu is set.
Does NOT fabricate data or download models unless explicitly invoked.
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

from prison360_ml.checkpoints.registry import ModelLifecycleStatus, ModelRegistry, RegistryEntry
from prison360_ml.evaluation.metrics import evaluate_classification
from prison360_ml.utils.paths import ensure_workspace_dirs


def main() -> None:
    parser = argparse.ArgumentParser(description="Fine-tune google/muril-base-cased with LoRA on PRISON360 split manifest.")
    parser.add_argument("--split-manifest", required=True, help="Path to split JSON created by create_grouped_splits().")
    parser.add_argument("--model-name", default="google/muril-base-cased", help="HuggingFace model ID.")
    parser.add_argument("--epochs", type=int, default=4)
    parser.add_argument("--batch-size", type=int, default=4)
    parser.add_argument("--grad-accum", type=int, default=4)
    parser.add_argument("--lr", type=float, default=2e-4)
    parser.add_argument("--max-length", type=int, default=192)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--require-gpu", action="store_true", default=True)
    args = parser.parse_args()

    import torch
    from datasets import Dataset
    from peft import LoraConfig, TaskType, get_peft_model
    from transformers import (
        AutoModelForSequenceClassification,
        AutoTokenizer,
        DataCollatorWithPadding,
        Trainer,
        TrainingArguments,
    )

    if args.require_gpu and not torch.cuda.is_available():
        raise RuntimeError(
            "CUDA GPU is required for MuRIL LoRA fine-tuning but torch.cuda.is_available() == False. "
            "Install CUDA-enabled PyTorch into .venv-ml first."
        )

    torch.manual_seed(args.seed)
    split_data = json.loads(Path(args.split_manifest).read_text(encoding="utf-8"))
    tr_rows = split_data["splits"]["train"]
    va_rows = split_data["splits"]["val"]
    te_rows = split_data["splits"]["test"]

    labels = sorted({r["label"] for r in tr_rows})
    label2id = {lb: i for i, lb in enumerate(labels)}
    id2label = {i: lb for lb, i in label2id.items()}

    tokenizer = AutoTokenizer.from_pretrained(args.model_name)

    def _to_ds(rows: list[dict]) -> Dataset:
        filtered = [r for r in rows if r["label"] in label2id]
        ds = Dataset.from_dict({
            "text": [r["text"] for r in filtered],
            "label": [label2id[r["label"]] for r in filtered],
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
    lora_cfg = LoraConfig(
        task_type=TaskType.SEQ_CLS,
        r=8,
        lora_alpha=16,
        lora_dropout=0.1,
        target_modules=["query", "value"],
    )
    model = get_peft_model(base_model, lora_cfg)
    model.print_trainable_parameters()

    dirs = ensure_workspace_dirs()
    exp_id = f"exp-muril-lora-{int(time.time())}"
    out_dir = dirs["experiments"] / exp_id
    ckpt_dir = dirs["models"] / exp_id

    targs = TrainingArguments(
        output_dir=str(out_dir),
        num_train_epochs=args.epochs,
        per_device_train_batch_size=args.batch_size,
        per_device_eval_batch_size=args.batch_size * 2,
        gradient_accumulation_steps=args.grad_accum,
        learning_rate=args.lr,
        fp16=torch.cuda.is_available(),
        eval_strategy="epoch",
        save_strategy="epoch",
        load_best_model_at_end=True,
        metric_for_best_model="eval_loss",
        seed=args.seed,
        report_to="none",
    )

    trainer = Trainer(
        model=model,
        args=targs,
        train_dataset=train_ds,
        eval_dataset=val_ds,
        tokenizer=tokenizer,
        data_collator=DataCollatorWithPadding(tokenizer),
    )

    t0 = time.perf_counter()
    trainer.train()
    train_sec = round(time.perf_counter() - t0, 2)

    test_out = trainer.predict(test_ds)
    pred_ids = test_out.predictions.argmax(axis=-1).tolist()
    y_true = [id2label[i] for i in test_out.label_ids.tolist()]
    y_pred = [id2label[i] for i in pred_ids]
    test_metrics = evaluate_classification(y_true, y_pred)

    ckpt_dir.mkdir(parents=True, exist_ok=True)
    model.save_pretrained(ckpt_dir)
    tokenizer.save_pretrained(ckpt_dir)
    (dirs["reports"] / f"{exp_id}.json").write_text(
        json.dumps({"experiment_id": exp_id, "train_seconds": train_sec, "test_metrics": test_metrics}, indent=2),
        encoding="utf-8",
    )

    ModelRegistry(root=dirs["models"]).register(
        RegistryEntry(
            model_id=exp_id,
            model_name=f"{args.model_name}-lora",
            version="1.0.0",
            task="contextual_classification",
            architecture="muril_lora_seq_cls",
            dataset_version=str(split_data.get("source_dataset_id", "custom")),
            experiment_id=exp_id,
            checkpoint_path=str(ckpt_dir),
            evaluation_metrics={
                "test_accuracy": test_metrics["accuracy"],
                "test_f1_macro": test_metrics["f1_macro"],
            },
            status=ModelLifecycleStatus.EVALUATED,
        )
    )
    print(f"DONE ({train_sec}s): test_acc={test_metrics['accuracy']}, test_f1_macro={test_metrics['f1_macro']}")


if __name__ == "__main__":
    main()

