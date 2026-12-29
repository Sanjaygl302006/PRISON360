"""Portable NumPy/JSON inference adapter for the approved DravidianCodeMix v2 model.

Zero pickle deserialization, zero scikit-learn version skew.
Gracefully returns None if the exported checkpoint is not present on disk.
"""

from __future__ import annotations

import json
import math
import re
from pathlib import Path
from typing import Dict, Optional, Tuple

import numpy as np

from app.core.config import PROJECT_ROOT

MODEL_DIR = PROJECT_ROOT / "ml" / "checkpoints" / "dravidian_kn_en_charword_v2"
TOKEN_RE = re.compile(r"(?u)\b\w\w+\b")


class PortableOffensiveClassifier:
    """Exact NumPy mirror of Word(1,2) + Char_wb(3,5) sublinear TF-IDF + LinearSVC."""

    def __init__(self, model_dir: Path = MODEL_DIR):
        self.model_dir = model_dir
        self._loaded = False
        self.model_id = "dcm-kn-en-charword-v2"
        self.classes: list[str] = []
        self.word_vocab: Dict[str, int] = {}
        self.char_vocab: Dict[str, int] = {}
        self.word_idf: Optional[np.ndarray] = None
        self.char_idf: Optional[np.ndarray] = None
        self.coef: Optional[np.ndarray] = None
        self.intercept: Optional[np.ndarray] = None

    def is_available(self) -> bool:
        return (self.model_dir / "portable_weights.npz").is_file() and (self.model_dir / "portable_meta.json").is_file()

    def _ensure_loaded(self) -> bool:
        if self._loaded:
            return self.coef is not None
        self._loaded = True
        if not self.is_available():
            return False
        meta = json.loads((self.model_dir / "portable_meta.json").read_text(encoding="utf-8"))
        weights = np.load(self.model_dir / "portable_weights.npz")
        self.model_id = meta.get("model_id", self.model_id)
        self.classes = list(meta["classes"])
        self.word_vocab = meta["word_vocab"]
        self.char_vocab = meta["char_vocab"]
        self.word_idf = weights["word_idf"]
        self.char_idf = weights["char_idf"]
        self.coef = weights["coef"]
        self.intercept = weights["intercept"]
        return True

    def _l2_sublinear_vec(self, counts: Dict[int, int], idf: np.ndarray) -> Dict[int, float]:
        if not counts:
            return {}
        weighted = {idx: (1.0 + math.log(c)) * float(idf[idx]) for idx, c in counts.items()}
        norm = math.sqrt(sum(v * v for v in weighted.values()))
        if norm <= 0:
            return {}
        return {idx: v / norm for idx, v in weighted.items()}

    def predict(self, text: str) -> Optional[Tuple[str, float]]:
        """Return (predicted_label, decision_margin) or None if unavailable."""
        if not self._ensure_loaded() or self.coef is None or self.intercept is None:
            return None
        if self.word_idf is None or self.char_idf is None:
            return None

        low = (text or "").lower()
        tokens = TOKEN_RE.findall(low)

        # Word (1,2) n-grams
        w_counts: Dict[int, int] = {}
        for i, tok in enumerate(tokens):
            idx = self.word_vocab.get(tok)
            if idx is not None:
                w_counts[idx] = w_counts.get(idx, 0) + 1
            if i + 1 < len(tokens):
                bg = f"{tok} {tokens[i + 1]}"
                idx2 = self.word_vocab.get(bg)
                if idx2 is not None:
                    w_counts[idx2] = w_counts.get(idx2, 0) + 1

        # Char-wb (3,5) n-grams
        c_counts: Dict[int, int] = {}
        for tok in tokens:
            padded = f" {tok} "
            plen = len(padded)
            for n in (3, 4, 5):
                if plen < n:
                    continue
                for start in range(plen - n + 1):
                    gram = padded[start : start + n]
                    cidx = self.char_vocab.get(gram)
                    if cidx is not None:
                        c_counts[cidx] = c_counts.get(cidx, 0) + 1

        w_vec = self._l2_sublinear_vec(w_counts, self.word_idf)
        c_vec = self._l2_sublinear_vec(c_counts, self.char_idf)

        offset = len(self.word_idf)
        scores = self.intercept.astype(np.float64).copy()
        for idx, val in w_vec.items():
            scores += self.coef[:, idx] * val
        for idx, val in c_vec.items():
            scores += self.coef[:, offset + idx] * val

        best_idx = int(np.argmax(scores))
        return self.classes[best_idx], round(float(scores[best_idx]), 3)


_singleton: Optional[PortableOffensiveClassifier] = None


def get_offensive_ml_classifier() -> PortableOffensiveClassifier:
    global _singleton
    if _singleton is None:
        _singleton = PortableOffensiveClassifier()
    return _singleton

