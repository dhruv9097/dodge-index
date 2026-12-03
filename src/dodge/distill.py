"""M3: distil the Gemini labels into a small encoder that can score all 150K answers.

    python -m dodge.distill export     # texts of the distill + gold items -> data/distill/texts.jsonl.gz
    python -m dodge.distill stats      # labels so far, class balance, train/val sizes
    python -m dodge.distill score --run <name> [--split dev]   # student vs Claude reference, next to Gemini

Training and prediction need a GPU and live in dodge.student (see notebooks/m3_kaggle.ipynb).

Targets: the item label (full/partial/deflect/dodge) and `main` (was the core question answered),
two heads on one encoder. Input: ministry, subject, type and question, then the answer.
Train/val: the Gemini-labelled distill items, split 90/10 by a hash of the id, so the split stays
the same as more labels arrive. Evaluation: the 150 dev / 100 test items with Claude reference
labels; none of them are in the distill set. Test needs `--final`, as in M2.

This module has no torch dependency, so the data and scoring code can be tested anywhere.
"""

import argparse
import gzip
import hashlib
import json
from collections import Counter
from pathlib import Path

from dodge.agreement import SCORED, cohen_kappa
from dodge.label import latest, read_jsonl
from dodge.llm import LLM_DIR, REFERENCE, bootstrap_ci
from dodge.sample import DISTILL

ROOT = DISTILL.parent.parent
TEXTS = ROOT / "data" / "distill" / "texts.jsonl.gz"
TEACHER = LLM_DIR / "distill" / "v3" / "gemini-3.5-flash-lite@high.jsonl"  # training labels
TEACHER_GOLD = LLM_DIR / "v3" / "gemini-3.5-flash-lite@high.jsonl"  # same setup on dev + test
PREDS = ROOT / "labels" / "student"
MAIN = ["no", "yes"]
VAL_FRAC = 0.1


def export() -> None:
    """Write question/answer text for every distill and reference item (a few MB, small enough for git,
    so a GPU notebook only needs to clone the repo, not download and process the 788 MB dataset)."""
    import polars as pl

    from dodge.prepare import OUT

    ids = [r["id"] for r in read_jsonl(DISTILL)] + [r["id"] for r in read_jsonl(REFERENCE)]
    cols = ["id", "ministry", "subject", "type", "question_text", "answer_text"]
    df = pl.read_parquet(OUT, columns=cols).filter(pl.col("id").is_in(ids))
    rows = {r["id"]: r for r in df.iter_rows(named=True)}
    missing = [i for i in ids if i not in rows]
    if missing:
        raise SystemExit(f"{len(missing)} ids not in {OUT.name}, e.g. {missing[:3]}")
    TEXTS.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(TEXTS, "wt", encoding="utf-8") as f:
        for i in dict.fromkeys(ids):
            f.write(json.dumps(rows[i], ensure_ascii=False) + "\n")
    print(f"wrote {len(rows)} items to {TEXTS.relative_to(ROOT)} ({TEXTS.stat().st_size / 1e6:.1f} MB)")


def corpus_rows() -> list[dict]:
    """Every answer the student scores: the population the gold and distill samples were drawn from
    (answered, 10 to 2,000 words; longer ones are mostly statistical annexures)."""
    import polars as pl

    from dodge.prepare import OUT
    from dodge.sample import MAX_WORDS

    cols = ["id", "ministry", "subject", "type", "question_text", "answer_text"]
    return (pl.read_parquet(OUT, columns=cols + ["has_answer", "answer_word_count"])
            .filter(pl.col("has_answer") & pl.col("answer_word_count").is_between(10, MAX_WORDS))
            .select(cols).to_dicts())


def shard_of(item_id: str, shards: int) -> int:
    """Stable shard for an id, so each GPU gets its own half however the corpus is ordered."""
    return int(hashlib.sha1(item_id.encode()).hexdigest(), 16) // 1000 % shards


def load_texts() -> dict[str, dict]:
    with gzip.open(TEXTS, "rt", encoding="utf-8") as f:
        return {r["id"]: r for r in map(json.loads, f)}


def is_val(item_id: str, frac: float = VAL_FRAC) -> bool:
    """Stable 90/10 split: the same id always lands on the same side."""
    return int(hashlib.sha1(item_id.encode()).hexdigest(), 16) % 1000 < frac * 1000


def examples(split: str, texts: dict[str, dict] | None = None) -> list[dict]:
    """Rows with text and targets. train/val: Gemini labels; dev/test: Claude reference labels."""
    texts = texts if texts is not None else load_texts()
    if split in ("train", "val"):
        labels = latest(read_jsonl(TEACHER))
        rows = [r for r in labels.values() if r["label"] in SCORED and r["main"] in MAIN
                and is_val(r["id"]) == (split == "val")]
    elif split in ("dev", "test"):
        rows = [r for r in read_jsonl(REFERENCE) if r["split"] == split]
    else:
        raise ValueError(f"unknown split {split!r}")
    return [{**texts[r["id"]], "label": r["label"], "main": r.get("main")} for r in rows]


def format_pair(row: dict) -> tuple[str, str]:
    """(question side, answer side). The tokenizer cuts the longer side first, which is the answer."""
    head = (f"Ministry: {row.get('ministry') or ''}\nSubject: {row.get('subject') or ''}\n"
            f"Type: {row.get('type') or ''}\nQuestion: {row['question_text']}")
    return head, f"Answer: {row['answer_text']}"


def class_weights(labels: list[str], classes: list[str]) -> list[float]:
    """Inverse square-root frequency, scaled to average 1 (dodge/deflect are ~5% of the data)."""
    n = Counter(labels)
    raw = [(len(labels) / max(n[c], 1)) ** 0.5 for c in classes]
    return [w * len(raw) / sum(raw) for w in raw]


def preds_path(run: str, split: str) -> Path:
    return PREDS / run / f"{split}.jsonl"


def macro_f1(gold: list[str], pred: list[str], classes: list[str]) -> float:
    f1s = []
    for c in classes:
        tp = sum(g == c and p == c for g, p in zip(gold, pred))
        fp = sum(g != c and p == c for g, p in zip(gold, pred))
        fn = sum(g == c and p != c for g, p in zip(gold, pred))
        f1s.append(2 * tp / (2 * tp + fp + fn) if tp else 0.0)
    return sum(f1s) / len(f1s)


def agreement(ref: dict[str, dict], out: dict[str, dict], ids: list[str]) -> dict:
    """Label and main kappa of `out` against `ref` on `ids`, with 95% bootstrap CIs."""
    def k_label(s): return cohen_kappa([ref[i]["label"] for i in s], [out[i]["label"] for i in s])

    def k_main(s):
        m = [i for i in s if ref[i]["main"] in MAIN]
        return cohen_kappa([ref[i]["main"] for i in m], [out[i]["main"] for i in m])

    gold, pred = [ref[i]["label"] for i in ids], [out[i]["label"] for i in ids]
    return {"n": len(ids), "label_acc": sum(g == p for g, p in zip(gold, pred)) / len(ids),
            "label_kappa": k_label(ids), "label_kappa_ci": bootstrap_ci(ids, k_label),
            "label_macro_f1": macro_f1(gold, pred, SCORED),
            "main_kappa": k_main(ids), "main_kappa_ci": bootstrap_ci(ids, k_main)}


def score(run: str, split: str) -> None:
    """Student and Gemini against the Claude reference, on the items both of them labelled."""
    ref = {r["id"]: r for r in read_jsonl(REFERENCE) if r["split"] == split}
    student = latest(read_jsonl(preds_path(run, split)))
    teacher = latest(read_jsonl(TEACHER_GOLD))
    if not student:
        raise SystemExit(f"no predictions at {preds_path(run, split)}; run `dodge.student predict` first")
    ids = sorted(i for i in ref if i in student and i in teacher and ref[i]["label"] in SCORED
                 and teacher[i]["label"] in SCORED)
    print(f"{split}: {len(ids)} items scored by the reference, Gemini and the student ({run})\n")
    rows = [("Gemini v3 (teacher)", agreement(ref, teacher, ids)), (f"student {run}", agreement(ref, student, ids))]
    print(f"{'':<34}{'label acc':>10}{'label κ':>9}{'95% CI':>15}{'macro F1':>10}{'main κ':>9}{'95% CI':>15}")
    for name, a in rows:
        ci_l, ci_m = ("[{:.2f}, {:.2f}]".format(*a[k]) for k in ("label_kappa_ci", "main_kappa_ci"))
        print(f"{name:<34}{a['label_acc']:>10.1%}{a['label_kappa']:>9.3f}{ci_l:>15}"
              f"{a['label_macro_f1']:>10.3f}{a['main_kappa']:>9.3f}{ci_m:>15}")
    gold, pred = [ref[i]["label"] for i in ids], [student[i]["label"] for i in ids]
    print("\nstudent confusion (rows = reference, cols = student)")
    print(" " * 12 + "".join(f"{c:>9}" for c in SCORED))
    for r in SCORED:
        print(f"{r:>12}" + "".join(f"{sum(g == r and p == c for g, p in zip(gold, pred)):>9}" for c in SCORED))


def stats() -> None:
    texts = load_texts()
    for split in ("train", "val", "dev", "test"):
        ex = examples(split, texts)
        print(f"{split:>5}: {len(ex):>5}  " + "  ".join(f"{c} {n}" for c, n in Counter(e["label"] for e in ex).most_common())
              + f"  | main no {sum(e['main'] == 'no' for e in ex)}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["export", "stats", "score"])
    ap.add_argument("--run", help="score: the run name used in dodge.student train")
    ap.add_argument("--split", default="dev", choices=["dev", "test"])
    ap.add_argument("--final", action="store_true", help="required to score the held-out test split")
    args = ap.parse_args()
    if args.cmd == "export":
        export()
    elif args.cmd == "stats":
        stats()
    else:
        if not args.run:
            raise SystemExit("--run is required")
        if args.split == "test" and not args.final:
            raise SystemExit("test split is held out; pass --final once the student is frozen on dev")
        score(args.run, args.split)


if __name__ == "__main__":
    main()
