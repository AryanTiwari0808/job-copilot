"""Time the steps a command depends on, one at a time, to find the slow one."""

from __future__ import annotations

import socket
import time
from collections.abc import Callable, Iterator
from dataclasses import replace

from pydantic import BaseModel

from . import intake
from .brain import GEMINI_FALLBACKS, GeminiBrain, get_brain
from .config import Settings
from .demo import DemoBrain
from .errors import CopilotError

HOSTS = {"gemini": "generativelanguage.googleapis.com", "claude": "api.anthropic.com"}


class _Reply(BaseModel):
    word: str


def run_checks(settings: Settings, url: str | None) -> Iterator[tuple[str, float, str | None]]:
    """Yield (step, seconds, problem or None) as each step finishes."""
    host = HOSTS.get(settings.brain, HOSTS["gemini"])
    for name, family in (("IPv4", socket.AF_INET), ("IPv6", socket.AF_INET6)):
        yield _timed(f"Connect to {host} over {name}", _connect, host, family)
    if url:
        yield _timed("Download the job page", intake.fetch, url)
    yield _timed("Load CrewAI", _load_crewai)
    for effort in ("low", "medium"):
        yield _timed(f"Ask {settings.model}, {effort} effort", _ask, settings, effort)
    others = [m for m in GEMINI_FALLBACKS if m != settings.model][:2]
    for model in others if settings.brain == "gemini" else []:
        fallback = replace(settings, model=model)
        yield _timed(f"Ask {model} (a fallback), low effort", _ask, fallback, "low")


def _timed(name: str, step: Callable, *args: object) -> tuple[str, float, str | None]:
    start, problem = time.perf_counter(), None
    try:
        step(*args)
    except (CopilotError, OSError) as err:
        problem = str(err)
    return name, time.perf_counter() - start, problem


def _connect(host: str, family: socket.AddressFamily) -> None:
    address = socket.getaddrinfo(host, 443, family, socket.SOCK_STREAM)[0][4]
    with socket.socket(family, socket.SOCK_STREAM) as connection:
        connection.settimeout(10)
        connection.connect(address)


def _load_crewai() -> None:
    from . import crew  # noqa: F401


def _ask(settings: Settings, effort: str) -> None:
    brain = get_brain(settings)
    if isinstance(brain, GeminiBrain):
        brain.fallbacks = []  # time this model, not its stand-ins
    if not isinstance(brain, DemoBrain):
        brain.ask("You are a connection test.", "Reply with the word ready.", _Reply, effort)
