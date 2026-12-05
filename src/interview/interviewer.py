from __future__ import annotations

import anthropic

from src.interview.models import Exchange, InterviewerTurn, QuestionRecord, Round
from src.llm import load_prompt, structured
from src.parsers.models import JD, Profile
from src.research.models import CompanyBrief


def render_context(jd: JD, profile: Profile, brief: CompanyBrief | None) -> str:
    parts = [
        f"<jd>\n{jd.model_dump_json(indent=2)}\n</jd>",
        f"<profile>\n{profile.model_dump_json(indent=2)}\n</profile>",
    ]
    if brief:
        parts.append(f"<company>\n{brief.what_they_do.text}\n</company>")
    return "\n".join(parts)


def render_transcript(records: list[QuestionRecord]) -> str:
    lines: list[str] = []
    for r in records:
        for e in r.exchanges:
            tag = "Interviewer (follow-up)" if e.is_follow_up else "Interviewer"
            lines.append(f"{tag}: {e.question}\nCandidate: {e.answer or '(no answer)'}")
    return "\n\n".join(lines) or "(interview has not started)"


class Interviewer:
    def __init__(
        self, jd: JD, profile: Profile, brief: CompanyBrief | None = None,
        client: anthropic.Anthropic | None = None,
    ):
        self.context = render_context(jd, profile, brief)
        self.client = client
        self.system = load_prompt("interviewer")

    def next_turn(
        self, rnd: Round, records: list[QuestionRecord], *, followups_used: int
    ) -> InterviewerTurn:
        """Next single question. Enforces the follow-up cap in code, not just in the prompt."""
        remaining = rnd.max_followups - followups_used
        has_answer = bool(records and records[-1].exchanges)
        user = (
            f"{self.context}\n<round>\n{rnd.model_dump_json(indent=2)}\n</round>\n"
            f"<progress>\nPrimary questions asked: {len(records)} of {rnd.num_questions}\n"
            f"Follow-ups remaining on the current question: {remaining if has_answer else 0}\n</progress>\n"
            f"<transcript>\n{render_transcript(records)}\n</transcript>"
        )
        turn = structured(InterviewerTurn, system=self.system, user=user, client=self.client)
        invalid_followup = turn.is_follow_up and (not has_answer or remaining <= 0)
        if invalid_followup:
            user += "\n<correction>No follow-up is allowed now. Set is_follow_up=false and ask a new primary question.</correction>"
            turn = structured(InterviewerTurn, system=self.system, user=user, client=self.client)
            if turn.is_follow_up:
                turn = turn.model_copy(update={"is_follow_up": False})
        return turn
