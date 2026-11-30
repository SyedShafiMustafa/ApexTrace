from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from apextrace.db.database import Database
from apextrace.models import Event, Season


def test_engine_creates_parent_directory_but_no_import_side_effect(tmp_path: Path) -> None:
    nested = tmp_path / "nested" / "deeper"
    url = f"sqlite:///{(nested / 'metadata.sqlite3').as_posix()}"

    database = Database(url)

    assert nested.is_dir()
    assert not (nested / "metadata.sqlite3").exists()
    database.dispose()


def test_session_commits_on_success(database: Database) -> None:
    with database.session() as session:
        session.add(Season(year=2024))

    with database.session() as session:
        assert session.query(Season).count() == 1


def test_session_rolls_back_on_exception(database: Database) -> None:
    with pytest.raises(RuntimeError):
        with database.session() as session:
            session.add(Season(year=2023))
            raise RuntimeError("boom")

    with database.session() as session:
        assert session.query(Season).count() == 0


def test_foreign_keys_are_enforced(database: Database) -> None:
    with pytest.raises(IntegrityError):
        with database.session() as session:
            session.add(
                Event(
                    season_id=9999,
                    round_number=1,
                    name="Nonexistent season",
                )
            )


def test_unique_constraint_is_enforced(database: Database) -> None:
    with database.session() as session:
        session.add(Season(year=2024))

    with pytest.raises(IntegrityError):
        with database.session() as session:
            session.add(Season(year=2024))


def test_in_memory_database_is_shared_across_sessions() -> None:
    database = Database("sqlite://")
    database.create_schema()
    try:
        with database.session() as session:
            session.add(Season(year=2022))

        with database.session() as session:
            assert session.query(Season).count() == 1
    finally:
        database.dispose()


def test_schema_creation_is_idempotent(database: Database) -> None:
    database.create_schema()
    database.create_schema()

    with database.session() as session:
        tables = session.execute(
            text("SELECT name FROM sqlite_master WHERE type='table'")
        ).scalars().all()

    assert {"seasons", "events", "sessions", "session_drivers", "laps"} <= set(tables)
    assert "telemetry_datasets" in tables
    assert "ingestion_runs" in tables


def test_schema_creation_does_not_add_tables_to_an_existing_database(tmp_path: Path) -> None:
    """An existing schema belongs to Alembic; the bootstrap must not add tables."""

    database_path = tmp_path / "legacy.sqlite3"
    with sqlite3.connect(database_path) as connection:
        connection.execute(
            "CREATE TABLE seasons ("
            "id INTEGER PRIMARY KEY, year INTEGER NOT NULL, created_at DATETIME NOT NULL)"
        )

    database = Database(f"sqlite:///{database_path.as_posix()}")
    try:
        database.create_schema()
        with database.session() as session:
            tables = set(
                session.execute(text("SELECT name FROM sqlite_master WHERE type='table'"))
                .scalars()
                .all()
            )
    finally:
        database.dispose()

    assert tables == {"seasons"}
