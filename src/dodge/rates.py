"""M4: evasion rates by group (ministry, year, Lok Sabha, question type) with honest uncertainty.

    python -m dodge.rates            # prints the tables, writes results/rates_<group>.csv

A group's rate is the mean calibrated probability of its answers (dodge.calibrate). Two kinds of error:

1. Calibration: the Platt fit rests on 593 val items. Each bootstrap draw refits it on resampled val items
   and recomputes every group. This error is shared: it moves all groups up or down together.
2. Answer-level noise: a probability of 0.3 is not a 30% dodge. Treating each answer as a coin flip with
   its calibrated probability gives a normal term with variance sum p(1 - p) / n^2 per group.

The 95% interval for a rate combines both. Comparisons between groups use the difference from the overall
rate within each draw, where the shared calibration error largely cancels, so `vs_overall` says
"higher" or "lower" only when that difference's 95% interval excludes zero. Ranks get the same treatment.

Not covered: errors the model makes more in some ministries than others. `check` compares the ministry
rates with Gemini's own rates on the distill sample (independent labels, ~100 per ministry) as a test.
"""

import argparse
import json

import numpy as np
import polars as pl

from dodge.calibrate import (
    CALIBRATION,
    SCORES,
    TARGETS,
    calibrated,
    load_corpus,
    logit,
    platt,
    raw_probs,
    val_data,
)
from dodge.distill import ROOT, TEACHER
from dodge.label import latest, read_jsonl
from dodge.prepare import OUT
from dodge.sample import DISTILL

RESULTS = ROOT / "results"
GROUPS = {"ministry": "ministry_std", "year": "year", "lok_sabha": "lok_no", "type": "type"}
MIN_N = 300  # smaller groups are reported, but not ranked or compared


def answers() -> pl.DataFrame:
    """Calibrated scores joined to the answer metadata, in the order of the corpus file."""
    meta = pl.read_parquet(OUT, columns=["id", "ministry_std", "year", "lok_no", "session_no", "type", "date"])
    return pl.read_parquet(SCORES).join(meta, on="id", how="left", maintain_order="left")


def draws(reps: int, seed: int = 0) -> dict[str, np.ndarray]:
    """Calibrated probabilities of every answer under `reps` bootstrap refits: target -> (reps, n_answers)."""
    corpus = load_corpus()
    v, rng = val_data(), np.random.default_rng(seed)
    out = {}
    for t in TARGETS:
        raw = np.array([raw_probs(r)[t] for r in corpus])
        rows = []
        for _ in range(reps):
            i = rng.integers(0, len(v["w"]), len(v["w"]))
            rows.append(calibrated(platt(logit(v["p"][t][i]), v["y"][t][i], v["w"][i]), raw).astype(np.float32))
        out[t] = np.stack(rows)
    return out


def group_rates(df: pl.DataFrame, col: str, target: str, sims: np.ndarray, seed: int = 1) -> pl.DataFrame:
    """Rate, 95% interval, difference from overall and rank interval for each value of `col`.
    `df` rows must be in the same order as the columns of `sims` (the corpus order, see answers())."""
    rng = np.random.default_rng(seed)
    keys, idx = np.unique(df[col].cast(pl.String).fill_null("?").to_numpy(), return_inverse=True)
    n = np.bincount(idx, minlength=len(keys))
    p = df[f"p_{target}"].to_numpy()
    point = np.bincount(idx, weights=p, minlength=len(keys)) / n
    noise_sd = np.sqrt(np.bincount(idx, weights=p * (1 - p), minlength=len(keys))) / n
    reps = sims.shape[0]
    g = np.stack([np.bincount(idx, weights=sims[b], minlength=len(keys)) / n for b in range(reps)])
    g = g + rng.normal(0, 1, g.shape) * noise_sd  # answer-level noise on top of each calibration draw
    overall = sims.mean(axis=1, keepdims=True)
    diff = g - overall
    rankable = n >= MIN_N
    ranks = np.full(g.shape, np.nan)
    order = (-g[:, rankable]).argsort(axis=1).argsort(axis=1) + 1
    ranks[:, rankable] = order
    lo, hi = np.clip(np.percentile(g, [2.5, 97.5], axis=0), 0, 1)
    dlo, dhi = np.percentile(diff, [2.5, 97.5], axis=0)
    point_rank = np.full(len(keys), np.nan)
    point_rank[rankable] = (-point[rankable]).argsort().argsort() + 1
    rlo, rhi = np.full(len(keys), np.nan), np.full(len(keys), np.nan)
    rlo[rankable], rhi[rankable] = np.percentile(ranks[:, rankable], [2.5, 97.5], axis=0)
    return pl.DataFrame({
        col: keys, "n": n, "rate": point, "lo": lo, "hi": hi,
        "vs_overall": np.where(~rankable, "", np.where(dlo > 0, "higher", np.where(dhi < 0, "lower", ""))),
        "rank": point_rank, "rank_lo": np.round(rlo), "rank_hi": np.round(rhi),
    }).sort("rate", descending=True)


def show(t: pl.DataFrame, col: str, target: str, sort_key: str | None = None) -> None:
    t = t.sort(sort_key) if sort_key else t
    print(f"\n{target} by {col}  (rate %, 95% interval, vs overall, rank with 95% interval)")
    for r in t.iter_rows(named=True):
        rank = f"{r['rank']:.0f} [{r['rank_lo']:.0f}-{r['rank_hi']:.0f}]" if r["rank"] == r["rank"] else ""
        print(f"  {str(r[col])[:44]:<44}{r['n']:>7}{r['rate']:>7.1%}  [{r['lo']:.1%}, {r['hi']:.1%}]"
              f"  {r['vs_overall']:<7}{rank}")


def check(df: pl.DataFrame) -> None:
    """Do the student's ministry rates agree with Gemini's own labels on the distill sample?"""
    weights = {r["id"]: r.get("weight", 1.0) for r in read_jsonl(DISTILL)}
    teacher = latest(read_jsonl(TEACHER))
    g = pl.DataFrame([{"id": i, "w": w, "evasive": float(teacher[i]["label"] in ("deflect", "dodge")),
                       "main_no": float(teacher[i]["main"] == "no")}
                      for i, w in weights.items() if i in teacher and teacher[i]["label"] != "unreadable"])
    g = g.join(df.select("id", "ministry_std"), on="id")
    gem = g.group_by("ministry_std").agg(
        n_gemini=pl.len(), **{f"gemini_{t}": (pl.col(t) * pl.col("w")).sum() / pl.col("w").sum() for t in TARGETS})
    stu = df.group_by("ministry_std").agg(n=pl.len(), **{f"student_{t}": pl.col(f"p_{t}").mean() for t in TARGETS})
    m = stu.join(gem, on="ministry_std").filter(pl.col("n") >= 1000)
    print(f"\ncheck: student (all answers) vs Gemini (distill sample, weighted), {m.height} ministries with 1,000+ answers")
    for t in TARGETS:
        a, b = m[f"student_{t}"].to_numpy(), m[f"gemini_{t}"].to_numpy()
        rank = lambda x: x.argsort().argsort()
        print(f"  {t:<8} Pearson r {np.corrcoef(a, b)[0, 1]:.2f}   Spearman {np.corrcoef(rank(a), rank(b))[0, 1]:.2f}"
              f"   (median {m['n_gemini'].median():.0f} Gemini labels per ministry, so their rates are noisy too)")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--reps", type=int, default=500)
    args = ap.parse_args()
    df = answers()
    assert df["ministry_std"].null_count() == 0, "rebuild qa.parquet: python -m dodge.prepare"
    print(f"{df.height:,} answers, {args.reps} calibration draws; calibration fitted on "
          f"{json.loads(CALIBRATION.read_text())['n_val']} val items")
    sims = draws(args.reps)
    RESULTS.mkdir(exist_ok=True)
    for name, col in GROUPS.items():
        tables = {t: group_rates(df, col, t, sims[t]) for t in TARGETS}
        both = tables["evasive"].join(tables["main_no"], on=[col, "n"], suffix="_main_no")
        both.write_csv(RESULTS / f"rates_{name}.csv", float_precision=4)
        for t in TARGETS:
            show(tables[t], col, t, sort_key=None if name == "ministry" else col)
    check(df)
    print(f"\nwrote {', '.join(f'results/rates_{n}.csv' for n in GROUPS)}")


if __name__ == "__main__":
    main()
