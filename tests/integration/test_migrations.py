from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import select

from apextrace.db.database import Database
from apextrace.models import Season


def migration_config(database_url: str) -> Config:
    config = Config()
    config.set_main_option("script_location", "apextrace:migrations")
    config.attributes["database_url"] = database_url
    return config


def test_initial_migration_upgrade_check_and_downgrade(tmp_path: Path) -> None:
    database_path = tmp_path / "migrated.sqlite3"
    config = migration_config(f"sqlite:///{database_path.as_posix()}")

    command.upgrade(config, "head")
    command.check(config)

    with sqlite3.connect(database_path) as connection:
        tables = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
        }
        assert {
            "seasons",
            "events",
            "sessions",
            "session_drivers",
            "laps",
            "telemetry_datasets",
            "ingestion_runs",
            "alembic_version",
        } <= tables
        assert connection.execute("PRAGMA foreign_key_list(events)").fetchall()

    command.downgrade(config, "base")
    with sqlite3.connect(database_path) as connection:
        remaining = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
        }
    assert not remaining.intersection(
        {
            "seasons",
            "events",
            "sessions",
            "session_drivers",
            "laps",
            "telemetry_datasets",
            "ingestion_runs",
        }
    )


def test_existing_create_all_database_can_be_stamped_without_data_loss(
    tmp_path: Path,
) -> None:
    database_path = tmp_path / "existing.sqlite3"
    url = f"sqlite:///{database_path.as_posix()}"
    database = Database(url)
    database.create_schema()
    with database.session() as session:
        session.add(Season(year=2022))
    database.dispose()

    config = migration_config(url)
    command.stamp(config, "head")
    command.upgrade(config, "head")

    database = Database(url)
    try:
        with database.session_factory() as session:
            assert session.scalar(select(Season.year)) == 2022
    finally:
        database.dispose()


def test_migration_scripts_resolve_from_the_installed_package(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The container installs the package and resolves ``apextrace:migrations``."""

    monkeypatch.chdir(tmp_path)

    from apextrace.db.migrations import MIGRATION_SCRIPT_LOCATION, head_revision

    config = Config()
    config.set_main_option("script_location", MIGRATION_SCRIPT_LOCATION)
    assert MIGRATION_SCRIPT_LOCATION == "apextrace:migrations"
    assert head_revision() == "e38c381df567"
