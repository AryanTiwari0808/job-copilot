"""Where private files live, and the few settings there are."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

from .errors import CopilotError

DEFAULT_MODELS = {"gemini": "gemini-3.8-flash", "claude": "claude-opus-5-6", "demo": "demo"}


@dataclass(frozen=True)
class Settings:
    home: Path
    brain: str
    model: str

    @property
    def profile_path(self) -> Path:
        return self.home / "profile.yaml"

    @property
    def db_path(self) -> Path:
        return self.home / "copilot.db"

    @property
    def token_path(self) -> Path:
        return self.home / "token.json"

    @property
    def client_secret_path(self) -> Path:
        """The OAuth client file, under the name Google gives it or a simpler one."""
        found = sorted(self.home.glob("client_secret*.json")) + sorted(
            self.home.glob("credentials*.json")
        )
        return found[0] if found else self.home / "client_secret.json"


def load_settings() -> Settings:
    """COPILOT_HOME (default: the current folder) holds .env, profile.yaml and copilot.db."""
    home = Path(os.environ.get("COPILOT_HOME", ".")).expanduser().resolve()
    load_dotenv(home / ".env")
    brain = os.environ.get("COPILOT_BRAIN", "gemini").strip().lower()
    if brain not in DEFAULT_MODELS:
        raise CopilotError(f"COPILOT_BRAIN must be gemini, claude or demo, not '{brain}'.")
    model = os.environ.get("COPILOT_MODEL") or DEFAULT_MODELS[brain]
    return Settings(home=home, brain=brain, model=model)
