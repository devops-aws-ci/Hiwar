"""Engine and session factory.

SQLite specifics:
- check_same_thread=False because FastAPI may serve a request from any thread;
- foreign_keys pragma enabled on every connection (OFF by default in SQLite),
  required for ON DELETE CASCADE (channel members, reactions, attachments);
- busy_timeout so a writer blocked by another writer (e.g. an HTTP request
  racing a long history import) waits and retries for a few seconds instead
  of raising "database is locked" immediately — SQLite allows only one
  writer at a time, and the pysqlite driver's default busy_timeout is 0.
"""
from collections.abc import Generator

from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings

settings = get_settings()

connect_args = {}
if settings.database_url.startswith("sqlite"):
    connect_args["check_same_thread"] = False

engine = create_engine(settings.database_url, connect_args=connect_args)

if settings.database_url.startswith("sqlite"):

    @event.listens_for(engine, "connect")
    def _configure_sqlite(dbapi_connection, _record) -> None:  # pragma: no cover
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA busy_timeout=5000")
        cursor.close()


SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a scoped database session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
