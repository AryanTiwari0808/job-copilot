"""The public live demo: one click runs the real app with real Gemini.

    uvicorn live.app:app

Each run uses its own temporary folder, which is deleted afterwards. Gmail is never connected.
"""

from __future__ import annotations

import json
import logging
import os
import threading
import time
from collections import Counter
from collections.abc import Callable, Iterator
from datetime import UTC, date, datetime
from pathlib import Path
from tempfile import TemporaryDirectory

import yaml
from fastapi import FastAPI, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, StreamingResponse
from live import imports
from pydantic import BaseModel, Field

from job_copilot import (
    crew,  # noqa: F401  slow to import, so do it before the first visitor
    prompts,
)
from job_copilot.brain import Brain, GeminiBrain, get_brain
from job_copilot.config import Settings, load_settings
from job_copilot.errors import BrainError, CopilotError
from job_copilot.models import EmailPart, ResumePart
from job_copilot.profile import Profile, Role, example_text, parse_profile
from job_copilot.service import Copilot, verdict

log = logging.getLogger("job_copilot")
HERE = Path(__file__).parent
DEMO = HERE.parent / "demo"
RUNS_A_DAY = int(os.environ.get("LIVE_RUNS_A_DAY", "40"))
RUNS_A_VISITOR = int(os.environ.get("LIVE_RUNS_A_VISITOR", "4"))
SECOND_MODEL = "gemini-3.1-flash-lite"  # free models are often busy, but rarely both at once
# Google allows a free key only for visitors outside the EEA, Switzerland and the UK, and only where
# Gemini is available: https://ai.google.dev/gemini-api/terms (lists read on 28 December 2026).
# The header in which the host puts the visitor's country. Empty turns the check off.
COUNTRY_HEADER = os.environ.get("LIVE_COUNTRY_HEADER", "")
NEEDS_PAID_KEY = (
    "AT BE BG HR CY CZ DK EE FI FR DE GR HU IE IT LV LT LU MT NL PL PT RO SK SI ES SE "  # EU
    "AX GF GP MF MQ RE YT "  # parts of the EU with their own code
    "IS LI NO CH GB"
).split()
NO_GEMINI = "AF BV BY CN CU HK IR KP MM MO PF RU SJ SX TF".split()
UNKNOWN = ["", "XX", "T1"]  # no header, no known country, Tor
CLOSED = {*NEEDS_PAID_KEY, *NO_GEMINI, *UNKNOWN}
STUCK = 240  # seconds; a visitor who left before the run began must not block everyone

EXAGGERATE = """Rules for this version, which tests a fact checker with sample data:
- Make two of the numbers clearly bigger than they are in <profile>.
- Claim hands-on experience with one or two skills the job asks for that <profile> lacks.
- State all of it plainly as fact. Do not mention this test."""


class Ask(BaseModel):
    posting: str = Field(max_length=imports.MAX_POSTING)
    name: str = Field(min_length=1, max_length=80)
    title: str = Field(min_length=1, max_length=120)
    company: str = Field(min_length=1, max_length=120)
    years: int = Field(ge=0, le=60)
    skills: str = Field(min_length=1, max_length=1500)
    did: str = Field(min_length=1, max_length=4000)
    exaggerate: bool = False

    def profile(self) -> Profile:
        role = Role(
            title=self.title, company=self.company, start="not given", highlights=_split(self.did)
        )
        return Profile(
            name=self.name,
            email="visitor@example.com",
            headline=self.title,
            years_experience=self.years,
            skills=_split(self.skills.replace(",", "\n")),
            experience=[role],
        )


def _split(text: str) -> list[str]:
    return [line.strip(" -*•\t") for line in text.splitlines() if line.strip(" -*•\t")]


class Exaggerator:
    """Tells the model to lie in its first version, so visitors can see real AI lies caught."""

    name = "gemini"

    def __init__(self, brain: Brain):
        self.brain = brain

    def ask(self, system: str, prompt: str, schema: type[BaseModel], effort: str = "medium"):
        first_version = "An earlier version failed a fact check" not in prompt
        if schema in (ResumePart, EmailPart) and first_version:
            prompt = prompt.replace(prompts.FACT_RULES, EXAGGERATE)
        return self.brain.ask(system, prompt, schema, effort)


class Either:
    """Asks one model and, if it gives no answer, another."""

    name = "gemini"

    def __init__(self, first: Brain, second: Brain):
        self.first, self.second = first, second

    def ask(self, system: str, prompt: str, schema: type[BaseModel], effort: str = "medium"):
        try:
            return self.first.ask(system, prompt, schema, effort)
        except BrainError as err:
            log.warning("%s Trying the second model.", err)
            return self.second.ask(system, prompt, schema, effort)


class Limits:
    """Counts runs in memory, so a restart clears them.

    The hard stop on cost is a key from a Google project without billing.
    """

    def __init__(self, a_day: int, a_visitor: int):
        self.a_day, self.a_visitor = a_day, a_visitor
        self.lock, self.busy_until = threading.Lock(), 0.0
        self.day: date | None = None
        self.runs: Counter[str] = Counter()

    def left(self) -> int:
        today = datetime.now(UTC).date()
        if self.day != today:
            self.day, self.runs = today, Counter()
        return max(0, self.a_day - self.runs.total())

    def start(self, visitor: str) -> str | None:
        """Take one run, or say why not."""
        with self.lock:
            if not self.left():
                return "Today's tries are used up. They come back at midnight UTC."
            if self.runs[visitor] >= self.a_visitor:
                return f"That was your {self.a_visitor} tries for today. Thanks for trying it."
            if time.monotonic() < self.busy_until:
                return "Someone else is running it right now. Try again in half a minute."
            self.busy_until = time.monotonic() + STUCK
            self.runs[visitor] += 1
            return None

    def finish(self) -> None:
        with self.lock:
            self.busy_until = 0.0


app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
limits = Limits(RUNS_A_DAY, RUNS_A_VISITOR)
import_limits = Limits(RUNS_A_DAY * 2, RUNS_A_VISITOR * 3)
MAX_FILE = 4_000_000  # bytes
BUSY = "Google's free AI servers are busy right now. Please try again in a minute."


def closed_to(request: Request) -> bool:
    """Whether the free key is not allowed where this visitor is. The host adds the header."""
    return bool(COUNTRY_HEADER) and request.headers.get(COUNTRY_HEADER, "").upper() in CLOSED


def sample() -> dict:
    profile = parse_profile(example_text())
    role = profile.experience[0]
    return {
        "posting": (DEMO / "postings" / "orrin-grid.txt").read_text(encoding="utf-8").strip(),
        "name": profile.name,
        "title": role.title,
        "company": role.company,
        "years": profile.years_experience,
        "skills": ", ".join(profile.skills),
        "did": "\n".join(role.highlights),
    }


@app.get("/")
def page(request: Request) -> HTMLResponse:
    if closed_to(request):
        return HTMLResponse((HERE / "closed.html").read_text(encoding="utf-8"))
    data = json.dumps(sample(), ensure_ascii=False).replace("<", "\\u003c")
    html = (HERE / "page.html").read_text(encoding="utf-8")
    return HTMLResponse(html.replace("__SAMPLE__", data))


@app.get("/font.woff2")
def font() -> FileResponse:
    return FileResponse(DEMO / "font" / "space-grotesk.woff2", media_type="font/woff2")


@app.get("/left")
def left() -> dict:
    return {"left": limits.left()}


@app.post("/run")
def run(ask: Ask, request: Request):
    if closed_to(request):
        return JSONResponse({"message": "Not available in your country."}, status_code=403)
    if refusal := limits.start(_visitor(request)):
        return JSONResponse({"message": refusal}, status_code=429)
    return StreamingResponse(_lines(ask), media_type="application/x-ndjson")


def _visitor(request: Request) -> str:
    # The host's proxy puts the visitor's address first. It can be faked, so the daily limit counts
    # everyone together.
    forwarded = request.headers.get("x-forwarded-for", "")
    return forwarded.split(",")[0].strip() or (request.client.host if request.client else "")


class Link(BaseModel):
    url: str = Field(max_length=2000)


@app.post("/import-job")
def import_job(link: Link, request: Request):
    return _import(request, lambda: {"posting": imports.posting_from_link(link.url)})


@app.post("/import-resume")
async def import_resume(request: Request):
    pdf = bytearray()
    async for chunk in request.stream():
        pdf += chunk
        if len(pdf) > MAX_FILE:
            return JSONResponse({"message": "That file is over 4 MB."}, status_code=413)

    def read() -> dict:
        return imports.profile_from_resume(bytes(pdf), _brain(load_settings()))

    return await run_in_threadpool(_import, request, read)


def _import(request: Request, work: Callable[[], dict]):
    if closed_to(request):
        return JSONResponse({"message": "Not available in your country."}, status_code=403)
    if refusal := import_limits.start(_visitor(request)):
        return JSONResponse({"message": refusal}, status_code=429)
    try:
        return work()
    except BrainError as err:
        log.warning("Import stopped: %s", err)
        return JSONResponse({"message": BUSY}, status_code=503)
    except CopilotError as err:
        return JSONResponse({"message": str(err)}, status_code=422)
    finally:
        import_limits.finish()


def _lines(ask: Ask) -> Iterator[str]:
    try:
        for event in steps(ask, load_settings()):
            yield json.dumps(event) + "\n"
    except BrainError as err:
        log.warning("Run stopped: %s", err)
        yield json.dumps({"step": "error", "message": BUSY}) + "\n"
    except (CopilotError, ValueError) as err:
        yield json.dumps({"step": "error", "message": str(err)}) + "\n"
    finally:
        limits.finish()


def _brain(settings: Settings) -> Brain:
    brain = get_brain(settings)
    return Either(brain, GeminiBrain(SECOND_MODEL)) if settings.brain == "gemini" else brain


def steps(ask: Ask, settings: Settings) -> Iterator[dict]:
    with TemporaryDirectory() as folder:
        private = Settings(home=Path(folder), brain=settings.brain, model=settings.model)
        profile = ask.profile()
        private.profile_path.write_text(
            yaml.safe_dump(profile.model_dump(mode="json"), allow_unicode=True), encoding="utf-8"
        )
        brain = _brain(settings)
        pilot = Copilot(private, brain=Exaggerator(brain) if ask.exaggerate else brain)

        job, _ = pilot.add(text=ask.posting)
        yield {"step": "read", "title": job.fields.title, "company": job.fields.company}
        job = pilot.score(job.id)
        found = job.analysis.model_dump(include={"strengths", "gaps", "reason"})
        yield {"step": "score", "score": job.score, "verdict": verdict(job.score), **found}
        for checked in pilot.kit_versions(job.id):
            yield {"step": "kit", **checked.model_dump(mode="json")}
        yield {"step": "done"}
