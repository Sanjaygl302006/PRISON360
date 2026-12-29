"""Inference adapter with explicit uncertainty/abstention handling for MuRIL LoRA checkpoints.

Does NOT modify the production backend directly. Ready for staged evaluation
once a model is explicitly APPROVED in ml/checkpoints/registry.json.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, Optional


class MurilLoraInferenceAdapter:
    """Lazy-loading inference wrapper returning explicit NEEDS_HUMAN_REVIEW when uncertain."""

    def __init__(self, checkpoint_dir: Path, device: Optional[str] = None):
        self.checkpoint_dir = Path(checkpoint_dir)
        self.device = device
        self._model = None
        self._tokenizer = None
        self._id2label: Dict[int, str] = {}
        self._abstain_threshold: float = 0.50

    def load(self) -> None:
        if self._model is not None:
            return
        import torch
        from peft import PeftModel
        from transformers import AutoModelForSequenceClassification, AutoTokenizer

        label_meta = json.loads((self.checkpoint_dir / "label_map.json").read_text(encoding="utf-8"))
        train_cfg = json.loads((self.checkpoint_dir / "training_config.json").read_text(encoding="utf-8"))

        self._id2label = {int(k): v for k, v in label_meta["id2label"].items()}
        self._abstain_threshold = float(label_meta.get("abstain_threshold", 0.50))

        target_device = self.device or ("cuda" if torch.cuda.is_available() else "cpu")
        self.device = target_device

        self._tokenizer = AutoTokenizer.from_pretrained(self.checkpoint_dir)
        base = AutoModelForSequenceClassification.from_pretrained(
            train_cfg["base_model"],
            num_labels=len(self._id2label),
            id2label=self._id2label,
        )
        self._model = PeftModel.from_pretrained(base, self.checkpoint_dir).to(target_device)
        self._model.eval()

    def predict(self, text: str, max_length: int = 128) -> Dict[str, Any]:
        import torch

        self.load()
        assert self._model is not None and self._tokenizer is not None
        enc = self._tokenizer(
            text or "",
            truncation=True,
            max_length=max_length,
            return_tensors="pt",
        ).to(self.device)
        with torch.no_grad():
            logits = self._model(**enc).logits
            probs = torch.softmax(logits, dim=-1)[0]
            conf, idx = torch.max(probs, dim=-1)
        conf_val = round(float(conf.item()), 4)
        pred_label = self._id2label[int(idx.item())]
        abstained = conf_val < self._abstain_threshold
        return {
            "label": "UNCERTAIN_NEEDS_REVIEW" if abstained else pred_label,
            "raw_top_label": pred_label,
            "model_score": conf_val,
            "abstained": abstained,
            "abstain_threshold": self._abstain_threshold,
            "device": self.device,
            "human_verification_required": True,
        }

