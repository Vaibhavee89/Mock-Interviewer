from types import SimpleNamespace as NS

import pytest
from pydantic import ValidationError

from src.interview import (
    AnswerEvaluation, Interviewer, InterviewerTurn, Round, build_rounds, load_session,
    run_interview, run_round,
)
from src.interview.models import Exchange, QuestionRecord
from src.parsers.models import JD, GapAnalysis, Profile, Project, WeakArea
from src.research.models import Claim, CompanyBrief


def turn(q="Tell me about X?", follow=False, quality="none"):
    return InterviewerTurn(last_answer_quality=quality, is_follow_up=follow, question=q)


def evaluation(c=4, d=3, m=5):
    return AnswerEvaluation(correctness=c, depth=d, communication=m, ideal_answer="x")


class ScriptedClient:
    """Replays queued interviewer turns and evaluations, routed by output_format."""

    def __init__(self, turns=(), evals=()):
        self.turns, self.evals, self.calls = list(turns), list(evals), []
        self.messages = NS(parse=self._parse)

    def _parse(self, **kw):
        self.calls.append(kw)
        queue = self.turns if kw["output_format"] is InterviewerTurn else self.evals
        out = queue.pop(0) if queue else (evaluation() if kw["output_format"] is AnswerEvaluation else None)
        return NS(parsed_output=out, stop_reason="end_turn")


JD_ = JD(role="Backend Engineer", company="Acme", must_have_skills=["Python", "Kafka"])
PROFILE = Profile(projects=[Project(name="Tracker")], achievements=["Won hackathon"])
GAPS = GapAnalysis(matched_skills=["Python"], missing_skills=["Kafka"],
                   weakest_areas=[WeakArea(area=f"a{i}", reason="r", prep_tip="t") for i in range(3)])


def test_turn_rejects_multiple_questions_and_empty():
    with pytest.raises(ValidationError):
        turn("What is Kafka? And why use it?")
    with pytest.raises(ValidationError):
        turn("  ")


def test_build_rounds_uses_gaps_and_brief():
    brief = CompanyBrief(company="Acme", role="BE", what_they_do=Claim(text="x"),
                         business_model=Claim(text="y"), products=[Claim(text="Widgets")])
    rounds = build_rounds(JD_, PROFILE, brief, GAPS)
    assert [r.kind for r in rounds] == ["intro", "technical", "gap_deep_dive", "behavioral", "company_fit"]
    assert rounds[2].focus == ["a0", "a1", "a2"] and rounds[2].num_questions == 3
    assert "project: Tracker" in rounds[1].focus
    assert "Widgets" in rounds[4].focus


def test_build_rounds_without_brief_or_gaps():
    gaps = GapAnalysis(matched_skills=[], missing_skills=[], weakest_areas=[])
    rounds = build_rounds(JD_, PROFILE, None, gaps)
    assert "gap_deep_dive" not in [r.kind for r in rounds]
    assert rounds[-1].focus


def test_round_follows_up_on_weak_answer_then_moves_on():
    rnd = Round(kind="technical", title="T", focus=["a"], num_questions=2, max_followups=1)
    client = ScriptedClient(turns=[
        turn("Q1?"),
        turn("Be specific, what numbers?", follow=True, quality="vague"),
        turn("Q2?", quality="adequate"),
        turn("Q3?", quality="strong"),  # asked after Q2 to see if a follow-up is wanted; round is full, so ignored
    ])
    asked = []
    result = run_round(rnd, Interviewer(JD_, PROFILE, client=client), JD_, lambda q: asked.append(q) or "ans", client)
    assert asked == ["Q1?", "Be specific, what numbers?", "Q2?"]
    assert [len(q.exchanges) for q in result.questions] == [2, 1]
    assert result.questions[0].exchanges[1].is_follow_up
    assert all(q.evaluation for q in result.questions)
    assert result.score == 4.0  # (4+3+5)/3 per question


def test_followup_cap_enforced_in_code():
    rnd = Round(kind="technical", title="T", focus=["a"], num_questions=1, max_followups=0)
    client = ScriptedClient(turns=[turn("Q1?"), turn("More?", follow=True), turn("Q2?")])
    asked = []
    run_round(rnd, Interviewer(JD_, PROFILE, client=client), JD_, lambda q: asked.append(q) or "a", client)
    assert asked == ["Q1?"]  # cap reached on the only question: no further turn requested
    assert len([c for c in client.calls if c["output_format"] is InterviewerTurn]) == 1


def test_invalid_followup_triggers_one_correction_call():
    rnd = Round(kind="technical", title="T", focus=["a"], num_questions=2, max_followups=0)
    client = ScriptedClient(turns=[turn("More?", follow=True), turn("Q2?")])
    interviewer = Interviewer(JD_, PROFILE, client=client)
    recs = [QuestionRecord(exchanges=[Exchange(question="Q1?", answer="a")])]
    t = interviewer.next_turn(rnd, recs, followups_used=0)
    assert t.question == "Q2?" and not t.is_follow_up
    assert "No follow-up is allowed" in client.calls[-1]["messages"][0]["content"]


def test_last_question_can_be_followed_up():
    rnd = Round(kind="technical", title="T", focus=["a"], num_questions=1, max_followups=1)
    client = ScriptedClient(turns=[turn("Q1?"), turn("Why?", follow=True, quality="weak")])
    asked = []
    result = run_round(rnd, Interviewer(JD_, PROFILE, client=client), JD_, lambda q: asked.append(q) or "a", client)
    assert asked == ["Q1?", "Why?"] and len(result.questions) == 1


def test_run_interview_saves_session(tmp_path):
    rounds = [Round(kind="intro", title="I", focus=["x"], num_questions=1, max_followups=0)]
    client = ScriptedClient(turns=[turn("Hi?")])
    session = run_interview(rounds, JD_, PROFILE, None, lambda q: "hello", client, directory=tmp_path)
    loaded = load_session(tmp_path / f"{session.id}.json")
    assert loaded == session and loaded.score == 4.0
    assert loaded.rounds[0].questions[0].exchanges[0].answer == "hello"
