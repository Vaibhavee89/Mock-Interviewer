from __future__ import annotations

import re

import anthropic

from src.llm import load_prompt, structured
from src.parsers.models import JD, GapAnalysis, Profile, WeakAreas

_ALIASES = {
    "js": "javascript",
    "ts": "typescript",
    "k8s": "kubernetes",
    "postgres": "postgresql",
    "golang": "go",
    "py": "python",
    "node": "nodejs",
    "node.js": "nodejs",
    "reactjs": "react",
    "react.js": "react",
    "ml": "machine learning",
    "gcp": "google cloud",
}


def normalize(skill: str) -> str:
    s = re.sub(r"\s+", " ", skill.strip().lower())
    return _ALIASES.get(s, s)


def profile_skills(profile: Profile) -> set[str]:
    """Every skill the profile evidences: listed skills plus tech used in projects/jobs."""
    raw = list(profile.skills)
    for p in profile.projects:
        raw += p.tech
    for i in profile.internships:
        raw += i.tech
    return {normalize(s) for s in raw if s.strip()}


def split_skills(jd: JD, profile: Profile) -> tuple[list[str], list[str]]:
    """Deterministic matched/missing split over the JD's must-have and nice-to-have skills."""
    have = profile_skills(profile)
    matched: list[str] = []
    missing: list[str] = []
    seen: set[str] = set()
    for skill in [*jd.must_have_skills, *jd.nice_to_have_skills]:
        key = normalize(skill)
        if not key or key in seen:
            continue
        seen.add(key)
        (matched if key in have else missing).append(skill)
    return matched, missing


def gap_analysis(
    jd: JD, profile: Profile, client: anthropic.Anthropic | None = None
) -> GapAnalysis:
    """Matched skills, missing skills, and the 3 weakest areas to prep."""
    matched, missing = split_skills(jd, profile)
    user = (
        f"<jd>\n{jd.model_dump_json(indent=2)}\n</jd>\n"
        f"<profile>\n{profile.model_dump_json(indent=2)}\n</profile>\n"
        f"<missing_skills>\n{missing}\n</missing_skills>"
    )
    weak = structured(WeakAreas, system=load_prompt("weak_areas"), user=user, client=client)
    return GapAnalysis(matched_skills=matched, missing_skills=missing, weakest_areas=weak.areas)
