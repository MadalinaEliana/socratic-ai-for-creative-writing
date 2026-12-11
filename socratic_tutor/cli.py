"""Command-line interface to test the full system or the baseline.

  python -m socratic_tutor.cli --system socratic               # uses Ollama (qwen3.5:9b) by default
  python -m socratic_tutor.cli --system baseline --mock        # offline
Commands: /premise (character/desire/conflict/stakes)  /state  /exit
"""
from __future__ import annotations

import argparse
import json

from .baseline import BaselineTutor
from .config import Config
from .llm import create_client
from .mock_llm import MockLLM
from .models import Premise
from .tutor import SocraticTutor


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--system", choices=["socratic", "baseline"], default="socratic")
    ap.add_argument("--provider", choices=["ollama", "anthropic"], default=None)
    ap.add_argument("--model", default=None)
    ap.add_argument("--mock", action="store_true")
    ap.add_argument("--log-dir", default="logs")
    args = ap.parse_args()

    overrides = {"log_dir": args.log_dir}
    if args.provider:
        overrides["provider"] = args.provider
    if args.model:
        overrides["model"] = args.model
    cfg = Config(**overrides)

    client = MockLLM() if args.mock else create_client(cfg)
    tutor = (SocraticTutor if args.system == "socratic" else BaselineTutor)(client, cfg)
    print(
        f"[{args.system} | {cfg.provider}:{cfg.model}] session {tutor.logger.session_id} -> {tutor.logger.path}\n"
        "Share your story idea. Commands: /premise, /state, /exit\n"
    )
    while True:
        try:
            msg = input("You: ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if not msg:
            continue
        if msg == "/exit":
            break
        if msg == "/state":
            print(json.dumps(tutor.state.snapshot(), ensure_ascii=False, indent=2))
            continue
        if msg == "/premise":
            premise = Premise(
                input(" character: "),
                input(" desire: "),
                input(" conflict: "),
                input(" stakes: "),
            )
            tutor.state.premise = premise
            print(" (premise saved)")
            continue
        r = tutor.respond(msg)
        print(f"Tutor: {r.reply}\n  [{r.source}, {r.n_llm_calls} calls]\n")


if __name__ == "__main__":
    main()