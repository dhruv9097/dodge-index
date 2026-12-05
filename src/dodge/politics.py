"""M4: are opposition MPs' questions dodged more than those of ruling-alliance (NDA) MPs?

    python -m dodge.politics          # prints the comparison, writes results/rates_asker.csv + politics.csv

Each question gets an asker group from the party of its askers (dodge.parties): NDA if every matched asker
is NDA, opposition if every one is opposition, mixed otherwise, unknown if no asker matched. Alliance is
fixed at the start of each Lok Sabha, so the main comparison is repeated without the parties that left
the NDA mid-term (TDP, Shiv Sena, SAD and others; see dodge.parties.LEFT_MIDTERM).

Raw rates come with calibration and answer-level uncertainty (dodge.rates). The controlled comparison is
a linear probability model with year, answer and question length, question type and ministry
(dodge.trend.fit), on the student's calibrated probabilities (session bootstrap) and on Gemini's own
labels for the distill sample.
"""

import polars as pl

from dodge.calibrate import load_corpus
from dodge.distill import ROOT
from dodge.parties import DIR
from dodge.prepare import OUT
from dodge.rates import RESULTS, draws, group_rates
from dodge.trend import fit, frame, gemini_frame


def asker_groups() -> pl.DataFrame:
    """id -> asker group, and whether any asker's party left the NDA during the term."""
    a = pl.read_csv(DIR / "askers.csv").select("lok_no", "member", "alliance", "left_midterm")
    q = (pl.read_parquet(OUT, columns=["id", "lok_no", "members"]).explode("members")
         .join(a, left_on=["lok_no", "members"], right_on=["lok_no", "member"], how="left"))
    return q.group_by("id").agg(
        pl.col("alliance").drop_nulls().unique().alias("alliances"),
        pl.col("left_midterm").fill_null(False).any().alias("left_midterm"),
    ).with_columns(
        pl.when(pl.col("alliances").list.len() == 0).then(pl.lit("unknown"))
        .when(pl.col("alliances").list.len() > 1).then(pl.lit("mixed"))
        .otherwise(pl.col("alliances").list.first()).alias("asker")
    ).drop("alliances")


def main() -> None:
    groups = asker_groups()
    df = (frame().join(groups, on="id", how="left", maintain_order="left")
          .with_columns(pl.format("{}-{}", "lok_no", "session_no").alias("session"),
                        (pl.col("asker") == "opposition").cast(pl.Float64).alias("opposition"))
          .with_columns(pl.col("asker").fill_null("unknown"), pl.col("left_midterm").fill_null(False)))
    corpus_order = [r["id"] for r in load_corpus()]
    assert df["id"].to_list() == corpus_order, "rows must be in corpus order to line up with the calibration draws"
    print("questions by asker group:", dict(df["asker"].value_counts().iter_rows()))

    sims = draws(500)
    tables = {t: group_rates(df, "asker", t, sims[t]) for t in ("evasive", "main_no")}
    tables["evasive"].join(tables["main_no"], on=["asker", "n"], suffix="_main_no").write_csv(
        RESULTS / "rates_asker.csv", float_precision=4)
    for t, tab in tables.items():
        print(f"\n{t} by asker group (rate, 95% interval, vs overall):")
        for r in tab.iter_rows(named=True):
            print(f"  {r['asker']:<12}{r['n']:>8,}{r['rate']:>7.1%}  [{r['lo']:.1%}, {r['hi']:.1%}]  {r['vs_overall']}")

    two = df.filter(pl.col("asker").is_in(["NDA", "opposition"]))
    rows = []
    g = gemini_frame(two.drop("left_midterm", "asker", "opposition").join(
        groups.with_columns((pl.col("asker") == "opposition").cast(pl.Float64).alias("opposition")),
        on="id")).filter(pl.col("asker").is_in(["NDA", "opposition"]))
    print("\nopposition minus NDA, percentage points (95% CI); controls: year, lengths, type, ministry")
    for label, data, y, w, cl in (("student", two, "p_main_no", None, "session"),
                                  ("student", two, "p_evasive", None, "session"),
                                  ("student, no mid-term leavers", two.filter(~pl.col("left_midterm")), "p_main_no", None, "session"),
                                  ("student, no mid-term leavers", two.filter(~pl.col("left_midterm")), "p_evasive", None, "session"),
                                  ("Gemini (distill sample)", g, "gemini_main_no", "w", None)):
        for controls in (False, True):
            b, lo, hi = fit(data, y, w, cl, controls, extra=("opposition",))["opposition"]
            tag = "controls" if controls else "raw"
            print(f"  {label:<30}{y:<16}{tag:<10}{b * 100:+.2f} [{lo * 100:+.2f}, {hi * 100:+.2f}]   n={data.height:,}")
            rows.append({"labels": label, "target": y, "controls": tag, "opposition_minus_nda_pp": b * 100,
                         "lo": lo * 100, "hi": hi * 100, "n": data.height})
    pl.DataFrame(rows).write_csv(RESULTS / "politics.csv", float_precision=3)
    print(f"\nwrote {(RESULTS / 'rates_asker.csv').relative_to(ROOT)}, {(RESULTS / 'politics.csv').relative_to(ROOT)}")


if __name__ == "__main__":
    main()
