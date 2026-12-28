"""Collect the few files the live page needs into one folder for Vercel.

    python live/build_vercel.py <empty folder>

Only the files named here are copied, so private files such as .env and profile.yaml cannot be
uploaded by accident.
"""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
COPY = [
    "src/job_copilot",
    "live/app.py",
    "live/imports.py",
    "live/page.html",
    "live/closed.html",
    "demo/postings/orrin-grid.txt",
    "demo/font/space-grotesk.woff2",
]

APP = """import os
import sys
from pathlib import Path

os.environ.setdefault("LIVE_COUNTRY_HEADER", "x-vercel-ip-country")
os.environ.setdefault("COPILOT_MODEL", "gemini-3.5-flash-lite")
os.environ["HOME"] = "/tmp"  # the only folder that can be written to
sys.path.insert(0, str(Path(__file__).parent / "src"))

from live.app import app  # noqa: E402, F401
"""

# The whole project is about 890 MB and Vercel allows 500. This leaves out the tracker page and
# Gmail, and three large packages that CrewAI lists but this page never loads.
PYPROJECT = """[project]
name = "job-copilot-live"
version = "0.1.0"
requires-python = "==3.12.*"
dependencies = [
    "anthropic>=2,<3",
    "beautifulsoup4>=4.12",
    "crewai>=1.15,<2",
    "fastapi>=0.132",
    "google-genai>=3,<4",
    "httpx>=0.27",
    "httpx2",
    "pydantic>=2.7",
    "pypdf>=5",
    "python-dotenv>=1.0",
    "pyyaml>=6.0",
]

[tool.uv]
package = false
override-dependencies = [
    "lancedb ; sys_platform == 'never'",
    "pyarrow ; sys_platform == 'never'",
    "uv ; sys_platform == 'never'",
]

[tool.vercel]
entrypoint = "app:app"
"""


def build(target: Path) -> None:
    target.mkdir(parents=True, exist_ok=True)
    if any(target.iterdir()):
        sys.exit(f"{target} is not empty")
    for name in COPY:
        source, copy = ROOT / name, target / name
        if source.is_dir():
            shutil.copytree(source, copy, ignore=shutil.ignore_patterns("__pycache__"))
        else:
            copy.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(source, copy)
    (target / "app.py").write_text(APP, encoding="utf-8")
    (target / "pyproject.toml").write_text(PYPROJECT, encoding="utf-8")


if __name__ == "__main__":
    build(Path(sys.argv[1]))
