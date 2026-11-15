from __future__ import annotations

from datetime import date, datetime

import pytest
from sqlalchemy.exc import IntegrityError

from apextrace.db.database import Database
from apextrace.models import (
    Event,
    Lap,
    Season,
    Session,
    SessionDriver,
    TelemetryDataset,
)


def _build_chain(database: Database) -> tuple[int, int, int, int]:
    with database.session() as session:
        season = Season(year=2024)
        session.add(season)
        session.flush()
        event = Event(
            season_id=season.id,
            round_number=16,
            name="Italian Grand Prix",
            country="Italy",
            location="Monza",
            event_date=date(2024, 8, 30),
        )
        session.add(event)
        session.flush()
        race = Session(
            event_id=event.id,
            code="Q",
            name="Qualifying",
            session_date=datetime(2024, 8, 31, 14, 0),
        )
        session.add(race)
        session.flush()
        driver = SessionDriver(
            session_id=race.id,
            driver_number="16",
            abbreviation="LEC",
            full_name="Charles Leclerc",
            team_name="Ferrari",
        )
        session.add(driver)
        session.flush()
        lap = Lap(session_driver_id=driver.id, lap_number=1, lap_time_seconds=80.5)
        session.add(lap)
        session.flush()
        return season.id, event.id, race.id, driver.id


def test_relationships_navigate_both_directions(database: Database) -> None:
    _build_chain(database)

    with database.session() as session:
        season = session.query(Season).one()
        assert [event.name for event in season.events] == ["Italian Grand Prix"]
        event = season.events[0]
        assert event.season.year == 2024
        assert [item.code for item in event.sessions] == ["Q"]
        race = event.sessions[0]
        assert [item.driver_number for item in race.drivers] == ["16"]
        driver = race.drivers[0]
        assert [lap.lap_number for lap in driver.laps] == [1]
        assert driver.laps[0].session_driver.abbreviation == "LEC"


def test_lap_time_may_be_null_and_is_not_zero(database: Database) -> None:
    _build_chain(database)

    with database.session() as session:
        driver = session.query(SessionDriver).one()
        session.add(
            Lap(session_driver_id=driver.id, lap_number=2, lap_time_seconds=None)
        )

    with database.session() as session:
        lap = session.query(Lap).filter_by(lap_number=2).one()
        assert lap.lap_time_seconds is None


def test_duplicate_lap_number_for_driver_is_rejected(database: Database) -> None:
    _build_chain(database)

    with pytest.raises(IntegrityError):
        with database.session() as session:
            driver = session.query(SessionDriver).one()
            session.add(Lap(session_driver_id=driver.id, lap_number=1))


def test_invalid_telemetry_status_is_rejected(database: Database) -> None:
    _build_chain(database)

    with pytest.raises(IntegrityError):
        with database.session() as session:
            lap = session.query(Lap).one()
            lap.telemetry_status = "definitely-not-a-status"


def test_dataset_is_unique_per_lap(database: Database) -> None:
    _build_chain(database)

    with database.session() as session:
        lap = session.query(Lap).one()
        session.add(
            TelemetryDataset(
                lap_id=lap.id,
                relative_path="a/lap_001.parquet",
                row_count=10,
                columns_json='["Speed"]',
                file_size_bytes=100,
                sha256="a" * 64,
                storage_schema_version=1,
                fastf1_version="test",
            )
        )

    with pytest.raises(IntegrityError):
        with database.session() as session:
            lap = session.query(Lap).one()
            session.add(
                TelemetryDataset(
                    lap_id=lap.id,
                    relative_path="a/lap_001_copy.parquet",
                    row_count=10,
                    columns_json='["Speed"]',
                    file_size_bytes=100,
                    sha256="b" * 64,
                    storage_schema_version=1,
                    fastf1_version="test",
                )
            )


def test_deleting_a_season_cascades_to_laps_and_datasets(database: Database) -> None:
    _build_chain(database)
    with database.session() as session:
        lap = session.query(Lap).one()
        session.add(
            TelemetryDataset(
                lap_id=lap.id,
                relative_path="a/lap_001.parquet",
                row_count=10,
                columns_json='["Speed"]',
                file_size_bytes=100,
                sha256="a" * 64,
                storage_schema_version=1,
                fastf1_version="test",
            )
        )

    with database.session() as session:
        session.delete(session.query(Season).one())

    with database.session() as session:
        assert session.query(Season).count() == 0
        assert session.query(Event).count() == 0
        assert session.query(Session).count() == 0
        assert session.query(SessionDriver).count() == 0
        assert session.query(Lap).count() == 0
        assert session.query(TelemetryDataset).count() == 0
