"""The single entry point. The CLI and the API call this, never a crew directly."""

from collections.abc import Callable
from pathlib import Path

from copilot import __version__
from copilot.brain import Brain
from copilot.db import is_reachable, open_db
from copilot.models import DemoFit, Profile


def _default_brain() -> Brain:
    # Imported here because loading CrewAI is slow and most commands don't need it.
    from copilot.brain.gemini import GeminiBrain

    return GeminiBrain()


class Orchestrator:
    def __init__(
        self,
        profile_path: Path = Path("profile.yaml"),
        db_path: Path = Path("copilot.db"),
        make_brain: Callable[[], Brain] = _default_brain,
    ):
        self.profile_path = profile_path
        self.db_path = db_path
        self._make_brain = make_brain

    def health(self) -> dict[str, str]:
        engine = open_db(self.db_path)
        try:
            database = "ok" if is_reachable(engine) else "error"
        finally:
            engine.dispose()
        return {"status": database, "version": __version__}

    def profile(self) -> Profile:
        return Profile.load(self.profile_path)

    def demo(self, job_text: str) -> DemoFit:
        from copilot.crews.demo import run_demo

        profile = self.profile()
        return run_demo(self._make_brain(), job_text, profile.skills)
