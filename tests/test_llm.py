from dodge.llm import (
    align_parts,
    codebook_text,
    derive_label,
    parts_str,
    retry_delay,
    system_prompt,
)


def test_derive_label_follows_codebook_step2():
    assert derive_label(["Y", "Y"], False) == "full"
    assert derive_label(["Y", "N", "D"], False) == "partial"
    assert derive_label(["N", "D"], False) == "deflect"
    assert derive_label(["N", "N"], False) == "dodge"
    assert derive_label(["Y"], True) == "unreadable"
    assert derive_label([], False) == "unreadable"


def test_parts_str_normalises_letters():
    parts = [{"part": "(a)", "verdict": "Y"}, {"part": "B", "verdict": "N"}, {"part": "", "verdict": "D"}]
    assert parts_str(parts) == "a:Y b:N a:D"


def test_align_parts_by_letter():
    pairs, mismatched = align_parts("a:Y b:N c:D", "a:Y c:Y d:N")
    assert pairs == [("Y", "Y"), ("D", "Y")]
    assert mismatched == 2  # b only in reference, d only in LLM


def test_retry_delay_parsing():
    assert retry_delay("... 'retryDelay': '37s' ...", 20) == 38
    assert retry_delay("Please retry in 12.5s.", 20) == 13.5
    assert retry_delay("no hint here", 20) == 20


def test_prompt_contains_codebook_without_changelog():
    text = system_prompt("v1")
    assert "Step 1: verdict for every part" in text
    assert "{codebook}" not in text
    assert "## Changelog" not in codebook_text()


def test_bootstrap_ci_brackets_the_mean():
    from dodge.llm import bootstrap_ci
    xs = list(range(100))
    lo, hi = bootstrap_ci(xs, lambda s: sum(s) / len(s), reps=500)
    assert lo < 49.5 < hi
    assert hi - lo < 20
