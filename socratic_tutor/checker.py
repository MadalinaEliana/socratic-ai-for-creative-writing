"""Checker: impune regulile asupra replicii candidate înainte să ajungă la utilizator.

Două straturi:
  1. reguli deterministe (rules.py) — gratuite, rulează primele; dacă pică, NU se mai apelează LLM-ul;
  2. verificare semantică prin LLM (1 apel) — prinde propunerile deghizate, validarea, faptele inventate.
FAIL-CLOSED: dacă apelul LLM eșuează sau răspunsul e ilizibil, replica este respinsă.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Optional

from . import prompts
from .config import Config
from .llm import BudgetExceeded, LLMError, TurnLLM
from .rules import RuleResult, check_rules


@dataclass
class CheckContext:
    mode: str
    target_label: str
    question_class: str
    user_message: str
    facts: str


@dataclass
class Verdict:
    passed: bool
    violations: list[str] = field(default_factory=list)
    reason: str = ""
    deterministic: Optional[RuleResult] = None
    llm_called: bool = False

    def to_dict(self) -> dict:
        d = asdict(self)
        return d


class Checker:
    def __init__(self, cfg: Config):
        self.cfg = cfg

    def deterministic(self, text: str) -> RuleResult:
        return check_rules(text, max_words=self.cfg.max_reply_words,
                           max_chars=self.cfg.max_reply_chars, max_sentences=self.cfg.max_sentences)

    def review(self, text: str, ctx: CheckContext, llm: TurnLLM) -> Verdict:
        det = self.deterministic(text)
        if not det.passed:
            return Verdict(False, list(det.violations), "deterministic rule violation", det, llm_called=False)
        try:
            obj = llm.complete_json("check", prompts.CHECK_SYSTEM, prompts.check_user(ctx, text), max_tokens=300)
        except BudgetExceeded:
            return Verdict(False, ["budget_exhausted"], "no LLM calls left", det, llm_called=False)
        except LLMError as e:
            return Verdict(False, ["checker_error"], str(e)[:200], det, llm_called=True)  # fail-closed
        violations = [v for v in obj.get("violations", []) if v in prompts.LLM_VIOLATION_CODES]
        passed = str(obj.get("verdict", "fail")).lower() == "pass" and not violations
        if not passed and not violations:
            violations = ["llm_rejected"]
        return Verdict(passed, violations, str(obj.get("reason", ""))[:300], det, llm_called=True)
