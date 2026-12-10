"""Smoke test for the web server: real HTTP, fake LLM."""
import json
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

import app
from socratic_tutor import Config
from socratic_tutor.logger import read_session


def test_web_flow(tmp_path):
    app.Handler.cfg, app.Handler.mock = Config(log_dir=str(tmp_path)), True
    server = ThreadingHTTPServer(("127.0.0.1", 0), app.Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_address[1]}"

    def post(path, body):
        req = urllib.request.Request(base + path, json.dumps(body).encode(), {"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    try:
        page = urllib.request.urlopen(base + "/").read()
        assert b'id="mock-banner" role="status" hidden' not in page  # mock banner is visible in mock mode
        assert post("/api/session", {"system": "nope"})[0] == 400
        assert post("/api/message", {"session_id": "missing", "message": "hi"})[0] == 404

        for system in ("socratic", "baseline"):
            code, s = post("/api/session", {"system": system})
            assert code == 200
            sid = s["session_id"]
            assert post("/api/message", {"session_id": sid, "message": ""})[0] == 400
            code, r = post("/api/message", {"session_id": sid, "message": "A girl finds an old map.",
                                            "premise": {"character": "a girl"}})
            assert code == 200 and r["reply"].endswith("?")
            assert ("action" in r["trace"]) == (system == "socratic")  # plain-English explanation built
            premise = {"character": "Ana", "desire": "the treasure", "conflict": "her brother", "stakes": "home"}
            assert post("/api/end", {"session_id": sid, "premise": premise})[0] == 200
            assert post("/api/message", {"session_id": sid, "message": "more"})[0] == 409
            log = read_session(str(app.SESSIONS[sid]["tutor"].logger.path))
            assert log[-1]["event"] == "session_end" and log[-1]["final_premise"] == premise
    finally:
        server.shutdown()
