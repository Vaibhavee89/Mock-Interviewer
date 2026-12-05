from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

Seniority = Literal["intern", "junior", "mid", "senior", "staff", "unspecified"]


class JD(BaseModel):
    role: str
    company: str = ""
    seniority: Seniority = "unspecified"
    must_have_skills: list[str] = Field(default_factory=list)
    nice_to_have_skills: list[str] = Field(default_factory=list)
    responsibilities: list[str] = Field(default_factory=list)
    domain: str = ""


class Project(BaseModel):
    name: str
    description: str = ""
    tech: list[str] = Field(default_factory=list)
    outcome: str = ""


class Internship(BaseModel):
    company: str
    role: str = ""
    tech: list[str] = Field(default_factory=list)
    highlights: list[str] = Field(default_factory=list)


class Profile(BaseModel):
    name: str = ""
    projects: list[Project] = Field(default_factory=list)
    internships: list[Internship] = Field(default_factory=list)
    skills: list[str] = Field(default_factory=list)
    achievements: list[str] = Field(default_factory=list)


class WeakArea(BaseModel):
    area: str
    reason: str
    prep_tip: str


class WeakAreas(BaseModel):
    """LLM output for ranking the weakest areas."""

    areas: list[WeakArea] = Field(min_length=3, max_length=3)


class GapAnalysis(BaseModel):
    matched_skills: list[str]
    missing_skills: list[str]
    weakest_areas: list[WeakArea]
