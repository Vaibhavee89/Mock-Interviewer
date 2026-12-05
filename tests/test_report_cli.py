from src import cli
from src.interview.models import (
    AnswerEvaluation, Exchange, QuestionRecord, Round, RoundResult, Session,
)
from src.parsers.models import GapAnalysis, WeakArea
from src.report import build_report
from src.research.models import Claim, CompanyBrief


def make_session():
    rnd = Round(kind="technical", title="Technical", focus=["a"], num_questions=2)
    good = QuestionRecord(exchanges=[Exchange(question="Good Q?", answer="great")],
                          evaluation=AnswerEvaluation(correctness=5, depth=5, communication=5, ideal_answer="ok"))
    bad = QuestionRecord(
        exchanges=[Exchange(question="Bad Q?", answer=""), Exchange(question="Why?", answer="idk", is_follow_up=True)],
        evaluation=AnswerEvaluation(correctness=1, depth=1, communication=2, weaknesses=["no detail"],
                                    ideal_answer="Explain partitions."))
    return Session(id="abc", company="Acme", role="BE", rounds=[RoundResult(round=rnd, questions=[good, bad])])


def test_report_contents():
    brief = CompanyBrief(company="Acme", role="BE", what_they_do=Claim(text="Makes widgets", sources=["https://a.com"]),
                         business_model=Claim(text="Unclear"))
    gaps = GapAnalysis(matched_skills=[], missing_skills=["Kafka"],
                       weakest_areas=[WeakArea(area="Streaming", reason="JD needs it", prep_tip="Build a consumer")])
    md = build_report(make_session(), brief, gaps)
    assert "overall **3.2/5**" in md  # (5.0 + 1.33) / 2
    assert "(no answer)" in md and "Follow-up" in md
    assert "[1](https://a.com)" in md
    assert "Unclear *(unverified)*" in md
    assert "Explain partitions." in md.split("Answers to revisit")[1]
    assert "Good Q?" not in md.split("Answers to revisit")[1]
    assert "Build a consumer" in md


def test_report_without_brief_or_gaps():
    md = build_report(make_session())
    assert "Prep cheat sheet" in md and "company brief" not in md


def test_cli_run_end_to_end(tmp_path, monkeypatch):
    from src.parsers.models import JD, Profile
    jd_file = tmp_path / "jd.txt"
    jd_file.write_text("jd")
    monkeypatch.setattr(cli, "parse_jd", lambda t: JD(role="BE", company="Acme", must_have_skills=["Python"]))
    monkeypatch.setattr(cli, "parse_resume", lambda p: Profile())
    monkeypatch.setattr(cli, "gap_analysis", lambda jd, p: GapAnalysis(matched_skills=[], missing_skills=[], weakest_areas=[]))
    called = {}
    monkeypatch.setattr(cli, "research_company", lambda *a, **k: called.setdefault("r", True) and None)
    monkeypatch.setattr(cli, "run_interview", lambda *a, **k: make_session())
    monkeypatch.setattr(cli.console, "print", lambda *a, **k: None)
    rc = cli.main(["run", "--jd", str(jd_file), "--resume", "r.txt", "--sessions", str(tmp_path)])
    assert rc == 0 and called and (tmp_path / "abc.md").exists()
    called.clear()
    cli.main(["run", "--jd", str(jd_file), "--resume", "r.txt", "--no-research", "--sessions", str(tmp_path)])
    assert not called
