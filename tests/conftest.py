import socket

import pytest

PROFILE = """
name: Test Person
degree: B.E. Automation
college: Test College
graduation_year: 2026
cgpa: 8.0
skills: [Python, FastAPI]
projects:
  - name: Demo
    bullets: [Built a thing]
"""


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    """No network and no API keys in any test."""
    for key in ("GEMINI_API_KEY", "GOOGLE_API_KEY", "COPILOT_MODEL"):
        monkeypatch.delenv(key, raising=False)

    real_connect = socket.socket.connect

    def guarded(self, address):
        # asyncio on Windows opens a loopback socket pair for itself.
        if isinstance(address, tuple) and address[0] in ("127.0.0.1", "::1"):
            return real_connect(self, address)
        raise AssertionError(f"Test tried to use the network: {address}")

    monkeypatch.setattr(socket.socket, "connect", guarded)


@pytest.fixture
def profile_path(tmp_path):
    path = tmp_path / "profile.yaml"
    path.write_text(PROFILE, encoding="utf-8")
    return path
