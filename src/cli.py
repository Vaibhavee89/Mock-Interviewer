"""CLI: `uv run python -m src.cli run --jd jd.txt --resume resume.pdf`."""
from __future__ import annotations

import argparse
from pathlib import Path

from rich.console import Console
from rich.markdown import Markdown
from rich.panel import Panel

from src.interview import build_rounds, run_interview
from src.interview.session import SESSIONS_DIR
from src.parsers import gap_analysis, parse_jd, parse_resume
from src.report import build_report
from src.research import research_company

console = Console()


def run(args: argparse.Namespace) -> int:
    with console.status("Parsing JD and resume..."):
        jd = parse_jd(Path(args.jd).read_text(encoding="utf-8"))
        profile = parse_resume(args.resume)
        gaps = gap_analysis(jd, profile)
    company = args.company or jd.company
    brief = None
    if company and not args.no_research:
        with console.status(f"Researching {company}..."):
            brief = research_company(company, jd.role, refresh=args.refresh)
    elif not company:
        console.print("[yellow]No company found in the JD; skipping research (use --company).[/yellow]")

    rounds = build_rounds(jd, profile, brief, gaps)
    console.print(Panel("\n".join(f"{i}. {r.title}" for i, r in enumerate(rounds, 1)),
                        title=f"{jd.role} at {company or 'unknown'}: {len(rounds)} rounds"))

    def ask(question: str) -> str:
        console.print(f"\n[bold cyan]Interviewer:[/bold cyan] {question}")
        return console.input("[bold green]You:[/bold green] ")

    try:
        session = run_interview(rounds, jd, profile, brief, ask, directory=Path(args.sessions))
    except (KeyboardInterrupt, EOFError):
        console.print("\n[yellow]Interview stopped. Completed rounds were saved.[/yellow]")
        return 130
    session.company = session.company or company
    report = build_report(session, brief, gaps)
    path = Path(args.sessions) / f"{session.id}.md"
    path.write_text(report, encoding="utf-8")
    console.print(Markdown(report))
    console.print(f"\nReport saved to {path}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="mock-interviewer")
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("run", help="Run a full mock interview")
    p.add_argument("--jd", required=True, help="Path to a job description text file")
    p.add_argument("--resume", required=True, help="Path to a resume (.pdf or .txt)")
    p.add_argument("--company", help="Override the company from the JD")
    p.add_argument("--no-research", action="store_true", help="Skip web research")
    p.add_argument("--refresh", action="store_true", help="Ignore the cached company brief")
    p.add_argument("--sessions", default=str(SESSIONS_DIR), help="Where to save sessions")
    p.set_defaults(func=run)
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
