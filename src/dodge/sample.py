"""Draw the stratified gold sample for hand labelling.

Stratified on the regex flag so that rare non-answers show up often enough to learn from:
half the sample has a stock phrase (vs ~14% of the population). Each row carries a weight
(population share / sample share of its stratum) so later estimates can be re-weighted.

Split: 150 `dev` items (for prompt iteration) and 350 `test` items (held out, scored once).

    python -m dodge.sample            -> labels/gold_sample.jsonl
    python -m dodge.sample distill    -> labels/distill_ids.jsonl (training set for the small model)
"""

import json
import sys

import polars as pl

from dodge.phrases import match
from dodge.prepare import OUT, ROOT

SAMPLE = ROOT / "labels" / "gold_sample.jsonl"
N_TOTAL, N_DEV = 500, 150
MAX_WORDS = 2000  # longer answers are mostly statistical annexures; too slow to label by hand
SEED = 20261129
DISTILL = ROOT / "labels" / "distill_ids.jsonl"
N_DISTILL, DISTILL_FLAGGED = 6000, 1 / 3  # milder oversampling than gold: closer to the real mix


def population() -> pl.DataFrame:
    return (
        pl.read_parquet(OUT)
        .filter(pl.col("has_answer") & pl.col("answer_word_count").is_between(10, MAX_WORDS))
        .with_columns(
            (pl.col("answer_text").map_elements(match, return_dtype=pl.List(pl.String))
             .list.len() > 0).alias("flagged")
        )
    )


def draw() -> pl.DataFrame:
    df = population()
    pop = df.height
    parts = []
    for flagged in (True, False):
        stratum = df.filter(pl.col("flagged") == flagged)
        n = N_TOTAL // 2
        weight = (stratum.height / pop) / (n / N_TOTAL)
        parts.append(
            stratum.sample(n, seed=SEED).with_columns(
                pl.lit("flagged" if flagged else "unflagged").alias("stratum"),
                pl.lit(weight).alias("weight"),
            )
        )
    out = pl.concat(parts).sample(fraction=1.0, shuffle=True, seed=SEED)
    split = ["dev"] * N_DEV + ["test"] * (N_TOTAL - N_DEV)
    out = out.with_columns(pl.Series("split", split))
    print(f"population (10-{MAX_WORDS} words): {pop:,}; excluded longer/shorter answers")
    return out


def main() -> None:
    out = draw()
    cols = ["id", "split", "stratum", "weight", "ministry", "type", "date", "subject",
            "members", "question_text", "answer_text", "answer_word_count", "pdf_url"]
    SAMPLE.parent.mkdir(exist_ok=True)
    with SAMPLE.open("w") as f:
        for row in out.select(cols).iter_rows(named=True):
            row["date"] = str(row["date"])
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    print(f"wrote {out.height} items -> {SAMPLE.relative_to(ROOT)}")
    print(out.group_by("split", "stratum").len().sort("split", "stratum"))


def draw_distill(n: int = N_DISTILL) -> pl.DataFrame:
    """Items for the LLM to label as training data for the small model, excluding the gold sample.

    Stored in a shuffled order so any prefix is itself a stratified sample: the free API quota
    (~500 requests/day) means the set is labelled a few hundred items at a time.
    """
    gold = {json.loads(line)["id"] for line in SAMPLE.read_text().splitlines()}
    df = population().filter(~pl.col("id").is_in(list(gold)))
    pop, parts = df.height, []
    for flagged, share in ((True, DISTILL_FLAGGED), (False, 1 - DISTILL_FLAGGED)):
        stratum = df.filter(pl.col("flagged") == flagged)
        k = round(n * share)
        parts.append(stratum.sample(k, seed=SEED + 1).with_columns(
            pl.lit("flagged" if flagged else "unflagged").alias("stratum"),
            pl.lit((stratum.height / pop) / (k / n)).alias("weight")))
    return pl.concat(parts).sample(fraction=1.0, shuffle=True, seed=SEED + 1)


def main_distill() -> None:
    out = draw_distill()
    with DISTILL.open("w") as f:
        for row in out.select("id", "stratum", "weight").iter_rows(named=True):
            f.write(json.dumps(row) + "\n")
    print(f"wrote {out.height} ids -> {DISTILL.relative_to(ROOT)}")
    print(out.group_by("stratum").agg(pl.len(), pl.col("weight").first()))


if __name__ == "__main__":
    main_distill() if sys.argv[1:2] == ["distill"] else main()
