"""Objective evaluation metrics for ASR, LID, diarization, and contextual classification."""

from __future__ import annotations

from typing import Any, Dict, List

from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
)


def _levenshtein(seq_a: List[str], seq_b: List[str]) -> int:
    m, n = len(seq_a), len(seq_b)
    dp = list(range(n + 1))
    for i in range(1, m + 1):
        prev = dp[0]
        dp[0] = i
        for j in range(1, n + 1):
            temp = dp[j]
            cost = 0 if seq_a[i - 1] == seq_b[j - 1] else 1
            dp[j] = min(dp[j] + 1, dp[j - 1] + 1, prev + cost)
            prev = temp
    return dp[n]


def compute_wer(reference: str, hypothesis: str) -> float:
    """Compute Word Error Rate (WER) between reference and hypothesis strings."""
    ref_words = (reference or "").strip().lower().split()
    hyp_words = (hypothesis or "").strip().lower().split()
    if not ref_words:
        return 0.0 if not hyp_words else 1.0
    return round(_levenshtein(ref_words, hyp_words) / len(ref_words), 4)


def compute_cer(reference: str, hypothesis: str) -> float:
    """Compute Character Error Rate (CER) between reference and hypothesis strings."""
    ref_chars = list((reference or "").strip().lower())
    hyp_chars = list((hypothesis or "").strip().lower())
    if not ref_chars:
        return 0.0 if not hyp_chars else 1.0
    return round(_levenshtein(ref_chars, hyp_chars) / len(ref_chars), 4)


def evaluate_classification(y_true: List[str], y_pred: List[str]) -> Dict[str, Any]:
    """Compute accuracy, precision, recall, macro-F1, per-class metrics, and confusion matrix."""
    if not y_true or len(y_true) != len(y_pred):
        raise ValueError("y_true and y_pred must be non-empty and equal length.")
    labels = sorted(set(y_true) | set(y_pred))
    return {
        "sample_count": len(y_true),
        "labels": labels,
        "accuracy": round(float(accuracy_score(y_true, y_pred)), 4),
        "precision_macro": round(float(precision_score(y_true, y_pred, average="macro", zero_division=0)), 4),
        "recall_macro": round(float(recall_score(y_true, y_pred, average="macro", zero_division=0)), 4),
        "f1_macro": round(float(f1_score(y_true, y_pred, average="macro", zero_division=0)), 4),
        "per_class": classification_report(y_true, y_pred, labels=labels, output_dict=True, zero_division=0),
        "confusion_matrix": confusion_matrix(y_true, y_pred, labels=labels).tolist(),
    }


def compute_der_placeholder_note() -> Dict[str, Any]:
    """Honest status when no diarization reference RTTM annotations are available."""
    return {
        "metric": "DER",
        "status": "PENDING_DIARIZATION_ANNOTATIONS",
        "value": None,
        "note": "Diarization Error Rate requires time-aligned RTTM/segment reference annotations with anonymous speaker IDs.",
    }

