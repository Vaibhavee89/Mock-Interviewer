"""Drives an interview: rounds -> one question at a time -> evaluation, saved to ./sessions/."""
from __future__ import annotations

import uuid
from collections.abc import Callable
from pathlib import Path

import anthropic

from src.interview.evaluator import evaluate_question
from src.interview.interviewer import Interviewer
from src.interview.models import Exchange, QuestionRecord, Round, RoundResult, Session
from src.parsers.models import JD, Profile
from src.research.models import CompanyBrief

SESSIONS_DIR = Path("sessions")

Ask = Callable[[str], str]  # shows the question, returns the candidate's answer


def save_session(session: Session, directory: Path = SESSIONS_DIR) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"{session.id}.json"
    path.write_text(session.model_dump_json(indent=2), encoding="utf-8")
    return path


def load_session(path: Path) -> Session:
    return Session.model_validate_json(path.read_text(encoding="utf-8"))


def run_round(
    rnd: Round, interviewer: Interviewer, jd: JD, ask: Ask,
    client: anthropic.Anthropic | None = None,
) -> RoundResult:
    result = RoundResult(round=rnd)
    current: QuestionRecord | None = None
    followups = 0
    while True:
        last_question_exhausted = (
            len(result.questions) >= rnd.num_questions and followups >= rnd.max_followups
        )
        turn = None if last_question_exhausted else interviewer.next_turn(
            rnd, result.questions, followups_used=followups
        )
        if turn is not None and turn.is_follow_up and current is not None:
            followups += 1
        else:
            # Moving on (or finishing): close out the question we were on.
            if current is not None:
                current.evaluation = evaluate_question(jd, rnd, current, client)
            if turn is None or len(result.questions) >= rnd.num_questions:
                return result
            current = QuestionRecord(exchanges=[])
            result.questions.append(current)
            followups = 0
        current.exchanges.append(
            Exchange(question=turn.question, answer=ask(turn.question), is_follow_up=turn.is_follow_up)
        )


def run_interview(
    rounds: list[Round], jd: JD, profile: Profile, brief: CompanyBrief | None, ask: Ask,
    client: anthropic.Anthropic | None = None, directory: Path = SESSIONS_DIR,
    on_round_start: Callable[[int, Round], None] | None = None,
) -> Session:
    interviewer = Interviewer(jd, profile, brief, client=client)
    session = Session(id=uuid.uuid4().hex[:12], company=jd.company, role=jd.role)
    for i, rnd in enumerate(rounds):
        if on_round_start:
            on_round_start(i, rnd)
        session.rounds.append(run_round(rnd, interviewer, jd, ask, client))
        save_session(session, directory)  # progress survives a crash mid-interview
    return session
