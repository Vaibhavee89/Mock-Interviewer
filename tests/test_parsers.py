from pathlib import Path
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from src import llm
from src.parsers import (
    JD, Profile, Project, WeakArea, gap_analysis, parse_jd, parse_resume, parse_resume_text,
)
from src.parsers.gap_analysis import normalize, split_skills

FIXTURES = Path(__file__).parent / "fixtures"


class FakeClient:
    """Stands in for anthropic.Anthropic; replays queued outputs from messages.parse."""

    def __init__(self, *outputs):
        self.outputs = list(outputs)
        self.calls = []
        self.messages = SimpleNamespace(parse=self._parse)

    def _parse(self, **kwargs):
        self.calls.append(kwargs)
        out = self.outputs.pop(0)
        if isinstance(out, Exception):
            raise out
        return SimpleNamespace(parsed_output=out, stop_reason="end_turn")


def make_jd(**kw):
    base = dict(role="Backend Engineer", must_have_skills=["Python", "PostgreSQL", "Kafka", "Kubernetes"],
                nice_to_have_skills=["Terraform"])
    return JD(**{**base, **kw})


def make_profile():
    return Profile(
        skills=["Python", "Postgres", "Docker"],
        projects=[Project(name="Tracker", tech=["FastAPI", "Redis", "Terraform"])],
    )


def weak3():
    return {"areas": [WeakArea(area=f"a{i}", reason="r", prep_tip="t") for i in range(3)]}


def weak_obj():
    from src.parsers.models import WeakAreas
    return WeakAreas(**weak3())


# --- structured() ---

def test_structured_returns_parsed_output():
    jd = make_jd()
    client = FakeClient(jd)
    assert llm.structured(JD, system="s", user="u", client=client) is jd
    assert client.calls[0]["output_format"] is JD


def test_structured_retries_once_on_validation_error():
    jd = make_jd()
    try:
        JD.model_validate({})
    except ValidationError as e:
        err = e
    client = FakeClient(err, jd)
    assert llm.structured(JD, system="s", user="u", client=client) is jd
    assert len(client.calls) == 2


def test_structured_gives_up_after_second_failure():
    client = FakeClient(None, None)
    with pytest.raises(llm.StructuredOutputError):
        llm.structured(JD, system="s", user="u", client=client)
    assert len(client.calls) == 2


# --- normalization / matching ---

def test_normalize_aliases():
    assert normalize("  Postgres ") == "postgresql"
    assert normalize("K8s") == "kubernetes"
    assert normalize("Node.js") == "nodejs"


def test_split_skills_uses_project_tech_and_aliases():
    matched, missing = split_skills(make_jd(), make_profile())
    assert matched == ["Python", "PostgreSQL", "Terraform"]  # Postgres alias; Terraform via project tech
    assert missing == ["Kafka", "Kubernetes"]


def test_split_skills_dedupes_across_must_and_nice():
    jd = make_jd(must_have_skills=["Python"], nice_to_have_skills=["python"])
    matched, _ = split_skills(jd, make_profile())
    assert matched == ["Python"]


# --- gap_analysis ---

def test_gap_analysis_combines_code_split_and_llm_weak_areas():
    client = FakeClient(weak_obj())
    result = gap_analysis(make_jd(), make_profile(), client=client)
    assert result.missing_skills == ["Kafka", "Kubernetes"]
    assert len(result.weakest_areas) == 3
    # missing skills are passed to the model
    assert "Kafka" in client.calls[0]["messages"][0]["content"]


def test_weak_areas_must_be_exactly_three():
    from src.parsers.models import WeakAreas
    with pytest.raises(ValidationError):
        WeakAreas(areas=[WeakArea(area="a", reason="r", prep_tip="t")])


# --- parse_jd / resume ---

def test_parse_jd_rejects_empty():
    with pytest.raises(ValueError):
        parse_jd("   ", client=FakeClient())


def test_parse_jd_sends_text_and_returns_model():
    text = (FIXTURES / "sample_jd.txt").read_text()
    jd = make_jd()
    client = FakeClient(jd)
    assert parse_jd(text, client=client) is jd
    assert "Acme Payments" in client.calls[0]["messages"][0]["content"]


def test_parse_resume_text_file():
    profile = make_profile()
    client = FakeClient(profile)
    assert parse_resume(FIXTURES / "sample_resume.txt", client=client) is profile
    assert "Order Tracker" in client.calls[0]["messages"][0]["content"]


def test_parse_resume_pdf(tmp_path):
    from pypdf import PdfWriter
    pdf = tmp_path / "cv.pdf"
    w = PdfWriter()
    w.add_blank_page(width=200, height=200)
    w.write(pdf)
    # blank page -> no extractable text -> clear error
    with pytest.raises(ValueError, match="No text"):
        parse_resume(pdf, client=FakeClient())


def test_parse_resume_missing_file():
    with pytest.raises(FileNotFoundError):
        parse_resume("nope.pdf", client=FakeClient())


def test_prompts_exist():
    for name in ("jd_parser", "resume_parser", "weak_areas"):
        assert llm.load_prompt(name).strip()
