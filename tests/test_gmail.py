from __future__ import annotations

import base64
import re
from email import message_from_bytes
from email.policy import default
from pathlib import Path

import pytest

import job_copilot
from job_copilot import gmail
from job_copilot.errors import CopilotError


def test_message_keeps_unicode_and_a_one_line_subject():
    message = gmail.build_message("a@b.example", "Rôle\nBcc: x@y.example", "Grüße,\nMaya")
    back = message_from_bytes(message.as_bytes(), policy=default)
    assert back["Subject"] == "Rôle Bcc: x@y.example" and back["Bcc"] is None
    assert back.get_content().strip() == "Grüße,\nMaya"


@pytest.mark.parametrize(
    "to", ["a@b.example, c@d.example", "a@b.example\nBcc: x@y.example", "nobody"]
)
def test_only_one_plain_recipient(to):
    with pytest.raises(CopilotError):
        gmail.build_message(to, "s", "b")


def test_only_drafts_create_is_called(settings, monkeypatch):
    calls = []

    class Recorder:
        def __getattr__(self, name):
            def call(**kwargs):
                calls.append((name, kwargs))
                return {"id": "d1"} if name == "execute" else self

            return call

    monkeypatch.setattr(gmail, "credentials", lambda *_: object())
    monkeypatch.setattr("googleapiclient.discovery.build", lambda *a, **k: Recorder())
    box = gmail.GmailDraftBox(settings, interactive=False)
    assert box.create(gmail.build_message("a@b.example", "Hi", "Body")) == "d1"
    assert [name for name, _ in calls] == ["users", "drafts", "create", "execute"]
    raw = calls[2][1]["body"]["message"]["raw"]
    assert b"To: a@b.example" in base64.urlsafe_b64decode(raw)


def test_no_code_in_the_package_sends_mail():
    for path in Path(job_copilot.__file__).parent.glob("*.py"):
        text = path.read_text(encoding="utf-8")
        assert not re.search(r"\.send\(|messages\(\)|smtplib|sendmail", text), path.name


def test_not_connected_is_explained(settings):
    with pytest.raises(CopilotError, match="gmail-login"):
        gmail.credentials(settings, interactive=False)
    with pytest.raises(CopilotError, match="client_secret.json"):
        gmail.credentials(settings, interactive=True)


def test_token_file_is_private(tmp_path):
    path = tmp_path / "token.json"
    gmail._save(path, "{}")
    assert path.stat().st_mode & 0o077 == 0
