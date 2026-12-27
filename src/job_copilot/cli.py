"""The `copilot` command."""

from __future__ import annotations

import logging
import os
import subprocess
import sys
import tempfile
from importlib.resources import files
from pathlib import Path
from typing import Annotated, Literal

import click
import typer
import yaml
from pydantic import ValidationError
from rich.console import Console
from rich.markup import escape
from rich.panel import Panel
from rich.table import Table

from .config import load_settings
from .errors import CopilotError
from .models import CheckedKit, Job, Kit, Status, Today
from .profile import example_text
from .service import Copilot, verdict

app = typer.Typer(
    help="Add a job, score the fit, build a kit, save a Gmail draft, track it. Nothing is sent.",
    no_args_is_help=True,
    pretty_exceptions_show_locals=False,
)
out = Console()
err_out = Console(stderr=True)
JobId = Annotated[int, typer.Argument(help="Job number from `copilot list`")]


def main() -> None:
    logging.getLogger("crewai").setLevel(logging.CRITICAL)
    try:
        app()
    except CopilotError as err:
        err_out.print(f"[red]{escape(str(err))}[/red]")
        sys.exit(1)


def _pilot() -> Copilot:
    pilot = Copilot(interactive=True)
    if pilot.settings.brain == "demo":
        err_out.print("[yellow]Demo brain: keyword rules, not real analysis.[/yellow]")
    return pilot


@app.command()
def init() -> None:
    """Create profile.yaml for you to fill in."""
    settings = load_settings()
    if settings.profile_path.exists():
        raise CopilotError(f"{settings.profile_path} already exists; it was left as it is.")
    settings.home.mkdir(parents=True, exist_ok=True)
    settings.profile_path.write_text(example_text(), encoding="utf-8")
    out.print(f"Created {settings.profile_path}. Replace the example values with your own.")


@app.command()
def add(
    url: Annotated[str | None, typer.Argument(help="Link to the posting")] = None,
    paste: Annotated[bool, typer.Option("--paste", help="Read the posting from the input")] = False,
) -> None:
    """Add a job from a link, or paste its text (you can give the link as well)."""
    text = None
    if paste:
        if sys.stdin.isatty():
            end = "Ctrl+Z then Enter" if os.name == "nt" else "Ctrl+D"
            err_out.print(f"Paste the posting, then press Enter and {end}:")
        text = sys.stdin.read()
        if not text.strip():
            raise CopilotError("Nothing was pasted.")
    pilot = _pilot()
    with err_out.status("Reading the posting..."):
        job, is_new = pilot.add(url, text)
    if not is_new:
        out.print(f"[yellow]You already have this link as job {job.id}.[/yellow]")
    _print_job(job)


@app.command("list")
def list_jobs(
    sort: Annotated[Literal["id", "score", "deadline", "new"], typer.Option()] = "id",
    status: Annotated[Status | None, typer.Option(help="Only this status")] = None,
    min_score: Annotated[int | None, typer.Option(help="Only this score or better")] = None,
) -> None:
    """List your jobs."""
    jobs = _pilot().jobs(sort, status, min_score)
    if not jobs:
        out.print("No jobs here yet. Add one with `copilot add <link>`.")
        return
    table = Table("#", "Score", "Role", "Company", "Location", "Status", "Deadline")
    for job in jobs:
        f = job.fields
        twin = f" (like #{job.duplicate_of})" if job.duplicate_of else ""
        table.add_row(
            str(job.id),
            "-" if job.score is None else str(job.score),
            escape(f.title or "-") + twin,
            escape(f.company or "-"),
            escape(f.location or f.work_mode or "-"),
            job.status.value,
            str(f.deadline or "-"),
        )
    out.print(table)


@app.command()
def show(
    job_id: JobId,
    posting: Annotated[bool, typer.Option("--posting", help="Also print the full text")] = False,
) -> None:
    """Show one job with its score and history."""
    pilot = _pilot()
    job = pilot.store.get(job_id)
    _print_job(job)
    if job.analysis:
        _print_score(job)
    out.print("\n[bold]History[/bold]")
    for event in pilot.store.events(job_id):
        note = f": {escape(event.note)}" if event.note else ""
        out.print(f"  {event.at.astimezone():%Y-%m-%d %H:%M}  {event.status.value}{note}")
    if posting:
        out.print(Panel(escape(job.posting), title="Posting"))


@app.command()
def edit(
    job_id: JobId,
    title: Annotated[str | None, typer.Option()] = None,
    company: Annotated[str | None, typer.Option()] = None,
    location: Annotated[str | None, typer.Option()] = None,
    contact_name: Annotated[str | None, typer.Option()] = None,
    contact_email: Annotated[str | None, typer.Option()] = None,
    deadline: Annotated[str | None, typer.Option(help="YYYY-MM-DD")] = None,
) -> None:
    """Correct a field that was read wrongly. An empty value clears it."""
    given = {
        "title": title,
        "company": company,
        "location": location,
        "contact_name": contact_name,
        "contact_email": contact_email,
        "deadline": deadline,
    }
    changes = {k: v for k, v in given.items() if v is not None}
    if not changes:
        raise CopilotError("Name at least one field, for example --company 'Acme'.")
    for key in changes.keys() - {"title", "company"}:
        changes[key] = changes[key] or None
    _print_job(_pilot().edit(job_id, changes))


@app.command()
def score(job_id: JobId) -> None:
    """Score how well a job fits your profile."""
    pilot = _pilot()
    with err_out.status("Comparing the job with your profile..."):
        job = pilot.score(job_id)
    out.print(f"[bold]{escape(job.label)}[/bold]")
    _print_score(job)


@app.command()
def kit(
    job_id: JobId,
    show: Annotated[bool, typer.Option("--show", help="Print the saved kit")] = False,
    edit: Annotated[bool, typer.Option("--edit", help="Edit the saved kit")] = False,
) -> None:
    """Write the summary, bullets and email for a job, then check the facts."""
    pilot = _pilot()
    if edit:
        checked = pilot.save_kit(job_id, _edit_kit(pilot.get_kit(job_id).kit))
    elif show:
        checked = pilot.get_kit(job_id)
    else:
        with err_out.status("Writing and checking the kit..."):
            checked = pilot.make_kit(job_id)
    _print_kit(checked)
    if checked.errors:
        out.print(f"\nFix the errors with `copilot kit {job_id} --edit`.")
    else:
        out.print(f"\nRead it through, then `copilot draft {job_id}`.")


@app.command()
def draft(
    job_id: JobId,
    to: Annotated[str | None, typer.Option(help="Recipient, if the posting has none")] = None,
    dry_run: Annotated[bool, typer.Option("--dry-run", help="Print it, contact no one")] = False,
    force: Annotated[bool, typer.Option("--force", help="Ignore fact-check errors")] = False,
    again: Annotated[bool, typer.Option("--again", help="Create another draft")] = False,
) -> None:
    """Save the email as a Gmail draft. It is never sent for you."""
    pilot = _pilot()
    message = pilot.preview(job_id, to)
    if dry_run:
        _print_message(message)
        return
    pilot.draft(job_id, to, force, again)
    out.print(f"Draft saved for {message['To'] or 'no recipient yet'}. Nothing was sent.")
    out.print(f"Open Gmail, review it, press Send, then run `copilot status {job_id} applied`.")


@app.command()
def check(
    url: Annotated[str | None, typer.Argument(help="Also time this job link")] = None,
) -> None:
    """Find out what is slow: your connection, a job site, or the AI model."""
    from .check import run_checks

    slow = False
    for name, seconds, problem in run_checks(load_settings(), url):
        color = "red" if problem else "yellow" if seconds > 15 else "green"
        slow = slow or bool(problem) or seconds > 15
        out.print(f"[{color}]{seconds:6.1f}s[/{color}]  {escape(name)}  {escape(problem or 'ok')}")
    out.print("Something above is slow or failing." if slow else "Everything looks healthy.")


@app.command("gmail-login")
def gmail_login() -> None:
    """Connect Gmail in your browser."""
    from .gmail import credentials

    credentials(load_settings(), interactive=True)
    out.print("Gmail is connected.")


@app.command()
def status(
    job_id: JobId,
    new_status: Annotated[Status, typer.Argument(help="Where the application stands")],
    note: Annotated[str | None, typer.Option(help="Kept in the job's history")] = None,
) -> None:
    """Record where an application stands."""
    job = _pilot().set_status(job_id, new_status, note)
    out.print(f"{escape(job.label)} is now [bold]{job.status.value}[/bold].")


@app.command()
def today() -> None:
    """What to do next, and your count for the week."""
    _print_today(_pilot().today())


@app.command()
def serve(port: Annotated[int, typer.Option()] = 8000) -> None:
    """Run the HTTP API on this computer. Docs are at /docs."""
    import uvicorn

    from .api import create_app

    uvicorn.run(create_app(), host="127.0.0.1", port=port)


@app.command()
def ui(port: Annotated[int, typer.Option()] = 8501) -> None:
    """Open the tracker page in your browser."""
    page = Path(__file__).with_name("dashboard.py")
    command = [sys.executable, "-m", "streamlit", "run", str(page)]
    options = [f"--server.port={port}", "--server.address=127.0.0.1"]
    options += ["--browser.gatherUsageStats=false"]
    raise typer.Exit(subprocess.call([*command, *options]))


@app.command()
def demo() -> None:
    """Run the whole loop offline on a made-up job. Touches none of your files."""
    from .config import Settings

    with tempfile.TemporaryDirectory() as folder:
        pilot = Copilot(Settings(home=Path(folder), brain="demo", model="demo"))
        pilot.settings.profile_path.write_text(example_text(), encoding="utf-8")
        posting = (files("job_copilot") / "sample_job.txt").read_text(encoding="utf-8")
        out.print("[yellow]Made-up person, made-up job, keyword rules instead of AI.[/yellow]")
        out.rule("1. copilot add")
        job, _ = pilot.add(text=posting)
        _print_job(job)
        out.rule("2. copilot score 1")
        _print_score(pilot.score(job.id))
        out.rule("3. copilot kit 1")
        _print_kit(pilot.make_kit(job.id))
        out.rule("4. copilot draft 1 --dry-run")
        _print_message(pilot.preview(job.id))
        out.rule("5. copilot today")
        _print_today(pilot.today())


# --- Printing ---------------------------------------------------------------


def _print_job(job: Job) -> None:
    f = job.fields
    out.print(f"\n[bold]#{job.id} {escape(job.label)}[/bold]  ({job.status.value})")
    if job.duplicate_of:
        out.print(f"[yellow]Looks like a duplicate of job {job.duplicate_of}.[/yellow]")
    rows = {
        "Where": ", ".join(x for x in (f.location, f.work_mode) if x),
        "Pay": f.salary,
        "Years": f.min_years and f"{f.min_years}+",
        "Must have": ", ".join(f.required_skills),
        "Nice to have": ", ".join(f.nice_skills),
        "Contact": ", ".join(x for x in (f.contact_name, f.contact_email) if x),
        "Deadline": f.deadline,
        "Link": job.url,
        "Summary": f.summary,
    }
    for name, value in rows.items():
        if value:
            out.print(f"  [dim]{name}:[/dim] {escape(str(value))}")


def _print_score(job: Job) -> None:
    a = job.analysis
    out.print(f"\nScore [bold]{job.score}[/bold]: {verdict(job.score)}")
    out.print(f"  Skills {a.skills} · Experience {a.experience} · Preferences {a.preferences}")
    out.print(f"  {escape(a.reason)}")
    for text in a.strengths:
        out.print(f"  [green]+[/green] {escape(text)}")
    for text in a.gaps:
        out.print(f"  [red]-[/red] {escape(text)}")


def _print_kit(checked: CheckedKit) -> None:
    kit = checked.kit
    out.print(Panel(escape(kit.summary), title="Resume summary"))
    bullets = "\n".join(f"• {escape(b.text)} [dim]({escape(b.source)})[/dim]" for b in kit.bullets)
    out.print(Panel(bullets, title="Resume bullets"))
    out.print(Panel(escape(kit.body), title=f"Email: {escape(kit.subject)}"))
    if not checked.issues:
        out.print("[green]Fact check passed.[/green]")
    for issue in checked.issues:
        color = "red" if issue.level == "error" else "yellow"
        text = f"{issue.level}: {issue.where} {issue.message}"
        out.print(f"[{color}]{escape(text)}[/{color}]")


def _print_message(message) -> None:
    out.print(f"To: {escape(message['To'] or '(none)')}\nSubject: {escape(message['Subject'])}\n")
    out.print(escape(message.get_content()))


def _print_today(plan: Today) -> None:
    week = plan.week
    out.print(f"This week: [bold]{week.applied} of {week.goal}[/bold] applied, {week.added} added")
    if not plan.items:
        out.print("Nothing waiting. Add a job with `copilot add <link>`.")
        return
    table = Table("#", "Job", "Next step", "Command")
    for item in plan.items:
        table.add_row(str(item.job_id), escape(item.label), escape(item.action), item.command)
    out.print(table)


def _edit_kit(kit: Kit) -> Kit:
    text = yaml.safe_dump(kit.model_dump(), sort_keys=False, allow_unicode=True, width=90)
    # Show the email as a readable block instead of one quoted line.
    head = yaml.safe_dump(kit.model_dump(exclude={"body"}), sort_keys=False, allow_unicode=True)
    block = "body: |-\n" + "".join(f"  {line}\n" for line in kit.body.splitlines())
    if yaml.safe_load(head + block) == kit.model_dump():
        text = head + block
    edited = click.edit(text, extension=".yaml")
    if edited is None:
        raise CopilotError("Nothing was changed.")
    try:
        return Kit.model_validate(yaml.safe_load(edited))
    except (yaml.YAMLError, ValidationError) as err:
        raise CopilotError(f"The edited kit could not be read, so nothing changed: {err}") from err


if __name__ == "__main__":
    main()
