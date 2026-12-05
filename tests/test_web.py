import threading
import time

import pytest
from fastapi.testclient import TestClient

from src.interview.models import (
    AnswerEvaluation, Exchange, QuestionRecord, Round, RoundResult, Session,
)
from src.parsers.models import JD, GapAnalysis, Profile
from src.web import app as web


def wait_for(client, job_id, status, timeout=5):
    end = time.time() + timeout
    while time.time() < end:
        s = client.get(f"/api/jobs/{job_id}").json()
        if s["status"] == status:
            return s
        time.sleep(0.02)
    raise AssertionError(f"never reached {status}: {s}")


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(web, "parse_jd", lambda t: JD(role="BE", company="Acme"))
    monkeypatch.setattr(web, "parse_resume_text", lambda t: Profile())
    monkeypatch.setattr(web, "parse_resume", lambda p: Profile())
    monkeypatch.setattr(web, "gap_analysis", lambda jd, p: GapAnalysis(matched_skills=[], missing_skills=[], weakest_areas=[]))
    monkeypatch.setattr(web, "research_company", lambda *a, **k: None)

    def fake_run(rounds, jd, profile, brief, ask, **kw):
        kw["on_round_start"](0, rounds[0])
        a1 = ask("Q1?")
        a2 = ask("Q2?")
        ev = AnswerEvaluation(correctness=4, depth=4, communication=4, ideal_answer="x")
        rec = QuestionRecord(exchanges=[Exchange(question="Q1?", answer=a1), Exchange(question="Q2?", answer=a2)], evaluation=ev)
        return Session(id="s1", company="Acme", role="BE", rounds=[RoundResult(round=rounds[0], questions=[rec])])

    monkeypatch.setattr(web, "run_interview", fake_run)
    return TestClient(web.create_app(tmp_path))


def start(client, **extra):
    return client.post("/api/jobs", data={"jd": "a job", "resume_text": "me", **extra})


def test_full_flow(client, tmp_path):
    job = start(client).json()
    s = wait_for(client, job["id"], "waiting_answer")
    assert s["question"] == "Q1?" and s["round_total"] >= 1 and s["round_title"]
    assert client.get(f"/api/jobs/{job['id']}/report").status_code == 409
    assert client.post(f"/api/jobs/{job['id']}/answer", json={"answer": "one"}).status_code == 200
    wait_for(client, job["id"], "waiting_answer")
    client.post(f"/api/jobs/{job['id']}/answer", json={"answer": "two"})
    wait_for(client, job["id"], "done")
    report = client.get(f"/api/jobs/{job['id']}/report").text
    assert "Scorecard" in report or "scorecard" in report
    assert "one" in report and "two" in report
    assert (tmp_path / "s1.md").exists()


def test_answer_rejected_when_not_waiting(client, monkeypatch):
    gate = threading.Event()
    monkeypatch.setattr(web, "parse_jd", lambda t: gate.wait(5) and JD(role="BE"))
    job = start(client).json()
    assert client.post(f"/api/jobs/{job['id']}/answer", json={"answer": "early"}).status_code == 409
    gate.set()


def test_validation_and_unknown_job(client):
    assert client.post("/api/jobs", data={"jd": " ", "resume_text": "x"}).status_code == 422
    assert client.post("/api/jobs", data={"jd": "x"}).status_code == 422
    assert client.get("/api/jobs/nope").status_code == 404
    assert client.post("/api/jobs/nope/answer", json={"answer": "a"}).status_code == 404


def test_pipeline_error_is_reported(client, monkeypatch):
    def boom(t):
        raise RuntimeError("bad jd")
    monkeypatch.setattr(web, "parse_jd", boom)
    s = wait_for(client, start(client).json()["id"], "error")
    assert "bad jd" in s["error"]


def test_upload_is_parsed_then_deleted(client, monkeypatch):
    seen = {}
    def fake_parse(path):
        seen["path"] = path
        seen["existed"] = path.exists()
        return Profile()
    monkeypatch.setattr(web, "parse_resume", fake_parse)
    r = client.post("/api/jobs", data={"jd": "x"}, files={"resume_file": ("cv.pdf", b"%PDF-1.4")})
    wait_for(client, r.json()["id"], "waiting_answer")
    assert seen["existed"] and seen["path"].suffix == ".pdf"
    assert not seen["path"].exists()


def test_oversized_upload_rejected(client):
    r = client.post("/api/jobs", data={"jd": "x"}, files={"resume_file": ("cv.txt", b"a" * (web.MAX_UPLOAD + 1))})
    assert r.status_code == 413


def test_index_served(client):
    r = client.get("/")
    assert r.status_code == 200 and "Mock Interviewer" in r.text
