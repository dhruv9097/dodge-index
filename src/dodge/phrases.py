"""Stock phrases that often signal a non-answer in Lok Sabha replies.

This is the rule-based baseline. It is deliberately simple: the LLM and the
distilled model have to beat it on the hand-labelled gold set to earn their place.
"""

import re

# name -> pattern. Matched case-insensitively against answer_text.
PATTERNS: dict[str, str] = {
    "being_collected": r"information is being collected and will be laid on the table",
    "state_subject": r"\b(is|being|are)\s+(a\s+)?state\s+subjects?\b",
    "not_maintained_centrally": r"(not|no such data is)\s+(being\s+)?maintained\s+centrally"
    r"|data\s+(is|are)\s+not\s+(centrally\s+)?maintained",
    "does_not_arise": r"(question|does)\s+not\s+arise",
    "no_proposal": r"no\s+(such\s+)?proposals?\s+(is|are)\s+(under\s+consideration|pending)",
    "under_consideration": r"\bunder\s+(active\s+)?(consideration|examination)\b",
}

_COMPILED = {k: re.compile(v, re.IGNORECASE) for k, v in PATTERNS.items()}


def match(answer: str | None) -> list[str]:
    """Return the names of every stock phrase found in an answer."""
    if not answer:
        return []
    text = " ".join(answer.split())  # collapse PDF line breaks
    return [name for name, rx in _COMPILED.items() if rx.search(text)]
