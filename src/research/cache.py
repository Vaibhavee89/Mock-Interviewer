from __future__ import annotations

import re
from pathlib import Path

from src.research.models import CompanyBrief

CACHE_DIR = Path(".cache")


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-") or "unknown"


def cache_path(company: str, role: str, cache_dir: Path = CACHE_DIR) -> Path:
    return cache_dir / f"{slug(company)}--{slug(role)}.json"


def load_cached(company: str, role: str, cache_dir: Path = CACHE_DIR) -> CompanyBrief | None:
    path = cache_path(company, role, cache_dir)
    if not path.exists():
        return None
    try:
        return CompanyBrief.model_validate_json(path.read_text(encoding="utf-8"))
    except ValueError:
        return None  # corrupt or schema drift: treat as a miss


def save_cached(brief: CompanyBrief, cache_dir: Path = CACHE_DIR) -> Path:
    path = cache_path(brief.company, brief.role, cache_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(brief.model_dump_json(indent=2), encoding="utf-8")
    return path
