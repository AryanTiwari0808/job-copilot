"""SQLite storage. One connection per operation, so the API's threads are safe."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

from .errors import NotFound
from .models import AUTO_ORDER, Analysis, Event, Job, JobFields, Kit, Status

SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    url TEXT,
    url_key TEXT UNIQUE,
    fields TEXT NOT NULL,
    posting TEXT NOT NULL,
    status TEXT NOT NULL,
    score INTEGER,
    analysis TEXT,
    kit TEXT,
    draft_id TEXT,
    duplicate_of INTEGER REFERENCES jobs(id),
    created_at TEXT NOT NULL,
    status_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id INTEGER NOT NULL REFERENCES jobs(id),
    status TEXT NOT NULL,
    note TEXT,
    at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS events_job ON events(job_id);
"""


def utcnow() -> datetime:
    return datetime.now(UTC)


class Store:
    def __init__(self, path: Path):
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with self._db() as db:
            db.executescript(SCHEMA)

    @contextmanager
    def _db(self) -> Iterator[sqlite3.Connection]:
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        try:
            with db:  # commits, or rolls back on an exception
                yield db
        finally:
            db.close()

    @staticmethod
    def _job(row: sqlite3.Row) -> Job:
        data = dict(row)
        data.pop("url_key")
        data["fields"] = JobFields.model_validate_json(data["fields"])
        if data["analysis"]:
            data["analysis"] = Analysis.model_validate_json(data["analysis"])
        if data["kit"]:
            data["kit"] = Kit.model_validate_json(data["kit"])
        return Job.model_validate(data)

    def add(
        self,
        fields: JobFields,
        posting: str,
        url: str | None,
        url_key: str | None,
        duplicate_of: int | None,
        now: datetime | None = None,
    ) -> Job:
        at = (now or utcnow()).isoformat()
        with self._db() as db:
            cur = db.execute(
                "INSERT INTO jobs (url, url_key, fields, posting, status, duplicate_of,"
                " created_at, status_at) VALUES (?,?,?,?,?,?,?,?)",
                (
                    url,
                    url_key,
                    fields.model_dump_json(),
                    posting,
                    Status.SAVED,
                    duplicate_of,
                    at,
                    at,
                ),
            )
            job_id = cur.lastrowid
            db.execute(
                "INSERT INTO events (job_id, status, at) VALUES (?,?,?)", (job_id, Status.SAVED, at)
            )
        return self.get(job_id)

    def get(self, job_id: int) -> Job:
        with self._db() as db:
            row = db.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
        if row is None:
            raise NotFound(f"There is no job {job_id}. See `copilot list`.")
        return self._job(row)

    def by_url_key(self, url_key: str) -> Job | None:
        with self._db() as db:
            row = db.execute("SELECT * FROM jobs WHERE url_key = ?", (url_key,)).fetchone()
        return self._job(row) if row else None

    def all(self) -> list[Job]:
        with self._db() as db:
            rows = db.execute("SELECT * FROM jobs ORDER BY id").fetchall()
        return [self._job(r) for r in rows]

    def save_fields(self, job_id: int, fields: JobFields) -> Job:
        return self._update(job_id, None, fields=fields.model_dump_json())

    def save_analysis(self, job_id: int, analysis: Analysis) -> Job:
        return self._update(
            job_id, Status.SCORED, analysis=analysis.model_dump_json(), score=analysis.total
        )

    def save_kit(self, job_id: int, kit: Kit) -> Job:
        return self._update(job_id, Status.KIT_READY, kit=kit.model_dump_json())

    def save_draft(self, job_id: int, draft_id: str) -> Job:
        return self._update(job_id, Status.DRAFTED, draft_id=draft_id)

    def _update(self, job_id: int, reached: Status | None, **columns: object) -> Job:
        """Write columns, and move the status forward to `reached` if the job is not past it."""
        job = self.get(job_id)
        assignments = ", ".join(f"{name} = ?" for name in columns)
        with self._db() as db:
            db.execute(f"UPDATE jobs SET {assignments} WHERE id = ?", (*columns.values(), job_id))
        if (
            reached
            and job.status in AUTO_ORDER
            and AUTO_ORDER.index(job.status) < AUTO_ORDER.index(reached)
        ):
            return self.set_status(job_id, reached)
        return self.get(job_id)

    def set_status(
        self, job_id: int, status: Status, note: str | None = None, now: datetime | None = None
    ) -> Job:
        at = (now or utcnow()).isoformat()
        self.get(job_id)
        with self._db() as db:
            db.execute(
                "UPDATE jobs SET status = ?, status_at = ? WHERE id = ?", (status, at, job_id)
            )
            db.execute(
                "INSERT INTO events (job_id, status, note, at) VALUES (?,?,?,?)",
                (job_id, status, note, at),
            )
        return self.get(job_id)

    def events(self, job_id: int | None = None) -> list[Event]:
        query, args = "SELECT job_id, status, note, at FROM events", ()
        if job_id is not None:
            query, args = query + " WHERE job_id = ?", (job_id,)
        with self._db() as db:
            rows = db.execute(query + " ORDER BY id", args).fetchall()
        return [Event.model_validate(dict(r)) for r in rows]
