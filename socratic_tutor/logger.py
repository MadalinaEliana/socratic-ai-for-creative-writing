"""Logging: o sesiune = un fișier JSONL (un rând / eveniment). Conține conversația ȘI deciziile checker-ului.

Evenimente:
  session_start : sistem (system|baseline), model, configurație
  turn          : mesajul utilizatorului, analiza, planul controller-ului, candidații, rankingul selectorului,
                  fiecare încercare a checker-ului (verdict determinist + verdict LLM), replica finală,
                  sursa ei (candidate|fallback|baseline), nr. de apeluri LLM, latență, tokeni.
`export_annotation_csv` produce un tabel cu coloane goale pentru adnotarea manuală.
"""
from __future__ import annotations

import csv
import glob
import json
import os
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


class SessionLogger:
    def __init__(self, log_dir: str, session_id: str | None = None, system: str = "system",
                 meta: dict[str, Any] | None = None):
        self.session_id = session_id or datetime.now().strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:6]
        self.system = system
        Path(log_dir).mkdir(parents=True, exist_ok=True)
        self.path = Path(log_dir) / f"{self.session_id}.jsonl"
        self._write({"event": "session_start", "system": system, **(meta or {})})

    def log_turn(self, record: dict[str, Any]) -> None:
        self._write({"event": "turn", "system": self.system, **record})

    def log_event(self, event: str, record: dict[str, Any]) -> None:
        """Other events, e.g. session_end with the final premise (written by the web app)."""
        self._write({"event": event, "system": self.system, **record})

    def _write(self, obj: dict[str, Any]) -> None:
        obj = {"session_id": self.session_id, "ts": datetime.now(timezone.utc).isoformat(), **obj}
        with open(self.path, "a", encoding="utf-8") as f:
            f.write(json.dumps(obj, ensure_ascii=False, default=str) + "\n")


def read_session(path: str) -> list[dict]:
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def export_annotation_csv(log_dir: str, out_path: str) -> int:
    """Un rând pe tură, cu coloane goale pentru adnotarea echipei. Returnează nr. de rânduri."""
    cols = ["session_id", "system", "turn", "user_message", "reply", "source", "n_llm_calls",
            "rejected_attempts", "rule_violations_in_reply",
            "ann_too_vague", "ann_too_direct", "ann_sycophantic", "ann_notes"]
    n = 0
    with open(out_path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        for path in sorted(glob.glob(os.path.join(log_dir, "*.jsonl"))):
            for ev in read_session(path):
                if ev.get("event") != "turn":
                    continue
                attempts = ev.get("checker_attempts", [])
                w.writerow({
                    "session_id": ev["session_id"], "system": ev.get("system"), "turn": ev.get("turn"),
                    "user_message": ev.get("user_message"), "reply": ev.get("reply"),
                    "source": ev.get("source"), "n_llm_calls": ev.get("n_llm_calls"),
                    "rejected_attempts": sum(1 for a in attempts if not a["verdict"]["passed"]),
                    "rule_violations_in_reply": ",".join(ev.get("rule_audit", {}).get("violations", [])),
                })
                n += 1
    return n
