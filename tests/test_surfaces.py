"""The CLI, the API and the page all drive the same service."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from streamlit.testing.v1 import AppTest
from typer.testing import CliRunner

import job_copilot
from conftest import POSTING
from job_copilot.api import create_app
from job_copilot.cli import app
from job_copilot.errors import BrainError, CopilotError
from job_copilot.profile import example_text, parse_profile

run = CliRunner().invoke


def test_help():
    result = run(app, ["--help"])
    assert result.exit_code == 0
    for command in ("add", "score", "list", "kit", "draft", "status", "today"):
        assert command in result.output


def test_cli_loop(tmp_path):
    assert run(app, ["init"]).exit_code == 0
    assert isinstance(run(app, ["init"]).exception, CopilotError)  # never overwrites a profile
    result = run(app, ["add", "https://jobs.example/9", "--paste"], input=POSTING)
    assert "Harbor Analytics" in result.output, result.output
    assert "Score" in run(app, ["score", "1"]).output
    assert "Fact check passed" in run(app, ["kit", "1"]).output
    assert "Jonas" in run(app, ["draft", "1", "--dry-run"]).output
    assert "Harbor" in run(app, ["list", "--sort", "score"]).output
    assert "applied" in run(app, ["status", "1", "applied", "--note", "sent"]).output
    assert "sent" in run(app, ["show", "1"]).output
    assert "1 of 5" in run(app, ["today"]).output
    assert (tmp_path / "copilot.db").exists()


def test_cli_edit_kit(settings, monkeypatch):
    run(app, ["add", "--paste"], input=POSTING)
    run(app, ["kit", "1"])
    monkeypatch.setattr("click.edit", lambda text, extension: text.replace("40%", "99%"))
    result = run(app, ["kit", "1", "--edit"])
    assert "99%" in result.output and "error" in result.output


def test_check_reports_each_step(settings, monkeypatch):
    from job_copilot import check

    def broken(*_):
        raise OSError("no route")

    monkeypatch.setattr(check, "_connect", broken)
    result = run(app, ["check"])
    assert result.exit_code == 0 and "no route" in result.output and "low" in result.output
    assert "slow or failing" in result.output


def test_demo_command():
    result = run(app, ["demo"])
    assert result.exit_code == 0 and "Fact check passed" in result.output


def test_api_loop(pilot):
    api = TestClient(create_app(pilot))
    assert api.get("/health").json() == {"status": "ok", "brain": "demo"}
    added = api.post("/jobs", json={"text": POSTING})
    assert added.status_code == 201 and added.json()["is_new"]
    assert api.post("/jobs/1/score").json()["score"] > 50
    kit = api.post("/jobs/1/kit").json()
    assert kit["issues"] == []

    bad = {**kit["kit"], "summary": "Kubernetes expert."}
    assert api.put("/jobs/1/kit", json=bad).json()["issues"]
    assert api.post("/jobs/1/draft", json={}).status_code == 409
    api.put("/jobs/1/kit", json=kit["kit"])
    assert api.post("/jobs/1/draft", json={}).json()["status"] == "drafted"

    assert api.put("/jobs/1/status", json={"status": "applied"}).json()["status"] == "applied"
    assert api.get("/week").json()["applied"] == 1
    assert api.get("/today").json()["items"] == []
    assert len(api.get("/jobs/1/events").json()) == 5
    assert api.patch("/jobs/1", json={"company": "New"}).json()["fields"]["company"] == "New"
    assert [j["id"] for j in api.get("/jobs?sort=score").json()] == [1]


def test_api_errors(pilot):
    api = TestClient(create_app(pilot))
    assert api.get("/jobs/5").status_code == 404
    assert api.get("/jobs/5/events").status_code == 404
    assert api.post("/jobs", json={}).status_code == 400
    assert api.get("/jobs", params={"sort": "luck"}).status_code == 400
    assert api.get("/health", headers={"host": "evil.example"}).status_code == 400


def _page():
    return AppTest.from_file(
        str(Path(job_copilot.__file__).with_name("dashboard.py")), default_timeout=60
    )


def test_page_without_a_profile_says_what_to_do():
    page = _page().run()
    assert not page.exception and "copilot init" in page.error[0].value


def test_page_loop(pilot):
    page = _page().run()
    assert not page.exception
    assert not page.json  # Streamlit prints bare expressions; the profile was once dumped here
    page.text_area[0].set_value(POSTING)
    next(b for b in page.button if b.label == "Add job").click()
    page.run()
    for name in ("Score the fit", "Build the kit"):
        next(b for b in page.button if b.label == name).click()
        page.run()
        assert not page.exception and not page.error
    job = pilot.store.get(1)
    assert job.score and job.kit
    assert any("Fact check passed" in s.value for s in page.success)


def test_page_offers_to_try_again_when_the_ai_fails(pilot, monkeypatch):
    from job_copilot.demo import DemoBrain

    real, failures = DemoBrain.ask, []

    def flaky(self, *args, **kwargs):
        if len(failures) < 2:
            failures.append(1)
            raise BrainError("every model is busy")
        return real(self, *args, **kwargs)

    def press(name):
        next(b for b in page.button if b.label == name).click()
        page.run()
        assert not page.exception

    page = _page().run()
    monkeypatch.setattr(DemoBrain, "ask", flaky)
    page.text_area[0].set_value(POSTING)
    press("Add job")
    assert "every model is busy" in page.error[0].value.replace("\\", "")
    press("Try again")  # fails again, and offers the button again
    assert page.error and not pilot.jobs()
    press("Try again")  # still has the pasted text
    assert not page.error and pilot.store.get(1).fields.company == "Harbor Analytics"
    assert not any(b.label == "Try again" for b in page.button)

    failures.clear()
    press("Score the fit")
    press("Try again")
    press("Try again")
    assert pilot.store.get(1).score


def test_example_profile_and_typos():
    assert "E1.2" in parse_profile(example_text()).evidence()
    with pytest.raises(CopilotError, match="skils"):
        parse_profile(example_text().replace("skills:", "skils:"))
