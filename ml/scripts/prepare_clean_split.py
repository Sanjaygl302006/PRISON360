"""Build a leak-free, deduplicated, near-duplicate-grouped stratified split
for DravidianCodeMix 2020 (Kannada-English offensive language — CC-BY-4.0).

Leaves the original v1 raw split UNTOUCHED for auditability.
Saves to: ml/data/splits/dravidian_codemix_kn_en_clean_v2.json
"""

from __future__ import annotations

import collections
import json
import random
import re
from pathlib import Path

from prison360_ml.utils.paths import ensure_workspace_dirs

NORM_RE = re.compile(r"[^\w\s\u0C80-\u0CFF]")


def normalize_text(text: str) -> str:
    return " ".join(NORM_RE.sub(" ", (text or "").lower()).split())


def token_set(norm: str) -> set[str]:
    return {w for w in norm.split() if len(w) > 1}


def script_group(text: str) -> str:
    has_kn = any("\u0c80" <= ch <= "\u0cff" for ch in text)
    has_lat = any("a" <= ch.lower() <= "z" for ch in text)
    if has_kn and has_lat:
        return "kn_script+latin_mixed"
    if has_kn:
        return "kn_script_only"
    if has_lat:
        return "latin_only"
    return "other"


class UnionFind:
    def __init__(self, n: int) -> None:
        self.parent = list(range(n))

    def find(self, x: int) -> int:
        while self.parent[x] != x:
            self.parent[x] = self.parent[self.parent[x]]
            x = self.parent[x]
        return x

    def union(self, a: int, b: int) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.parent[rb] = ra


def main() -> None:
    dirs = ensure_workspace_dirs()
    manifest_path = dirs["manifests"] / "dravidian_codemix_kn_en_offensive.json"
    out_path = dirs["splits"] / "dravidian_codemix_kn_en_clean_v2.json"

    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    raw_records = data["records"]

    # 1. Exact/normalized deduplication + conflicting-label removal
    by_norm: dict[str, list[dict]] = collections.defaultdict(list)
    for rec in raw_records:
        key = normalize_text(rec["text"])
        if not key:
            continue
        by_norm[key].append(rec)

    deduped: list[dict] = []
    exact_dupes_dropped = 0
    label_conflicts_dropped = 0
    for key in sorted(by_norm.keys()):
        group = by_norm[key]
        labels = {r["label"] for r in group}
        if len(labels) > 1:
            label_conflicts_dropped += len(group)
            continue
        exact_dupes_dropped += len(group) - 1
        chosen = dict(group[0])
        chosen["norm_text"] = key
        chosen["script_group"] = script_group(chosen["text"])
        deduped.append(chosen)

    # 2. Cluster near-duplicates (token Jaccard >= 0.80) using inverted index
    n = len(deduped)
    tok_sets = [token_set(r["norm_text"]) for r in deduped]
    inv: dict[str, list[int]] = collections.defaultdict(list)
    for i, ts in enumerate(tok_sets):
        if len(ts) >= 3:
            for w in ts:
                inv[w].append(i)

    uf = UnionFind(n)
    near_edges = 0
    for i, ts in enumerate(tok_sets):
        if len(ts) < 3:
            continue
        cand: collections.Counter = collections.Counter()
        for w in ts:
            for j in inv[w]:
                if j > i:
                    cand[j] += 1
        for j, inter in cand.items():
            if inter < 3:
                continue
            jac = inter / max(1, len(ts) + len(tok_sets[j]) - inter)
            if jac >= 0.80:
                uf.union(i, j)
                near_edges += 1

    clusters: dict[int, list[dict]] = collections.defaultdict(list)
    for i, r in enumerate(deduped):
        clusters[uf.find(i)].append(r)

    # 3. Stratified cluster assignment (75% train, 12.5% val, 12.5% test)
    rng = random.Random(42)
    by_maj_label: dict[str, list[list[dict]]] = collections.defaultdict(list)
    for cid in sorted(clusters.keys()):
        c_rows = clusters[cid]
        maj = collections.Counter(r["label"] for r in c_rows).most_common(1)[0][0]
        by_maj_label[maj].append(c_rows)

    splits: dict[str, list[dict]] = {"train": [], "val": [], "test": []}
    for label in sorted(by_maj_label.keys()):
        c_list = by_maj_label[label]
        rng.shuffle(c_list)
        total_c = len(c_list)
        n_test = max(1, round(total_c * 0.125))
        n_val = max(1, round(total_c * 0.125))
        for idx, c_rows in enumerate(c_list):
            if idx < n_test:
                target = "test"
            elif idx < n_test + n_val:
                target = "val"
            else:
                target = "train"
            for r in c_rows:
                rr = dict(r)
                rr["split"] = target
                splits[target].append(rr)

    # 4. Assert zero exact normalized overlap across splits
    s_tr = {r["norm_text"] for r in splits["train"]}
    s_va = {r["norm_text"] for r in splits["val"]}
    s_te = {r["norm_text"] for r in splits["test"]}
    assert len(s_tr & s_va) == 0, "train/val overlap!"
    assert len(s_tr & s_te) == 0, "train/test overlap!"
    assert len(s_va & s_te) == 0, "val/test overlap!"

    # Strip internal norm_text key before saving
    for k in splits:
        for r in splits[k]:
            r.pop("norm_text", None)

    payload = {
        "source_dataset_id": data["dataset_id"],
        "source_license": data["license"],
        "source_url": data["source"],
        "strategy": "dedup_conflict_drop_jaccard080_grouped_stratified",
        "seed": 42,
        "domain_disclaimer": (
            "DravidianCodeMix 2020 YouTube offensive-language proxy ONLY. "
            "NOT prison threat-detection ground truth."
        ),
        "cleaning_stats": {
            "raw_total": len(raw_records),
            "exact_dupes_dropped": exact_dupes_dropped,
            "conflicting_label_rows_dropped": label_conflicts_dropped,
            "near_dup_jaccard_edges": near_edges,
            "cluster_count": len(clusters),
            "final_total": sum(len(v) for v in splits.values()),
            "cross_split_exact_overlap": {"train_val": 0, "train_test": 0, "val_test": 0},
        },
        "counts": {k: len(v) for k, v in splits.items()},
        "script_counts_by_split": {
            k: dict(collections.Counter(r["script_group"] for r in v)) for k, v in splits.items()
        },
        "label_counts_by_split": {
            k: dict(collections.Counter(r["label"] for r in v)) for k, v in splits.items()
        },
        "splits": splits,
    }
    out_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({k: payload[k] for k in ("cleaning_stats", "counts", "script_counts_by_split")}, indent=2))
    print(f"Saved leak-free split to: {out_path}")


if __name__ == "__main__":
    main()

