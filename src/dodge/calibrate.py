"""M4 step 1: correct the student's under-counting of evasion before any rates are reported.

    python -m dodge.calibrate fit      # fit on the held-out val items -> calibration.json, with diagnostics
    python -m dodge.calibrate apply    # calibrated scores for all answers -> scores.parquet, overall rates

The student is precise but misses most evasive answers: on the 593 val items (never trained on) it calls
1.9% evasive where Gemini says 5.6%. Two binary targets are recalibrated against Gemini on val, with the
population weights of the distill sample:

- evasive = deflect or dodge, from the student's P(deflect) + P(dodge)
- main_no = the core question was not answered, from 1 - P(main yes)

Platt scaling (a logistic regression on the logit of the student's probability) gives a calibrated
probability per answer. Averaging those probabilities gives unbiased rates for any group, assuming the
calibration holds across groups. Per-answer flags use the threshold at which the flagged share of the
corpus equals the calibrated rate, so counts on the site agree with the reported rates. (On val, the
same rule flags about half of Gemini's evasive answers at about 50% precision: individual flags are
rough, rates are what the model is good for.) Uncertainty: bootstrap over val items,
refitting the calibration each time.

Gemini is the target because it is what the student learned from. On the gold sample (weighted), Gemini
calls 5.3% evasive and the Claude reference 4.3%, so these rates lean slightly high, not low.
"""

import argparse
import gzip
import json

import numpy as np

from dodge.agreement import SCORED
from dodge.distill import PREDS, REFERENCE, TEACHER, preds_path
from dodge.label import latest, read_jsonl
from dodge.sample import DISTILL, SAMPLE

RUN = "mbert-large-v2"
EVASIVE = ("deflect", "dodge")
TARGETS = ("evasive", "main_no")
CALIBRATION = PREDS / RUN / "calibration.json"
SCORES = PREDS / RUN / "scores.parquet"


def logit(p) -> np.ndarray:
    p = np.clip(np.asarray(p, float), 1e-6, 1 - 1e-6)
    return np.log(p / (1 - p))


def platt(x: np.ndarray, y: np.ndarray, w: np.ndarray, iters: int = 100) -> tuple[float, float]:
    """Weighted logistic regression y ~ sigmoid(a + b * x) by Newton's method."""
    X, beta = np.c_[np.ones_like(x), x], np.zeros(2)
    for _ in range(iters):
        p = 1 / (1 + np.exp(-X @ beta))
        hess = (X * (w * p * (1 - p))[:, None]).T @ X + 1e-9 * np.eye(2)
        step = np.linalg.solve(hess, X.T @ (w * (y - p)))
        beta += step
        if np.abs(step).max() < 1e-10:
            break
    return float(beta[0]), float(beta[1])


def calibrated(params: tuple[float, float], p) -> np.ndarray:
    a, b = params
    return 1 / (1 + np.exp(-(a + b * logit(p))))


def matching_threshold(p: np.ndarray, y: np.ndarray, w: np.ndarray) -> float:
    """Threshold t such that the weighted share with p >= t is as close as possible to the weighted rate of y."""
    target = (w * y).sum() / w.sum()
    order = np.argsort(-p)
    share = np.cumsum(w[order]) / w.sum()
    k = int(np.argmin(np.abs(share - target)))
    return float(p[order][k])


def raw_probs(row: dict) -> dict[str, float]:
    lp = row["label_probs"]
    return {"evasive": lp[SCORED.index("deflect")] + lp[SCORED.index("dodge")], "main_no": 1 - row["main_yes"]}


def adjusted_label(row: dict, evasive: bool) -> str:
    """The 4-class label after the evasive decision: the likelier of deflect/dodge, or of full/partial."""
    lp = dict(zip(SCORED, row["label_probs"]))
    pair = EVASIVE if evasive else ("full", "partial")
    return max(pair, key=lp.__getitem__)


def val_data() -> dict:
    """Student probabilities, Gemini targets and population weights on the held-out val items."""
    weights = {r["id"]: r.get("weight", 1.0) for r in read_jsonl(DISTILL)}
    teacher = latest(read_jsonl(TEACHER))
    rows = list(read_jsonl(preds_path(RUN, "val")))
    probs = [raw_probs(r) for r in rows]
    return {
        "w": np.array([weights[r["id"]] for r in rows]),
        "p": {t: np.array([p[t] for p in probs]) for t in TARGETS},
        "y": {"evasive": np.array([teacher[r["id"]]["label"] in EVASIVE for r in rows], float),
              "main_no": np.array([teacher[r["id"]]["main"] == "no" for r in rows], float)},
    }


def wrate(v, w) -> float:
    return float((w * v).sum() / w.sum())


def flag_stats(flag: np.ndarray, y: np.ndarray, w: np.ndarray) -> dict:
    tp = (w * flag * y).sum()
    prec, rec = tp / max((w * flag).sum(), 1e-12), tp / max((w * y).sum(), 1e-12)
    return {"flagged": wrate(flag, w), "precision": prec, "recall": rec,
            "f1": 2 * prec * rec / max(prec + rec, 1e-12)}


def cross_fitted(x: np.ndarray, y: np.ndarray, w: np.ndarray, folds: int = 5) -> np.ndarray:
    """Out-of-fold calibrated probabilities, for honest diagnostics on the same val items."""
    fold, out = np.arange(len(x)) % folds, np.zeros(len(x))
    for k in range(folds):
        tr = fold != k
        out[~tr] = calibrated(platt(x[tr], y[tr], w[tr]), 1 / (1 + np.exp(-x[~tr])))
    return out


def fit() -> dict:
    v, out = val_data(), {"run": RUN, "n_val": None, "targets": {}}
    w = v["w"]
    out["n_val"] = len(w)
    print(f"val: {len(w)} items held out from training, weighted to the population\n")
    print(f"{'':<9}{'Gemini':>8}{'raw':>8}{'calib.':>8}{'thresh.':>9}{'flagged':>9}{'prec.':>7}{'recall':>8}{'F1':>6}"
          f"   (raw flags: prec. / recall)")
    for t in TARGETS:
        p, y = v["p"][t], v["y"][t]
        params = platt(logit(p), y, w)
        cv = cross_fitted(logit(p), y, w)
        thr = matching_threshold(calibrated(params, p), y, w)
        s, raw = flag_stats(cv >= thr, y, w), flag_stats(p >= 0.5, y, w)
        out["targets"][t] = {"a": params[0], "b": params[1], "threshold": thr, "gemini_rate": wrate(y, w),
                             "raw_rate": wrate(p, w), "calibrated_rate_cv": wrate(cv, w),
                             "flags_cv": s, "raw_flags": raw}
        print(f"{t:<9}{wrate(y, w):>8.1%}{wrate(p, w):>8.1%}{wrate(cv, w):>8.1%}{thr:>9.3f}{s['flagged']:>9.1%}"
              f"{s['precision']:>7.2f}{s['recall']:>8.2f}{s['f1']:>6.2f}   ({raw['precision']:.2f} / {raw['recall']:.2f})")
    print("\ncalib. and the flag columns are out-of-fold (5-fold), so they are not fitted on the items they score.")
    dev_check(out)
    CALIBRATION.write_text(json.dumps(out, indent=2))
    print(f"\nwrote {CALIBRATION.relative_to(PREDS.parent.parent)}")
    return out


def dev_check(cal: dict) -> None:
    """Calibrated rates on the 150 gold dev items against the Claude reference (weighted)."""
    weights = {r["id"]: r.get("weight", 1.0) for r in read_jsonl(SAMPLE)}
    ref = {r["id"]: r for r in read_jsonl(REFERENCE) if r["split"] == "dev" and r["label"] in SCORED}
    rows = [r for r in read_jsonl(preds_path(RUN, "dev")) if r["id"] in ref]
    w = np.array([weights[r["id"]] for r in rows])
    y = {"evasive": np.array([ref[r["id"]]["label"] in EVASIVE for r in rows], float),
         "main_no": np.array([ref[r["id"]].get("main") == "no" for r in rows], float)}
    print(f"\ngold dev check ({len(rows)} items, Claude reference, weighted; only ~6 evasive items, so rough):")
    for t in TARGETS:
        c = cal["targets"][t]
        p = calibrated((c["a"], c["b"]), np.array([raw_probs(r)[t] for r in rows]))
        s = flag_stats(p >= c["threshold"], y[t], w)
        print(f"  {t:<8} reference {wrate(y[t], w):5.1%}   calibrated {wrate(p, w):5.1%}   "
              f"flags: precision {s['precision']:.2f}, recall {s['recall']:.2f}")


def load_corpus() -> list[dict]:
    with gzip.open(PREDS / RUN / "corpus.jsonl.gz", "rt", encoding="utf-8") as f:
        return [json.loads(line) for line in f]


def apply(reps: int = 1000) -> None:
    import polars as pl

    cal = json.loads(CALIBRATION.read_text())["targets"]
    rows = load_corpus()
    raw = {t: np.array([raw_probs(r)[t] for r in rows]) for t in TARGETS}
    p = {t: calibrated((cal[t]["a"], cal[t]["b"]), raw[t]) for t in TARGETS}
    thr = {t: float(np.quantile(p[t], 1 - p[t].mean())) for t in TARGETS}  # flagged share = calibrated rate
    flag = {t: p[t] >= thr[t] for t in TARGETS}
    pl.DataFrame({
        "id": [r["id"] for r in rows],
        "p_evasive": p["evasive"].round(4), "p_main_no": p["main_no"].round(4),
        "evasive": flag["evasive"], "main_no": flag["main_no"],
        "label": [adjusted_label(r, bool(e)) for r, e in zip(rows, flag["evasive"])],
        "raw_label": [r["label"] for r in rows],
    }).write_parquet(SCORES, compression="zstd")
    print("flag thresholds on calibrated probability: " + ", ".join(f"{t} {thr[t]:.3f}" for t in TARGETS))
    print(f"wrote {len(rows)} calibrated scores to {SCORES.relative_to(PREDS.parent.parent)} "
          f"({SCORES.stat().st_size / 1e6:.1f} MB)\n")

    v, rng = val_data(), np.random.default_rng(0)
    print(f"all {len(rows):,} answers{'':<8}{'raw':>8}{'calibrated':>12}{'95% CI':>18}{'flagged':>9}")
    for t in TARGETS:
        boots = []
        for _ in range(reps):  # refit on resampled val items: the calibration is the main source of error
            i = rng.integers(0, len(v["w"]), len(v["w"]))
            boots.append(calibrated(platt(logit(v["p"][t][i]), v["y"][t][i], v["w"][i]), raw[t]).mean())
        lo, hi = np.percentile(boots, [2.5, 97.5])
        print(f"  {t:<25}{raw[t].mean():>8.1%}{p[t].mean():>12.1%}{f'[{lo:.1%}, {hi:.1%}]':>18}{flag[t].mean():>9.1%}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["fit", "apply"])
    args = ap.parse_args()
    fit() if args.cmd == "fit" else apply()


if __name__ == "__main__":
    main()
