"""Command line interface."""

from pathlib import Path
from typing import Annotated

import typer
from dotenv import load_dotenv

from copilot.brain import BrainError
from copilot.models import ProfileError
from copilot.orchestrator import Orchestrator

app = typer.Typer(no_args_is_help=True, help="AI Job Copilot. It drafts; you review and send.")
profile_app = typer.Typer(no_args_is_help=True, help="Your profile, the source of truth.")
app.add_typer(profile_app, name="profile")

ProfileFile = Annotated[Path, typer.Option("--file", help="Path to your profile.")]


@app.callback()
def main() -> None:
    load_dotenv(Path(".env"))


@profile_app.command("check")
def profile_check(file: ProfileFile = Path("profile.yaml")) -> None:
    """Load the profile and name anything missing or wrong."""
    try:
        profile = Orchestrator(profile_path=file).profile()
    except ProfileError as error:
        _fail(error.problems)
    typer.echo(
        f"Profile OK: {profile.name}, {profile.degree}, {profile.graduation_year}, "
        f"CGPA {profile.cgpa}, {len(profile.skills)} skills, {len(profile.projects)} projects"
    )


@app.command()
def demo(job_text: str, file: ProfileFile = Path("profile.yaml")) -> None:
    """Send one job through the demo crew, using the real LLM."""
    try:
        fit = Orchestrator(profile_path=file).demo(job_text)
    except ProfileError as error:
        _fail(error.problems)
    except BrainError as error:
        _fail([str(error)])
    typer.echo(f"{fit.score}/100: {fit.reason}")


@app.command()
def serve(port: int = 8000) -> None:
    """Run the local API, reachable from this computer only."""
    import uvicorn

    uvicorn.run("copilot.api:app", host="127.0.0.1", port=port)


def _fail(problems: list[str]) -> None:
    for problem in problems:
        typer.echo(f"- {problem}", err=True)
    raise typer.Exit(1)
