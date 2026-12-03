import pytest

from dodge import distill
from dodge.agreement import SCORED
from dodge.distill import class_weights, examples, format_pair, is_val, macro_f1


def test_is_val_is_stable_and_about_ten_percent():
    ids = [f"LS17-S{s}-UNSTARRED-{n}" for s in range(1, 9) for n in range(500)]
    assert [is_val(i) for i in ids] == [is_val(i) for i in ids]
    assert 0.08 < sum(map(is_val, ids)) / len(ids) < 0.12


def test_class_weights_favour_rare_classes_and_average_one():
    w = class_weights(["full"] * 90 + ["dodge"] * 10, ["full", "dodge"])
    assert w[1] == pytest.approx(3 * w[0])
    assert sum(w) / len(w) == pytest.approx(1.0)


def test_class_weights_handle_a_missing_class():
    w = class_weights(["full", "full"], ["full", "dodge"])
    assert all(x > 0 for x in w)


def test_format_pair_puts_question_first_and_answer_second():
    head, tail = format_pair({"ministry": "RAILWAYS", "subject": "Trains", "type": "STARRED",
                              "question_text": "Will the Minister state...", "answer_text": "(a) Yes."})
    assert head.startswith("Ministry: RAILWAYS") and "Question: Will the Minister" in head
    assert tail == "Answer: (a) Yes."


def test_macro_f1():
    assert macro_f1(["a", "b"], ["a", "b"], ["a", "b"]) == 1.0
    assert macro_f1(["a", "a"], ["a", "b"], ["a", "b"]) == pytest.approx((2 / 3 + 0) / 2)


def test_examples_split_teacher_labels_by_hash(tmp_path, monkeypatch):
    rows = [{"id": f"X-{n}", "label": SCORED[n % 4], "main": "yes" if n % 3 else "no"} for n in range(200)]
    rows.append({"id": "X-bad", "label": "unreadable", "main": "no"})
    teacher = tmp_path / "teacher.jsonl"
    teacher.write_text("".join(__import__("json").dumps(r) + "\n" for r in rows))
    monkeypatch.setattr(distill, "TEACHER", teacher)
    texts = {r["id"]: {"id": r["id"], "question_text": "q", "answer_text": "a"} for r in rows}
    train, val = examples("train", texts), examples("val", texts)
    assert {r["id"] for r in train} | {r["id"] for r in val} == {f"X-{n}" for n in range(200)}
    assert not {r["id"] for r in train} & {r["id"] for r in val}
    assert all(is_val(r["id"]) for r in val)


def test_shard_of_is_stable_and_splits_evenly():
    from dodge.distill import shard_of
    ids = [f"LS18-S{s}-STARRED-{n}" for s in range(1, 6) for n in range(1000)]
    shards = [shard_of(i, 2) for i in ids]
    assert shards == [shard_of(i, 2) for i in ids]
    assert set(shards) == {0, 1} and 0.45 < sum(shards) / len(ids) < 0.55
