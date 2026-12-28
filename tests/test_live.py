"""The public live demo, run offline: limits, retries and what leaves the server."""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient
from live import app as live

from job_copilot import prompts
from job_copilot.errors import BrainError
from job_copilot.models import EmailPart


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(live, "limits", live.Limits(a_day=3, a_visitor=2))
    return TestClient(live.app)


def go(client, visitor="1.1.1.1", **changes):
    ask = live.sample() | {"exaggerate": False} | changes
    return client.post("/run", json=ask, headers={"x-forwarded-for": visitor})


def events(response):
    return [json.loads(line) for line in response.text.splitlines()]


def test_the_page_is_filled_in_and_holds_no_key(client, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "secret-key")
    page = client.get("/").text
    assert "Orrin Grid" in page and "__SAMPLE__" not in page and "secret-key" not in page


def test_one_run_shows_every_step(client):
    found = events(go(client))
    assert [e["step"] for e in found] == ["read", "score", "kit", "done"]
    assert not [i for i in found[2]["issues"] if i["level"] == "error"]


def test_limits_per_visitor_and_per_day(client):
    assert [go(client).status_code for _ in range(3)] == [200, 200, 429]
    assert go(client, "2.2.2.2").status_code == 200
    refused = go(client, "3.3.3.3")
    assert refused.status_code == 429 and "used up" in refused.json()["message"]


def test_only_one_run_at_a_time(client):
    assert live.limits.start("someone") is None
    assert "right now" in go(client).json()["message"]
    live.limits.finish()
    assert go(client).status_code == 200


def test_a_bad_posting_ends_in_a_plain_message_and_frees_the_slot(client):
    assert events(go(client, posting="hi"))[-1]["step"] == "error"
    assert go(client).status_code == 200


def test_text_that_is_too_long_is_refused(client):
    assert go(client, posting="x" * 12_001).status_code == 422


def test_only_the_first_version_is_told_to_lie():
    seen = []

    class Recorder:
        def ask(self, system, prompt, schema, effort="medium"):
            seen.append(prompt)

    brain = live.Exaggerator(Recorder())
    brain.ask("", prompts.FACT_RULES, EmailPart)
    brain.ask("", prompts.FACT_RULES + prompts.feedback_block(["a problem"]), EmailPart)
    assert seen[0] == live.EXAGGERATE
    assert prompts.FACT_RULES in seen[1] and live.EXAGGERATE not in seen[1]


def test_a_busy_model_hands_over_to_the_second():
    class Busy:
        def ask(self, *args):
            raise BrainError("overloaded")

    class Works:
        def ask(self, *args):
            return "answer"

    assert live.Either(Busy(), Works()).ask("", "", EmailPart) == "answer"


def test_visitors_see_a_plain_message_when_the_model_fails(client, monkeypatch):
    def fail(ask, settings):
        raise BrainError("Gemini rejected the API key.")
        yield

    monkeypatch.setattr(live, "steps", fail)
    last = events(go(client))[-1]
    assert last["step"] == "error" and "busy" in last["message"] and "key" not in last["message"]


@pytest.mark.parametrize("country", ["DE", "GB", "CH", "CN", "XX", None])
def test_a_free_key_is_not_used_where_google_forbids_it(client, monkeypatch, country):
    monkeypatch.setattr(live, "COUNTRY_HEADER", "x-country")
    headers = {"x-country": country} if country else {}
    page = client.get("/", headers=headers).text
    assert "isn’t open here" in page and "Orrin Grid" not in page
    assert client.post("/run", json=live.sample(), headers=headers).status_code == 403
    assert live.limits.left() == 3


def test_other_countries_get_the_live_page(client, monkeypatch):
    monkeypatch.setattr(live, "COUNTRY_HEADER", "x-country")
    headers = {"x-country": "IN"}
    assert "Orrin Grid" in client.get("/", headers=headers).text
    assert client.post("/run", json=live.sample(), headers=headers).status_code == 200


def test_the_vercel_folder_holds_only_what_the_page_needs(tmp_path):
    from live.build_vercel import build

    build(tmp_path / "out")
    names = {p.relative_to(tmp_path / "out").parts[0] for p in (tmp_path / "out").rglob("*")}
    assert names == {"app.py", "pyproject.toml", "src", "live", "demo"}
