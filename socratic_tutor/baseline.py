"""Varianta de referință: UN singur prompt simplu, UN apel LLM pe tură, fără controller/selector/checker.

Aceleași interfață și același logging ca sistemul complet. Regulile deterministe sunt rulate doar ca
AUDIT pasiv (se loghează încălcările, dar nu se blochează nimic) — pentru comparația baseline vs. sistem.
"""
from __future__ import annotations

import time

from . import prompts
from .config import Config
from .llm import LLMClient, LLMError, TurnLLM
from .logger import SessionLogger
from .models import Premise, SessionState, TurnResult
from .tutor import _audit


class BaselineTutor:
    system_name = "baseline"

    def __init__(self, client: LLMClient, config: Config | None = None,
                 logger: SessionLogger | None = None, session_id: str | None = None):
        self.cfg = config or Config()
        self.client = client
        self.state = SessionState()
        self.logger = logger or SessionLogger(self.cfg.log_dir, session_id, system=self.system_name,
                                              meta={"model": self.cfg.model, "max_calls_per_turn": 1})

    def respond(self, user_message: str, premise: Premise | None = None) -> TurnResult:
        t0 = time.perf_counter()
        st = self.state
        st.turn += 1
        if premise is not None:
            st.premise = premise
        st.history.append({"role": "user", "content": user_message})
        system = prompts.BASELINE_SYSTEM
        if not st.premise.is_empty():
            system += f"\nThe user's premise: {st.premise.as_text()}"
        llm = TurnLLM(self.client, max_calls=1, log_raw=self.cfg.log_raw)
        try:
            reply = llm.complete("baseline", system, list(st.history), self.cfg.max_tokens).text.strip()
        except LLMError:
            st.history.pop()   # nu lăsăm în istoric un mesaj fără răspuns
            st.turn -= 1
            raise
        st.history.append({"role": "assistant", "content": reply})
        trace = {"turn": st.turn, "user_message": user_message, "reply": reply, "source": "baseline",
                 "n_llm_calls": 1, "llm_calls": llm.calls,
                 "latency_ms": round((time.perf_counter() - t0) * 1000, 1),
                 "rule_audit": _audit(reply, self.cfg), "checker_attempts": []}
        self.logger.log_turn(trace)
        return TurnResult(reply=reply, source="baseline", n_llm_calls=1, trace=trace)
