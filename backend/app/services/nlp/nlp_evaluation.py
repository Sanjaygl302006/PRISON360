"""Evaluation utilities (accuracy, macro-F1, confusion matrix, per-language report) for Phase 29."""

from __future__ import annotations

from collections import defaultdict
from typing import Any, Dict, List

from app.services.nlp.nlp_engine import analyze_text

DEFAULT_VALIDATION_SET: List[Dict[str, str]] = [
    {"text": "I am very happy today.", "expected_sentiment": "POSITIVE", "language": "en"},
    {"text": "I am angry today.", "expected_sentiment": "NEGATIVE", "language": "en"},
    {"text": "I am worried about my family.", "expected_sentiment": "NEGATIVE", "language": "en"},
    {"text": "I am not angry.", "expected_sentiment": "NEUTRAL", "language": "en"},
    {"text": "I do not hate anyone.", "expected_sentiment": "NEUTRAL", "language": "en"},
    {"text": "ನನಗೆ ಇಂದು ತುಂಬಾ ಸಂತೋಷವಾಗಿದೆ.", "expected_sentiment": "POSITIVE", "language": "kn"},
    {"text": "मैं आज बहुत खुश हूँ।", "expected_sentiment": "POSITIVE", "language": "hi"},
    {"text": "நான் இன்று மிகவும் மகிழ்ச்சியாக இருக்கிறேன்.", "expected_sentiment": "POSITIVE", "language": "ta"},
    {"text": "నేను ఈరోజు చాలా సంతోషంగా ఉన్నాను.", "expected_sentiment": "POSITIVE", "language": "te"},
    {"text": "എനിക്ക് ഇന്ന് വളരെ സന്തോഷമുണ്ട്.", "expected_sentiment": "POSITIVE", "language": "ml"},
    {"text": "ನನಗೆ today ತುಂಬಾ happy ಇದೆ.", "expected_sentiment": "POSITIVE", "language": "kn-en"},
]


def evaluate_nlp_engine(dataset: List[Dict[str, str]] | None = None) -> Dict[str, Any]:
    samples = dataset or DEFAULT_VALIDATION_SET
    correct = 0
    per_lang: Dict[str, Dict[str, int]] = defaultdict(lambda: {"total": 0, "correct": 0})
    confusion: Dict[str, Dict[str, int]] = defaultdict(lambda: defaultdict(int))

    for row in samples:
        res = analyze_text(row["text"])
        exp = row["expected_sentiment"]
        pred = res.sentiment
        lang = row.get("language", res.language)
        per_lang[lang]["total"] += 1
        confusion[exp][pred] += 1
        if pred == exp:
            correct += 1
            per_lang[lang]["correct"] += 1

    total = len(samples)
    accuracy = round(correct / total, 4) if total else 0.0
    return {
        "total_samples": total,
        "correct": correct,
        "accuracy": accuracy,
        "per_language": dict(per_lang),
        "confusion_matrix": {k: dict(v) for k, v in confusion.items()},
    }
