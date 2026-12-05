# Mock Interviewer

A round-specific mock interviewer. Give it a job description and your resume and it will:

1. Parse both and work out which required skills your resume doesn't evidence (your 3 weakest areas).
2. Research the company on the web. Every claim in the brief carries a source URL, or is marked *unverified*.
3. Interview you round by round (intro, technical, gap deep-dive, behavioral, company fit), asking **one question at a time** and following up on weak or vague answers.
4. Score each answer and produce a Markdown scorecard plus a prep cheat sheet.

All LLM outputs are structured (pydantic), validated, and retried once on failure.

## Setup

Requires Python 3.11+ and [uv](https://docs.astral.sh/uv/).

```bash
uv sync
echo "ANTHROPIC_API_KEY=your-key" > .env
```

Optional: set `MOCK_INTERVIEWER_MODEL` in `.env` to override the default model (`claude-opus-5-5`).

`.env`, resumes and `sessions/` are gitignored. Don't commit them.

## Usage

### CLI

```bash
uv run python -m src.cli run --jd path/to/jd.txt --resume path/to/resume.pdf
```

| Flag | Meaning |
|---|---|
| `--jd` | Job description, plain text file (required) |
| `--resume` | Resume, `.pdf` or `.txt` (required) |
| `--company` | Override the company named in the JD |
| `--no-research` | Skip web research |
| `--refresh` | Ignore the cached company brief |
| `--sessions` | Where to save sessions (default `./sessions`) |

Answer each question at the prompt. Ctrl-C stops the interview; rounds already finished are saved. At the end the report is printed and saved to `sessions/<id>.md`.

### Web UI

```bash
uv run uvicorn src.web.app:app
```

Open http://127.0.0.1:8000, paste the JD, upload or paste your resume, and start. The report appears when the interview ends and is also saved to `sessions/<id>.md`.

API, if you want to script it:

| Endpoint | Purpose |
|---|---|
| `POST /api/jobs` | Start (form fields: `jd`, `resume_file` or `resume_text`, `company`, `research`) |
| `GET /api/jobs/{id}` | Status, current question, round progress |
| `POST /api/jobs/{id}/answer` | Submit an answer (`{"answer": "..."}`) |
| `GET /api/jobs/{id}/report` | Markdown report once done |

Notes: interviews are held in server memory, so restarting the server loses one in progress (finished rounds are still saved to `sessions/`). There is no authentication, so keep it on localhost.

## Project layout

```
src/
  llm.py        structured, validated, retried-once Claude calls
  parsers/      JD + resume parsing, gap analysis
  research/     company research via Claude web search, cached in .cache/
  interview/    rounds, interviewer, evaluator, session runner
  report/       Markdown scorecard + cheat sheet
  prompts/      all prompts (*.md)
  web/          FastAPI app + static page
  cli.py
tests/
```

## Tests

```bash
uv run pytest
```

Tests mock the Anthropic client and web search, so they run offline and don't need an API key.
