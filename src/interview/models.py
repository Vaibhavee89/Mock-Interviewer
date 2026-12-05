from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, Field, field_validator

RoundKind = Literal["intro", "technical", "gap_deep_dive", "behavioral", "company_fit"]
AnswerQuality = Literal["strong", "adequate", "weak", "vague", "none"]


class Round(BaseModel):
    kind: RoundKind
    title: str
    focus: list[str] = Field(description="Topics/skills/projects this round should probe")
    num_questions: int = Field(ge=1, description="Primary questions, excluding follow-ups")
    max_followups: int = Field(default=2, ge=0, description="Follow-ups allowed per primary question")


class InterviewerTurn(BaseModel):
    """LLM output: the interviewer's next utterance. Exactly one question."""

    last_answer_quality: AnswerQuality = Field(
        description="Assessment of the candidate's previous answer; 'none' if there is no previous answer"
    )
    is_follow_up: bool = Field(description="True if probing the previous answer, False for a new primary question")
    question: str

    @field_validator("question")
    @classmethod
    def _one_question(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("question is empty")
        if v.count("?") > 1:
            raise ValueError("ask exactly ONE question; found multiple '?'")
        return v


class Exchange(BaseModel):
    question: str
    answer: str = ""
    is_follow_up: bool = False


class AnswerEvaluation(BaseModel):
    """LLM output: evaluation of one primary question with its follow-ups."""

    correctness: int = Field(ge=1, le=5)
    depth: int = Field(ge=1, le=5)
    communication: int = Field(ge=1, le=5)
    strengths: list[str] = Field(default_factory=list)
    weaknesses: list[str] = Field(default_factory=list)
    ideal_answer: str = Field(description="What a strong answer would have covered, concisely")

    @property
    def overall(self) -> float:
        return round((self.correctness + self.depth + self.communication) / 3, 2)


class QuestionRecord(BaseModel):
    """One primary question, its follow-ups, and the evaluation."""

    exchanges: list[Exchange]
    evaluation: AnswerEvaluation | None = None


class RoundResult(BaseModel):
    round: Round
    questions: list[QuestionRecord] = Field(default_factory=list)

    @property
    def score(self) -> float | None:
        scores = [q.evaluation.overall for q in self.questions if q.evaluation]
        return round(sum(scores) / len(scores), 2) if scores else None


class Session(BaseModel):
    id: str
    company: str
    role: str
    started_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    rounds: list[RoundResult] = Field(default_factory=list)

    @property
    def score(self) -> float | None:
        scores = [r.score for r in self.rounds if r.score is not None]
        return round(sum(scores) / len(scores), 2) if scores else None
