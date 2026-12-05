from __future__ import annotations

import anthropic

from src.llm import load_prompt, structured
from src.parsers.models import JD


def parse_jd(text: str, client: anthropic.Anthropic | None = None) -> JD:
    """Parse raw job-description text into a `JD`."""
    if not text.strip():
        raise ValueError("Job description is empty")
    return structured(
        JD,
        system=load_prompt("jd_parser"),
        user=f"<job_description>\n{text}\n</job_description>",
        client=client,
    )
