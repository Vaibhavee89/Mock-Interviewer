"""Company research: targeted web searches -> sourced CompanyBrief, cached on disk."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import anthropic

from src.llm import get_model, load_prompt, structured
from src.research.cache import CACHE_DIR, load_cached, save_cached
from src.research.models import CompanyBrief, Source, TopicNotes

WEB_SEARCH_TOOL = {"type": "web_search_20260209", "name": "web_search", "max_uses": 3}
MAX_CONTINUATIONS = 5


@dataclass(frozen=True)
class Topic:
    key: str
    focus: str


# 8 narrow searches rather than one broad one.
TOPICS: tuple[Topic, ...] = (
    Topic("overview", "What the company does, who its customers are, and its mission."),
    Topic("business_model", "How the company makes money, pricing, funding stage and key financials."),
    Topic("products", "Main products and services, and what was launched recently."),
    Topic("tech_stack", "Engineering tech stack: languages, frameworks, infrastructure. Check the careers page, engineering blog and job posts."),
    Topic("news", "News, funding, launches, layoffs or acquisitions from the last 6 months, with dates."),
    Topic("culture", "Company values, culture and engineering culture (careers page, handbook, employee reviews)."),
    Topic("role", "What the company looks for in this role: the job posting, team pages and expectations for this level."),
    Topic("interview", "The known interview process for this role and company, rounds, and typical questions candidates report."),
)


def _get(obj, name, default=None):
    return obj.get(name, default) if isinstance(obj, dict) else getattr(obj, name, default)


def extract_sources(content) -> list[Source]:
    """Collect unique source URLs from search-result blocks and text citations."""
    seen: dict[str, Source] = {}
    for block in content:
        btype = _get(block, "type")
        if btype == "web_search_tool_result":
            results = _get(block, "content")
            if isinstance(results, list):  # an error is an object, not a list
                for r in results:
                    url = _get(r, "url")
                    if url:
                        seen.setdefault(url, Source(url=url, title=_get(r, "title", "") or ""))
        elif btype == "text":
            for c in _get(block, "citations") or []:
                url = _get(c, "url")
                if url:
                    seen.setdefault(url, Source(url=url, title=_get(c, "title", "") or ""))
    return list(seen.values())


def search_topic(
    client: anthropic.Anthropic, company: str, role: str, topic: Topic
) -> TopicNotes:
    """Run one targeted search, resuming on pause_turn, and return notes + sources."""
    user = (
        f"Company: {company}\nRole being interviewed for: {role}\n"
        f"Today: {date.today().isoformat()}\nTopic: {topic.focus}"
    )
    messages: list[dict] = [{"role": "user", "content": user}]
    content: list = []
    for _ in range(MAX_CONTINUATIONS + 1):
        response = client.messages.create(
            model=get_model(),
            max_tokens=8000,
            system=load_prompt("research_topic"),
            tools=[WEB_SEARCH_TOOL],
            messages=messages,
        )
        content.extend(response.content)
        if response.stop_reason != "pause_turn":
            break
        messages = [
            {"role": "user", "content": user},
            {"role": "assistant", "content": list(content)},
        ]
    notes = "\n".join(_get(b, "text", "") for b in content if _get(b, "type") == "text").strip()
    return TopicNotes(topic=topic.key, notes=notes or "Nothing found.", sources=extract_sources(content))


def enforce_sources(brief: CompanyBrief, allowed_urls: set[str]) -> CompanyBrief:
    """Drop any source URL the searches never returned; claims left with none are unverified."""
    for claim in brief.all_claims():
        claim.sources = list(dict.fromkeys(u for u in claim.sources if u in allowed_urls))
    return brief


def synthesize(
    client: anthropic.Anthropic, company: str, role: str, findings: list[TopicNotes]
) -> CompanyBrief:
    all_sources = {s.url: s for f in findings for s in f.sources}
    notes = "\n\n".join(f"## {f.topic}\n{f.notes}" for f in findings)
    sources = "\n".join(f"- {s.url} ({s.title})" for s in all_sources.values())
    user = (
        f"Company: {company}\nRole: {role}\nToday: {date.today().isoformat()}\n\n"
        f"<notes>\n{notes}\n</notes>\n\n<sources>\n{sources or '(none)'}\n</sources>"
    )
    brief = structured(
        CompanyBrief, system=load_prompt("research_synthesis"), user=user, client=client
    )
    brief.company, brief.role = company, role
    return enforce_sources(brief, set(all_sources))


def research_company(
    company: str,
    role: str,
    *,
    client: anthropic.Anthropic | None = None,
    cache_dir: Path = CACHE_DIR,
    refresh: bool = False,
    max_workers: int = 4,
) -> CompanyBrief:
    """Return a sourced CompanyBrief, from cache when available."""
    if not refresh and (cached := load_cached(company, role, cache_dir)):
        return cached
    client = client or anthropic.Anthropic()
    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        findings = list(pool.map(lambda t: search_topic(client, company, role, t), TOPICS))
    brief = synthesize(client, company, role, findings)
    save_cached(brief, cache_dir)
    return brief
