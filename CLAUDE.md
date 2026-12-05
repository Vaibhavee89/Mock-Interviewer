# Mock Interviewer
Python 3.11+, uv, Anthropic SDK. CLI first (rich), then FastAPI + simple web UI.

## Architecture
src/
  parsers/    jd_parser.py, resume_parser.py   -> pydantic models
  research/   company_researcher.py            -> uses Claude web search tool, returns CompanyBrief
  interview/  rounds.py, interviewer.py, evaluator.py
  report/     report.py                        -> markdown scorecard + cheat sheet
  prompts/    *.md                             -> all prompts live here
  cli.py
tests/

## Rules
- All LLM outputs are structured (pydantic), validated, and retried once on failure.
- Every company claim in the brief must carry a source URL. If it can't be sourced, mark it "unverified".
- Interviewer asks ONE question at a time and follows up on weak/vague answers.
- Keep prompts in src/prompts/*.md, not inline strings.
- Never commit .env or resumes. Sessions saved to ./sessions/ (gitignored).
- Run `uv run pytest` before saying a task is done.
- Check current Claude API docs for the web search tool name/params before using it.
