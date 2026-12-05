import numpy as np
import pytest

from dodge.calibrate import adjusted_label, calibrated, logit, matching_threshold, platt


def test_platt_recovers_known_parameters():
    rng = np.random.default_rng(0)
    x = rng.normal(0, 2, 20_000)
    y = (rng.random(x.size) < 1 / (1 + np.exp(-(-1.0 + 0.5 * x)))).astype(float)
    a, b = platt(x, y, np.ones_like(x))
    assert a == pytest.approx(-1.0, abs=0.1) and b == pytest.approx(0.5, abs=0.05)


def test_calibration_is_monotonic_and_can_raise_rates():
    p = np.array([0.01, 0.05, 0.2, 0.6])
    c = calibrated((0.3, 0.3), p)  # a flat slope, like an overconfident student
    assert np.all(np.diff(c) > 0) and c.mean() > p.mean()
    assert logit(0.5) == pytest.approx(0.0)


def test_matching_threshold_flags_the_target_share():
    p = np.linspace(0, 1, 100)
    y = np.r_[np.zeros(90), np.ones(10)]
    t = matching_threshold(p, y, np.ones(100))
    assert (p >= t).mean() == pytest.approx(0.10, abs=0.011)


def test_adjusted_label_picks_within_the_decided_group():
    row = {"label_probs": [0.5, 0.2, 0.1, 0.2]}  # full, partial, deflect, dodge
    assert adjusted_label(row, evasive=False) == "full"
    assert adjusted_label(row, evasive=True) == "dodge"
