"""The user's profile: the only source of facts a kit may claim."""

from __future__ import annotations

from datetime import date
from importlib.resources import files
from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from .errors import CopilotError


class _Strict(BaseModel):
    # A mistyped key should be reported, not silently dropped from every application.
    model_config = ConfigDict(extra="forbid", coerce_numbers_to_str=True)


class Role(_Strict):
    title: str
    company: str
    start: str = Field(description="YYYY or YYYY-MM")
    end: str | None = Field(default=None, description="YYYY or YYYY-MM; empty means current")
    highlights: list[str] = Field(min_length=1)

    @field_validator("start", "end", mode="before")
    @classmethod
    def _date_to_text(cls, value: object) -> object:
        return value.strftime("%Y-%m") if isinstance(value, date) else value

    def tenure_years(self, today: date) -> set[int]:
        """Whole years in the role, rounded down and up. Empty if the dates are free text."""
        start = _months(self.start)
        end = _months(self.end) if self.end else today.year * 12 + today.month - 1
        if start is None or end is None or end < start:
            return set()
        years = (end - start) / 12
        return {int(years), round(years)} - {0}


class Project(_Strict):
    name: str
    description: str
    url: str | None = None


class Preferences(_Strict):
    roles: list[str] = []
    locations: list[str] = []
    work_modes: list[str] = []
    min_salary: str | None = None
    notes: str | None = None


class Profile(_Strict):
    name: str
    email: str
    phone: str | None = None
    links: list[str] = []
    headline: str
    years_experience: int = Field(ge=0)
    skills: list[str] = Field(min_length=1)
    experience: list[Role] = []
    projects: list[Project] = []
    education: list[str] = []
    preferences: Preferences = Preferences()
    weekly_goal: int = Field(default=5, ge=1)

    def evidence(self) -> dict[str, str]:
        """Every claimable achievement by id. Bullets must cite one of these."""
        out: dict[str, str] = {}
        for i, role in enumerate(self.experience, 1):
            for j, highlight in enumerate(role.highlights, 1):
                out[f"E{i}.{j}"] = f"{highlight} ({role.title}, {role.company})"
        for i, project in enumerate(self.projects, 1):
            out[f"P{i}"] = f"{project.name}: {project.description}"
        return out


def _months(text: str) -> int | None:
    year, _, month = text.strip().partition("-")
    if not (year.isdigit() and len(year) == 4 and (not month or month.isdigit())):
        return None
    return int(year) * 12 + (int(month) if month else 1) - 1


def example_text() -> str:
    return (files("job_copilot") / "profile.example.yaml").read_text(encoding="utf-8")


def parse_profile(text: str, source: str = "profile.yaml") -> Profile:
    try:
        return Profile.model_validate(yaml.safe_load(text) or {})
    except yaml.YAMLError as err:
        raise CopilotError(f"{source} is not valid YAML: {err}") from err
    except ValidationError as err:
        lines = [f"  {'.'.join(map(str, e['loc']))}: {e['msg']}" for e in err.errors()]
        raise CopilotError(f"{source} needs fixing:\n" + "\n".join(lines)) from err


def load_profile(path: Path) -> Profile:
    if not path.exists():
        raise CopilotError(f"No profile at {path}. Run `copilot init`, then fill it in.")
    return parse_profile(path.read_text(encoding="utf-8"), str(path))
