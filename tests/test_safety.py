import re
from pathlib import Path

import pytest

from copilot.checker import find_placeholders

SOURCE = Path(__file__).parent.parent / "src"
SENDING = re.compile(r"\.send\(|send_message|sendmail|smtplib|gmail\.send|mail\.google\.com")


def test_the_app_has_no_code_that_sends():
    files = list(SOURCE.rglob("*.py"))
    assert files
    offenders = [str(f) for f in files if SENDING.search(f.read_text(encoding="utf-8"))]
    assert offenders == []


@pytest.mark.parametrize("code", ["users().messages().send(x)", "import smtplib"])
def test_the_send_check_catches_real_send_code(code):
    assert SENDING.search(code)


@pytest.mark.parametrize(
    "text, found",
    [
        ("Hi, I am [Your Name]", ["[Your Name]"]),
        ("Dear {{company}} team", ["{{company}}"]),
        ("See [GitHub](https://github.com)", []),
        ("Scored 82 [1]", []),
    ],
)
def test_find_placeholders(text, found):
    assert find_placeholders(text) == found
