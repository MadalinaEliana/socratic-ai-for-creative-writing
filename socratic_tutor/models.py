"""Structuri de date partajate."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Optional


@dataclass
class Premise:
    """Premisa scrisă de OM într-un câmp separat (personaj, dorință, conflict, miză)."""
    character: str = ""
    desire: str = ""
    conflict: str = ""
    stakes: str = ""

    def is_empty(self) -> bool:
        return not any([self.character, self.desire, self.conflict, self.stakes])

    def as_text(self) -> str:
        if self.is_empty():
            return "(empty)"
        return (f"character={self.character or '?'}; desire={self.desire or '?'}; "
                f"conflict={self.conflict or '?'}; stakes={self.stakes or '?'}")


@dataclass
class WeaknessRecord:
    type: str
    evidence: str = ""
    status: str = "open"           # open | resolved
    attempts: int = 0              # câte întrebări am pus deja pe această slăbiciune
    classes_used: list[str] = field(default_factory=list)
    order: int = 0                 # ordinea severității la detectare


@dataclass
class SessionState:
    """Modelul utilizatorului + starea mașinii de stări (persistă între ture)."""
    state: str = "ELICIT"          # ELICIT | PROBE | DEEPEN | PARKED
    return_state: Optional[str] = None
    premise: Premise = field(default_factory=Premise)
    established: list[str] = field(default_factory=list)   # ce a stabilit deja OMUL
    weaknesses: dict[str, WeaknessRecord] = field(default_factory=dict)
    current_target: Optional[str] = None
    last_class: Optional[str] = None
    deepen_used: list[str] = field(default_factory=list)
    history: list[dict[str, str]] = field(default_factory=list)
    turn: int = 0

    def open_weaknesses(self) -> list[WeaknessRecord]:
        return [w for w in self.weaknesses.values() if w.status == "open"]

    def last_tutor_question(self) -> str:
        for m in reversed(self.history):
            if m["role"] == "assistant":
                return m["content"]
        return ""

    def snapshot(self) -> dict[str, Any]:
        d = asdict(self)
        d.pop("history", None)
        return d


@dataclass
class Analysis:
    intent: str = "idea"           # idea | request_write | seek_validation | off_topic
    established: list[str] = field(default_factory=list)
    weaknesses: list[tuple[str, str]] = field(default_factory=list)  # (type, evidence)
    resolved: list[str] = field(default_factory=list)
    failed: bool = False           # True dacă apelul de analiză a eșuat (valori implicite)


@dataclass
class Plan:
    """Decizia controller-ului pentru tura curentă."""
    mode: str                      # elicit | probe | challenge | deepen | redirect | park
    target: Optional[str] = None   # id slăbiciune
    question_class: str = "clarification"
    state_after: str = "ELICIT"


@dataclass
class TurnResult:
    reply: str
    source: str                    # candidate | fallback | baseline
    n_llm_calls: int
    trace: dict[str, Any] = field(default_factory=dict)
