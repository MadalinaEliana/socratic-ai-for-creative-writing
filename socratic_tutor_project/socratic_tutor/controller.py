"""Controller de dialog: mașina de stări + alegerea slăbiciunii-țintă și a clasei de întrebare.

Stări persistente:  ELICIT (aștept ideea) -> PROBE (există slăbiciuni deschise) <-> DEEPEN (idee solidă)
                    PARKED (utilizatorul a schimbat subiectul; se păstrează return_state)
Moduri pe tură:     elicit | probe | challenge | deepen | redirect | park

Toată logica de decizie e în cod (nu în prompt): LLM-ul nu poate decide singur să scrie text,
să valideze sau să abandoneze o slăbiciune.
"""
from __future__ import annotations

from .config import Config
from .models import Analysis, Plan, SessionState, WeaknessRecord
from .weaknesses import (DEEPEN_CLASSES, FALLBACK_BY_CLASS, FALLBACK_BY_MODE,
                         FALLBACK_BY_WEAKNESS, WEAKNESSES)

MAX_ATTEMPTS_PER_WEAKNESS = 2   # după 2 întrebări fără progres, trecem la altă slăbiciune


class DialogController:
    def __init__(self, cfg: Config):
        self.cfg = cfg

    # ------------------------------------------------------------- planificare
    def plan(self, st: SessionState, a: Analysis) -> Plan:
        # 1. Actualizăm modelul utilizatorului doar când mesajul chiar conține ideea
        if a.intent in ("idea", "seek_validation"):
            self._merge(st, a)

        # 2. Subiect schimbat: parcăm starea, NU o modificăm
        if a.intent == "off_topic":
            if st.state != "PARKED":
                st.return_state = st.state
                st.state = "PARKED"
            return Plan(mode="park", question_class="clarification", state_after=st.state)

        # 3. Revenire din PARKED
        if st.state == "PARKED":
            st.state = st.return_state or "ELICIT"
            st.return_state = None

        self._advance(st)

        # 4. Cere să scrie / să inventeze: refuzăm prin întrebare care readuce la idee
        if a.intent == "request_write":
            tgt = st.weaknesses.get(st.current_target or "")
            return Plan(mode="redirect", target=tgt.type if tgt and tgt.status == "open" else None,
                        question_class="clarification", state_after=st.state)

        if st.state == "ELICIT":
            return Plan(mode="elicit", question_class="clarification", state_after=st.state)

        if st.state == "DEEPEN":
            used = st.deepen_used if len(st.deepen_used) < len(DEEPEN_CLASSES) else []
            cls = self._pick_class(DEEPEN_CLASSES, used, st.last_class)
            return Plan(mode="deepen", question_class=cls, state_after=st.state)

        # PROBE
        escalate = a.intent == "seek_validation"   # insistă pe idee slabă -> altă clasă, aceeași slăbiciune
        target = self._pick_target(st, escalate)
        cls = self._pick_class(WEAKNESSES[target.type]["classes"], target.classes_used, st.last_class)
        return Plan(mode="challenge" if escalate else "probe", target=target.type,
                    question_class=cls, state_after=st.state)

    def commit(self, st: SessionState, plan: Plan, reply: str) -> None:
        """Apelat după ce replica finală e aleasă: actualizează contoarele."""
        if plan.mode in ("probe", "challenge") and plan.target:
            rec = st.weaknesses[plan.target]
            rec.attempts += 1
            rec.classes_used.append(plan.question_class)
            st.current_target = plan.target
        elif plan.mode == "deepen":
            if len(st.deepen_used) >= len(DEEPEN_CLASSES):
                st.deepen_used = []
            st.deepen_used.append(plan.question_class)
        if plan.mode != "park":
            st.last_class = plan.question_class

    # ---------------------------------------------------------------- fallback
    def fallback(self, st: SessionState, plan: Plan) -> str:
        """Întrebare sigură, scrisă de mână, folosită când niciun candidat nu trece de checker."""
        if plan.mode in FALLBACK_BY_MODE:
            return FALLBACK_BY_MODE[plan.mode]
        if plan.target and FALLBACK_BY_WEAKNESS.get(plan.target) != st.last_tutor_question():
            return FALLBACK_BY_WEAKNESS[plan.target]
        return FALLBACK_BY_CLASS[plan.question_class]

    # ----------------------------------------------------------------- interne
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
            elif rec.status == "resolved":      # ideea a regresat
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
