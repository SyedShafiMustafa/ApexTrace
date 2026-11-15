from __future__ import annotations

from datetime import date

import numpy as np
import pandas as pd
import pytest
from analytics_support import lap_frame

from apextrace.analytics.alignment import AlignmentConfig
from apextrace.analytics.delta import compute_delta
from apextrace.analytics.errors import TelemetryLoadError
from apextrace.analytics.intervals import compute_gain_loss
from apextrace.analytics.loader import SessionTelemetryLoader, prepare_loaded
from apextrace.analytics.overlay import build_overlay
from apextrace.db.database import Database
from apextrace.models import TelemetryDataset
from apextrace.models.enums import TelemetryStatus
from apextrace.repositories.catalog import (
    EventRepository,
    SeasonRepository,
    SessionRepository,
)
from apextrace.repositories.datasets import TelemetryDatasetRepository
from apextrace.repositories.participants import LapRepository, SessionDriverRepository
from apextrace.storage.telemetry_store import TelemetryStore, columns_to_json

YEAR = 2022
ROUND = 16
EVENT = "Italian Grand Prix"
SESSION = "Q"


def seed_session(database: Database) -> int:
    with database.session() as session:
        season = SeasonRepository(session).get_or_create(YEAR)
        event = EventRepository(session).get_or_create(
            season.id,
            ROUND,
            name=EVENT,
            country="Italy",
            location="Monza",
            event_date=date(2022, 9, 11),
        )
        race_session = SessionRepository(session).get_or_create(
            event.id,
            SESSION,
            name="Qualifying",
            session_date=None,
            session_start=None,
            session_end=None,
            fastf1_version="3.9.0",
        )
        return race_session.id


def add_lap(
    database: Database,
    store: TelemetryStore,
    session_id: int,
    *,
    driver_number: str,
    abbreviation: str,
    lap_number: int,
    frame: pd.DataFrame,
    lap_time_seconds: float | None = 90.0,
    lap_start_time_seconds: float | None = None,
) -> int:
    with database.session() as session:
        driver = SessionDriverRepository(session).upsert(
            session_id,
            driver_number=driver_number,
            abbreviation=abbreviation,
            full_name=f"Driver {driver_number}",
            team_name="Synthetic Racing",
            team_color=None,
        )
        lap = LapRepository(session).upsert(
            driver.id,
            lap_number=lap_number,
            lap_start_time_seconds=lap_start_time_seconds,
            lap_time_seconds=lap_time_seconds,
            sector1_seconds=None,
            sector2_seconds=None,
            sector3_seconds=None,
            stint_number=1,
            compound="SOFT",
            tyre_life_laps=1.0,
            is_fresh_tyre=True,
            pit_in_time_seconds=None,
            pit_out_time_seconds=None,
            is_personal_best=False,
            is_deleted=False,
        )
        relative_path = store.relative_path(
            year=YEAR,
            round_number=ROUND,
            event_name=EVENT,
            session_code=SESSION,
            driver_number=driver_number,
            lap_number=lap_number,
        )
        stored = store.write(frame, relative_path)
        TelemetryDatasetRepository(session).register(
            lap.id,
            relative_path=stored.relative_path,
            row_count=stored.row_count,
            columns_json=columns_to_json(stored.columns),
            file_size_bytes=stored.file_size_bytes,
            sha256=stored.sha256,
            storage_schema_version=stored.storage_schema_version,
            fastf1_version="3.9.0",
        )
        LapRepository(session).set_telemetry_status(
            lap.id, TelemetryStatus.AVAILABLE
        )
        return lap.id


def linear_lap_frame(*, metres_per_second: float, end_m: float = 100.0) -> pd.DataFrame:
    distance = np.arange(0.0, end_m + 1.0, 1.0)
    return lap_frame(elapsed=distance / metres_per_second, distance=distance)


def test_loader_reads_the_registered_parquet(database: Database, store: TelemetryStore) -> None:
    session_id = seed_session(database)
    frame = linear_lap_frame(metres_per_second=10.0)
    lap_id = add_lap(
        database,
        store,
        session_id,
        driver_number="16",
        abbreviation="LEC",
        lap_number=6,
        frame=frame,
    )

    with database.session() as session:
        loader = SessionTelemetryLoader(session, store)
        loaded = loader.load_lap(lap_id, verify_integrity=True)

    assert loaded.identity.driver_number == "16"
    assert loaded.identity.lap_number == 6
    assert loaded.identity.session_id == session_id
    assert len(loaded.frame) == len(frame)
    assert "Distance" in loaded.frame.columns


def test_loader_rejects_a_dataset_that_fails_integrity(
    database: Database, store: TelemetryStore
) -> None:
    session_id = seed_session(database)
    lap_id = add_lap(
        database,
        store,
        session_id,
        driver_number="16",
        abbreviation="LEC",
        lap_number=6,
        frame=linear_lap_frame(metres_per_second=10.0),
    )

    with database.session() as session:
        dataset = session.query(TelemetryDataset).filter_by(lap_id=lap_id).one()
        dataset.sha256 = "0" * 64

    with database.session() as session:
        loader = SessionTelemetryLoader(session, store)
        with pytest.raises(TelemetryLoadError, match="integrity"):
            loader.load_lap(lap_id, verify_integrity=True)


def test_loader_reports_a_lap_without_a_dataset(
    database: Database, store: TelemetryStore
) -> None:
    session_id = seed_session(database)
    with database.session() as session:
        driver = SessionDriverRepository(session).upsert(
            session_id,
            driver_number="16",
            abbreviation="LEC",
            full_name="Driver 16",
            team_name="Synthetic Racing",
            team_color=None,
        )
        lap = LapRepository(session).upsert(
            driver.id,
            lap_number=1,
            lap_start_time_seconds=None,
            lap_time_seconds=90.0,
            sector1_seconds=None,
            sector2_seconds=None,
            sector3_seconds=None,
            stint_number=1,
            compound="SOFT",
            tyre_life_laps=1.0,
            is_fresh_tyre=True,
            pit_in_time_seconds=None,
            pit_out_time_seconds=None,
            is_personal_best=False,
            is_deleted=False,
        )
        lap_id = lap.id

    with database.session() as session:
        loader = SessionTelemetryLoader(session, store)
        with pytest.raises(TelemetryLoadError, match="no registered telemetry dataset"):
            loader.load_lap(lap_id)


def test_loader_reports_a_missing_file(database: Database, store: TelemetryStore) -> None:
    session_id = seed_session(database)
    lap_id = add_lap(
        database,
        store,
        session_id,
        driver_number="16",
        abbreviation="LEC",
        lap_number=6,
        frame=linear_lap_frame(metres_per_second=10.0),
    )

    with database.session() as session:
        dataset = session.query(TelemetryDataset).filter_by(lap_id=lap_id).one()
        path = store.absolute_path(dataset.relative_path)
    path.unlink()

    with database.session() as session:
        loader = SessionTelemetryLoader(session, store)
        with pytest.raises(TelemetryLoadError, match="missing"):
            loader.load_lap(lap_id)


def test_loader_can_exclude_laps_without_a_lap_time(
    database: Database, store: TelemetryStore
) -> None:
    session_id = seed_session(database)
    add_lap(
        database,
        store,
        session_id,
        driver_number="16",
        abbreviation="LEC",
        lap_number=5,
        frame=linear_lap_frame(metres_per_second=10.0),
        lap_time_seconds=90.0,
    )
    add_lap(
        database,
        store,
        session_id,
        driver_number="16",
        abbreviation="LEC",
        lap_number=6,
        frame=linear_lap_frame(metres_per_second=10.0),
        lap_time_seconds=None,
    )

    with database.session() as session:
        loader = SessionTelemetryLoader(session, store)
        timed = loader.load_session_laps(session_id, require_lap_time=True)
        everything = loader.load_session_laps(session_id)

    assert [lap.identity.lap_number for lap in timed] == [5]
    assert [lap.identity.lap_number for lap in everything] == [5, 6]


def test_unknown_lap_is_reported(database: Database, store: TelemetryStore) -> None:
    seed_session(database)

    with database.session() as session:
        loader = SessionTelemetryLoader(session, store)
        with pytest.raises(TelemetryLoadError, match="does not exist"):
            loader.load_lap(999)


def test_full_comparison_pipeline_from_stored_parquet(
    database: Database, store: TelemetryStore
) -> None:
    session_id = seed_session(database)
    reference_frame = linear_lap_frame(metres_per_second=10.0)
    target_frame = linear_lap_frame(metres_per_second=5.0)
    reference_id = add_lap(
        database,
        store,
        session_id,
        driver_number="16",
        abbreviation="LEC",
        lap_number=6,
        frame=reference_frame,
    )
    target_id = add_lap(
        database,
        store,
        session_id,
        driver_number="1",
        abbreviation="VER",
        lap_number=6,
        frame=target_frame,
    )

    with database.session() as session:
        loader = SessionTelemetryLoader(session, store)
        reference = prepare_loaded(loader.load_lap(reference_id, verify_integrity=True))
        target = prepare_loaded(loader.load_lap(target_id, verify_integrity=True))

    assert reference.distance_source == "source"
    assert reference.time_source == "lap_time_channel"

    overlay = build_overlay(
        reference, [target], config=AlignmentConfig(spacing_m=5.0)
    )
    delta = compute_delta(reference, target, config=AlignmentConfig(spacing_m=5.0))
    gain_loss = compute_gain_loss(delta)

    assert overlay.channels == ("Speed", "Throttle", "Brake", "nGear", "RPM", "DRS")
    assert overlay.reference == reference.identity
    assert delta.delta_seconds[-1] == pytest.approx(10.0)
    assert delta.valid.all()
    assert gain_loss.intervals
    assert gain_loss.net_change_seconds == pytest.approx(10.0, abs=1e-6)
    assert all(
        np.isfinite(interval.net_change_seconds) for interval in gain_loss.intervals
    )
