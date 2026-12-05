"""Markdown scorecard + prep cheat sheet. Deterministic: no LLM calls."""
from __future__ import annotations

from src.interview.models import Session
from src.parsers.models import GapAnalysis
from src.research.models import Claim, CompanyBrief

LOW_SCORE = 3.0


def _fmt(score: float | None) -> str:
    return "n/a" if score is None else f"{score:.1f}/5"


def _claim(c: Claim) -> str:
    if not c.verified:
        return f"- {c.text} *(unverified)*"
    return f"- {c.text} " + " ".join(f"[{i}]({u})" for i, u in enumerate(c.sources, 1))


def scorecard(session: Session) -> str:
    lines = [
        f"# Mock interview scorecard: {session.role} at {session.company or 'unknown company'}",
        f"Session `{session.id}` · overall **{_fmt(session.score)}**",
        "",
        "| Round | Score |", "|---|---|",
        *[f"| {r.round.title} | {_fmt(r.score)} |" for r in session.rounds],
    ]
    for r in session.rounds:
        lines += ["", f"## {r.round.title} ({_fmt(r.score)})"]
        for n, q in enumerate(r.questions, 1):
            ev = q.evaluation
            head = q.exchanges[0].question if q.exchanges else "(no question)"
            lines += ["", f"### Q{n}. {head}"]
            if ev:
                lines.append(
                    f"Correctness {ev.correctness} · Depth {ev.depth} · Communication {ev.communication}"
                    f" → **{ev.overall:.1f}**"
                )
            for e in q.exchanges:
                label = "Follow-up" if e.is_follow_up else "Question"
                lines.append(f"- **{label}:** {e.question}\n  - *Your answer:* {e.answer.strip() or '(no answer)'}")
            if ev:
                lines += [f"- Strengths: {s}" for s in ev.strengths]
                lines += [f"- Weakness: {w}" for w in ev.weaknesses]
                lines.append(f"- *Ideal answer:* {ev.ideal_answer}")
    return "\n".join(lines)


def cheat_sheet(session: Session, brief: CompanyBrief | None, gaps: GapAnalysis | None) -> str:
    lines = ["# Prep cheat sheet"]
    if gaps:
        lines += ["", "## Weakest areas to prep"]
        lines += [f"{i}. **{w.area}**: {w.reason} *Prep:* {w.prep_tip}" for i, w in enumerate(gaps.weakest_areas, 1)]
        if gaps.missing_skills:
            lines.append(f"\nMissing skills: {', '.join(gaps.missing_skills)}")
    lines += ["", "## Answers to revisit"]
    revisit = [
        (q.evaluation.overall, q) for r in session.rounds for q in r.questions
        if q.evaluation and q.evaluation.overall < LOW_SCORE
    ]
    if revisit:
        for score, q in sorted(revisit, key=lambda t: t[0]):
            lines.append(f"- **{q.exchanges[0].question}** ({score:.1f}/5): {q.evaluation.ideal_answer}")
    else:
        lines.append("- None scored below 3.0.")
    if brief:
        lines += ["", f"## {brief.company}: company brief", "", "**What they do**", _claim(brief.what_they_do),
                  "", "**Business model**", _claim(brief.business_model)]
        for title, claims in [
            ("Products", brief.products), ("Tech stack", brief.tech_stack),
            ("Recent news", brief.recent_news), ("Culture and values", brief.culture_values),
            ("Role expectations", brief.role_expectations), ("Interview process", brief.interview_process),
            ("Reported questions", brief.typical_questions), ("Red flags", brief.red_flags),
        ]:
            if claims:
                lines += ["", f"**{title}**", *[_claim(c) for c in claims]]
        if (n := len(brief.unverified_claims())):
            lines += ["", f"*{n} claim(s) above could not be sourced and are marked unverified.*"]
    return "\n".join(lines)


def build_report(session: Session, brief: CompanyBrief | None = None, gaps: GapAnalysis | None = None) -> str:
    return scorecard(session) + "\n\n---\n\n" + cheat_sheet(session, brief, gaps) + "\n"
