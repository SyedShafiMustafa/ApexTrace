"""Database engine construction, schema creation and session lifecycle.

The engine is created explicitly through :class:`Database` instead of as an
import-time side effect. That keeps importing ``apextrace`` free of I/O, and it
lets tests and tooling point the application at an isolated SQLite file without
patching module globals.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path
from typing import Any

from sqlalchemy import Engine, create_engine, event, inspect
from sqlalchemy.engine import make_url
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.pool import StaticPool

from apextrace.core.config import get_settings


class Base(DeclarativeBase):
    """Declarative base shared by every metadata model."""


def _enable_sqlite_foreign_keys(engine: Engine) -> None:
    """Enforce ``ON DELETE``/``REFERENCES`` rules; SQLite ignores them by default."""

    @event.listens_for(engine, "connect")
    def _set_sqlite_pragma(dbapi_connection: Any, connection_record: Any) -> None:
        if not isinstance(dbapi_connection, sqlite3.Connection):
            return
        cursor = dbapi_connection.cursor()
        try:
            cursor.execute("PRAGMA foreign_keys=ON")
        finally:
            cursor.close()


def _prepare_sqlite_path(database_url: str) -> None:
    """Create the parent directory of a file-backed SQLite database.

    Called when the engine is built, not when the module is imported. In-memory
    and non-SQLite URLs are left untouched.
    """

    url = make_url(database_url)
    if url.get_backend_name() != "sqlite":
        return
    database = url.database
    if not database or database == ":memory:":
        return
    Path(database).expanduser().parent.mkdir(parents=True, exist_ok=True)


class Database:
    """Owns a SQLAlchemy engine and its session factory.

    Concurrency note: FastF1 retrieval never happens while one of these sessions
    is open. The ingestion service opens short sessions around persistence only.
    """

    def __init__(self, database_url: str, *, echo: bool = False) -> None:
        url = make_url(database_url)
        is_sqlite = url.get_backend_name() == "sqlite"
        _prepare_sqlite_path(database_url)

        connect_args: dict[str, Any] = {"check_same_thread": False} if is_sqlite else {}
        engine_options: dict[str, Any] = {}
        if is_sqlite and url.database in (None, "", ":memory:"):
            # A shared connection keeps an in-memory database alive across sessions.
            engine_options["poolclass"] = StaticPool

        self.engine: Engine = create_engine(
            database_url,
            connect_args=connect_args,
            pool_pre_ping=True,
            echo=echo,
            **engine_options,
        )
        if is_sqlite:
            _enable_sqlite_foreign_keys(self.engine)

        self._session_factory: sessionmaker[Session] = sessionmaker(
            bind=self.engine,
            autoflush=False,
            expire_on_commit=False,
        )

    @property
    def session_factory(self) -> sessionmaker[Session]:
        """Return the configured session factory."""

        return self._session_factory

    def create_schema(self) -> None:
        """Bootstrap an empty database; never modify an existing schema.

        Alembic owns every schema change once the database contains application
        tables. If any such table already exists this method is a no-op, so the
        ingestion bootstrap cannot silently add a table that a reviewed migration
        did not create. An empty (or version-only) database still gets the full
        baseline schema, which keeps first-run ingestion working.
        """

        from apextrace import models  # noqa: F401  (registers all mappers)

        existing = set(inspect(self.engine).get_table_names())
        if existing - {"alembic_version"}:
            return
        Base.metadata.create_all(self.engine)

    @contextmanager
    def session(self) -> Iterator[Session]:
        """Provide a transactional session that commits or rolls back as a unit."""

        session = self._session_factory()
        try:
            yield session
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def dispose(self) -> None:
        """Release pooled connections."""

        self.engine.dispose()


@lru_cache(maxsize=1)
def get_database() -> Database:
    """Return the process-wide database described by the application settings."""

    return Database(get_settings().database_url)


def get_db_session() -> Iterator[Session]:
    """FastAPI dependency yielding a session that is always closed.

    Committing is left to the caller: a route that only reads must not commit,
    and a route that writes should commit at the end of its unit of work.
    """

    session = get_database().session_factory()
    try:
        yield session
    finally:
        session.close()
