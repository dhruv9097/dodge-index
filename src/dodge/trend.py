"""M4: is the rise in unanswered main questions real, or a side effect of something else that changed?

    python -m dodge.trend            # prints the checks, writes results/trend_main_no.csv

Over 2015-2026 the share of answers that leave the core question unanswered rises from ~14% to ~21%, while
answers double in length. The worry is that the model (or Gemini) judges long answers differently. Two checks:

1. Within answer-length fifths: does the rate still rise inside each band of similar-length answers?
2. A linear probability model: main_no ~ year + log answer words + log question words + question type +
   ministry, so the year slope is net of length, topic mix and type. Fitted on the student's calibrated
   probabilities (all answers; 95% CI by bootstrap over sessions, since answers in one session share a
   context) and on Gemini's own labels for the distill sample (independent of the student; bootstrap over
   items, population weights).
"""

import numpy as np
import polars as pl

from dodge.distill import ROOT, TEACHER
from dodge.label import latest, read_jsonl
from dodge.prepare import OUT
from dodge.rates import RESULTS, answers
from dodge.sample import DISTILL

YEAR0 = 2015


def frame() -> pl.DataFrame:
    meta = pl.read_parquet(OUT, columns=["id", "answer_word_count", "question_word_count"])
    return answers().join(meta, on="id", how="left", maintain_order="left").with_columns(  # keep corpus order
        pl.col("answer_word_count").log().alias("log_a"), pl.col("question_word_count").clip(1).log().alias("log_q"))


def design(df: pl.DataFrame, controls: bool, extra: tuple[str, ...] = ()) -> tuple[np.ndarray, list[str]]:
    cols, names = [np.ones(df.height), (df["year"] - YEAR0).to_numpy().astype(float)], ["const", "year"]
    for c in extra:  # 0/1 or numeric columns of interest, reported next to the year slope
        cols.append(df[c].to_numpy().astype(float))
        names.append(c)
    if controls:
        cols += [df["log_a"].to_numpy(), df["log_q"].to_numpy(), (df["type"] == "STARRED").to_numpy().astype(float)]
        names += ["log_answer_words", "log_question_words", "starred"]
        for m in sorted(df["ministry_std"].unique())[1:]:  # one ministry is the baseline
            cols.append((df["ministry_std"] == m).to_numpy().astype(float))
            names.append(f"ministry={m}")
    return np.column_stack(cols), names


def wls(X: np.ndarray, y: np.ndarray, w: np.ndarray) -> np.ndarray:
    Xw = X * w[:, None]
    return np.linalg.lstsq(Xw.T @ X, Xw.T @ y, rcond=None)[0]


def fit(df: pl.DataFrame, y: str, w: str | None, clusters: str | None, controls: bool,
        reps: int = 300, seed: int = 0, extra: tuple[str, ...] = ()) -> dict:
    X, names = design(df, controls, extra)
    yv = df[y].to_numpy().astype(float)
    wv = df[w].to_numpy().astype(float) if w else np.ones(df.height)
    beta = wls(X, yv, wv)
    rng = np.random.default_rng(seed)
    groups = df[clusters].to_numpy() if clusters else np.arange(df.height)
    uniq, inv = np.unique(groups, return_inverse=True)
    members = [np.flatnonzero(inv == k) for k in range(len(uniq))]
    boots = []
    for _ in range(reps):
        idx = np.concatenate([members[k] for k in rng.integers(0, len(uniq), len(uniq))])
        boots.append(wls(X[idx], yv[idx], wv[idx]))
    boots = np.array(boots)
    out = {}
    for k, n in enumerate(names):
        if n in ("year", "log_answer_words", "log_question_words", "starred", *extra):
            lo, hi = np.percentile(boots[:, k], [2.5, 97.5])
            out[n] = (beta[k], lo, hi)
    return out


def gemini_frame(df: pl.DataFrame) -> pl.DataFrame:
    weights = {r["id"]: r.get("weight", 1.0) for r in read_jsonl(DISTILL)}
    teacher = latest(read_jsonl(TEACHER))
    g = pl.DataFrame([{"id": i, "w": w, "gemini_main_no": float(teacher[i]["main"] == "no")}
                      for i, w in weights.items() if i in teacher and teacher[i]["main"] in ("yes", "no")])
    return g.join(df, on="id")


def main() -> None:
    df = frame().with_columns(pl.format("{}-{}", "lok_no", "session_no").alias("session"))
    df = df.with_columns(pl.col("answer_word_count").rank("ordinal").truediv(df.height).mul(5).ceil()
                         .clip(1, 5).cast(pl.Int8).alias("length_fifth"))
    years = [2015, 2017, 2019, 2021, 2023, 2025, 2026]
    print("1. student main_no (%) within answer-length fifths (shortest first):")
    print(f"   {'fifth':<20}" + "".join(f"{y:>7}" for y in years))
    for q in range(1, 6):
        d = df.filter(pl.col("length_fifth") == q)
        rates = {y: d.filter(pl.col("year") == y)["p_main_no"].mean() for y in years}
        span = f"{d['answer_word_count'].min()}-{d['answer_word_count'].max()} words"
        print(f"   {q} ({span})".ljust(23) + "".join(f"{rates[y] * 100:>7.1f}" for y in years))

    g = gemini_frame(df)
    rows = []
    print("\n2. year slope of main_no, percentage points per year (95% CI):")
    for label, data, y, w, cl in (("student, all answers", df, "p_main_no", None, "session"),
                                  ("Gemini, distill sample", g, "gemini_main_no", "w", None)):
        for controls in (False, True):
            r = fit(data, y, w, cl, controls)
            b, lo, hi = r["year"]
            tag = "with length, type, ministry" if controls else "no controls"
            print(f"   {label:<24}{tag:<30}{b * 100:+.2f} [{lo * 100:+.2f}, {hi * 100:+.2f}]   (n={data.height:,})")
            rows.append({"labels": label, "controls": tag, "slope_pp_per_year": b * 100,
                         "lo": lo * 100, "hi": hi * 100, "n": data.height})
            if controls:
                print("      " + "   ".join(f"{k} {v[0] * 100:+.1f} [{v[1] * 100:+.1f}, {v[2] * 100:+.1f}]"
                                            for k, v in r.items() if k != "year"))
    RESULTS.mkdir(exist_ok=True)
    pl.DataFrame(rows).write_csv(RESULTS / "trend_main_no.csv", float_precision=3)
    print(f"\nwrote {(RESULTS / 'trend_main_no.csv').relative_to(ROOT)}")


if __name__ == "__main__":
    main()
