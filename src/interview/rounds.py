"""Deterministic round planning from the JD, profile, company brief and gap analysis."""
from __future__ import annotations

from src.interview.models import Round
from src.parsers.models import JD, GapAnalysis, Profile
from src.research.models import CompanyBrief


def build_rounds(
    jd: JD, profile: Profile, brief: CompanyBrief | None, gaps: GapAnalysis
) -> list[Round]:
    projects = [p.name for p in profile.projects][:3]
    tech_focus = list(jd.must_have_skills[:5]) or ["core skills for the role"]
    fit_focus = [jd.domain] if jd.domain else []
    if brief:
        fit_focus += [c.text for c in brief.recent_news[:2]] + [c.text for c in brief.products[:2]]

    rounds = [
        Round(kind="intro", title="Introduction", num_questions=2, max_followups=1,
              focus=["walk me through your background", f"why {jd.role}" + (f" at {jd.company}" if jd.company else "")]),
        Round(kind="technical", title="Technical", num_questions=4, max_followups=2,
              focus=tech_focus + [f"project: {n}" for n in projects]),
    ]
    if gaps.weakest_areas:
        rounds.append(Round(kind="gap_deep_dive", title="Gap deep-dive", num_questions=len(gaps.weakest_areas),
                            max_followups=2, focus=[w.area for w in gaps.weakest_areas]))
    rounds.append(Round(kind="behavioral", title="Behavioral", num_questions=3, max_followups=2,
                        focus=["ownership", "conflict or disagreement", "failure and learning", *profile.achievements[:2]]))
    rounds.append(Round(kind="company_fit", title="Company fit", num_questions=2, max_followups=1,
                        focus=fit_focus or ["motivation for this company and role"]))
    return rounds
