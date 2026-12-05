from __future__ import annotations

from pathlib import Path

import anthropic
from pypdf import PdfReader

from src.llm import load_prompt, structured
from src.parsers.models import Profile


def extract_text(source: str | Path) -> str:
    """Read resume text from a PDF or plain-text/markdown file."""
    path = Path(source)
    if not path.exists():
        raise FileNotFoundError(path)
    if path.suffix.lower() == ".pdf":
        reader = PdfReader(str(path))
        return "\n".join(page.extract_text() or "" for page in reader.pages).strip()
    return path.read_text(encoding="utf-8").strip()


def parse_resume(source: str | Path, client: anthropic.Anthropic | None = None) -> Profile:
    """Parse a resume file (PDF or text) into a `Profile`."""
    text = extract_text(source)
    if not text:
        raise ValueError(f"No text could be extracted from {source} (scanned PDF?)")
    return parse_resume_text(text, client=client)


def parse_resume_text(text: str, client: anthropic.Anthropic | None = None) -> Profile:
    return structured(
        Profile,
        system=load_prompt("resume_parser"),
        user=f"<resume>\n{text}\n</resume>",
        client=client,
    )
