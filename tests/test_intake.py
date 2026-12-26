from __future__ import annotations

import json

import httpx
import pytest

from conftest import POSTING
from job_copilot import intake
from job_copilot.errors import CopilotError
from job_copilot.models import JobFields


def test_same_posting_same_key():
    a = intake.url_key("https://www.Jobs.example/role/12/?utm_source=x&gh_jid=7&ref=mail#apply")
    b = intake.url_key("http://jobs.example/role/12?gh_jid=7")
    assert a == b
    assert a != intake.url_key("http://jobs.example/role/12?gh_jid=8")


@pytest.mark.parametrize("url", ["file:///etc/passwd", "jobs.example/1", "", "javascript:alert(1)"])
def test_only_web_links(url):
    with pytest.raises(CopilotError):
        intake.check_url(url)


def test_structured_data_is_preferred():
    data = {
        "@graph": [
            {"@type": "WebPage"},
            {
                "@type": "JobPosting",
                "title": "Data Engineer",
                "hiringOrganization": {"@type": "Organization", "name": "Acme"},
                "jobLocation": {"@type": "Place", "address": {"addressLocality": "Pune"}},
                "baseSalary": {"currency": "INR", "value": {"minValue": 10, "maxValue": 20}},
                "description": "&lt;p&gt;Build pipelines&lt;/p&gt;" + "<li>Python work</li>" * 20,
            },
        ]
    }
    html = f'<body><script type="application/ld+json">{json.dumps(data)}</script>Cookies!</body>'
    text = intake.html_to_text(html)
    assert text.startswith("Title: Data Engineer\nCompany: Acme\nLocation: Pune")
    assert "Build pipelines" in text and "<p>" not in text and "Cookies" not in text


def test_visible_text_when_there_is_no_structured_data():
    html = (
        "<title>Dev at Acme</title><nav>Menu</nav><script>var x</script><main><header><h1>Dev</h1>"
        f"</header><p>{'Real work. ' * 30}</p></main><footer>Legal</footer>"
    )
    text = intake.html_to_text(html)
    assert "Dev at Acme" in text and "Real work." in text
    assert not any(junk in text for junk in ("Menu", "var x", "Legal"))


def _client(handler):
    return httpx.Client(transport=httpx.MockTransport(handler), follow_redirects=True)


def test_fetch_problems_point_to_paste():
    def answer(request):
        if request.url.path == "/pdf":
            return httpx.Response(200, headers={"content-type": "application/pdf"})
        if request.url.path == "/down":
            raise httpx.ConnectError("refused")
        return httpx.Response(403)

    for path in ("pdf", "down", "blocked"):
        with pytest.raises(CopilotError, match="--paste"):
            intake.fetch(f"https://x.example/{path}", _client(answer))


def test_fetch_stops_at_the_size_limit(monkeypatch):
    monkeypatch.setattr(intake, "MAX_BYTES", 10)
    page = httpx.Response(200, html="x" * 50)
    with pytest.raises(CopilotError, match="too large"):
        intake.fetch("https://x.example", _client(lambda _: page))


def test_ground_drops_contacts_the_posting_does_not_have():
    fields = JobFields(
        title="t", company="c", contact_name="Eve Fox", contact_email="harbor-analytics.example"
    )
    made_up = fields.model_copy(update={"contact_email": "eve@harbor-analytics.example"})
    assert intake.ground(made_up, POSTING).contact_email is None
    assert intake.ground(made_up, POSTING).contact_name is None
    part = fields.model_copy(update={"contact_email": "obs@harbor-analytics.example"})
    assert intake.ground(part, POSTING).contact_email is None
    real = fields.model_copy(
        update={"contact_email": "Jobs@harbor-analytics.example", "contact_name": "Jonas Weber"}
    )
    assert intake.ground(real, POSTING) == real


def test_short_and_long_text():
    with pytest.raises(CopilotError, match="login or JavaScript"):
        intake.check_posting("Sign in", from_link=True)
    with pytest.raises(CopilotError, match="characters"):
        intake.check_posting("word " * 20_000, from_link=False)
