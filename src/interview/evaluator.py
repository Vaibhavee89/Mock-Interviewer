from __future__ import annotations

import anthropic

from src.interview.models import AnswerEvaluation, QuestionRecord, Round
from src.llm import load_prompt, structured
from src.parsers.models import JD


def evaluate_question(
    jd: JD, rnd: Round, record: QuestionRecord, client: anthropic.Anthropic | None = None
) -> AnswerEvaluation:
    """Score one primary question together with its follow-ups."""
    qa = "\n\n".join(
        f"{'Follow-up' if e.is_follow_up else 'Question'}: {e.question}\nAnswer: {e.answer.strip() or '(no answer)'}"
        for e in record.exchanges
    )
    user = f"<jd>\n{jd.model_dump_json(indent=2)}\n</jd>\n<round>{rnd.kind}: {rnd.title}</round>\n<exchange>\n{qa}\n</exchange>"
    return structured(AnswerEvaluation, system=load_prompt("evaluator"), user=user, client=client)
