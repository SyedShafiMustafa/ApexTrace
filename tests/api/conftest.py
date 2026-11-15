"""Isolated fixtures for API tests.

Every API test runs against a temporary SQLite file with the catalogue seeded
through the repositories. The real ``data/metadata.sqlite3`` is never resolved:
an autouse guard replaces ``get_database`` with a function that fails loudly.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from pathlib import Path

import numpy as np
import pytest
from analytics_support import lap_frame
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from apextrace.api.dependencies import get_corner_metadata_store, get_store
from apextrace.db.database import Database, get_db_session
from apextrace.main import create_app
from apextrace.models import Lap, SessionDriver
from apextrace.repositories.catalog import (
    EventRepository,
    SeasonRepository,
    SessionRepository,
)
from apextrace.repositories.datasets import TelemetryDatasetRepository
from apextrace.repositories.participants import LapRepository, SessionDriverRepository
from apextrace.services.corner_metadata import CornerSnapshotStore
from apextrace.storage.telemetry_store import TelemetryStore

FIRST_SESSION_DATE = datetime(2021, 5, 8, 13, 0, tzinfo=UTC)


@dataclass(frozen=True, slots=True)
class CatalogSeed:
    """Identifiers created by the catalogue seed."""

    season_ids: dict[int, int] = field(default_factory=dict)
    event_ids: dict[str, int] = field(default_factory=dict)
    session_ids: dict[str, int] = field(default_factory=dict)
    lap_ids: list[int] = field(default_factory=list)
    dataset_lap_ids: list[int] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class TelemetrySeed:
    """Laps whose telemetry files exist in the temporary store."""

    session_id: int
    clean_slow_lap: int
    clean_fast_lap: int
    unusable_lap: int
    gapped_lap: int
    other_session_lap: int
    no_dataset_lap: int


@pytest.fixture(autouse=True)
def _never_resolve_the_real_database(monkeypatch: pytest.MonkeyPatch) -> None:
    """Fail any API test that would fall back to the project's real database."""

    def _explode(*args: object, **kwargs: object) -> Database:
        raise AssertionError(
            "API tests must inject a temporary database; the real database was requested"
        )

    monkeypatch.setattr("apextrace.db.database.get_database", _explode)


@pytest.fixture
def api_database(tmp_path: Path) -> Iterator[Database]:
    """An isolated file-backed SQLite database with the schema created."""

    url = f"sqlite:///{(tmp_path / 'api-metadata.sqlite3').as_posix()}"
    database = Database(url)
    database.create_schema()
    try:
        yield database
    finally:
        database.dispose()


@pytest.fixture
def telemetry_store(tmp_path: Path) -> TelemetryStore:
    """A telemetry directory inside the test's temporary tree.

    API tests can therefore never read ``data/telemetry``: the dependency that
    builds the real store is overridden in ``api_app``.
    """

    return TelemetryStore(tmp_path / "telemetry")


#: Synthetic markers for the seeded ``2022-r16-Q`` session. The seeded laps are
#: 200 m long, so the third marker deliberately has an exit boundary past the
#: lap's end and exercises the start/finish wrapping path.
CORNER_SNAPSHOT_CORNERS: tuple[dict[str, object], ...] = (
    {"number": 1, "letter": "", "x": 1.0, "y": 2.0, "angle": 10.0, "marker_distance_m": 40.0},
    {"number": 2, "letter": "", "x": 3.0, "y": 4.0, "angle": 20.0, "marker_distance_m": 120.0},
    {"number": 3, "letter": "", "x": 5.0, "y": 6.0, "angle": 30.0, "marker_distance_m": 190.0},
)


def corner_snapshot_payload(
    corners: tuple[dict[str, object], ...] = CORNER_SNAPSHOT_CORNERS,
) -> dict[str, object]:
    """Build a valid snapshot document for the seeded qualifying session."""

    return {
        "schema_version": 1,
        "year": 2022,
        "round_number": 16,
        "session_code": "Q",
        "session_name": "Qualifying",
        "event_name": "Italian Grand Prix",
        "country": "Italy",
        "location": "Monza",
        "circuit_key": 39,
        "circuit_name": "Monza",
        "rotation": 95.0,
        "corner_count": len(corners),
        "reference_lap": {
            "driver_number": "16",
            "lap_number": 1,
            "lap_time_seconds": 81.0,
        },
        "fastf1_version": "3.9.0",
        "source": "Synthetic markers",
        "generated_at": "2026-11-01T12:00:00Z",
        "corners": list(corners),
    }


@pytest.fixture
def corner_snapshot_store(tmp_path: Path) -> CornerSnapshotStore:
    """A snapshot store in the test's temporary tree, never the packaged resources."""

    root = tmp_path / "circuits"
    root.mkdir()
    (root / "2022-r16-Q.json").write_text(
        json.dumps(corner_snapshot_payload(), indent=2), encoding="utf-8"
    )
    return CornerSnapshotStore(root)


@pytest.fixture
def api_app(
    api_database: Database,
    telemetry_store: TelemetryStore,
    corner_snapshot_store: CornerSnapshotStore,
) -> FastAPI:
    """The real application wired to the temporary database, store and snapshots."""

    application = create_app()

    def override_session() -> Iterator[Session]:
        session = api_database.session_factory()
        try:
            yield session
        finally:
            session.close()

    application.dependency_overrides[get_db_session] = override_session
    application.dependency_overrides[get_store] = lambda: telemetry_store
    application.dependency_overrides[get_corner_metadata_store] = lambda: corner_snapshot_store
    return application


@pytest.fixture
def api_client(api_app: FastAPI) -> TestClient:
    return TestClient(api_app)


def _add_driver(
    session: Session,
    session_id: int,
    *,
    number: str,
    abbreviation: str,
    full_name: str,
) -> int:
    driver = SessionDriverRepository(session).upsert(
        session_id,
        driver_number=number,
        abbreviation=abbreviation,
        full_name=full_name,
        team_name="Synthetic Racing",
        team_color="123456",
    )
    return driver.id


def _add_lap(
    session: Session,
    driver_id: int,
    *,
    lap_number: int,
    lap_time_seconds: float | None,
    telemetry_status: str,
) -> int:
    lap = LapRepository(session).upsert(
        driver_id,
        lap_number=lap_number,
        lap_start_time_seconds=None if lap_time_seconds is None else lap_number * 100.0,
        lap_time_seconds=lap_time_seconds,
        sector1_seconds=None,
        sector2_seconds=None,
        sector3_seconds=None,
        stint_number=1,
        compound="SOFT",
        tyre_life_laps=float(lap_number),
        is_fresh_tyre=True,
        pit_in_time_seconds=None,
        pit_out_time_seconds=None,
        is_personal_best=False,
        is_deleted=False,
    )
    lap.telemetry_status = telemetry_status
    session.flush()
    return lap.id


def seed_catalog(database: Database) -> CatalogSeed:
    """Seed two seasons, three events and five sessions.

    Shapes are chosen so ordering, pagination and aggregate counts are actually
    exercised: five sessions with different driver/lap totals, driver numbers
    whose numeric order (1, 2, 10, 16) differs from their text order.
    """

    season_ids: dict[int, int] = {}
    event_ids: dict[str, int] = {}
    session_ids: dict[str, int] = {}
    lap_ids: list[int] = []
    dataset_lap_ids: list[int] = []

    with database.session() as session:
        seasons = SeasonRepository(session)
        events = EventRepository(session)
        sessions = SessionRepository(session)

        for year in (2021, 2022):
            season_ids[year] = seasons.get_or_create(year).id

        event_ids["2022-r1"] = events.get_or_create(
            season_ids[2022],
            1,
            name="Bahrain Grand Prix",
            country="Bahrain",
            location="Sakhir",
            event_date=date(2022, 3, 20),
        ).id
        event_ids["2022-r16"] = events.get_or_create(
            season_ids[2022],
            16,
            name="Italian Grand Prix",
            country="Italy",
            location="Monza",
            event_date=date(2022, 9, 11),
        ).id
        event_ids["2021-r1"] = events.get_or_create(
            season_ids[2021],
            1,
            name="Spanish Grand Prix",
            country="Spain",
            location="Barcelona",
            event_date=date(2021, 5, 9),
        ).id

        session_ids["2022-r16-q"] = sessions.get_or_create(
            event_ids["2022-r16"],
            "Q",
            name="Qualifying",
            session_date=datetime(2022, 9, 10, 14, 0, tzinfo=UTC),
            session_start=datetime(2022, 9, 10, 14, 0, tzinfo=UTC),
            session_end=datetime(2022, 9, 10, 15, 0, tzinfo=UTC),
            fastf1_version="3.9.0",
        ).id
        session_ids["2022-r16-r"] = sessions.get_or_create(
            event_ids["2022-r16"],
            "R",
            name="Race",
            session_date=datetime(2022, 9, 11, 13, 0, tzinfo=UTC),
            session_start=datetime(2022, 9, 11, 13, 0, tzinfo=UTC),
            session_end=datetime(2022, 9, 11, 15, 0, tzinfo=UTC),
            fastf1_version="3.9.0",
        ).id
        session_ids["2022-r1-q"] = sessions.get_or_create(
            event_ids["2022-r1"],
            "Q",
            name="Qualifying",
            session_date=datetime(2022, 3, 19, 15, 0, tzinfo=UTC),
            session_start=None,
            session_end=None,
            fastf1_version=None,
        ).id
        session_ids["2021-r1-q"] = sessions.get_or_create(
            event_ids["2021-r1"],
            "Q",
            name="Qualifying",
            session_date=FIRST_SESSION_DATE,
            session_start=None,
            session_end=None,
            fastf1_version="3.8.0",
        ).id
        session_ids["2021-r1-r"] = sessions.get_or_create(
            event_ids["2021-r1"],
            "R",
            name="Race",
            session_date=datetime(2021, 5, 9, 13, 0, tzinfo=UTC),
            session_start=None,
            session_end=None,
            fastf1_version="3.8.0",
        ).id

        # 2022 Italian GP Qualifying: 4 drivers, 8 laps, 2 datasets.
        drivers = {
            "16": _add_driver(
                session,
                session_ids["2022-r16-q"],
                number="16",
                abbreviation="LEC",
                full_name="Charles Leclerc",
            ),
            "1": _add_driver(
                session,
                session_ids["2022-r16-q"],
                number="1",
                abbreviation="VER",
                full_name="Max Verstappen",
            ),
            "2": _add_driver(
                session,
                session_ids["2022-r16-q"],
                number="2",
                abbreviation="SAI",
                full_name="Carlos Sainz",
            ),
            "10": _add_driver(
                session,
                session_ids["2022-r16-q"],
                number="10",
                abbreviation="GAS",
                full_name="Pierre Gasly",
            ),
        }
        lap_plan = {
            "16": [1, 2, 3],
            "1": [1, 2],
            "2": [1],
            "10": [1, 2],
        }
        for number, lap_numbers in lap_plan.items():
            for lap_number in lap_numbers:
                lap_id = _add_lap(
                    session,
                    drivers[number],
                    lap_number=lap_number,
                    lap_time_seconds=80.0 + lap_number,
                    telemetry_status="available"
                    if number == "16" and lap_number < 3
                    else "pending",
                )
                lap_ids.append(lap_id)
                if number == "16" and lap_number < 3:
                    TelemetryDatasetRepository(session).register(
                        lap_id,
                        relative_path=f"2022/16_italian_grand_prix/q/16/lap_{lap_number:03d}.parquet",
                        row_count=100,
                        columns_json='["Speed"]',
                        file_size_bytes=1000,
                        sha256="a" * 64,
                        storage_schema_version=1,
                        fastf1_version="3.9.0",
                    )
                    dataset_lap_ids.append(lap_id)

        # 2022 Italian GP Race: 2 drivers, 2 laps.
        race_drivers = [
            _add_driver(
                session,
                session_ids["2022-r16-r"],
                number="16",
                abbreviation="LEC",
                full_name="Charles Leclerc",
            ),
            _add_driver(
                session,
                session_ids["2022-r16-r"],
                number="1",
                abbreviation="VER",
                full_name="Max Verstappen",
            ),
        ]
        for driver_id in race_drivers:
            lap_ids.append(
                _add_lap(
                    session,
                    driver_id,
                    lap_number=1,
                    lap_time_seconds=None,
                    telemetry_status="unavailable",
                )
            )

        # 2022 Bahrain Qualifying: 1 driver, 1 lap.
        bahrain_driver = _add_driver(
            session,
            session_ids["2022-r1-q"],
            number="16",
            abbreviation="LEC",
            full_name="Charles Leclerc",
        )
        lap_ids.append(
            _add_lap(
                session,
                bahrain_driver,
                lap_number=1,
                lap_time_seconds=91.5,
                telemetry_status="available",
            )
        )

        # 2021 Spanish Qualifying: 1 driver, 1 lap.
        spanish_driver = _add_driver(
            session,
            session_ids["2021-r1-q"],
            number="44",
            abbreviation="HAM",
            full_name="Lewis Hamilton",
        )
        lap_ids.append(
            _add_lap(
                session,
                spanish_driver,
                lap_number=1,
                lap_time_seconds=78.0,
                telemetry_status="available",
            )
        )

        # 2021 Spanish Race intentionally has no drivers or laps.

    return CatalogSeed(
        season_ids=season_ids,
        event_ids=event_ids,
        session_ids=session_ids,
        lap_ids=lap_ids,
        dataset_lap_ids=dataset_lap_ids,
    )


@pytest.fixture
def catalog(api_database: Database) -> CatalogSeed:
    return seed_catalog(api_database)


@pytest.fixture
def seeded_client(api_client: TestClient, catalog: CatalogSeed) -> tuple[TestClient, CatalogSeed]:
    return api_client, catalog


def _session_lap_ids(database: Database, session_id: int) -> dict[tuple[str, int], int]:
    with database.session() as session:
        rows = session.execute(
            select(Lap.id, SessionDriver.driver_number, Lap.lap_number)
            .join(SessionDriver, Lap.session_driver_id == SessionDriver.id)
            .where(SessionDriver.session_id == session_id)
        ).all()
    return {(number, lap): lap_id for lap_id, number, lap in rows}


def _write_lap(
    database: Database,
    store: TelemetryStore,
    *,
    lap_id: int,
    driver_number: str,
    lap_number: int,
    frame,
) -> int:
    relative_path = f"2022/16_italian_grand_prix/q/{driver_number}/lap_{lap_number:03d}.parquet"
    stored = store.write(frame, relative_path)
    with database.session() as session:
        TelemetryDatasetRepository(session).register(
            lap_id,
            relative_path=stored.relative_path,
            row_count=stored.row_count,
            columns_json='["Speed", "Throttle"]',
            file_size_bytes=stored.file_size_bytes,
            sha256=stored.sha256,
            storage_schema_version=stored.storage_schema_version,
            fastf1_version="3.9.0",
        )
        lap = session.get(Lap, lap_id)
        assert lap is not None
        lap.telemetry_status = "available"
    return lap_id


@pytest.fixture
def telemetry_catalog(
    api_database: Database,
    catalog: CatalogSeed,
    telemetry_store: TelemetryStore,
) -> TelemetrySeed:
    """Write real Parquet files for four laps of the seeded qualifying session."""

    session_id = catalog.session_ids["2022-r16-q"]
    ids = _session_lap_ids(api_database, session_id)

    distance = np.arange(0.0, 201.0, 10.0)
    slow = _write_lap(
        api_database,
        telemetry_store,
        lap_id=ids[("16", 1)],
        driver_number="16",
        lap_number=1,
        frame=lap_frame(elapsed=distance / 40.0, distance=distance, speed=100.0 + distance / 2.0),
    )
    fast = _write_lap(
        api_database,
        telemetry_store,
        lap_id=ids[("1", 1)],
        driver_number="1",
        lap_number=1,
        frame=lap_frame(elapsed=distance / 50.0, distance=distance, speed=150.0 + distance / 2.0),
    )
    unusable = _write_lap(
        api_database,
        telemetry_store,
        lap_id=ids[("16", 2)],
        driver_number="16",
        lap_number=2,
        frame=lap_frame(
            elapsed=[0.0, 0.1, 0.2],
            distance=[0.0, 10.0, 20.0],
            include_time=False,
        ),
    )
    gapped_distance = np.concatenate((np.arange(0.0, 101.0, 10.0), np.arange(300.0, 401.0, 10.0)))
    gapped = _write_lap(
        api_database,
        telemetry_store,
        lap_id=ids[("1", 2)],
        driver_number="1",
        lap_number=2,
        frame=lap_frame(elapsed=gapped_distance / 50.0, distance=gapped_distance),
    )

    return TelemetrySeed(
        session_id=session_id,
        clean_slow_lap=slow,
        clean_fast_lap=fast,
        unusable_lap=unusable,
        gapped_lap=gapped,
        other_session_lap=catalog.lap_ids[8],
        no_dataset_lap=ids[("2", 1)],
    )


@pytest.fixture
def telemetry_client(api_client: TestClient, telemetry_catalog: TelemetrySeed) -> TestClient:
    return api_client
