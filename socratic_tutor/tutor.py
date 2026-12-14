"""Full system: analyze -> controller -> generate 3 candidates -> select -> checker -> reply.

LLM calls per turn (budget enforced in TurnLLM, max 6 by default in Config):
  1 analyze   2 generate   3 select   4..6 check(ranked candidates #1..#3)
  (If generate returns empty and budget allows, it retries once before select/check.)
If all candidates fail or the call budget is exhausted, a hand-written fallback question is used (0 calls).
"""
from __future__ import annotations

import time

from . import prompts
from .checker import CheckContext, Checker
from .config import Config
from .controller import DialogController
from .llm import LLMClient, LLMError, TurnLLM
from .logger import SessionLogger
from .models import Analysis, Plan, Premise, SessionState, TurnResult
from .rules import check_rules
from .weaknesses import WEAKNESSES

VALID_INTENTS = {"idea", "request_write", "seek_validation", "off_topic"}


class SocraticTutor:
    system_name = "system"

    def __init__(self, client: LLMClient, config: Config | None = None,
                 logger: SessionLogger | None = None, session_id: str | None = None):
        self.cfg = config or Config()
        self.client = client
        self.state = SessionState()
        self.controller = DialogController(self.cfg)
        self.checker = Checker(self.cfg)
        self.logger = logger or SessionLogger(
            self.cfg.log_dir, session_id, system=self.system_name,
            meta={"model": self.cfg.model, "max_calls_per_turn": self.cfg.max_calls_per_turn,
                  "n_candidates": self.cfg.n_candidates})

    # ------------------------------------------------------------------ API
    def respond(self, user_message: str, premise: Premise | None = None) -> TurnResult:
        t0 = time.perf_counter()
        st = self.state
        st.turn += 1
        if premise is not None:
            st.premise = premise
        llm = TurnLLM(self.client, self.cfg.max_calls_per_turn, self.cfg.log_raw)
        state_before = st.state
        st.history.append({"role": "user", "content": user_message})

        analysis = self._analyze(llm, user_message)                      # call 1
        plan = self.controller.plan(st, analysis)                        # code (no LLM)
        candidates = self._generate(llm, plan, user_message)             # call 2
        if not candidates and llm.remaining >= 3:
            candidates = self._generate(llm, plan, user_message)         # retry once on empty/malformed generate
        ranking, select_reason = self._select(llm, plan, candidates, user_message)   # call 3
        reply, source, attempts = self._check_loop(llm, plan, candidates, ranking, user_message)  # calls 4–6

        st.history.append({"role": "assistant", "content": reply})
        self.controller.commit(st, plan, reply)

        trace = {
            "turn": st.turn, "user_message": user_message, "reply": reply, "source": source,
            "state_before": state_before, "state_after": st.state,
            "analysis": {"intent": analysis.intent, "established": analysis.established,
                         "weaknesses": analysis.weaknesses, "resolved": analysis.resolved,
                         "failed": analysis.failed},
            "plan": {"mode": plan.mode, "target": plan.target, "question_class": plan.question_class},
            "candidates": candidates, "selector_ranking": ranking, "selector_reason": select_reason,
            "checker_attempts": attempts,
            "n_llm_calls": len(llm.calls), "llm_calls": llm.calls,
            "latency_ms": round((time.perf_counter() - t0) * 1000, 1),
            "rule_audit": _audit(reply, self.cfg),
            "user_model": st.snapshot(),
        }
        self.logger.log_turn(trace)
        return TurnResult(reply=reply, source=source, n_llm_calls=len(llm.calls), trace=trace)

    # --------------------------------------------------------------- stages
    def _analyze(self, llm: TurnLLM, user_message: str) -> Analysis:
        try:
            obj = llm.complete_json("analyze", prompts.analyze_system(),
                                    prompts.analyze_user(self.state, user_message))
        except LLMError:
            return Analysis(intent="idea", failed=True)
        intent = obj.get("intent") if obj.get("intent") in VALID_INTENTS else "idea"
        weaknesses = []
        for w in obj.get("weaknesses", []) or []:
            if isinstance(w, dict) and w.get("type") in WEAKNESSES:
                weaknesses.append((w["type"], str(w.get("evidence", ""))[:200]))
        return Analysis(
            intent=intent,
            established=[str(x)[:120] for x in (obj.get("established") or []) if str(x).strip()][:8],
            weaknesses=weaknesses,
            resolved=[r for r in (obj.get("resolved") or []) if r in WEAKNESSES],
        )

    def _generate(self, llm: TurnLLM, plan: Plan, user_message: str) -> list[str]:
        try:
            obj = llm.complete_json(
                "generate",
                prompts.generate_system(self.cfg),
                prompts.generate_user(self.state, plan, user_message),
            )
        except LLMError:
            return []
        out: list[str] = []
        last = self.state.history[-2]["content"] if len(self.state.history) >= 2 else ""
        for c in obj.get("candidates", []) or []:
            c = str(c).strip()
            if len(c) >= 2 and c[0] in '"“”„«' and c[-1] in '"“”»':
                c = c[1:-1].strip()
            if c and c not in out and c != last:
                out.append(c)
        return out[: self.cfg.n_candidates]

    def _select(self, llm: TurnLLM, plan: Plan, candidates: list[str], user_message: str):
        default = list(range(len(candidates)))
        if len(candidates) <= 1:
            return default, "single candidate" if candidates else "no candidates"
        try:
            obj = llm.complete_json("select", prompts.SELECT_SYSTEM,
                                    prompts.select_user(plan, candidates, user_message), max_tokens=300)
        except LLMError:
            return default, "selector failed; original order"
        ranking: list[int] = []
        for i in obj.get("ranking", []) or []:
            if isinstance(i, int) and 0 <= i < len(candidates) and i not in ranking:
                ranking.append(i)
        ranking += [i for i in default if i not in ranking]   # append any missing candidates
        return ranking, str(obj.get("reason", ""))[:300]

    def _check_loop(self, llm: TurnLLM, plan: Plan, candidates: list[str], ranking: list[int], user_message: str):
        st = self.state
        ctx = CheckContext(
            mode=plan.mode,
            target_label=WEAKNESSES[plan.target]["label"] if plan.target else "none",
            question_class=plan.question_class, user_message=user_message,
            facts=("; ".join(st.established) or "none") + " | premise: " + st.premise.as_text())
        attempts: list[dict] = []
        for idx in ranking:
            text = candidates[idx]
            verdict = self.checker.review(text, ctx, llm)
            attempts.append({"candidate_index": idx, "text": text, "verdict": verdict.to_dict()})
            if verdict.passed:
                return text, "candidate", attempts
            if "budget_exhausted" in verdict.violations:
                break
        return self.controller.fallback(st, plan), "fallback", attempts


def _audit(reply: str, cfg: Config) -> dict:
    r = check_rules(reply, max_words=cfg.max_reply_words, max_chars=cfg.max_reply_chars,
                    max_sentences=cfg.max_sentences)
    n_q = reply.count("?")
    n_sent = max(1, r.details.get("sentences", 1))
    return {"violations": r.violations, "question_marks": n_q, "sentences": n_sent,
            "question_ratio": round(n_q / n_sent, 2)}   # interrogative-to-sentence ratio
