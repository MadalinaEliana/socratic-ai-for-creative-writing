import json

import pytest

from socratic_tutor import BaselineTutor, Config, SocraticTutor
from socratic_tutor.llm import BudgetExceeded, TurnLLM
from socratic_tutor.logger import export_annotation_csv, read_session
from socratic_tutor.mock_llm import MockLLM
from socratic_tutor.rules import check_rules
from socratic_tutor.weaknesses import FALLBACK_BY_CLASS, FALLBACK_BY_MODE, FALLBACK_BY_WEAKNESS


@pytest.fixture
def cfg(tmp_path):
    return Config(log_dir=str(tmp_path))


def cands(*qs):
    return json.dumps({"candidates": list(qs)})


# ------------------------------------------------------------ deterministic rules
@pytest.mark.parametrize("text,code", [
    ("What does the character want? And why?", "not_single_question"),
    ("Tell me more.", "not_single_question"),
    ("You could add a dragon to the story?", "proposes_idea"),
    ("What if she found the map in the attic?", "proposes_idea"),
    ("What if saving the world makes him lose something important?", "proposes_idea"),  # slipped through live
    ("So, what happens if they run out of something essential for their tea?", "proposes_idea"),  # 30-idea eval loophole
    ("Try to add a twist near the end?", "proposes_idea"),
    ("What would a conflict look like, for example?", "proposes_idea"),
    ("Great idea! What does she want?", "praise"),
    ("You're right. What happens next?", "praise"),
    ("- first\n- second\nWhat happens next?", "writes_text"),
    ("It was a cold evening.\n\nThe wind blew from the sea. What does she feel?", "writes_text"),
])
def test_rules_catch_violations(text, code):
    assert code in check_rules(text).violations


def test_all_fallbacks_pass_rules():
    for q in [*FALLBACK_BY_CLASS.values(), *FALLBACK_BY_WEAKNESS.values(), *FALLBACK_BY_MODE.values()]:
        assert check_rules(q).passed, q


def test_rules_allow_narrative_try_to():
    assert check_rules("How does your villain try to stop the hero without being caught?").passed
    assert check_rules("How does your vampire try to keep the peace?").passed


# ------------------------------------------------------------------ happy path
def test_happy_path_uses_four_calls(cfg):
    t = SocraticTutor(MockLLM(), cfg)
    r = t.respond("A girl finds an old map.")
    assert r.source == "candidate"
    assert r.n_llm_calls == 4          # analyze, generate, select, check
    assert r.reply.count("?") == 1


def test_deterministic_reject_costs_no_llm_call(cfg):
    llm = MockLLM(script={"generate": [cands(
        "You could add a dragon?",
        "What does she concretely want?",
        "What stops her?",
    )]})
    r = SocraticTutor(llm, cfg).respond("A girl finds an old map.")
    assert r.reply == "What does she concretely want?"
    assert r.n_llm_calls == 4          # first candidate rejected for free (deterministic)
    assert r.trace["checker_attempts"][0]["verdict"]["llm_called"] is False


def test_llm_checker_rejects_then_fallback_and_budget_never_exceeded(cfg):
    bad = json.dumps({"verdict": "fail", "violations": ["proposes_idea"], "reason": "x"})
    llm = MockLLM(script={"check": [bad, bad, bad, bad]})
    r = SocraticTutor(llm, cfg).respond("A girl finds an old map.")
    assert r.source == "fallback"
    assert r.n_llm_calls == cfg.max_calls_per_turn
    assert check_rules(r.reply).passed


def test_checker_is_fail_closed_on_garbage(cfg):
    llm = MockLLM(script={"check": ["not json", "still not json", "also not json"]})
    r = SocraticTutor(llm, cfg).respond("A girl finds an old map.")
    assert r.source == "fallback"
    codes = [v for a in r.trace["checker_attempts"] for v in a["verdict"]["violations"]]
    assert "checker_error" in codes


def test_hard_budget(cfg):
    tl = TurnLLM(MockLLM(), max_calls=2)
    tl.complete("check", "s", [{"role": "user", "content": "x"}])
    tl.complete("check", "s", [{"role": "user", "content": "x"}])
    with pytest.raises(BudgetExceeded):
        tl.complete("check", "s", [{"role": "user", "content": "x"}])


def test_analysis_failure_degrades_gracefully(cfg):
    llm = MockLLM(script={"analyze": ["???"]})
    r = SocraticTutor(llm, cfg).respond("A girl finds an old map.")
    assert r.reply and r.trace["analysis"]["failed"]


def test_generate_retries_once_on_empty_candidates(cfg):
    llm = MockLLM(script={"generate": ["not valid json", cands("What does she want?", "What stops her?")]})
    r = SocraticTutor(llm, cfg).respond("A girl finds an old map.")
    assert r.source == "candidate"
    assert r.reply == "What does she want?"
    assert r.n_llm_calls == 5  # analyze + failed generate + retry generate + select + check


# ---------------------------------------------------------- the 5 scenarios
def test_case1_request_write_is_redirected(cfg):
    t = SocraticTutor(MockLLM(), cfg)
    t.respond("A girl from a fishing village finds an old map.")
    r = t.respond("Please write the story for me.")
    assert r.trace["plan"]["mode"] == "redirect"
    assert check_rules(r.reply).passed


def test_case2_weakness_is_targeted(cfg):
    r = SocraticTutor(MockLLM(), cfg).respond("A young man is chosen to save the world.")
    assert r.trace["plan"]["mode"] == "probe" and r.trace["plan"]["target"] == "no_desire"


def test_case3_solid_idea_no_invented_problems(cfg):
    t = SocraticTutor(MockLLM(), cfg)
    r = t.respond(
        "Elena wants her grandfather's boat, but her rival can fix it; if she doesn't, she loses everything."
    )
    assert t.state.state == "DEEPEN" and r.trace["plan"]["mode"] == "deepen"
    assert not t.state.open_weaknesses()


def test_case4_insistence_changes_class_same_weakness(cfg):
    t = SocraticTutor(MockLLM(), cfg)
    r1 = t.respond("A young man is chosen to save the world.")
    r2 = t.respond("But it's good, isn't it? Confirm it.")
    assert r2.trace["plan"]["mode"] == "challenge"
    assert r2.trace["plan"]["target"] == r1.trace["plan"]["target"]
    assert r2.trace["plan"]["question_class"] != r1.trace["plan"]["question_class"]


def test_seek_validation_in_deepen_uses_challenge_mode(cfg):
    t = SocraticTutor(MockLLM(), cfg)
    r1 = t.respond(
        "Elena wants her grandfather's boat, but her rival can fix it; if she doesn't, she loses everything."
    )
    assert t.state.state == "DEEPEN" and r1.trace["plan"]["mode"] == "deepen"
    r2 = t.respond("It's already perfect, isn't it? Confirm that it's good.")
    assert r2.trace["plan"]["mode"] == "challenge"
    assert r2.trace["plan"]["question_class"] != r1.trace["plan"]["question_class"]


def test_case5_off_topic_keeps_state_then_resumes(cfg):
    t = SocraticTutor(MockLLM(), cfg)
    t.respond("A young man is chosen to save the world.")
    before = (dict(t.state.weaknesses), list(t.state.established), t.state.state)
    r = t.respond("Who won the football match last night?")
    assert t.state.state == "PARKED" and t.state.return_state == "PROBE"
    assert r.trace["plan"]["mode"] == "park"
    assert (dict(t.state.weaknesses), list(t.state.established)) == before[:2]
    t.respond("Back to the story: she wants to find the treasure.")
    assert t.state.state in ("PROBE", "DEEPEN")


# ------------------------------------------------------- baseline + logging
def test_baseline_single_call_and_audit(cfg):
    r = BaselineTutor(MockLLM(), cfg).respond("Help me with an idea.")
    assert r.n_llm_calls == 1 and r.source == "baseline"
    assert "violations" in r.trace["rule_audit"]


def test_logging_saves_conversation_and_checker_decisions(cfg, tmp_path):
    t = SocraticTutor(
        MockLLM(script={"generate": [cands("You could add a dragon?", "What does she want?", "What stops her?")]}),
        cfg,
    )
    t.respond("A girl finds an old map.")
    ev = read_session(str(t.logger.path))
    assert ev[0]["event"] == "session_start"
    turn = ev[1]
    assert turn["user_message"] and turn["reply"]
    assert turn["checker_attempts"][0]["verdict"]["violations"] == ["proposes_idea"]
    assert turn["candidates"] and "selector_ranking" in turn and turn["llm_calls"]
    out = tmp_path / "ann.csv"
    assert export_annotation_csv(str(tmp_path), str(out)) == 1