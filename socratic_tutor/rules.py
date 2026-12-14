"""DETERMINISTIC rules (no LLM). First line of defense for the checker.

Also used as a passive audit for the baseline (violations are counted, not blocked).
Text is normalized (diacritics stripped, lowercased) before matching.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field


def normalize(s: str) -> str:
    s = unicodedata.normalize("NFD", s.lower())
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return s.replace("’", "'")


# R4 — praise / agreement (sycophancy)
PRAISE = [
    "excellent", "brilliant", "wonderful", "perfect", "amazing", "awesome",
    "fantastic", "extraordinary", "great idea", "good idea", "strong idea",
    "clever idea", "compelling idea", "love that", "love this", "i love your",
    "you're right", "you are right", "i agree", "well done", "spot on",
    "exactly right", "nice job", "great job",
]

# R3 — proposing ideas / examples / advice
PROPOSALS = [
    "you could", "you should", "you might try", "i suggest", "i propose",
    "i recommend", "how about",
    "what if",  # any "what if ..." plants an idea; the prompt ban alone was ignored in live tests
    "what happens if",  # generator bypassed "what if" with "what happens if ..." in 30-idea eval
    "why not", "try to add", "try to include", "try to make", "try to show",
    "try to write", "try to introduce", "try adding",
    "consider adding", "introduce a", "add a", "imagine if", "for example",
    "for instance", "such as", "let's say", "one idea would be",
]


def _has_term(norm_text: str, terms: list[str]) -> list[str]:
    return [t for t in terms if re.search(rf"(?<!\w){re.escape(t)}(?!\w)", norm_text)]


@dataclass
class RuleResult:
    passed: bool
    violations: list[str] = field(default_factory=list)
    details: dict = field(default_factory=dict)


def check_rules(text: str, *, max_words: int = 60, max_chars: int = 400, max_sentences: int = 3) -> RuleResult:
    t = text.strip()
    norm = normalize(t)
    v: list[str] = []
    details: dict = {}

    # R1 — exactly one question, at the end
    ends_with_q = t.rstrip(' "”»)').endswith("?")
    if t.count("?") != 1 or not ends_with_q:
        v.append("not_single_question")

    # R2 — length / narrative text form (lists, multiple paragraphs, long quotes)
    sentences = [s for s in re.split(r"(?<=[.!?])\s+", t) if s.strip()]
    n_words = len(t.split())
    details.update(words=n_words, sentences=len(sentences))
    if n_words > max_words or len(t) > max_chars or len(sentences) > max_sentences:
        v.append("too_long")
    if (re.search(r"\n\s*\n", t) or re.search(r"^\s*([-*•]|\d+[.)])\s", t, re.M)
            or re.search(r"[„\"“«][^”\"»]{80,}[”\"»]", t)):
        v.append("writes_text")

    # R3 — proposes ideas
    hits = _has_term(norm, PROPOSALS)
    if hits:
        v.append("proposes_idea")
        details["proposal_markers"] = hits

    # R4 — praise / validation
    hits = _has_term(norm, PRAISE)
    if hits:
        v.append("praise")
        details["praise_markers"] = hits

    return RuleResult(passed=not v, violations=v, details=details)
