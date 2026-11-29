"""Agreement between two sets of labels (you vs you a week later, or you vs the LLM).

    python -m dodge.agreement                      # gold vs blind re-label
    python -m dodge.agreement labels/gold.jsonl other.jsonl
"""

import sys
from collections import Counter
from pathlib import Path

from dodge.label import GOLD, LABELS, RELABEL, latest, read_jsonl

SCORED = [lab for lab in LABELS if lab != "unreadable"]


def cohen_kappa(a: list[str], b: list[str]) -> float:
    """Cohen's kappa for two raters over the same items."""
    if len(a) != len(b) or not a:
        raise ValueError("need two equal-length, non-empty label lists")
    n = len(a)
    po = sum(x == y for x, y in zip(a, b)) / n
    ca, cb = Counter(a), Counter(b)
    pe = sum(ca[k] * cb[k] for k in set(ca) | set(cb)) / (n * n)
    return 1.0 if pe == 1 else (po - pe) / (1 - pe)


def paired(path_a: Path, path_b: Path) -> tuple[list[str], list[str]]:
    a, b = latest(read_jsonl(path_a)), latest(read_jsonl(path_b))
    ids = [i for i in a if i in b and a[i]["label"] in SCORED and b[i]["label"] in SCORED]
    return [a[i]["label"] for i in ids], [b[i]["label"] for i in ids]


def report(path_a: Path, path_b: Path) -> None:
    a, b = paired(path_a, path_b)
    if not a:
        raise SystemExit("no overlapping scored items")
    print(f"items: {len(a)}  raw agreement: {sum(x == y for x, y in zip(a, b)) / len(a):.1%}  "
          f"kappa: {cohen_kappa(a, b):.3f}")
    # binary view: answered (full/partial) vs non-answer (deflect/dodge)
    ans = lambda xs: ["answered" if x in ("full", "partial") else "non" for x in xs]
    print(f"binary (answered vs non-answer) kappa: {cohen_kappa(ans(a), ans(b)):.3f}")
    print("\nconfusion (rows = first file, cols = second)")
    print(" " * 10 + "".join(f"{c:>9}" for c in SCORED))
    for r in SCORED:
        print(f"{r:>10}" + "".join(f"{sum(x == r and y == c for x, y in zip(a, b)):>9}" for c in SCORED))


if __name__ == "__main__":
    args = [Path(p) for p in sys.argv[1:]] or [GOLD, RELABEL]
    report(*args)
