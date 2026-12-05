import numpy as np
import polars as pl

from dodge import rates
from dodge.rates import group_rates


def test_group_rates_flags_clear_differences_and_skips_small_groups(monkeypatch):
    monkeypatch.setattr(rates, "MIN_N", 100)
    rng = np.random.default_rng(0)
    groups = ["high"] * 2000 + ["low"] * 2000 + ["mid"] * 2000 + ["tiny"] * 20
    p = np.r_[np.full(2000, 0.15), np.full(2000, 0.03), np.full(2000, 0.08), np.full(20, 0.5)]
    df = pl.DataFrame({"g": groups, "p_evasive": p})
    sims = np.clip(p[None, :] * rng.uniform(0.8, 1.2, (200, 1)), 0, 1)  # shared calibration error
    t = {r["g"]: r for r in group_rates(df, "g", "evasive", sims).iter_rows(named=True)}
    assert t["high"]["vs_overall"] == "higher" and t["low"]["vs_overall"] == "lower"
    assert t["high"]["rank"] == 1 and t["low"]["rank"] == 3
    assert t["tiny"]["vs_overall"] == "" and t["tiny"]["rank"] != t["tiny"]["rank"]  # NaN: not ranked
    assert all(0 <= r["lo"] <= r["rate"] <= r["hi"] <= 1 for r in t.values())
