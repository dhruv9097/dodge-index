"""M5: write the data files the website reads (web/public/data/).

    python -m dodge.export        # needs scores.parquet, qa.parquet, results/*.csv, data/parties/askers.csv

- summary.json: overall rates, and the year / Lok Sabha / type / asker tables from results/*.csv
- ministries.json: one entry per ministry with its rates, ranks, a rate per year, its share of stock
  phrases (the M0 baseline) and its highest-scoring answers
- mps.json: how often each MP's questions went unanswered (MPs with MIN_MP questions or more)
- answers.parquet: every scored answer with its probabilities and PDF link, queried in the browser
  with DuckDB-WASM. No question or answer text (that would be ~116 MB); the PDF link has the full text.

Intervals for ministry-years and MPs come from the same calibration draws as dodge.rates (plus
answer-level noise), so they cover the uncertainty of the bias correction, not just sampling.
"""

import json
import re
from datetime import date

import numpy as np
import polars as pl

from dodge.calibrate import load_corpus
from dodge.distill import ROOT
from dodge.parties import DIR
from dodge.phrases import match
from dodge.politics import asker_groups
from dodge.prepare import OUT
from dodge.rates import RESULTS, answers, draws, group_rates

WEB = ROOT / "web" / "public" / "data"
MIN_MP = 30  # questions; fewer and an MP's rate is mostly noise
TOP = 10  # highest-scoring answers listed per ministry
SMALL = {"and", "of", "for", "the", "in", "on"}
UPPER = {"AYUSH", "MSME"}
HONORIFIC = re.compile(r"^((SHRI|SHRIMATI|SMT|KUMARI|SUSHRI|DR|ADV|ADVOCATE|PROF|MR|MRS|MS)\.?\s+)+", re.IGNORECASE)


def title(name: str) -> str:
    """LAW AND JUSTICE -> Law and Justice."""
    words = re.split(r"(\s+|-)", name.strip())
    out = []
    for i, w in enumerate(words):
        if w.upper() in UPPER or not w.strip() or w == "-":
            out.append(w)
        elif i > 0 and w.lower() in SMALL:
            out.append(w.lower())
        else:
            out.append(".".join(x[:1].upper() + x[1:].lower() for x in w.split(".")))  # J.C. -> J.C.
    return "".join(out)


def person(raw: str) -> str:
    """Display form of a raw asker name with no Wikipedia match: SHRI RAJA RAM SINGH -> Raja Ram Singh."""
    return title(HONORIFIC.sub("", raw.strip()))


def slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def rows(path, rename: dict | None = None) -> list[dict]:
    df = pl.read_csv(path)
    return df.rename(rename or {}).fill_nan(None).to_dicts()


def interval(t: pl.DataFrame, key: str) -> dict:
    return {r[key]: {"rate": round(r["rate"], 4), "lo": round(r["lo"], 4), "hi": round(r["hi"], 4)}
            for r in t.iter_rows(named=True)}


def members_table() -> pl.DataFrame:
    """(lok_no, raw name) -> display name, party, alliance."""
    a = pl.read_csv(DIR / "askers.csv").select("lok_no", "member", "wiki_name", "party", "alliance")
    return a.with_columns(pl.coalesce("wiki_name", pl.col("member").map_elements(person, return_dtype=pl.String))
                          .alias("display"))


def main() -> None:
    WEB.mkdir(parents=True, exist_ok=True)
    df = answers()
    assert df["id"].to_list() == [r["id"] for r in load_corpus()], "answers() must be in corpus order"
    qa = pl.read_parquet(OUT, columns=["id", "subject", "members", "pdf_url", "answer_text", "answer_word_count"])
    df = df.join(qa, on="id", how="left", maintain_order="left").join(
        asker_groups().select("id", "asker"), on="id", how="left", maintain_order="left").with_columns(
        pl.col("asker").fill_null("unknown"),
        pl.col("ministry_std").map_elements(title, return_dtype=pl.String).alias("ministry"),
        pl.col("answer_text").map_elements(lambda a: bool(match(a)), return_dtype=pl.Boolean).alias("phrase"))
    print(f"{df.height:,} answers; drawing calibration refits")
    sims = draws(300)
    p = {t: df[f"p_{t}"].to_numpy() for t in ("evasive", "main_no")}
    overall = {t: {"rate": round(float(p[t].mean()), 4),
                   **dict(zip(("lo", "hi"), np.round(np.percentile(sims[t].mean(axis=1), [2.5, 97.5]), 4).tolist()))}
               for t in sims}

    # ministries: rates and ranks from results/rates_ministry.csv, plus per-year rates on the same draws
    mins = pl.read_csv(RESULTS / "rates_ministry.csv").fill_nan(None)
    df = df.with_columns(pl.format("{}|{}", "ministry_std", "year").alias("ministry_year"))
    by_year = {t: group_rates(df, "ministry_year", t, sims[t]) for t in sims}
    phrase = df.group_by("ministry_std").agg(pl.col("phrase").mean())
    phrase = dict(phrase.iter_rows())
    words = dict(df.group_by("ministry_std").agg(pl.col("answer_word_count").median()).iter_rows())
    ministries = []
    for r in mins.iter_rows(named=True):
        name = r["ministry_std"]
        years = []
        for t in sims:
            for k, v in interval(by_year[t], "ministry_year").items():
                m, y = k.split("|")
                if m == name:
                    years.append({"year": int(y), "target": t, **v})
        series = {}
        for y in years:
            series.setdefault(y["year"], {"year": y["year"]})[y["target"]] = {k: y[k] for k in ("rate", "lo", "hi")}
        counts = dict(df.filter(pl.col("ministry_std") == name).group_by("year").len().iter_rows())
        top = (df.filter(pl.col("ministry_std") == name).sort("p_evasive", descending=True).head(TOP)
               .select("id", pl.col("date").cast(pl.String), "subject", "p_evasive", "p_main_no", "pdf_url"))
        ministries.append({
            "name": title(name), "slug": slug(name), "n": r["n"],
            "evasive": {k: r[k] for k in ("rate", "lo", "hi", "vs_overall", "rank", "rank_lo", "rank_hi")},
            "main_no": {k: r[f"{k}_main_no"] for k in ("rate", "lo", "hi", "vs_overall", "rank", "rank_lo", "rank_hi")},
            "phrase_share": round(phrase[name], 4), "median_words": words[name],
            "years": [{**series[y], "n": counts[y]} for y in sorted(series)],
            "top": [{**a, "p_evasive": round(a["p_evasive"], 3), "p_main_no": round(a["p_main_no"], 3)}
                    for a in top.to_dicts()],
        })
    ranked = [m for m in ministries if m["evasive"]["rank"] is not None]
    for key in ("evasive", "main_no"):
        assert sorted(m[key]["rank"] for m in ranked) == list(range(1, len(ranked) + 1)), key

    # MPs: one row per asker per question; the same calibration draws, indexed by answer
    mt = members_table()
    # expected rate of each answer: the mean for its ministry and year, so an MP's rate can be read
    # against the ministries and years they asked about (rates rose over time and differ by ministry)
    df = df.with_columns(pl.col("p_main_no").mean().over("ministry_year").alias("expected"))
    ex = (df.select("id", "lok_no", "members", "p_evasive", "p_main_no", "expected").with_row_index("i")
          .explode("members")
          .join(mt, left_on=["lok_no", "members"], right_on=["lok_no", "member"], how="left", maintain_order="left")
          .with_columns(pl.coalesce("display", pl.col("members").map_elements(person, return_dtype=pl.String))
                        .alias("display")))
    idx = ex["i"].to_numpy()
    mp_rates = {t: group_rates(ex, "display", t, sims[t][:, idx]) for t in sims}
    info = (ex.sort("lok_no").group_by("display").agg(
        pl.col("lok_no").unique().sort().alias("loks"), pl.col("party").drop_nulls().last(),
        pl.col("alliance").drop_nulls().last(), pl.col("expected").mean()))
    mp = (mp_rates["main_no"].select("display", "n", "rate", "lo", "hi", "vs_overall")
          .join(mp_rates["evasive"].select("display", pl.col("rate").alias("evasive")), on="display")
          .join(info, on="display").filter(pl.col("n") >= MIN_MP).sort("rate", descending=True))
    mps = [{"name": r["display"], "n": r["n"], "loks": r["loks"], "party": r["party"], "alliance": r["alliance"],
            "main_no": round(r["rate"], 4), "lo": round(r["lo"], 4), "hi": round(r["hi"], 4),
            "vs_overall": r["vs_overall"], "evasive": round(r["evasive"], 4), "expected": round(r["expected"], 4)}
           for r in mp.iter_rows(named=True)]

    # answers: display names for the askers, no text
    names = dict(zip(zip(mt["lok_no"], mt["member"]), mt["display"]))
    askers = [" ; ".join(names.get((lok, m), person(m)) for m in ms) for lok, ms in zip(df["lok_no"], df["members"])]
    out = df.select(
        "id", "date", "year", "lok_no", "ministry", pl.col("ministry_std").map_elements(slug, return_dtype=pl.String)
        .alias("slug"), "type", "subject", pl.Series("askers", askers).str.replace_all(" ; ", "; "), "asker",
        pl.col("p_evasive").round(3).cast(pl.Float32), pl.col("p_main_no").round(3).cast(pl.Float32),
        "label", "answer_word_count", "pdf_url")
    out.write_parquet(WEB / "answers.parquet", compression="zstd", compression_level=19, row_group_size=50_000)

    summary = {
        "generated": date.today().isoformat(), "model": "mbert-large-v2", "n_answers": df.height,
        "n_ministries": len(ministries), "date_min": str(df["date"].min()), "date_max": str(df["date"].max()),
        "overall": overall,
        "years": rows(RESULTS / "rates_year.csv"),
        "median_words": [{"year": y, "words": w} for y, w in
                         df.group_by("year").agg(pl.col("answer_word_count").median()).sort("year").iter_rows()],
        "lok_sabha": rows(RESULTS / "rates_lok_sabha.csv"),
        "type": rows(RESULTS / "rates_type.csv"),
        "asker": rows(RESULTS / "rates_asker.csv"),
        "politics": rows(RESULTS / "politics.csv"),
        "trend": rows(RESULTS / "trend_main_no.csv"),
        "n_mps": len(mps), "min_mp": MIN_MP,
    }
    for name, obj in (("summary", summary), ("ministries", ministries), ("mps", mps)):
        (WEB / f"{name}.json").write_text(json.dumps(obj, separators=(",", ":")))
    for f in sorted(WEB.iterdir()):
        print(f"wrote {f.relative_to(ROOT)} ({f.stat().st_size / 1e6:.2f} MB)")


if __name__ == "__main__":
    main()
