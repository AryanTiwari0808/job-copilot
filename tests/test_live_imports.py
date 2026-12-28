"""Filling the live form from a link or a resume. No network and no real AI."""

from __future__ import annotations

import socket

import httpcore
import pytest
from fastapi.testclient import TestClient
from live import app as live
from live import imports

from job_copilot.errors import CopilotError

RESUME = """Asha Verma  asha@mail.example  +91 98765 43210
Data Analyst, Bluepeak Foods, 2021 - 2023
Skills: Python, SQL
Cut weekly report time by 30% with
a Python script
Built a stock tracker used by 12 shops
"""


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(live, "import_limits", live.Limits(a_day=3, a_visitor=2))
    return TestClient(live.app)


class Reader:
    """Stands in for the AI, and keeps what it was sent."""

    def __init__(self, **changes):
        self.answer = {
            "name": "Asha Verma",
            "title": "Data Analyst",
            "company": "Bluepeak Foods",
            "years": 2,
            "skills": ["Python", "SQL"],
            "did": [
                {"text": "Cut weekly report time by 30% with a Python script", "elsewhere": None}
            ],
        } | changes

    def ask(self, system, prompt, schema, effort="medium"):
        self.prompt = prompt
        return schema.model_validate(self.answer)


def pdf(text: str) -> bytes:
    lines = " ".join(f"({line}) Tj T*" for line in text.splitlines())
    stream = f"BT /F1 12 Tf 14 TL 40 700 Td {lines} ET".encode()
    objects = [
        b"<</Type/Catalog/Pages 2 0 R>>",
        b"<</Type/Pages/Kids[3 0 R]/Count 1>>",
        b"<</Type/Page/Parent 2 0 R/MediaBox[0 0 600 800]/Contents 4 0 R"
        b"/Resources<</Font<</F1 5 0 R>>>>>>",
        b"<</Length %d>>stream\n%s\nendstream" % (len(stream), stream),
        b"<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>",
    ]
    out, starts = b"%PDF-1.4\n", []
    for number, body in enumerate(objects, 1):
        starts.append(len(out))
        out += b"%d 0 obj%s endobj\n" % (number, body)
    table = b"".join(b"%010d 00000 n \n" % start for start in starts)
    head = b"xref\n0 6\n0000000000 65535 f \n" + table
    return out + head + b"trailer<</Size 6/Root 1 0 R>>\nstartxref\n%d\n%%%%EOF" % len(out)


def test_a_resume_fills_the_form():
    found = imports.profile_from_resume(pdf(RESUME), Reader())
    assert found["did"] == "Cut weekly report time by 30% with a Python script"
    assert (found["company"], found["skills"], found["left_out"]) == (
        "Bluepeak Foods",
        "Python, SQL",
        0,
    )


def test_what_the_ai_adds_or_changes_is_left_out():
    reader = Reader(
        company="Google",
        skills=["Python", "Kubernetes"],
        did=[
            {"text": "Cut weekly report time by 60% with a Python script", "elsewhere": None},
            {"text": "Built a stock tracker used by 12 shops", "elsewhere": "Harvard"},
        ],
    )
    found = imports.profile_from_resume(pdf(RESUME), reader)
    assert found["company"] == "" and found["skills"] == "Python"
    assert found["did"] == "Built a stock tracker used by 12 shops"
    assert found["left_out"] == 2


def test_contact_details_are_not_sent_to_the_ai():
    reader = Reader()
    imports.profile_from_resume(pdf(RESUME), reader)
    assert "asha@" not in reader.prompt and "43210" not in reader.prompt
    assert "2021 - 2023" in reader.prompt


@pytest.mark.parametrize("file", [b"not a pdf", b"", pdf("too short")])
def test_a_file_that_is_no_readable_resume_gets_a_plain_message(client, monkeypatch, file):
    monkeypatch.setattr(live, "_brain", lambda settings: Reader())
    answer = client.post("/import-resume", content=file)
    assert answer.status_code == 422 and "PDF" in answer.json()["message"]


def test_a_huge_file_is_refused(client):
    assert client.post("/import-resume", content=b"x" * 4_000_001).status_code == 413


@pytest.mark.parametrize("address", ["127.0.0.1", "10.0.0.5", "169.254.169.254", "::1"])
def test_links_into_a_private_network_are_refused(monkeypatch, address):
    found = [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (address, 80))]
    monkeypatch.setattr(socket, "getaddrinfo", lambda *a, **k: found)
    with pytest.raises(httpcore.ConnectError, match="public"):
        imports._PublicOnly().connect_tcp("looks-fine.example", 80)
    with pytest.raises(CopilotError, match="public"):
        imports.posting_from_link("http://looks-fine.example/")


def test_a_link_fills_the_posting(client, monkeypatch):
    page = "<main><h1>Data Analyst</h1><p>" + "We need SQL. " * 30 + "</p></main>"
    monkeypatch.setattr(imports.intake, "fetch", lambda url, client: page)
    answer = client.post("/import-job", json={"url": "https://jobs.example/1"})
    assert answer.json()["posting"].startswith("Data Analyst")


def test_a_link_that_fails_says_to_paste_the_text(client):
    answer = client.post("/import-job", json={"url": "ftp://jobs.example"})
    assert answer.status_code == 422 and "web link" in answer.json()["message"]


def test_imports_are_limited_and_closed_with_the_page(client, monkeypatch):
    codes = [client.post("/import-job", json={"url": "nope"}).status_code for _ in range(3)]
    assert codes == [422, 422, 429]
    monkeypatch.setattr(live, "COUNTRY_HEADER", "x-country")
    assert client.post("/import-job", json={"url": "nope"}).status_code == 403
    assert client.post("/import-resume", content=b"x").status_code == 403
