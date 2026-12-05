"""Thin wrapper around the Anthropic SDK: structured, validated, retried-once outputs."""
from __future__ import annotations

import os
from pathlib import Path
from typing import TypeVar

import anthropic
from dotenv import load_dotenv
from pydantic import BaseModel, ValidationError

load_dotenv()

T = TypeVar("T", bound=BaseModel)

DEFAULT_MODEL = "claude-opus-5-5"
PROMPTS_DIR = Path(__file__).parent / "prompts"


class StructuredOutputError(RuntimeError):
    """The model failed to return a valid structured output after one retry."""


def get_model() -> str:
    return os.environ.get("MOCK_INTERVIEWER_MODEL", DEFAULT_MODEL)


def load_prompt(name: str) -> str:
    return (PROMPTS_DIR / f"{name}.md").read_text(encoding="utf-8")


def structured(
    output_model: type[T],
    *,
    system: str,
    user: str,
    client: anthropic.Anthropic | None = None,
    max_tokens: int = 16000,
) -> T:
    """Call Claude and return a validated `output_model`; retry once on failure."""
    client = client or anthropic.Anthropic()
    last_error: Exception | None = None
    for _ in range(2):
        try:
            response = client.messages.parse(
                model=get_model(),
                max_tokens=max_tokens,
                system=system,
                messages=[{"role": "user", "content": user}],
                output_format=output_model,
            )
        except (ValidationError, ValueError) as e:
            last_error = e
            continue
        if response.parsed_output is not None:
            return response.parsed_output
        last_error = StructuredOutputError(f"no parsed output (stop_reason={response.stop_reason})")
    raise StructuredOutputError(f"{output_model.__name__}: {last_error}") from last_error
