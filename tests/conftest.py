from __future__ import annotations

from importlib.resources import files

import pytest

from job_copilot.config import Settings
from job_copilot.models import Bullet, Job, JobFields, Kit, Status
from job_copilot.profile import example_text, parse_profile
from job_copilot.service import Copilot
from job_copilot.store import utcnow

POSTING = (files("job_copilot") / "sample_job.txt").read_text(encoding="utf-8")


class FakeDraftBox:
    def __init__(self):
        self.messages = []

    def create(self, message):
        self.messages.append(message)
        return f"draft-{len(self.messages)}"


@pytest.fixture(autouse=True)
def clean_env(monkeypatch, tmp_path):
    """No test may read the developer's own files, key or settings."""
    for name in (
        "ANTHROPIC_API_KEY",
        "ANTHROPIC_AUTH_TOKEN",
        "COPILOT_MODEL",
        "GEMINI_API_KEY",
        "GOOGLE_API_KEY",
    ):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("COPILOT_HOME", str(tmp_path))
    monkeypatch.setenv("COPILOT_BRAIN", "demo")
    monkeypatch.setattr("job_copilot.brain.RETRY_PAUSE", 0)


@pytest.fixture
def profile():
    return parse_profile(example_text())


@pytest.fixture
def settings(tmp_path):
    (tmp_path / "profile.yaml").write_text(example_text(), encoding="utf-8")
    return Settings(home=tmp_path, brain="demo", model="demo")


@pytest.fixture
def box():
    return FakeDraftBox()


@pytest.fixture
def pilot(settings, box):
    def no_network(url):
        raise AssertionError("a test tried to use the network")

    return Copilot(settings, draft_box=box, fetch=no_network)


@pytest.fixture
def job():
    return Job(
        id=1,
        url=None,
        posting=POSTING,
        status=Status.SAVED,
        created_at=utcnow(),
        status_at=utcnow(),
        fields=JobFields(
            title="Senior Backend Engineer",
            company="Harbor Analytics",
            location="Berlin, Germany",
            min_years=4,
            required_skills=["Python", "PostgreSQL", "Docker", "Kubernetes"],
            nice_skills=["Redis", "Kafka"],
            contact_name="Jonas Weber",
            contact_email="jobs@harbor-analytics.example",
        ),
    )


@pytest.fixture
def good_kit():
    return Kit(
        summary="Backend engineer with 5 years of experience building Python services on AWS.",
        bullets=[
            Bullet(text="Cut p95 API latency by 40% with Redis and PostgreSQL work", source="E1.2"),
            Bullet(text="Built a FastAPI service handling 2M events a day", source="E1.1"),
            Bullet(text="Moved twelve services to Docker on AWS", source="E1.3"),
        ],
        subject="Senior Backend Engineer: Maya Rao",
        body=(
            "Hi Jonas,\n\nI would like to apply for the Senior Backend Engineer role at Harbor "
            "Analytics. At Northwind Labs I cut p95 API latency by 40% and built a FastAPI service "
            "that handles 2 million events a day.\n\nYour team of 14 turns ship data into "
            "forecasts, and that is the kind of Python platform I like to work on. I have not used "
            "Kubernetes in production yet, but I have run 12 services in Docker.\n\n"
            "I would be glad to talk.\n\nBest regards,\nMaya Rao"
        ),
    )
