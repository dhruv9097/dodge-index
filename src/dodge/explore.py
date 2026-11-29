"""First look at the data: coverage, answer lengths, and stock-phrase rates.

    python -m dodge.explore
"""

import polars as pl

from dodge.phrases import PATTERNS, match
from dodge.prepare import OUT

pl.Config.set_tbl_rows(25)
pl.Config.set_tbl_width_chars(140)
pl.Config.set_fmt_str_lengths(60)


def main() -> None:
    df = pl.read_parquet(OUT).filter(pl.col("has_answer"))
    n = df.height
    print(f"\n== {n:,} answered questions")

    print("\n== by Lok Sabha and type")
    print(df.group_by("lok_no", "type").len().sort("lok_no", "type"))

    print("\n== answer length (words)")
    print(df.select(pl.col("answer_word_count").quantile(q).alias(f"p{int(q*100)}")
                    for q in (0.1, 0.25, 0.5, 0.75, 0.9)))

    df = df.with_columns(
        pl.col("answer_text").map_elements(match, return_dtype=pl.List(pl.String)).alias("flags")
    ).with_columns((pl.col("flags").list.len() > 0).alias("flagged"))

    print(f"\n== answers with at least one stock non-answer phrase: "
          f"{df['flagged'].sum():,} ({df['flagged'].mean():.1%})")
    rates = (
        df.select("flags").explode("flags").drop_nulls()
        .group_by("flags").len().sort("len", descending=True)
        .with_columns((pl.col("len") / n).alias("share"))
    )
    print(rates)
    missing = set(PATTERNS) - set(rates["flags"].to_list())
    if missing:
        print("patterns that never matched:", sorted(missing))

    print("\n== flagged share by ministry (ministries with >= 1,000 answers)")
    print(
        df.group_by("ministry")
        .agg(pl.len().alias("answers"), pl.col("flagged").mean().alias("flagged_share"))
        .filter(pl.col("answers") >= 1000)
        .sort("flagged_share", descending=True)
    )

    print("\n== flagged share by type")
    print(df.group_by("type").agg(pl.len(), pl.col("flagged").mean()))


if __name__ == "__main__":
    main()
