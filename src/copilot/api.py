"""Local REST API. Each endpoint is a thin wrapper over the orchestrator."""

from fastapi import FastAPI

from copilot import __version__
from copilot.orchestrator import Orchestrator


def create_app(orchestrator: Orchestrator | None = None) -> FastAPI:
    orchestrator = orchestrator or Orchestrator()
    api = FastAPI(title="AI Job Copilot", version=__version__)

    @api.get("/health")
    def health() -> dict[str, str]:
        return orchestrator.health()

    return api


app = create_app()
