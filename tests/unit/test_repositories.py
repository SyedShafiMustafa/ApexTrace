from __future__ import annotations

import pytest
from sqlalchemy.exc import IntegrityError

from apextrace.db.database import Database
from apextrace.models import Event, IngestionRun, Lap, Season, SessionDriver, TelemetryDataset
from apextrace.models.enums import IngestionStatus, TelemetryStatus
from apextrace.repositories import (
    EventRepository,
    IngestionRunRepository,
    LapRepository,
    SeasonRepository,
    SessionDriverRepository,
    SessionRepository,
    TelemetryDatasetRepository,
)


def _chain(database: Database) -> tuple[int, int, int]:
    with database.session() as session:
        season = SeasonRepository(session).get_or_create(2024)
        event = EventRepository(session).get_or_create(
            season.id, 16, name="Italian Grand Prix", country="Italy", location="Monza",
            event_date=None,
        )
        race = SessionRepository(session).get_or_create(
            event.id, "Q", name="Qualifying", session_date=None, session_start=None,
            session_end=None, fastf1_version="test",
        )
        return season.id, event.id, race.id


def test_season_get_or_create_is_idempotent(database: Database) -> None:
    with database.session() as session:
        first = SeasonRepository(session).get_or_create(2024).id
    with database.session() as session:
        second = SeasonRepository(session).get_or_create(2024).id
        assert first == second
        assert session.query(Season).count() == 1


def test_event_refreshes_descriptive_fields_without_changing_identity(
    database: Database,
) -> None:
    season_id, event_id, _ = _chain(database)

    with database.session() as session:
        event = EventRepository(session).get_or_create(
            season_id, 16, name="Italian GP", country="Italy", location="Monza",
            event_date=None,
        )
        assert event.id == event_id
        assert event.name == "Italian GP"

    with database.session() as session:
        assert session.query(Event).count() == 1


def test_session_get_or_create_preserves_ingestion_state(database: Database) -> None:
    _, event_id, session_id = _chain(database)

    with database.session() as session:
        row = SessionRepository(session).get(event_id, "Q")
        assert row is not None
        row.status = "completed"
        row.last_ingested_at = row.created_at

    with database.session() as session:
        row = SessionRepository(session).get_or_create(
            event_id, "Q", name="Qualifying Session", session_date=None,
            session_start=None, session_end=None, fastf1_version="test",
        )
        assert row.id == session_id
        assert row.name == "Qualifying Session"
        assert row.status == "completed"
        assert row.last_ingested_at is not None


def test_driver_upsert_updates_and_does_not_duplicate(database: Database) -> None:
    _, _, session_id = _chain(database)

    with database.session() as session:
        first = SessionDriverRepository(session).upsert(
            session_id, driver_number="16", abbreviation="LEC",
            full_name="Charles Leclerc", team_name="Ferrari", team_color="DC0000",
        )
        first_id = first.id

    with database.session() as session:
        updated = SessionDriverRepository(session).upsert(
            session_id, driver_number="16", abbreviation="LEC",
            full_name="Charles Leclerc", team_name="Scuderia Ferrari", team_color="FF0000",
        )
        assert updated.id == first_id
        assert updated.team_name == "Scuderia Ferrari"
        assert session.query(SessionDriver).count() == 1


def test_same_driver_number_can_appear_in_two_sessions(database: Database) -> None:
    season_id, event_id, _ = _chain(database)

    with database.session() as session:
        event = EventRepository(session).get(event_id, 16)
        assert event is not None
        race = SessionRepository(session).get_or_create(
            event.id, "R", name="Race", session_date=None, session_start=None,
            session_end=None, fastf1_version="test",
        )
        SessionDriverRepository(session).upsert(
            race.id, driver_number="16", abbreviation="LEC", full_name=None,
            team_name=None, team_color=None,
        )
        qualifying = SessionRepository(session).get(event_id, "Q")
        assert qualifying is not None
        SessionDriverRepository(session).upsert(
            qualifying.id, driver_number="16", abbreviation="LEC", full_name=None,
            team_name=None, team_color=None,
        )

    with database.session() as session:
        assert session.query(SessionDriver).count() == 2


def test_lap_upsert_preserves_telemetry_state(database: Database) -> None:
    _, _, session_id = _chain(database)

    with database.session() as session:
        driver = SessionDriverRepository(session).upsert(
            session_id, driver_number="16", abbreviation="LEC", full_name=None,
            team_name=None, team_color=None,
        )
        lap = LapRepository(session).upsert(
            driver.id, lap_number=1, lap_start_time_seconds=None, lap_time_seconds=80.1,
            sector1_seconds=None, sector2_seconds=None, sector3_seconds=None,
            stint_number=1, compound="SOFT", tyre_life_laps=1.0, is_fresh_tyre=True,
            pit_in_time_seconds=None, pit_out_time_seconds=None,
            is_personal_best=False, is_deleted=False,
        )
        lap_id = lap.id
        driver_id = driver.id
        LapRepository(session).set_telemetry_status(lap_id, TelemetryStatus.AVAILABLE)

    with database.session() as session:
        LapRepository(session).upsert(
            driver_id, lap_number=1, lap_start_time_seconds=None,
            lap_time_seconds=80.2, sector1_seconds=None, sector2_seconds=None,
            sector3_seconds=None, stint_number=1, compound="SOFT", tyre_life_laps=1.0,
            is_fresh_tyre=True, pit_in_time_seconds=None, pit_out_time_seconds=None,
            is_personal_best=False, is_deleted=False,
        )

    with database.session() as session:
        lap = session.query(Lap).one()
        assert lap.lap_time_seconds == pytest.approx(80.2)
        assert lap.telemetry_status == "available"
        assert session.query(Lap).count() == 1


def test_set_telemetry_status_records_reason_and_rejects_unknown_lap(
    database: Database,
) -> None:
    with pytest.raises(LookupError):
        with database.session() as session:
            LapRepository(session).set_telemetry_status(12345, TelemetryStatus.FAILED)

    _, _, session_id = _chain(database)
    with database.session() as session:
        driver = SessionDriverRepository(session).upsert(
            session_id, driver_number="16", abbreviation="LEC", full_name=None,
            team_name=None, team_color=None,
        )
        lap = LapRepository(session).upsert(
            driver.id, lap_number=1, lap_start_time_seconds=None, lap_time_seconds=80.0,
            sector1_seconds=None, sector2_seconds=None, sector3_seconds=None,
            stint_number=None, compound=None, tyre_life_laps=None, is_fresh_tyre=None,
            pit_in_time_seconds=None, pit_out_time_seconds=None, is_personal_best=None,
            is_deleted=None,
        )
        LapRepository(session).set_telemetry_status(
            lap.id, TelemetryStatus.FAILED, reason="synthetic failure"
        )

    with database.session() as session:
        lap = session.query(Lap).one()
        assert lap.telemetry_status == "failed"
        assert lap.telemetry_failure_reason == "synthetic failure"


def test_dataset_registration_updates_one_row_per_lap(database: Database) -> None:
    _, _, session_id = _chain(database)

    with database.session() as session:
        driver = SessionDriverRepository(session).upsert(
            session_id, driver_number="16", abbreviation="LEC", full_name=None,
            team_name=None, team_color=None,
        )
        lap = LapRepository(session).upsert(
            driver.id, lap_number=1, lap_start_time_seconds=None, lap_time_seconds=80.0,
            sector1_seconds=None, sector2_seconds=None, sector3_seconds=None,
            stint_number=None, compound=None, tyre_life_laps=None, is_fresh_tyre=None,
            pit_in_time_seconds=None, pit_out_time_seconds=None, is_personal_best=None,
            is_deleted=None,
        )
        lap_id = lap.id
        TelemetryDatasetRepository(session).register(
            lap_id, relative_path="a/lap_001.parquet", row_count=10,
            columns_json='["Speed"]', file_size_bytes=100, sha256="a" * 64,
            storage_schema_version=1, fastf1_version="test",
        )

    with database.session() as session:
        TelemetryDatasetRepository(session).register(
            lap_id, relative_path="a/lap_001.parquet", row_count=12,
            columns_json='["Speed", "Brake"]', file_size_bytes=120, sha256="b" * 64,
            storage_schema_version=1, fastf1_version="test",
        )

    with database.session() as session:
        dataset = session.query(TelemetryDataset).one()
        assert dataset.row_count == 12
        assert dataset.sha256 == "b" * 64


def test_two_laps_cannot_reference_the_same_file(database: Database) -> None:
    _, _, session_id = _chain(database)

    with database.session() as session:
        driver = SessionDriverRepository(session).upsert(
            session_id, driver_number="16", abbreviation="LEC", full_name=None,
            team_name=None, team_color=None,
        )
        repository = LapRepository(session)
        first = repository.upsert(
            driver.id, lap_number=1, lap_start_time_seconds=None, lap_time_seconds=80.0,
            sector1_seconds=None, sector2_seconds=None, sector3_seconds=None,
            stint_number=None, compound=None, tyre_life_laps=None, is_fresh_tyre=None,
            pit_in_time_seconds=None, pit_out_time_seconds=None, is_personal_best=None,
            is_deleted=None,
        )
        second = repository.upsert(
            driver.id, lap_number=2, lap_start_time_seconds=None, lap_time_seconds=81.0,
            sector1_seconds=None, sector2_seconds=None, sector3_seconds=None,
            stint_number=None, compound=None, tyre_life_laps=None, is_fresh_tyre=None,
            pit_in_time_seconds=None, pit_out_time_seconds=None, is_personal_best=None,
            is_deleted=None,
        )
        datasets = TelemetryDatasetRepository(session)
        datasets.register(
            first.id, relative_path="a/lap_001.parquet", row_count=10,
            columns_json="[]", file_size_bytes=10, sha256="a" * 64,
            storage_schema_version=1, fastf1_version="test",
        )
        second_lap_id = second.id
        driver_id = driver.id

    with pytest.raises(IntegrityError):
        with database.session() as session:
            second_lap = LapRepository(session).get(driver_id, 2)
            assert second_lap is not None
            assert second_lap.id == second_lap_id
            TelemetryDatasetRepository(session).register(
                second_lap_id, relative_path="a/lap_001.parquet", row_count=10,
                columns_json="[]", file_size_bytes=10, sha256="c" * 64,
                storage_schema_version=1, fastf1_version="test",
            )


def test_ingestion_run_lifecycle(database: Database) -> None:
    _, _, session_id = _chain(database)

    with database.session() as session:
        run = IngestionRunRepository(session).start(session_id, driver_filter="16")
        run_id = run.id
        assert run.status == "running"
        assert run.completed_at is None

    with database.session() as session:
        run = IngestionRunRepository(session).finalize(
            run_id, status=IngestionStatus.PARTIAL, drivers_processed=1,
            laps_processed=2, telemetry_files_written=1, telemetry_rows_stored=8,
            message="written=1 skipped=0 unavailable=1 failed=0",
        )
        assert run.status == "partial"
        assert run.completed_at is not None
        assert run.telemetry_rows_stored == 8
        assert run.driver_filter == "16"

    with database.session() as session:
        assert session.query(IngestionRun).count() == 1
