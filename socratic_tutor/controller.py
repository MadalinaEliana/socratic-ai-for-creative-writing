"""Dialogue controller: state machine + target weakness and question-class selection.

Persistent states:  ELICIT (waiting for idea) -> PROBE (open weaknesses exist) <-> DEEPEN (solid idea)
                    PARKED (user changed topic; return_state is preserved)
Per-turn modes:     elicit | probe | challenge | deepen | redirect | park

All decision logic lives in code (not in prompts): the LLM cannot independently decide to write text,
validate a weak idea, or abandon a weakness.
"""
from __future__ import annotations

from .config import Config
from .models import Analysis, Plan, SessionState, WeaknessRecord
from .weaknesses import (DEEPEN_CLASSES, FALLBACK_BY_CLASS, FALLBACK_BY_MODE,
                         FALLBACK_BY_WEAKNESS, WEAKNESSES)

MAX_ATTEMPTS_PER_WEAKNESS = 2   # after 2 questions without progress, move to another weakness


class DialogController:
    def __init__(self, cfg: Config):
        self.cfg = cfg

    # ---------------------------------------------------------------- planning
    def plan(self, st: SessionState, a: Analysis) -> Plan:
        # 1. Update the user model only when the message actually relates to the idea
        if a.intent in ("idea", "seek_validation"):
            self._merge(st, a)

        # 2. Topic changed: park the state without modifying it
        if a.intent == "off_topic":
            if st.state != "PARKED":
                st.return_state = st.state
                st.state = "PARKED"
            return Plan(mode="park", question_class="clarification", state_after=st.state)

        # 3. Return from PARKED
        if st.state == "PARKED":
            st.state = st.return_state or "ELICIT"
            st.return_state = None

        self._advance(st)

        # 4. User asks to write / invent: decline via a question that redirects back to their idea
        if a.intent == "request_write":
            tgt = st.weaknesses.get(st.current_target or "")
            return Plan(mode="redirect", target=tgt.type if tgt and tgt.status == "open" else None,
                        question_class="clarification", state_after=st.state)

        if st.state == "ELICIT":
            return Plan(mode="elicit", question_class="clarification", state_after=st.state)

        if st.state == "DEEPEN":
            used = st.deepen_used if len(st.deepen_used) < len(DEEPEN_CLASSES) else []
            cls = self._pick_class(DEEPEN_CLASSES, used, st.last_class)
            mode = "challenge" if a.intent == "seek_validation" else "deepen"
            return Plan(mode=mode, question_class=cls, state_after=st.state)

        # PROBE
        escalate = a.intent == "seek_validation"   # insists on weak idea -> different class, same weakness
        target = self._pick_target(st, escalate)
        cls = self._pick_class(WEAKNESSES[target.type]["classes"], target.classes_used, st.last_class)
        return Plan(mode="challenge" if escalate else "probe", target=target.type,
                    question_class=cls, state_after=st.state)

    def commit(self, st: SessionState, plan: Plan, reply: str) -> None:
        """Called after the final reply is chosen: updates turn counters."""
        if plan.mode in ("probe", "challenge") and plan.target:
            rec = st.weaknesses[plan.target]
            rec.attempts += 1
            rec.classes_used.append(plan.question_class)
            st.current_target = plan.target
        elif plan.mode == "deepen" or (plan.mode == "challenge" and not plan.target):
            if len(st.deepen_used) >= len(DEEPEN_CLASSES):
                st.deepen_used = []
            st.deepen_used.append(plan.question_class)
        if plan.mode != "park":
            st.last_class = plan.question_class

    # ---------------------------------------------------------------- fallback
    def fallback(self, st: SessionState, plan: Plan) -> str:
        """Safe, hand-written question used when no candidate passes the checker."""
        if plan.mode in FALLBACK_BY_MODE:
            return FALLBACK_BY_MODE[plan.mode]
        if plan.target and FALLBACK_BY_WEAKNESS.get(plan.target) != st.last_tutor_question():
            return FALLBACK_BY_WEAKNESS[plan.target]
        return FALLBACK_BY_CLASS[plan.question_class]

    # --------------------------------------------------------------- internals
    def _merge(self, st: SessionState, a: Analysis) -> None:
        for fact in a.established:
            if fact and fact not in st.established:
                st.established.append(fact)
        found = set()
        for wtype, evidence in a.weaknesses:
            found.add(wtype)
            rec = st.weaknesses.get(wtype)
            if rec is None:
                st.weaknesses[wtype] = WeaknessRecord(wtype, evidence, order=len(st.weaknesses))
            elif rec.status == "resolved":      # idea regressed
                rec.status, rec.evidence = "open", evidence
        for wtype in a.resolved:
            rec = st.weaknesses.get(wtype)
            if rec and wtype not in found:
                rec.status = "resolved"

    def _advance(self, st: SessionState) -> None:
        has_idea = bool(st.established) or bool(st.weaknesses) or not st.premise.is_empty()
        if not has_idea:
            st.state = "ELICIT"
        elif st.open_weaknesses():
            st.state = "PROBE"
        else:
            st.state = "DEEPEN"

    def _pick_target(self, st: SessionState, escalate: bool) -> WeaknessRecord:
        cur = st.weaknesses.get(st.current_target or "")
        if cur and cur.status == "open" and (escalate or cur.attempts < MAX_ATTEMPTS_PER_WEAKNESS):
            return cur
        return min(st.open_weaknesses(), key=lambda w: (w.attempts, w.order))

    @staticmethod
    def _pick_class(seq: list[str], used: list[str], last: str | None) -> str:
        for c in seq:
            if c not in used and c != last:
                return c
        for c in seq:
            if c != last:
                return c
        return seq[0]
