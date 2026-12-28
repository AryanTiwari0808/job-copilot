"""Every data shape that crosses a module boundary."""

from __future__ import annotations

from datetime import date, datetime
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, Field, field_validator

# --- Job -------------------------------------------------------------------


class JobFields(BaseModel):
    """What the Brain extracts from a posting."""

    title: str = Field(description="Job title as written, or an empty string if not stated")
    company: str = Field(description="Hiring company, or an empty string if not stated")
    location: str | None = Field(default=None, description="Location as written")
    work_mode: Literal["remote", "hybrid", "onsite"] | None = Field(
        default=None, description="Only when the posting says so"
    )
    salary: str | None = Field(default=None, description="Pay as written, with currency")
    min_years: int | None = Field(default=None, description="Minimum years of experience asked for")
    required_skills: list[str] = Field(
        default_factory=list, description="Short names of must-have skills, e.g. 'Python'"
    )
    nice_skills: list[str] = Field(
        default_factory=list, description="Short names of nice-to-have skills"
    )
    contact_name: str | None = Field(default=None, description="Named recruiter or hiring manager")
    contact_email: str | None = Field(default=None, description="Address to apply to, verbatim")
    deadline: date | None = Field(default=None, description="Application deadline, if a full date")
    summary: str = Field(default="", description="Two plain sentences on what the job is")


class Status(StrEnum):
    SAVED = "saved"
    SCORED = "scored"
    KIT_READY = "kit_ready"
    DRAFTED = "drafted"
    APPLIED = "applied"
    INTERVIEWING = "interviewing"
    OFFER = "offer"
    REJECTED = "rejected"
    CLOSED = "closed"


# The tool moves a job along these by itself, and only forward. The rest are set by the user.
AUTO_ORDER = [Status.SAVED, Status.SCORED, Status.KIT_READY, Status.DRAFTED]

# --- Fit -------------------------------------------------------------------


class Analysis(BaseModel):
    """The job analyst's output. The total is computed in Python, not by the model."""

    skills: int = Field(description="0-100: how well proven skills cover the required ones")
    experience: int = Field(description="0-100: how well level and years match")
    preferences: int = Field(description="0-100: how well it meets the candidate's preferences")
    strengths: list[str] = Field(description="Up to 4 matches, each backed by the profile")
    gaps: list[str] = Field(description="Up to 4 requirements the profile does not show")
    reason: str = Field(description="One or two sentences: is this worth an application, and why")

    @field_validator("skills", "experience", "preferences")
    @classmethod
    def _clamp(cls, value: int) -> int:
        return max(0, min(100, value))

    @property
    def total(self) -> int:
        return round(0.5 * self.skills + 0.3 * self.experience + 0.2 * self.preferences)


# --- Kit -------------------------------------------------------------------


class Bullet(BaseModel):
    text: str = Field(description="One resume bullet")
    source: str = Field(description="Id of the profile evidence it rests on, e.g. 'E1.2'")


class ResumePart(BaseModel):
    """The resume strategist's output."""

    summary: str = Field(description="Resume summary of 2-3 sentences, no first person")
    bullets: list[Bullet] = Field(description="3 to 6 bullets, most relevant first")


class EmailPart(BaseModel):
    """The email writer's output."""

    subject: str = Field(description="Subject line, under 80 characters")
    body: str = Field(description="Plain-text email, 90-180 words, signed with the candidate name")


class Kit(BaseModel):
    summary: str
    bullets: list[Bullet]
    subject: str
    body: str


class Issue(BaseModel):
    level: Literal["error", "warning"]
    where: str
    message: str


class CheckedKit(BaseModel):
    kit: Kit
    issues: list[Issue]

    @property
    def errors(self) -> list[Issue]:
        return [i for i in self.issues if i.level == "error"]


# --- Stored job and tracker -------------------------------------------------


class Job(BaseModel):
    id: int
    url: str | None
    fields: JobFields
    posting: str
    status: Status
    score: int | None = None
    analysis: Analysis | None = None
    kit: Kit | None = None
    draft_id: str | None = None
    duplicate_of: int | None = None
    created_at: datetime
    status_at: datetime

    @property
    def label(self) -> str:
        return f"{self.fields.title or 'Untitled role'} at {self.fields.company or 'unknown'}"


class Event(BaseModel):
    job_id: int
    status: Status
    note: str | None
    at: datetime


class TodoItem(BaseModel):
    job_id: int
    label: str
    action: str
    command: str


class Week(BaseModel):
    start: date
    added: int
    applied: int
    goal: int


class Today(BaseModel):
    items: list[TodoItem]
    week: Week
