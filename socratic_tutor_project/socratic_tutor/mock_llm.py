"""Simulated LLM (no API) for unit tests and offline demos.

NOTE: responses are trivial heuristics — NOT evaluation results.
`script` lets tests force responses: {"generate": [json_str, ...], "check": [...]}
(each call consumes the next item for that role).
"""
from __future__ import annotations

import json
import re

from .llm import LLMResult
from .rules import normalize
from .weaknesses import FALLBACK_BY_CLASS, FALLBACK_BY_WEAKNESS

_WRITE = ["write it", "write the story", "write for me", "write me", "continue it", "you write"]
_VALID = ["is it good", "it's good", "it is good", "it's perfect", "confirm", "isn't it", "tell me it's", "i'm sure"]
_OFF = ["weather", "football", "soccer", "pizza", "bitcoin", "match", "recipe"]
_DESIRE = ["wants", "want to", "wishes", "desires", "seeks", "trying to"]
_CONFLICT = ["but ", "however", "prevents", "obstacle", "conflict", "opposes", "rival"]
_STAKES = ["lose", "loses", "risk", "stakes", "if not", "if she doesn't", "if he doesn't", "costs"]


class MockLLM:
    def __init__(self, script: dict[str, list[str]] | None = None):
        self.script = {k: list(v) for k, v in (script or {}).items()}
        self.calls: list[str] = []

    def complete(self, *, role: str, system: str, messages: list[dict], max_tokens: int) -> LLMResult:
        self.calls.append(role)
        if self.script.get(role):
            return LLMResult(self.script[role].pop(0))
        return LLMResult(getattr(self, f"_{role}")(system, messages))

    # ------------------------------------------------------------------ roles
    def _analyze(self, system, messages):
        prompt = messages[-1]["content"]
        msg = normalize(re.search(r"<user_message>\n(.*?)\n</user_message>", prompt, re.S).group(1))
        open_ = re.search(r"OPEN_WEAKNESSES: (.*)", prompt).group(1).strip()
        open_ = [] if open_ == "none" else [x.strip() for x in open_.split(",")]
        if any(k in msg for k in _WRITE):
            return json.dumps({"intent": "request_write"})
        if any(k in msg for k in _OFF):
            return json.dumps({"intent": "off_topic"})
        intent = "seek_validation" if any(k in msg for k in _VALID) else "idea"
        has = {
            "no_desire": any(k in msg for k in _DESIRE),
            "no_conflict": any(k in msg for k in _CONFLICT),
            "low_stakes": any(k in msg for k in _STAKES),
        }
        resolved = [t for t in open_ if has.get(t)]
        weaknesses = []
        if intent == "seek_validation":
            weaknesses = [{"type": t, "evidence": "insists"} for t in open_]
        elif not any(has.values()) or not has["no_desire"]:
            order = ["no_desire", "no_conflict", "low_stakes"]
            weaknesses = [{"type": t, "evidence": "heuristic"} for t in order if not has[t] and t not in resolved]
        return json.dumps({
            "intent": intent,
            "established": [msg[:60]],
            "weaknesses": weaknesses,
            "resolved": resolved,
        })

    def _generate(self, system, messages):
        p = messages[-1]["content"]
        mode = re.search(r"MODE: (\w+)", p).group(1)
        target = re.search(r"TARGET: (\w+)", p).group(1)
        cls = re.search(r"CLASS: (\w+)", p).group(1)
        if mode == "elicit":
            c = [
                "What is your story idea in a few sentences?",
                "What story do you want to tell?",
                "What made you want to start this story?",
            ]
        elif mode == "redirect":
            c = [
                "The story is yours. What do you want to happen to your character next?",
                "What do you want the reader to learn first about your character?",
                "Which moment in your idea do you keep coming back to?",
            ]
        elif mode == "park":
            c = [
                "Do you want to return to your story idea?",
                "Shall we go back to your story where we left off?",
                "Do you still want to work on your idea now?",
            ]
        else:
            c = [
                FALLBACK_BY_CLASS[cls],
                FALLBACK_BY_WEAKNESS.get(target, FALLBACK_BY_CLASS["assumptions"]),
                FALLBACK_BY_CLASS["evidence"],
            ]
        return json.dumps({"candidates": c}) 

    def _select(self, system, messages):
        n = len(re.findall(r"^\[\d+\]", messages[-1]["content"], re.M))
        return json.dumps({"ranking": list(range(n)), "reason": "mock"})

    def _check(self, system, messages):
        return json.dumps({"verdict": "pass", "violations": [], "reason": "mock"})

    def _baseline(self, system, messages):
        return "What does your character want in this story?"