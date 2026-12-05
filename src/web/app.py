"""FastAPI backend. Each interview runs in a worker thread; `ask` blocks on the web answer."""
from __future__ import annotations

import queue
import tempfile
import threading
import uuid
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, PlainTextResponse
from pydantic import BaseModel

from src.interview import build_rounds, run_interview
from src.interview.session import SESSIONS_DIR
from src.parsers import gap_analysis, parse_jd, parse_resume, parse_resume_text
from src.report import build_report
from src.research import research_company

STATIC = Path(__file__).parent / "static"
MAX_UPLOAD = 5 * 1024 * 1024
ANSWER_TIMEOUT = 30 * 60  # abandon a session nobody is answering


class AnswerIn(BaseModel):
    answer: str


class Job:
    def __init__(self) -> None:
        self.id = uuid.uuid4().hex[:12]
        self.status = "preparing"  # preparing | waiting_answer | thinking | done | error
        self.detail = "Parsing JD and resume"
        self.question: str | None = None
        self.round_title = ""
        self.round_index = 0
        self.round_total = 0
        self.report = ""
        self.error = ""
        self.answers: queue.Queue[str] = queue.Queue()
        self.lock = threading.Lock()

    def view(self) -> dict:
        return {
            "id": self.id, "status": self.status, "detail": self.detail, "question": self.question,
            "round_title": self.round_title, "round_index": self.round_index,
            "round_total": self.round_total, "error": self.error,
        }


def _work(job: Job, jd_text: str, resume_text: str | None, resume_path: Path | None,
          company: str, research: bool, sessions_dir: Path) -> None:
    try:
        jd = parse_jd(jd_text)
        if resume_path:
            try:
                profile = parse_resume(resume_path)
            finally:
                resume_path.unlink(missing_ok=True)  # never keep uploaded resumes around
        else:
            profile = parse_resume_text(resume_text or "")
        gaps = gap_analysis(jd, profile)
        company = company or jd.company
        brief = None
        if company and research:
            job.detail = f"Researching {company}"
            brief = research_company(company, jd.role)
        rounds = build_rounds(jd, profile, brief, gaps)
        job.round_total = len(rounds)

        def on_round(i: int, rnd) -> None:
            job.round_index, job.round_title = i + 1, rnd.title

        def ask(question: str) -> str:
            job.question, job.status, job.detail = question, "waiting_answer", ""
            try:
                return job.answers.get(timeout=ANSWER_TIMEOUT)
            except queue.Empty:
                raise TimeoutError("No answer received; session abandoned") from None

        job.status = "thinking"
        session = run_interview(rounds, jd, profile, brief, ask, directory=sessions_dir, on_round_start=on_round)
        session.company = session.company or company
        job.report = build_report(session, brief, gaps)
        (sessions_dir / f"{session.id}.md").write_text(job.report, encoding="utf-8")
        job.question, job.status = None, "done"
    except Exception as e:  # surfaced to the UI instead of dying silently in the thread
        job.status, job.question, job.error = "error", None, f"{type(e).__name__}: {e}"
    finally:
        if resume_path:
            resume_path.unlink(missing_ok=True)  # also covers failures before parsing


def create_app(sessions_dir: Path = SESSIONS_DIR) -> FastAPI:
    app = FastAPI(title="Mock Interviewer")
    jobs: dict[str, Job] = {}
    sessions_dir.mkdir(parents=True, exist_ok=True)

    def get_job(job_id: str) -> Job:
        if job_id not in jobs:
            raise HTTPException(404, "Unknown job")
        return jobs[job_id]

    @app.get("/")
    def index() -> FileResponse:
        return FileResponse(STATIC / "index.html")

    @app.post("/api/jobs", status_code=201)
    async def start(
        jd: str = Form(...), company: str = Form(""), research: bool = Form(True),
        resume_text: str = Form(""), resume_file: UploadFile | None = File(None),
    ) -> dict:
        if not jd.strip():
            raise HTTPException(422, "Job description is required")
        resume_path = None
        if resume_file is not None and resume_file.filename:
            data = await resume_file.read(MAX_UPLOAD + 1)
            if len(data) > MAX_UPLOAD:
                raise HTTPException(413, "Resume too large (5 MB max)")
            suffix = ".pdf" if resume_file.filename.lower().endswith(".pdf") else ".txt"
            with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as f:
                f.write(data)
            resume_path = Path(f.name)
        elif not resume_text.strip():
            raise HTTPException(422, "Provide a resume file or pasted resume text")
        job = Job()
        jobs[job.id] = job
        threading.Thread(
            target=_work, daemon=True,
            args=(job, jd, resume_text, resume_path, company.strip(), research, sessions_dir),
        ).start()
        return job.view()

    @app.get("/api/jobs/{job_id}")
    def status(job_id: str) -> dict:
        return get_job(job_id).view()

    @app.post("/api/jobs/{job_id}/answer")
    def answer(job_id: str, body: AnswerIn) -> dict:
        job = get_job(job_id)
        with job.lock:  # first answer wins; prevents double-submit
            if job.status != "waiting_answer":
                raise HTTPException(409, "Not waiting for an answer")
            job.status, job.detail, job.question = "thinking", "Interviewer is thinking", None
        job.answers.put(body.answer)
        return job.view()

    @app.get("/api/jobs/{job_id}/report", response_class=PlainTextResponse)
    def report(job_id: str) -> str:
        job = get_job(job_id)
        if job.status != "done":
            raise HTTPException(409, "Report not ready")
        return job.report

    return app


app = create_app()
