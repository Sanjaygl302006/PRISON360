"""Annotation quality assurance: double-annotation pairing, disagreement detection,
Cohen's Kappa IAA, human adjudication, duplicate/near-duplicate checks,
grouped leakage-free splitting, and model training readiness evaluation.
"""

from __future__ import annotations

import collections
import json
import random
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from prison360_ml.datasets.contextual_schema import (
    AnnotationWorkflowStatus,
    ContextualDatasetRecord,
    DataSourceType,
    PrimaryContextLabel,
)

NORM_RE = re.compile(r"[^\w\s\u0C80-\u0CFF\u0900-\u097F]")
TARGET_LANGUAGES = ("kn", "en", "kn-en")
PROTOTYPE_MIN_PER_CLASS = 50
RELIABLE_MIN_PER_CLASS = 200
PROTOTYPE_MIN_PER_LANG = 150


def normalize_text(text: str) -> str:
    return " ".join(NORM_RE.sub(" ", (text or "").lower()).split())


def token_set(norm: str) -> set[str]:
    return {w for w in norm.split() if len(w) > 1}


def cohens_kappa(labels_a: List[str], labels_b: List[str]) -> Optional[float]:
    """Compute unweighted Cohen's Kappa for two independent annotators."""
    if not labels_a or len(labels_a) != len(labels_b):
        return None
    n = len(labels_a)
    po = sum(1 for a, b in zip(labels_a, labels_b) if a == b) / n
    ca = collections.Counter(labels_a)
    cb = collections.Counter(labels_b)
    all_keys = set(ca) | set(cb)
    pe = sum((ca[k] / n) * (cb[k] / n) for k in all_keys)
    if pe >= 1.0:
        return 1.0 if po == 1.0 else 0.0
    return round((po - pe) / (1.0 - pe), 4)


def detect_disagreements_and_iaa(
    pass1: List[ContextualDatasetRecord],
    pass2: List[ContextualDatasetRecord],
) -> Dict[str, Any]:
    """Pair independent annotations by (conversation_id, segment_id) and compute IAA + disagreements."""
    map1 = {(r.conversation_id, r.segment_id): r for r in pass1}
    map2 = {(r.conversation_id, r.segment_id): r for r in pass2}
    shared_keys = sorted(set(map1) & set(map2))

    primary_a, primary_b = [], []
    ctx_a, ctx_b = [], []
    disagreements = []
    same_annotator_warnings = []

    for key in shared_keys:
        r1, r2 = map1[key], map2[key]
        if r1.annotator_id == r2.annotator_id:
            same_annotator_warnings.append(f"{key[0]}/{key[1]} ({r1.annotator_id})")
            continue
        p1, p2 = r1.primary_label.value, r2.primary_label.value
        c1, c2 = r1.context_type.value, r2.context_type.value
        primary_a.append(p1)
        primary_b.append(p2)
        ctx_a.append(c1)
        ctx_b.append(c2)
        if p1 != p2 or c1 != c2:
            disagreements.append({
                "conversation_id": key[0],
                "segment_id": key[1],
                "language": r1.language.value,
                "original_text": r1.original_text,
                "annotator_1": r1.annotator_id,
                "annotator_1_primary": p1,
                "annotator_1_context": c1,
                "annotator_2": r2.annotator_id,
                "annotator_2_primary": p2,
                "annotator_2_context": c2,
                "status": "DISAGREEMENT",
            })

    n = len(primary_a)
    primary_agree = round(sum(1 for a, b in zip(primary_a, primary_b) if a == b) / n, 4) if n else None
    ctx_agree = round(sum(1 for a, b in zip(ctx_a, ctx_b) if a == b) / n, 4) if n else None

    return {
        "paired_independent_count": n,
        "unpaired_pass1": len(set(map1) - set(map2)),
        "unpaired_pass2": len(set(map2) - set(map1)),
        "same_annotator_skipped": same_annotator_warnings,
        "primary_percent_agreement": primary_agree,
        "primary_cohens_kappa": cohens_kappa(primary_a, primary_b),
        "context_type_percent_agreement": ctx_agree,
        "context_type_cohens_kappa": cohens_kappa(ctx_a, ctx_b),
        "disagreement_count": len(disagreements),
        "disagreements": disagreements,
    }


def adjudicate_record(
    base_record: ContextualDatasetRecord,
    adjudicator_id: str,
    final_primary_label: PrimaryContextLabel,
    note: str,
) -> ContextualDatasetRecord:
    """Create an ADJUDICATED record enforcing independent human reviewer."""
    if adjudicator_id.strip() == base_record.annotator_id:
        raise ValueError("Adjudicator must be independent from the original annotator.")
    return ContextualDatasetRecord.model_validate({
        **base_record.model_dump(mode="json"),
        "primary_label": final_primary_label.value,
        "annotation_status": AnnotationWorkflowStatus.ADJUDICATED.value,
        "adjudicator_id": adjudicator_id.strip(),
        "adjudication_note": note.strip(),
    })


def find_duplicates_and_near_duplicates(
    records: List[ContextualDatasetRecord],
    jaccard_threshold: float = 0.80,
) -> Dict[str, Any]:
    """Identify normalized exact duplicates and token-Jaccard near-duplicates."""
    norm_groups: dict[str, list[str]] = collections.defaultdict(list)
    tok_sets: list[tuple[str, set[str]]] = []

    for r in records:
        norm = normalize_text(r.original_text)
        norm_groups[norm].append(r.sample_id)
        tok_sets.append((r.sample_id, token_set(norm)))

    exact_dupes = {k: v for k, v in norm_groups.items() if len(v) > 1}

    inv: dict[str, list[int]] = collections.defaultdict(list)
    for idx, (_, ts) in enumerate(tok_sets):
        if len(ts) >= 3:
            for w in ts:
                inv[w].append(idx)

    near_pairs = []
    seen_pairs: set[tuple[int, int]] = set()
    for i, (sid_i, ts_i) in enumerate(tok_sets):
        if len(ts_i) < 3:
            continue
        cand: collections.Counter = collections.Counter()
        for w in ts_i:
            for j in inv[w]:
                if j > i:
                    cand[j] += 1
        for j, inter in cand.items():
            if inter < 3 or (i, j) in seen_pairs:
                continue
            sid_j, ts_j = tok_sets[j]
            jac = inter / max(1, len(ts_i) + len(ts_j) - inter)
            if jaccard_threshold <= jac < 1.0:
                seen_pairs.add((i, j))
                near_pairs.append({"sample_a": sid_i, "sample_b": sid_j, "jaccard": round(jac, 4)})

    return {
        "exact_duplicate_group_count": len(exact_dupes),
        "exact_duplicate_groups": list(exact_dupes.values())[:25],
        "near_duplicate_pair_count": len(near_pairs),
        "near_duplicate_pairs": near_pairs[:25],
    }


def compute_distributions(records: List[ContextualDatasetRecord]) -> Dict[str, Any]:
    return {
        "total_records": len(records),
        "by_source_type": dict(collections.Counter(r.source_type.value for r in records)),
        "by_language": dict(collections.Counter(r.language.value for r in records)),
        "by_primary_label": dict(collections.Counter(r.primary_label.value for r in records)),
        "by_context_type": dict(collections.Counter(r.context_type.value for r in records)),
        "by_annotation_status": dict(collections.Counter(r.annotation_status.value for r in records)),
        "by_consent_status": dict(collections.Counter(r.consent_status.value for r in records)),
    }


def evaluate_training_readiness(records: List[ContextualDatasetRecord]) -> Dict[str, Any]:
    """Determine if enough REAL (non-synthetic) labelled data exists per class and language."""
    real_records = [r for r in records if r.source_type != DataSourceType.SYNTHETIC_DEVELOPMENT_ONLY]
    syn_count = len(records) - len(real_records)

    label_counts = collections.Counter(r.primary_label.value for r in real_records)
    lang_counts = collections.Counter(r.language.value for r in real_records)

    class_readiness = {}
    for lb in PrimaryContextLabel:
        cnt = label_counts.get(lb.value, 0)
        status = (
            "READY_RELIABLE" if cnt >= RELIABLE_MIN_PER_CLASS
            else ("READY_PROTOTYPE" if cnt >= PROTOTYPE_MIN_PER_CLASS else "INSUFFICIENT_DATA")
        )
        class_readiness[lb.value] = {
            "real_labelled_count": cnt,
            "prototype_target": PROTOTYPE_MIN_PER_CLASS,
            "reliable_target": RELIABLE_MIN_PER_CLASS,
            "status": status,
        }

    lang_readiness = {}
    for lg in TARGET_LANGUAGES:
        cnt = lang_counts.get(lg, 0)
        lang_readiness[lg] = {
            "real_labelled_count": cnt,
            "prototype_target": PROTOTYPE_MIN_PER_LANG,
            "status": "READY_PROTOTYPE" if cnt >= PROTOTYPE_MIN_PER_LANG else "INSUFFICIENT_DATA",
        }

    overall_ready = (
        all(v["status"] != "INSUFFICIENT_DATA" for v in class_readiness.values())
        and all(v["status"] != "INSUFFICIENT_DATA" for v in lang_readiness.values())
    )
    return {
        "overall_status": "TRAINING_READY" if overall_ready else "NOT_READY_INSUFFICIENT_REAL_DATA",
        "total_input_records": len(records),
        "real_labelled_records": len(real_records),
        "synthetic_dev_records_excluded": syn_count,
        "class_readiness": class_readiness,
        "language_readiness": lang_readiness,
    }


def create_conversation_grouped_splits(
    records: List[ContextualDatasetRecord],
    output_path: Path,
    train_ratio: float = 0.70,
    val_ratio: float = 0.15,
    seed: int = 42,
    overwrite: bool = False,
    allow_synthetic_dev: bool = False,
) -> Dict[str, Any]:
    """Deterministic conversation-grouped, leakage-checked split manifest generator."""
    if output_path.exists() and not overwrite:
        raise FileExistsError(f"Split manifest already exists at {output_path}. Pass overwrite=True explicitly.")
    filtered = (
        records if allow_synthetic_dev
        else [r for r in records if r.source_type != DataSourceType.SYNTHETIC_DEVELOPMENT_ONLY]
    )
    if len(filtered) < 3:
        raise ValueError(
            "Need at least 3 non-synthetic records (or pass allow_synthetic_dev=True for dev tests) to split."
        )

    groups: dict[str, list[ContextualDatasetRecord]] = collections.defaultdict(list)
    for r in filtered:
        groups[r.conversation_id].append(r)

    group_ids = sorted(groups.keys())
    if len(group_ids) < 3:
        raise ValueError("Need at least 3 distinct conversation_ids to build train/val/test without leakage.")

    rng = random.Random(seed)
    rng.shuffle(group_ids)
    n = len(group_ids)
    n_train = max(1, int(round(n * train_ratio)))
    n_val = max(1, int(round(n * val_ratio)))
    if n_train + n_val >= n:
        n_train = max(1, n - 2)
        n_val = 1

    tr_g = set(group_ids[:n_train])
    va_g = set(group_ids[n_train : n_train + n_val])

    splits: dict[str, list[dict[str, Any]]] = {"train": [], "val": [], "test": []}
    for gid, rows in groups.items():
        tgt = "train" if gid in tr_g else ("val" if gid in va_g else "test")
        for r in rows:
            splits[tgt].append(r.model_dump(mode="json"))

    # Verify zero conversation overlap AND zero exact normalized text overlap
    conv_tr = {x["conversation_id"] for x in splits["train"]}
    conv_va = {x["conversation_id"] for x in splits["val"]}
    conv_te = {x["conversation_id"] for x in splits["test"]}
    assert not (conv_tr & conv_va or conv_tr & conv_te or conv_va & conv_te), "Conversation leakage detected!"

    txt_tr = {normalize_text(x["original_text"]) for x in splits["train"]}
    txt_va = {normalize_text(x["original_text"]) for x in splits["val"]}
    txt_te = {normalize_text(x["original_text"]) for x in splits["test"]}
    text_overlaps = {
        "train_val": len(txt_tr & txt_va),
        "train_test": len(txt_tr & txt_te),
        "val_test": len(txt_va & txt_te),
    }

    manifest = {
        "seed": seed,
        "allow_synthetic_dev": allow_synthetic_dev,
        "dataset_versions": sorted({r.dataset_version for r in filtered}),
        "counts": {k: len(v) for k, v in splits.items()},
        "conversation_counts": {
            "train": len(conv_tr), "val": len(conv_va), "test": len(conv_te),
        },
        "conversation_overlaps": {"train_val": 0, "train_test": 0, "val_test": 0},
        "exact_text_overlaps": text_overlaps,
        "splits": splits,
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    return manifest
