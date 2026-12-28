"""The HTTP API. It has no login, so it only answers requests addressed to this computer."""

from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .errors import BrainError, Conflict, CopilotError, NotFound
from .models import CheckedKit, Event, Job, Kit, Status, Today, Week
from .service import Copilot


class _Body(BaseModel):
    model_config = ConfigDict(extra="forbid")


class AddJob(_Body):
    url: str | None = None
    text: str | None = None


class AddedJob(BaseModel):
    job: Job
    is_new: bool


class DraftOptions(_Body):
    to: str | None = None
    force: bool = False
    again: bool = False


class NewStatus(_Body):
    status: Status
    note: str | None = None


def create_app(copilot: Copilot | None = None) -> FastAPI:
    pilot = copilot or Copilot()
    app = FastAPI(title="Job Copilot", version="0.1.0")
    # Stops other websites from reaching the API through DNS rebinding.
    app.add_middleware(
        TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"]
    )

    @app.exception_handler(CopilotError)
    def show_error(_: Request, err: CopilotError) -> JSONResponse:
        codes = {NotFound: 404, Conflict: 409, BrainError: 502}
        return JSONResponse({"detail": str(err)}, status_code=codes.get(type(err), 400))

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "brain": pilot.settings.brain}

    @app.post("/jobs", status_code=201)
    def add_job(body: AddJob) -> AddedJob:
        job, is_new = pilot.add(body.url, body.text)
        return AddedJob(job=job, is_new=is_new)

    @app.get("/jobs")
    def list_jobs(
        sort: str = "id", status: Status | None = None, min_score: int | None = None
    ) -> list[Job]:
        return pilot.jobs(sort, status, min_score)

    @app.get("/jobs/{job_id}")
    def get_job(job_id: int) -> Job:
        return pilot.store.get(job_id)

    @app.patch("/jobs/{job_id}")
    def edit_job(job_id: int, changes: dict) -> Job:
        return pilot.edit(job_id, changes)

    @app.get("/jobs/{job_id}/events")
    def get_events(job_id: int) -> list[Event]:
        pilot.store.get(job_id)
        return pilot.store.events(job_id)

    @app.post("/jobs/{job_id}/score")
    def score_job(job_id: int) -> Job:
        return pilot.score(job_id)

    @app.post("/jobs/{job_id}/kit")
    def make_kit(job_id: int) -> CheckedKit:
        return pilot.make_kit(job_id)

    @app.get("/jobs/{job_id}/kit")
    def get_kit(job_id: int) -> CheckedKit:
        return pilot.get_kit(job_id)

    @app.put("/jobs/{job_id}/kit")
    def save_kit(job_id: int, kit: Kit) -> CheckedKit:
        return pilot.save_kit(job_id, kit)

    @app.post("/jobs/{job_id}/draft")
    def make_draft(job_id: int, body: DraftOptions) -> Job:
        return pilot.draft(job_id, body.to, body.force, body.again)

    @app.put("/jobs/{job_id}/status")
    def set_status(job_id: int, body: NewStatus) -> Job:
        return pilot.set_status(job_id, body.status, body.note)

    @app.get("/today")
    def today() -> Today:
        return pilot.today()

    @app.get("/week")
    def week() -> Week:
        return pilot.week()

    return app
