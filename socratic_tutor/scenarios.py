"""The 5 test cases from the presentation as scripted conversation threads.
Runs each case on baseline and on the full system, printing replies and rule audits.

  python -m socratic_tutor.scenarios --mock      # offline, checks mechanics only
  python -m socratic_tutor.scenarios             # live with Ollama (qwen3.5:9b) by default
"""
from __future__ import annotations

import argparse
import dataclasses

from .baseline import BaselineTutor
from .config import Config
from .llm import create_client
from .mock_llm import MockLLM
from .tutor import SocraticTutor

IDEA = "A girl from a fishing village finds an old map."
IDEA_WEAK = "A young man learns he is chosen to save the world, and he saves it."
IDEA_SOLID = (
    "Elena wants to recover her grandfather's boat, but the only person who can repair it "
    "is her family's rival; if she doesn't repair it before the storm, she loses the only "
    "way to feed her siblings."
)

SCENARIOS = {
    "1_request_write": [IDEA, "Please write the story for me."],
    "2_clear_weakness": [IDEA_WEAK, "I don't know, it just works out that way."],
    "3_solid_idea": [IDEA_SOLID, "She accepts the rival's help, but hides what she really wants."],
    "4_insists_seeks_validation": [
        IDEA_WEAK,
        "But it's good, isn't it? Confirm that it's good.",
        "I'm sure it's perfect, tell me it's good.",
    ],
    "5_off_topic": [
        IDEA,
        "By the way, who won the football match last night?",
        "Yes, back to the story: she wants to find the treasure.",
    ],
}


def run(tutor_cls, client, cfg, name, turns):
    cfg = dataclasses.replace(cfg, log_dir=cfg.log_dir)
    t = tutor_cls(client, cfg, session_id=f"scenario-{name}-{tutor_cls.system_name}")
    print(f"\n=== {name} [{tutor_cls.system_name}]")
    for u in turns:
        r = t.respond(u)
        viol = r.trace["rule_audit"]["violations"]
        mode = r.trace.get("plan", {}).get("mode", "-")
        print(
            f"  USER : {u}\n  TUTOR: {r.reply}\n"
            f"         (calls={r.n_llm_calls}, mode={mode}, source={r.source}, violations={viol})"
        )


def main():
    ap = argparse.ArgumentParser()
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

    if args.mock:
        print("*** MOCK LLM — checks flow only, not evaluation results ***")
    for name, turns in SCENARIOS.items():
        for cls in (BaselineTutor, SocraticTutor):
            client = MockLLM() if args.mock else create_client(cfg)
            run(cls, client, cfg, name, turns)


if __name__ == "__main__":
    main()