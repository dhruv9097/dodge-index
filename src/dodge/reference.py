"""Merge the reference labels and measure labeller consistency.

Reference labels were produced by Claude (claude-opus-5-5), not by a human, following
labels/CODEBOOK.md. Labelling was split into 5 independent runs. Every run also labelled the
same 10 calibration items, which gives a consistency estimate (Fleiss' kappa across 5 runs).

    python -m dodge.reference [v2]   -> labels/reference/<version>/merged.jsonl
"""

import json
import sys
from collections import Counter
from itertools import combinations

from dodge.agreement import SCORED
from dodge.label import LABELS, read_jsonl
from dodge.sample import SAMPLE

REF_DIR = SAMPLE.parent / "reference"
LATEST = "v2"


def fleiss_kappa(ratings: list[list[str]], categories: list[str]) -> float:
    """Fleiss' kappa. `ratings[i]` is the list of labels item i received (same count per item)."""
    n = len(ratings[0])
    if n < 2 or any(len(r) != n for r in ratings):
        raise ValueError("every item needs the same number (>= 2) of ratings")
    N = len(ratings)
    counts = [Counter(r) for r in ratings]
    p_j = [sum(c[k] for c in counts) / (N * n) for k in categories]
    P_i = [(sum(v * v for v in c.values()) - n) / (n * (n - 1)) for c in counts]
    P_bar, P_e = sum(P_i) / N, sum(p * p for p in p_j)
    return 1.0 if P_e == 1 else (P_bar - P_e) / (1 - P_e)


def main(version: str = LATEST) -> None:
    vdir = REF_DIR / version
    OUT = vdir / "merged.jsonl"
    runs = {p.stem: {r["id"]: r for r in read_jsonl(p)} for p in sorted(vdir.glob("out_*.jsonl"))}
    if not runs:
        raise SystemExit(f"no out_*.jsonl files in {vdir}")
    calib = json.loads((REF_DIR / "calibration_ids.json").read_text())
    split = {r["id"]: r["split"] for r in read_jsonl(SAMPLE)}

    for name, run in runs.items():
        bad = [r for r in run.values() if r["label"] not in LABELS]
        missing = [i for i in calib if i not in run]
        if bad or missing:
            raise SystemExit(f"{name}: {len(bad)} bad labels, missing calibration {missing}")

    # consistency on calibration items
    ratings = [[run[i]["label"] for run in runs.values()] for i in calib]
    print(f"runs: {len(runs)}   calibration items: {len(calib)}")
    print(f"Fleiss' kappa (5 labels): {fleiss_kappa(ratings, list(LABELS)):.3f}")
    binary = [["answered" if x in ("full", "partial") else "non" for x in r] for r in ratings]
    print(f"Fleiss' kappa (answered vs non-answer): {fleiss_kappa(binary, ['answered', 'non']):.3f}")
    pairs = [sum(a == b for a, b in combinations(r, 2)) / 10 for r in ratings]
    print(f"mean pairwise agreement: {sum(pairs) / len(pairs):.1%}")
    unanimous = sum(len(set(r)) == 1 for r in ratings)
    print(f"unanimous items: {unanimous}/{len(calib)}")
    for i, r in zip(calib, ratings):
        if len(set(r)) > 1:
            print(f"  split: {i}  {dict(Counter(r))}")

    # merge: calibration items take the majority label (ties -> more generous, i.e. earlier in LABELS)
    merged = {}
    for run in runs.values():
        for i, r in run.items():
            if i not in calib:
                merged[i] = r
    for i, r in zip(calib, ratings):
        top = max(Counter(r).items(), key=lambda kv: (kv[1], -LABELS.index(kv[0])))[0]
        parts = next(run[i].get("parts", "") for run in runs.values() if run[i]["label"] == top)
        merged[i] = {"id": i, "label": top, "parts": parts, "note": f"calibration majority {dict(Counter(r))}",
                     "confidence": "high" if len(set(r)) == 1 else "medium", "labeler": "claude-opus-5-5"}

    with OUT.open("w") as f:
        for i in sorted(merged, key=lambda x: (split.get(x, "z"), x)):
            f.write(json.dumps({**merged[i], "split": split.get(i)}, ensure_ascii=False) + "\n")

    labs = Counter((merged[i]["label"], split.get(i)) for i in merged)
    print(f"\nmerged {len(merged)} items -> {OUT.relative_to(SAMPLE.parent.parent)}")
    for s in ("dev", "test"):
        print(f"  {s}: " + ", ".join(f"{lab} {labs[(lab, s)]}" for lab in LABELS))
    low = sum(r.get("confidence") == "low" for r in merged.values())
    print(f"  low confidence: {low}")
    print(f"  scored (excl. unreadable): {sum(merged[i]['label'] in SCORED for i in merged)}")


if __name__ == "__main__":
    main(*sys.argv[1:2])
