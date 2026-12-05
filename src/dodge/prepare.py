"""Build the slim working dataset from the raw OpenSansad shards.

Drops `full_text` (it repeats question + answer), cleans a few fields, adds `ministry_std` (the
ministry's current name across renames and mergers, see dodge.ministries), and writes
data/processed/qa.parquet.

    python -m dodge.prepare
"""

from pathlib import Path

import polars as pl

from dodge.ministries import standard

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data" / "raw"
OUT = ROOT / "data" / "processed" / "qa.parquet"

KEEP = [
    "id", "lok_no", "session_no", "ques_no", "type", "date", "subject",
    "ministry", "members", "question_text", "answer_text",
    "question_word_count", "answer_word_count", "pdf_url",
]


def build() -> pl.DataFrame:
    shards = sorted(RAW.glob("train-*.parquet"))
    if not shards:
        raise SystemExit(f"No shards in {RAW}. Download them first (see README).")

    df = (
        pl.scan_parquet(shards)
        .select(KEEP)
        .with_columns(
            pl.col("date").str.to_date("%Y-%m-%d", strict=False),
            pl.col("ministry").str.strip_chars().str.to_uppercase(),
            pl.col("type").str.to_uppercase(),
            pl.col("answer_word_count").cast(pl.Int32, strict=False),
            pl.col("question_word_count").cast(pl.Int32, strict=False),
        )
        .with_columns(
            pl.col("ministry").map_elements(standard, return_dtype=pl.String).alias("ministry_std"),
            pl.col("date").dt.year().alias("year"),
            (pl.col("answer_text").is_not_null() & (pl.col("answer_text").str.len_chars() > 0))
            .alias("has_answer"),
        )
        .unique(subset="id", keep="first")
        .sort(["lok_no", "session_no", "date", "ques_no"])
        .collect()
    )
    return df


def main() -> None:
    df = build()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    df.write_parquet(OUT, compression="zstd")
    print(f"{df.height:,} rows -> {OUT.relative_to(ROOT)} ({OUT.stat().st_size / 1e6:.0f} MB)")
    print(f"with answer text: {df['has_answer'].sum():,}")


if __name__ == "__main__":
    main()
