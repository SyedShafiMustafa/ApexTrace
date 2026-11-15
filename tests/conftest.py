from __future__ import annotations

from collections.abc import Callable, Iterator
from pathlib import Path

import pandas as pd
import pytest
from fastapi.testclient import TestClient
from support import FakeTelemetrySource, make_snapshot, synthetic_telemetry

from apextrace.db.database import Database
from apextrace.ingestion.dto import DriverInfo, SessionSnapshot
from apextrace.main import create_app
from apextrace.storage.telemetry_store import TelemetryStore


@pytest.fixture
def client() -> TestClient:
    return TestClient(create_app())


@pytest.fixture
def database(tmp_path: Path) -> Iterator[Database]:
    """An isolated file-backed SQLite database with the schema created."""

    url = f"sqlite:///{(tmp_path / 'metadata.sqlite3').as_posix()}"
    db = Database(url)
    db.create_schema()
    try:
        yield db
    finally:
        db.dispose()


@pytest.fixture
def store(tmp_path: Path) -> TelemetryStore:
    return TelemetryStore(tmp_path / "telemetry")


@pytest.fixture
def telemetry_frame() -> Callable[..., pd.DataFrame]:
    return synthetic_telemetry


@pytest.fixture
def snapshot() -> Callable[..., SessionSnapshot]:
    return make_snapshot


@pytest.fixture
def make_source() -> Callable[..., FakeTelemetrySource]:
    return FakeTelemetrySource


@pytest.fixture
def driver() -> DriverInfo:
    return DriverInfo(
        number="16",
        abbreviation="LEC",
        full_name="Charles Leclerc",
        team_name="Ferrari",
        team_color="DC0000",
    )
