"""SQLite through SQLModel. Tables arrive with the milestone that needs them."""

from pathlib import Path

from sqlalchemy import Engine, text
from sqlmodel import SQLModel, create_engine


def open_db(path: Path) -> Engine:
    """Open the database file, creating it and any missing tables."""
    engine = create_engine(f"sqlite:///{path.as_posix()}")
    SQLModel.metadata.create_all(engine)
    return engine


def is_reachable(engine: Engine) -> bool:
    with engine.connect() as connection:
        return connection.execute(text("SELECT 1")).scalar() == 1
