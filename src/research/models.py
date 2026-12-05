from __future__ import annotations

from datetime import datetime, timezone

from pydantic import BaseModel, Field


class Claim(BaseModel):
    """A single statement about the company. Unsourced claims are flagged unverified."""

    text: str
    sources: list[str] = Field(default_factory=list, description="Source URLs supporting this claim")

    @property
    def verified(self) -> bool:
        return bool(self.sources)


class NewsItem(Claim):
    date: str = Field(default="", description="Publication date, YYYY-MM or YYYY-MM-DD, if known")


class CompanyBrief(BaseModel):
    company: str
    role: str
    what_they_do: Claim
    business_model: Claim
    products: list[Claim] = Field(default_factory=list)
    tech_stack: list[Claim] = Field(default_factory=list)
    recent_news: list[NewsItem] = Field(default_factory=list, description="Last 6 months only")
    culture_values: list[Claim] = Field(default_factory=list)
    role_expectations: list[Claim] = Field(default_factory=list)
    interview_process: list[Claim] = Field(default_factory=list)
    typical_questions: list[Claim] = Field(default_factory=list)
    red_flags: list[Claim] = Field(default_factory=list)
    searched_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    def all_claims(self) -> list[Claim]:
        singles = [self.what_they_do, self.business_model]
        lists = [
            self.products, self.tech_stack, self.recent_news, self.culture_values,
            self.role_expectations, self.interview_process, self.typical_questions, self.red_flags,
        ]
        return singles + [c for group in lists for c in group]

    def unverified_claims(self) -> list[Claim]:
        return [c for c in self.all_claims() if not c.verified]


class Source(BaseModel):
    url: str
    title: str = ""


class TopicNotes(BaseModel):
    """Raw findings from one targeted search."""

    topic: str
    notes: str
    sources: list[Source] = Field(default_factory=list)
