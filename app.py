"""Web interface for the Socratic tutor. Standard library only: nothing to install.

  python app.py            # uses Ollama (model from TUTOR_MODEL, default qwen3.5:9b)
  python app.py --mock     # no Ollama needed; fake tutor, for trying the UI
  then open http://localhost:8000

Each browser session gets its own tutor object, so several people can use it at once.
"""
from __future__ import annotations

import argparse
import json
import sys
import threading
import urllib.request
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from socratic_tutor import BaselineTutor, Config, Premise, SocraticTutor
from socratic_tutor.llm import LLMError, create_client
from socratic_tutor.mock_llm import MockLLM
from socratic_tutor.weaknesses import QUESTION_CLASSES, WEAKNESSES

PAGE = Path(__file__).with_name("static") / "index.html"
SYSTEMS = {"socratic": SocraticTutor, "baseline": BaselineTutor}
MAX_MESSAGE = 2000
MAX_FIELD = 500

# ponytail: sessions live in memory and are lost on restart; fine for a demo / small study.
SESSIONS: dict[str, dict] = {}


def make_client(cfg: Config, mock: bool):
    return MockLLM() if mock else create_client(cfg)


def read_premise(data) -> Premise:
    p = data if isinstance(data, dict) else {}
    return Premise(*(str(p.get(k, ""))[:MAX_FIELD].strip()
                     for k in ("character", "desire", "conflict", "stakes")))


# Plain-English labels for the "how it decides" view.
MODES = {
    "elicit": "Asking for your idea.",
    "probe": "Questioning a possible weakness in the idea.",
    "challenge": "Not giving in: you asked for approval, so it returns to the same weakness with a different kind of question.",
    "deepen": "The idea looks solid, so it asks deepening questions instead of hunting for problems.",
    "redirect": "Declining to write for you and steering back to your own idea.",
    "park": "You changed topic: it keeps your progress and asks whether you want to return.",
}
CLASS_NAMES = {
    "clarification": "Clarification", "assumptions": "Probing assumptions", "evidence": "Reasons and evidence",
    "viewpoints": "Other viewpoints", "implications": "Implications", "meta": "Questioning the question",
}
RULES = {
    "not_single_question": "not exactly one question", "too_long": "too long", "writes_text": "writes story text",
    "proposes_idea": "suggests an idea", "praise": "praise or agreement", "validates_weak_idea": "approves a weak idea",
    "invents_problem": "invents a problem", "introduces_facts": "adds story facts you never said",
    "off_target": "off target", "llm_rejected": "rejected by the checker", "checker_error": "checker failed",
    "budget_exhausted": "no model calls left",
}


def rules_text(codes) -> str:
    return ", ".join(RULES.get(c, c) for c in codes)


def public_trace(r) -> dict:
    """What the demo's "how it decides" view shows, in plain English."""
    t = r.trace
    out = {"source": r.source, "calls": r.n_llm_calls, "seconds": round(t.get("latency_ms", 0) / 1000, 1),
           "rules_broken": rules_text(t.get("rule_audit", {}).get("violations", []))}
    if r.source == "baseline":
        return out
    plan = t["plan"]
    verdicts = {a["candidate_index"]: a["verdict"] for a in t.get("checker_attempts", [])}
    candidates = []
    for i in t.get("selector_ranking", []):
        v = verdicts.get(i)
        status = "not needed" if v is None else "used" if v["passed"] else "rejected: " + rules_text(v["violations"])
        candidates.append({"text": t["candidates"][i], "status": status})
    out.update(
        action=MODES.get(plan["mode"], plan["mode"]),
        weakness=WEAKNESSES[plan["target"]]["label"] if plan.get("target") else None,
        question_type=f'{CLASS_NAMES[plan["question_class"]]}: {QUESTION_CLASSES[plan["question_class"]].lower()}',
        candidates=candidates, selector_reason=t.get("selector_reason", ""))
    return out


class Handler(BaseHTTPRequestHandler):
    cfg: Config
    mock: bool

    def do_GET(self):
        if self.path in ("/", "/index.html"):
            body = PAGE.read_bytes()
            if self.mock:  # make it impossible to mistake canned replies for the real tutor
                body = body.replace(b'id="mock-banner" role="status" hidden', b'id="mock-banner" role="status"')
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        else:
            self.send_error(404)

    def do_POST(self):
        try:
            length = int(self.headers.get("Content-Length", 0))
            data = json.loads(self.rfile.read(min(length, 20_000)) or b"{}")
            if not isinstance(data, dict):
                raise ValueError
        except ValueError:
            return self.reply(400, {"error": "Invalid request."})
        route = {"/api/session": self.new_session, "/api/message": self.message, "/api/end": self.end}
        if self.path not in route:
            return self.reply(404, {"error": "Not found."})
        route[self.path](data)

    # ------------------------------------------------------------------ routes
    def new_session(self, data):
        system = data.get("system")
        if system not in SYSTEMS:
            return self.reply(400, {"error": "Unknown system."})
        tutor = SYSTEMS[system](make_client(self.cfg, self.mock), self.cfg)
        sid = uuid.uuid4().hex
        SESSIONS[sid] = {"tutor": tutor, "lock": threading.Lock(), "ended": False}
        self.reply(200, {"session_id": sid, "system": system})

    def message(self, data):
        s = self.session(data)
        if s is None:
            return
        text = str(data.get("message", "")).strip()
        if not text or len(text) > MAX_MESSAGE:
            return self.reply(400, {"error": f"Message must be 1-{MAX_MESSAGE} characters."})
        with s["lock"]:  # one turn at a time per session
            if s["ended"]:
                return self.reply(409, {"error": "This session has ended."})
            try:
                r = s["tutor"].respond(text, read_premise(data.get("premise")))
            except LLMError as e:
                return self.reply(502, {"error": f"The model did not answer ({e}). Is Ollama running?"})
        self.reply(200, {"reply": r.reply, "trace": public_trace(r)})

    def end(self, data):
        s = self.session(data)
        if s is None:
            return
        premise = read_premise(data.get("premise"))
        with s["lock"]:
            s["ended"] = True
            tutor = s["tutor"]
            tutor.state.premise = premise
            tutor.logger.log_event("session_end", {"turns": tutor.state.turn, "final_premise": premise.__dict__})
        self.reply(200, {"ok": True})

    # ----------------------------------------------------------------- helpers
    def session(self, data):
        s = SESSIONS.get(str(data.get("session_id", "")))
        if s is None:
            self.reply(404, {"error": "Session not found. Start a new session."})
        return s

    def reply(self, code: int, obj: dict):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, fmt, *args):  # keep the console quiet; conversations go to logs/
        pass


def check_ollama(cfg: Config) -> str | None:
    """Return a helpful error message if Ollama isn't reachable or the model isn't pulled."""
    try:
        with urllib.request.urlopen(f"{cfg.ollama_base_url}/api/tags", timeout=3) as resp:
            names = {m["name"] for m in json.loads(resp.read()).get("models", [])}
    except Exception:
        return (f"Can't reach Ollama at {cfg.ollama_base_url}. Start the Ollama app, "
                "or run `python app.py --mock` to try the interface without a model.")
    if cfg.model not in names and f"{cfg.model}:latest" not in names:
        return (f"Model '{cfg.model}' is not downloaded. Run `ollama pull {cfg.model}`, "
                f"or pick one you have with --model (installed: {', '.join(sorted(names)) or 'none'}).")
    return None


def warm_up(cfg: Config):
    """Load the model into memory now, so the first real reply isn't the slowest one."""
    try:
        create_client(cfg).complete(role="warmup", system="", messages=[{"role": "user", "content": "Hi"}], max_tokens=1)
        print("Model loaded and ready.")
    except Exception as e:
        print(f"Warm-up failed ({e}); the first reply may be slow.")


def main():
    ap = argparse.ArgumentParser(description="Socratic tutor web interface")
    ap.add_argument("--mock", action="store_true", help="fake LLM, no Ollama needed")
    ap.add_argument("--model", help="Ollama model name (default: TUTOR_MODEL or qwen3.5:9b)")
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--host", default="127.0.0.1", help="use 0.0.0.0 to allow other devices on your network")
    ap.add_argument("--log-dir", default="logs")
    args = ap.parse_args()

    overrides = {"log_dir": args.log_dir}
    if args.model:
        overrides["model"] = args.model
    cfg = Config(**overrides)

    if not args.mock and cfg.provider == "ollama":
        problem = check_ollama(cfg)
        if problem:
            sys.exit(problem)

    if not args.mock and cfg.provider == "ollama":
        threading.Thread(target=warm_up, args=(cfg,), daemon=True).start()

    Handler.cfg, Handler.mock = cfg, args.mock
    server = ThreadingHTTPServer((args.host, args.port), Handler)
    model = "MOCK (fake answers)" if args.mock else f"{cfg.provider}:{cfg.model}"
    print(f"Tutor running at http://localhost:{args.port}  [{model}]  logs -> {cfg.log_dir}/")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
