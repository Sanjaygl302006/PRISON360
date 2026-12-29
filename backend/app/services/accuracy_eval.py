"""Non-persistent accuracy evaluation on the small labelled EN/KN test set."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List

from sqlalchemy.orm import Session

from app.core.config import BACKEND_ROOT
from app.services.contextual_classifier import get_contextual_classifier
from app.services.language_id import identify_segment_language

TEST_SET_PATH = BACKEND_ROOT / "data" / "labelled_test_clips.json"


def evaluate_labelled_testset(db: Session, test_path: Path = TEST_SET_PATH) -> Dict[str, Any]:
    """Run the production classifier on labelled EN/KN items without persisting alerts."""
    if not test_path.is_file():
        return {
            "label": "Small test set, not real-world accuracy",
            "total_items": 0,
            "correct_alerts": 0,
            "false_alarms": 0,
            "misses": 0,
            "correct_non_alerts": 0,
            "precision": None,
            "recall": None,
            "f1_score": None,
            "wrong_results": [],
        }

    items: List[Dict[str, Any]] = json.loads(test_path.read_text(encoding="utf-8"))
    clf = get_contextual_classifier()

    tp = fp = fn = tn = 0
    wrong_results: List[Dict[str, Any]] = []

    for item in items:
        text = str(item.get("text") or "")
        neighbor = str(item.get("neighbor_context") or "")
        expected_alert = bool(item.get("expected_alert"))
        expected_cat = str(item.get("expected_category") or "ROUTINE")

        lang = identify_segment_language(text)
        res = clf.classify_segment(text=text, language_code=lang.code, db=db, neighbor_context=neighbor)
        pred_alert = bool(res.should_alert)

        if expected_alert and pred_alert:
            tp += 1
        elif not expected_alert and pred_alert:
            fp += 1
            wrong_results.append({
                "id": item.get("id"),
                "language": item.get("language"),
                "label_type": item.get("label_type"),
                "text": text,
                "expected_alert": expected_alert,
                "expected_category": expected_cat,
                "predicted_alert": pred_alert,
                "predicted_category": res.category_code,
                "context_classification": res.context_classification,
                "matched_signals": res.matched_signals,
                "explanation": res.explanation,
                "error_type": "FALSE_ALARM",
            })
        elif expected_alert and not pred_alert:
            fn += 1
            wrong_results.append({
                "id": item.get("id"),
                "language": item.get("language"),
                "label_type": item.get("label_type"),
                "text": text,
                "expected_alert": expected_alert,
                "expected_category": expected_cat,
                "predicted_alert": pred_alert,
                "predicted_category": res.category_code,
                "context_classification": res.context_classification,
                "matched_signals": res.matched_signals,
                "explanation": res.explanation,
                "error_type": "MISS",
            })
        else:
            tn += 1

    precision = round(tp / (tp + fp), 4) if (tp + fp) > 0 else None
    recall = round(tp / (tp + fn), 4) if (tp + fn) > 0 else None
    f1 = (
        round((2 * precision * recall) / (precision + recall), 4)
        if (precision is not None and recall is not None and (precision + recall) > 0)
        else None
    )

    return {
        "label": "Small test set, not real-world accuracy",
        "total_items": len(items),
        "correct_alerts": tp,
        "false_alarms": fp,
        "misses": fn,
        "correct_non_alerts": tn,
        "precision": precision,
        "precision_support": tp + fp,
        "recall": recall,
        "recall_support": tp + fn,
        "f1_score": f1,
        "wrong_results": wrong_results,
    }
