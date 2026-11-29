import pytest

from dodge.agreement import cohen_kappa


def test_perfect_agreement():
    assert cohen_kappa(["full", "dodge", "full"], ["full", "dodge", "full"]) == 1.0


def test_textbook_value():
    # 2x2 example: po = 0.7, pe = 0.5 -> kappa = 0.4
    a = ["y"] * 5 + ["n"] * 5
    b = ["y"] * 4 + ["n"] + ["y"] * 2 + ["n"] * 3
    assert cohen_kappa(a, b) == pytest.approx(0.4)


def test_chance_level_is_zero():
    assert cohen_kappa(["y", "y", "n", "n"], ["y", "n", "y", "n"]) == pytest.approx(0.0)


def test_rejects_mismatched():
    with pytest.raises(ValueError):
        cohen_kappa(["y"], [])
