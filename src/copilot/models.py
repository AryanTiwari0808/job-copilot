"""Pydantic models shared across the app."""

from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from copilot.checker import find_placeholders


class ProfileError(Exception):
    """The profile is missing or invalid. `problems` has one line per issue."""

    def __init__(self, problems: list[str]):
        super().__init__("; ".join(problems))
        self.problems = problems


class _Strict(BaseModel):
    # Reject unknown keys, so a typo in profile.yaml is reported, not ignored.
    model_config = ConfigDict(extra="forbid")


class Project(_Strict):
    name: str
    stack: list[str] = []
    bullets: list[str] = Field(min_length=1)


class Internship(_Strict):
    company: str
    role: str
    bullets: list[str] = Field(min_length=1)


class Profile(_Strict):
    name: str
    degree: str
    college: str
    graduation_year: int = Field(ge=2000, le=2100)
    cgpa: float = Field(gt=0, le=10)
    skills: list[str] = Field(min_length=1)
    links: dict[str, str] = {}
    projects: list[Project] = Field(min_length=1)
    internship: Internship | None = None

    @classmethod
    def load(cls, path: Path) -> "Profile":
        """Load a profile, or raise ProfileError listing every problem."""
        if not path.exists():
            raise ProfileError([f"{path} not found. Copy profile.example.yaml to {path}."])
        text = path.read_text(encoding="utf-8")
        try:
            data = yaml.safe_load(text)
        except yaml.YAMLError as error:
            raise ProfileError([f"not valid YAML: {error}"]) from error

        problems = []
        profile = None
        try:
            profile = cls.model_validate(data)
        except ValidationError as error:
            for item in error.errors():
                field = ".".join(str(part) for part in item["loc"]) or "profile"
                problems.append(f"{field}: {item['msg']}")
        # Check parsed values, so brackets in YAML lists and comments don't count.
        for value in _strings(data):
            problems += [f"placeholder not filled in: {p}" for p in find_placeholders(value)]
        if problems or profile is None:
            raise ProfileError(problems)
        return profile


class DemoFit(BaseModel):
    """Output of the M0 demo crew. M2 replaces it with FitReport."""

    score: int = Field(ge=0, le=100)
    reason: str


def _strings(value) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        value = list(value.values())
    if isinstance(value, list):
        return [text for item in value for text in _strings(item)]
    return []
