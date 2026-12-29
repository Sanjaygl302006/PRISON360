"""Lightweight contextual text classification baseline: TF-IDF + Logistic Regression."""

from __future__ import annotations

import json
import pickle
from pathlib import Path
from typing import Any, Dict, List

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline


class TfidfContextualBaseline:
    """Reproducible, CPU/GPU-agnostic baseline classifier for contextual review research."""

    def __init__(
        self,
        max_features: int = 12000,
        ngram_range: tuple[int, int] = (1, 2),
        class_weight: str | None = "balanced",
        max_iter: int = 1000,
        c_value: float = 1.0,
        random_state: int = 42,
    ):
        self.config = {
            "architecture": "tfidf_logreg",
            "max_features": max_features,
            "ngram_range": list(ngram_range),
            "class_weight": class_weight,
            "max_iter": max_iter,
            "C": c_value,
            "random_state": random_state,
        }
        self.pipeline = Pipeline(
            [
                ("tfidf", TfidfVectorizer(max_features=max_features, ngram_range=ngram_range, sublinear_tf=True)),
                ("clf", LogisticRegression(C=c_value, class_weight=class_weight, max_iter=max_iter, random_state=random_state)),
            ]
        )

    def fit(self, texts: List[str], labels: List[str]) -> "TfidfContextualBaseline":
        self.pipeline.fit(texts, labels)
        return self

    def predict(self, texts: List[str]) -> List[str]:
        return list(self.pipeline.predict(texts))

    def save(self, checkpoint_dir: Path, metadata: Dict[str, Any] | None = None) -> Path:
        checkpoint_dir.mkdir(parents=True, exist_ok=True)
        model_path = checkpoint_dir / "model.pkl"
        with model_path.open("wb") as f:
            pickle.dump(self.pipeline, f)
        meta_path = checkpoint_dir / "metadata.json"
        meta_path.write_text(
            json.dumps({**self.config, **(metadata or {})}, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        return model_path

    @classmethod
    def load(cls, checkpoint_dir: Path) -> "TfidfContextualBaseline":
        obj = cls()
        with (checkpoint_dir / "model.pkl").open("rb") as f:
            obj.pipeline = pickle.load(f)
        meta_path = checkpoint_dir / "metadata.json"
        if meta_path.is_file():
            obj.config = json.loads(meta_path.read_text(encoding="utf-8"))
        return obj

