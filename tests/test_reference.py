import pytest

from dodge.reference import fleiss_kappa


def test_fleiss_perfect():
    r = [["a", "a", "a"], ["b", "b", "b"], ["a", "a", "a"]]
    assert fleiss_kappa(r, ["a", "b"]) == pytest.approx(1.0)


def test_fleiss_wikipedia_example():
    # Fleiss (1971) / Wikipedia worked example: 10 items, 14 raters, 5 categories -> 0.210
    table = [
        [0, 0, 0, 0, 14], [0, 2, 6, 4, 2], [0, 0, 3, 5, 6], [0, 3, 9, 2, 0], [2, 2, 8, 1, 1],
        [7, 7, 0, 0, 0], [3, 2, 6, 3, 0], [2, 5, 3, 2, 2], [6, 5, 2, 1, 0], [0, 2, 2, 3, 7],
    ]
    cats = list("12345")
    ratings = [[c for c, k in zip(cats, row) for _ in range(k)] for row in table]
    assert fleiss_kappa(ratings, cats) == pytest.approx(0.210, abs=0.001)


def test_fleiss_rejects_uneven():
    with pytest.raises(ValueError):
        fleiss_kappa([["a", "b"], ["a"]], ["a", "b"])


def test_parse_parts():
    from dodge.reference import parse_parts
    assert parse_parts("a:Y b:N c:D") == ["Y", "N", "D"]
    assert parse_parts("a : Y  bc:N") == ["Y", "N"]
    assert parse_parts("") == []
