"""LoRA fine-tuning of Whisper-small on ai4bharat/IndicVoices (Assamese, Bengali, Bodo).

Configured for 6 GB VRAM GPUs (fp16, batch_size=2, grad_accum=8, LoRA on attention).
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import os
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional

import librosa
import numpy as np
import soundfile as sf
import torch
from datasets import Audio, load_dataset
from peft import LoraConfig, get_peft_model
from torch.utils.data import Dataset
from transformers import (
    Seq2SeqTrainer,
    Seq2SeqTrainingArguments,
    WhisperForConditionalGeneration,
    WhisperProcessor,
)

from prison360_ml.checkpoints.registry import (
    ModelLifecycleStatus,
    ModelRegistry,
    RegistryEntry,
)
from prison360_ml.utils.paths import ensure_workspace_dirs

DEFAULT_LANGUAGES = ("assamese", "bengali", "bodo")
TARGET_SAMPLE_RATE = 16000


def _extract_audio_and_text(row: Dict[str, Any]) -> Optional[tuple[np.ndarray, str]]:
    """Extract 16 kHz mono float32 waveform and transcript from an IndicVoices row."""
    audio_obj = row.get("audio") or row.get("audio_filepath")
    if not isinstance(audio_obj, dict):
        return None

    text = (
        row.get("text")
        or row.get("verbatim")
        or row.get("normalized")
        or row.get("transcript")
        or ""
    )
    text = str(text).strip()
    if not text:
        return None

    if "array" in audio_obj and audio_obj["array"] is not None:
        arr = np.asarray(audio_obj["array"], dtype=np.float32)
        sr = int(audio_obj.get("sampling_rate", TARGET_SAMPLE_RATE))
    elif audio_obj.get("bytes"):
        arr, sr = sf.read(io.BytesIO(audio_obj["bytes"]), dtype="float32")
    elif audio_obj.get("path"):
        arr, sr = sf.read(audio_obj["path"], dtype="float32")
    else:
        return None

    if arr.ndim > 1:
        arr = np.mean(arr, axis=-1, dtype=np.float32)

    if int(sr) != TARGET_SAMPLE_RATE:
        arr = librosa.resample(arr, orig_sr=int(sr), target_sr=TARGET_SAMPLE_RATE)

    if arr.size == 0 or arr.size > TARGET_SAMPLE_RATE * 30:
        return None

    return arr, text


def load_indicvoices_splits(
    dataset_name: str,
    languages: tuple[str, ...],
    max_train_per_lang: int,
    max_eval_per_lang: int,
    streaming: bool,
    hf_token: Optional[str],
) -> tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Load train and validation samples across the requested Hugging Face ASR subsets."""
    train_samples: List[Dict[str, Any]] = []
    eval_samples: List[Dict[str, Any]] = []

    for lang in languages:
        for split_name, limit, bucket in (
            ("train", max_train_per_lang, train_samples),
            ("valid", max_eval_per_lang, eval_samples),
        ):
            try:
                ds = load_dataset(
                    dataset_name,
                    lang,
                    split=split_name,
                    streaming=streaming,
                    token=hf_token,
                )
            except Exception as exc:
                # Fallback if split is named 'validation' instead of 'valid'
                if split_name == "valid":
                    ds = load_dataset(
                        dataset_name,
                        lang,
                        split="validation",
                        streaming=streaming,
                        token=hf_token,
                    )
                else:
                    raise RuntimeError(
                        f"Failed loading {dataset_name} ({lang}, {split_name}): {exc}"
                    ) from exc

            for col in ("audio", "audio_filepath"):
                if getattr(ds, "features", None) and col in ds.features:
                    ds = ds.cast_column(col, Audio(decode=False))

            count = 0
            for row in ds:
                extracted = _extract_audio_and_text(row)
                if extracted is None:
                    continue
                arr, text = extracted
                bucket.append({"array": arr, "text": text, "language": lang})
                count += 1
                if limit > 0 and count >= limit:
                    break

    return train_samples, eval_samples


def load_csv_splits(csv_path: Path, eval_ratio: float = 0.15) -> tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Load audio/text samples from a combined CSV (e.g. from combine_datasets.py)."""
    all_samples: List[Dict[str, Any]] = []
    with csv_path.open("r", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            audio_file = (row.get("audio_file") or "").strip()
            text = (row.get("text") or "").strip()
            if not audio_file or not text or not Path(audio_file).is_file():
                continue
            arr, sr = sf.read(audio_file, dtype="float32")
            if arr.ndim > 1:
                arr = np.mean(arr, axis=-1, dtype=np.float32)
            if int(sr) != TARGET_SAMPLE_RATE:
                arr = librosa.resample(arr, orig_sr=int(sr), target_sr=TARGET_SAMPLE_RATE)
            if arr.size == 0 or arr.size > TARGET_SAMPLE_RATE * 30:
                continue
            all_samples.append({"array": arr, "text": text, "language": row.get("language", "und")})

    if not all_samples:
        return [], []
    split_idx = max(1, int(len(all_samples) * (1.0 - eval_ratio)))
    return all_samples[:split_idx], all_samples[split_idx:]


class WhisperAudioDataset(Dataset):
    """On-the-fly feature/label extractor for Whisper (skips labels > 448 tokens)."""

    def __init__(self, samples: List[Dict[str, Any]], processor: WhisperProcessor) -> None:
        self.processor = processor
        self.samples: List[Dict[str, Any]] = []
        self.skipped_long_labels = 0
        for item in samples:
            token_ids = self.processor.tokenizer(item["text"]).input_ids
            if len(token_ids) > 448:
                self.skipped_long_labels += 1
                continue
            self.samples.append(item)

    def __len__(self) -> int:
        return len(self.samples)

    def __getitem__(self, idx: int) -> Dict[str, Any]:
        item = self.samples[idx]
        inputs = self.processor.feature_extractor(
            item["array"],
            sampling_rate=TARGET_SAMPLE_RATE,
            return_tensors="np",
        )
        labels = self.processor.tokenizer(item["text"]).input_ids
        return {
            "input_features": inputs.input_features[0],
            "labels": labels,
        }


@dataclass
class DataCollatorSpeechSeq2SeqWithPadding:
    processor: WhisperProcessor

    def __call__(self, features: List[Dict[str, Any]]) -> Dict[str, torch.Tensor]:
        input_features = [{"input_features": f["input_features"]} for f in features]
        batch = self.processor.feature_extractor.pad(input_features, return_tensors="pt")

        label_features = [{"input_ids": f["labels"]} for f in features]
        labels_batch = self.processor.tokenizer.pad(label_features, return_tensors="pt")
        labels = labels_batch["input_ids"].masked_fill(labels_batch.attention_mask.ne(1), -100)

        bos_id = self.processor.tokenizer.bos_token_id
        if bos_id is not None and (labels[:, 0] == bos_id).all().cpu().item():
            labels = labels[:, 1:]

        batch["labels"] = labels
        return batch


def _compute_wer(refs: List[str], hyps: List[str]) -> float:
    """Word Error Rate without requiring external jiwer dependency."""
    total_words = 0
    total_edits = 0
    for ref, hyp in zip(refs, hyps):
        r_words = ref.strip().split()
        h_words = hyp.strip().split()
        total_words += max(1, len(r_words))
        # Levenshtein distance at word level
        dp = list(range(len(h_words) + 1))
        for i, rw in enumerate(r_words, start=1):
            prev = dp[0]
            dp[0] = i
            for j, hw in enumerate(h_words, start=1):
                cur = dp[j]
                cost = 0 if rw == hw else 1
                dp[j] = min(dp[j] + 1, dp[j - 1] + 1, prev + cost)
                prev = cur
        total_edits += dp[-1]
    return round(total_edits / max(1, total_words), 4)


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Train Whisper-small LoRA on Indian ASR datasets.")
    p.add_argument(
        "--dataset",
        default="ai4bharat/IndicVoices",
        help="Hugging Face dataset ID (e.g. ai4bharat/IndicVoices, ai4bharat/Kathbath).",
    )
    p.add_argument(
        "--from-csv",
        type=Path,
        default=None,
        help="Optional path to all_datasets.csv from combine_datasets.py (overrides --dataset).",
    )
    p.add_argument("--languages", nargs="+", default=list(DEFAULT_LANGUAGES))
    p.add_argument("--model-id", default="openai/whisper-small")
    p.add_argument("--max-train-samples", type=int, default=300, help="Per-language train cap (0=all).")
    p.add_argument("--max-eval-samples", type=int, default=60, help="Per-language eval cap (0=all).")
    p.add_argument("--epochs", type=int, default=2)
    p.add_argument("--batch-size", type=int, default=2)
    p.add_argument("--grad-accum", type=int, default=8)
    p.add_argument("--lr", type=float, default=1e-4)
    p.add_argument("--no-streaming", action="store_true", help="Download full dataset instead of streaming.")
    p.add_argument("--dry-run", action="store_true", help="Verify dataset loading only without training.")
    return p.parse_args()


def main() -> None:
    args = parse_args()
    dirs = ensure_workspace_dirs()
    hf_token = os.environ.get("HF_TOKEN") or os.environ.get("HUGGING_FACE_HUB_TOKEN")

    if args.from_csv:
        print(f"Loading samples from CSV: {args.from_csv}")
        train_samples, eval_samples = load_csv_splits(args.from_csv)
    else:
        print(f"Loading {args.dataset} for languages: {args.languages} (streaming={not args.no_streaming})")
        train_samples, eval_samples = load_indicvoices_splits(
            dataset_name=args.dataset,
            languages=tuple(args.languages),
            max_train_per_lang=args.max_train_samples,
            max_eval_per_lang=args.max_eval_samples,
            streaming=not args.no_streaming,
            hf_token=hf_token,
        )
    print(f"Loaded {len(train_samples)} train samples, {len(eval_samples)} eval samples.")

    if args.dry_run:
        return

    if not train_samples:
        raise RuntimeError("No training samples loaded. Check HF_TOKEN or dataset availability.")

    processor = WhisperProcessor.from_pretrained(args.model_id, task="transcribe")
    model = WhisperForConditionalGeneration.from_pretrained(args.model_id)
    model.generation_config.forced_decoder_ids = None
    model.config.use_cache = False
    model.enable_input_require_grads()

    lora_config = LoraConfig(
        r=16,
        lora_alpha=32,
        target_modules=["q_proj", "v_proj"],
        lora_dropout=0.05,
        bias="none",
    )
    model = get_peft_model(model, lora_config)
    model.print_trainable_parameters()

    ckpt_dir = dirs["models"] / "indicvoices_whisper_small_lora"
    ckpt_dir.mkdir(parents=True, exist_ok=True)

    use_fp16 = torch.cuda.is_available()
    training_args = Seq2SeqTrainingArguments(
        output_dir=str(ckpt_dir),
        per_device_train_batch_size=args.batch_size,
        per_device_eval_batch_size=args.batch_size,
        gradient_accumulation_steps=args.grad_accum,
        learning_rate=args.lr,
        num_train_epochs=args.epochs,
        fp16=use_fp16,
        gradient_checkpointing=True,
        eval_strategy="epoch" if eval_samples else "no",
        save_strategy="epoch",
        logging_steps=10,
        predict_with_generate=True,
        generation_max_length=225,
        remove_unused_columns=False,
        report_to="none",
    )

    def compute_metrics(pred: Any) -> Dict[str, float]:
        pred_ids = pred.predictions
        label_ids = pred.label_ids
        label_ids[label_ids == -100] = processor.tokenizer.pad_token_id
        hyps = processor.tokenizer.batch_decode(pred_ids, skip_special_tokens=True)
        refs = processor.tokenizer.batch_decode(label_ids, skip_special_tokens=True)
        return {"wer": _compute_wer(refs, hyps)}

    trainer = Seq2SeqTrainer(
        args=training_args,
        model=model,
        train_dataset=WhisperAudioDataset(train_samples, processor),
        eval_dataset=WhisperAudioDataset(eval_samples, processor) if eval_samples else None,
        data_collator=DataCollatorSpeechSeq2SeqWithPadding(processor),
        compute_metrics=compute_metrics if eval_samples else None,
    )

    t0 = time.perf_counter()
    train_out = trainer.train()
    train_sec = round(time.perf_counter() - t0, 2)

    eval_metrics: Dict[str, Any] = {}
    if eval_samples:
        eval_metrics = trainer.evaluate()

    model.save_pretrained(str(ckpt_dir))
    processor.save_pretrained(str(ckpt_dir))

    report = {
        "experiment_id": "exp-indicvoices-whisper-small-lora",
        "languages": args.languages,
        "base_model": args.model_id,
        "train_samples": len(train_samples),
        "eval_samples": len(eval_samples),
        "train_seconds": train_sec,
        "train_loss": getattr(train_out, "training_loss", None),
        "eval_metrics": eval_metrics,
        "checkpoint_path": str(ckpt_dir),
    }
    report_path = dirs["reports"] / "indicvoices_whisper_small_lora_report.json"
    report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Saved report to {report_path}")

    registry = ModelRegistry(dirs["models"])
    registry.register(
        RegistryEntry(
            model_id="indicvoices-whisper-small-lora-v1",
            model_name="indicvoices_whisper_small_lora",
            version="v1",
            task="asr",
            architecture="whisper-small+lora(r=16,q_proj,v_proj)",
            dataset_version=f"{args.dataset}[{','.join(args.languages)}]",
            experiment_id="exp-indicvoices-whisper-small-lora",
            checkpoint_path=str(ckpt_dir),
            evaluation_metrics=eval_metrics,
            status=ModelLifecycleStatus.EVALUATED if eval_metrics else ModelLifecycleStatus.EXPERIMENTAL,
        )
    )


if __name__ == "__main__":
    main()
