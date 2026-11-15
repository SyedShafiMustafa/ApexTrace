from __future__ import annotations

import hashlib
from dataclasses import replace
from datetime import datetime
from pathlib import Path

import pytest
from sqlalchemy import inspect
from support import FakeTelemetrySource, make_snapshot, synthetic_telemetry

from apextrace.db.database import Database
from apextrace.ingestion.errors import (
    DriverNotFoundError,
    IngestionAbortedError,
    SessionLoadError,
)
from apextrace.ingestion.service import IngestionRequest, IngestionService
from apextrace.models import (
    Event,
    IngestionRun,
    Lap,
    Season,
    Session,
    SessionDriver,
    TelemetryDataset,
)


def _request(**overrides: object) -> IngestionRequest:
    values: dict[str, object] = {
        "year": 2024,
        "event": "Italian Grand Prix",
        "session_code": "Q",
    }
    values.update(overrides)
    return IngestionRequest(**values)  # type: ignore[arg-type]


def _service(
    database: Database,
    store: object,
    source: FakeTelemetrySource,
) -> IngestionService:
    return IngestionService(database=database, store=store, source=source)  # type: ignore[arg-type]


def test_full_ingestion_persists_metadata_and_telemetry(
    database: Database, store, make_source
) -> None:
    source = make_source(snapshot=make_snapshot(laps_per_driver=3))
    report = _service(database, store, source).ingest(_request())

    assert report.status == "completed"
    assert report.exit_code == 0
    assert report.drivers_processed == 2
    assert report.laps_processed == 6
    assert report.telemetry_files_written == 6
    assert report.telemetry_rows_stored == 48
    assert report.failed_laps == 0
    assert report.unavailable_laps == 0

    with database.session() as session:
        assert session.query(Season).count() == 1
        assert session.query(Event).count() == 1
        assert session.query(Session).count() == 1
        assert session.query(SessionDriver).count() == 2
        assert session.query(Lap).count() == 6

        datasets = session.query(TelemetryDataset).all()
        assert len(datasets) == 6
        for dataset in datasets:
            path = store.absolute_path(dataset.relative_path)
            assert path.is_file()
            assert hashlib.sha256(path.read_bytes()).hexdigest() == dataset.sha256
            assert dataset.storage_schema_version == 1
            assert dataset.fastf1_version == "0.0.0-synthetic"
            assert dataset.row_count == 8

        assert {lap.telemetry_status for lap in session.query(Lap).all()} == {"available"}
        run = session.query(IngestionRun).one()
        assert run.status == "completed"
        assert run.telemetry_files_written == 6
        assert run.completed_at is not None
        session_row = session.query(Session).one()
        assert session_row.status == "completed"
        assert session_row.last_ingested_at is not None


def test_second_run_is_idempotent(database: Database, store, make_source) -> None:
    source = make_source(snapshot=make_snapshot(laps_per_driver=3))
    service = _service(database, store, source)

    service.ingest(_request())
    files_before = {
        path.relative_to(store.root): path.read_bytes()
        for path in store.root.rglob("*.parquet")
    }

    report = service.ingest(_request())

    assert report.status == "completed"
    assert report.skipped_datasets == 6
    assert report.telemetry_files_written == 0
    assert {
        path.relative_to(store.root): path.read_bytes()
        for path in store.root.rglob("*.parquet")
    } == files_before

    with database.session() as session:
        assert session.query(Season).count() == 1
        assert session.query(Event).count() == 1
        assert session.query(Session).count() == 1
        assert session.query(SessionDriver).count() == 2
        assert session.query(Lap).count() == 6
        assert session.query(TelemetryDataset).count() == 6
        assert session.query(IngestionRun).count() == 2


def _snapshot_with_session_times(start: datetime, end: datetime):
    snapshot = make_snapshot(laps_per_driver=2)
    return replace(
        snapshot,
        metadata=replace(snapshot.metadata, session_start=start, session_end=end),
    )


def test_reingestion_corrects_session_times_in_place(
    database: Database, store, make_source
) -> None:
    """The UTC correction must update the existing session, not duplicate it."""

    # Pre-correction state: local wall clock (16:00 CEST) stored as if it were UTC.
    legacy = _snapshot_with_session_times(
        datetime(2024, 8, 31, 16, 0), datetime(2024, 8, 31, 17, 0)
    )
    _service(database, store, make_source(snapshot=legacy)).ingest(_request())

    with database.session() as session:
        row = session.query(Session).one()
        session_id = row.id
        assert row.session_start == datetime(2024, 8, 31, 16, 0)

    files_before = {
        path.relative_to(store.root): path.read_bytes()
        for path in store.root.rglob("*.parquet")
    }

    corrected = _snapshot_with_session_times(
        datetime(2024, 8, 31, 14, 0), datetime(2024, 8, 31, 15, 0)
    )
    report = _service(database, store, make_source(snapshot=corrected)).ingest(_request())

    assert report.status == "completed"
    assert report.skipped_datasets == 4
    assert report.telemetry_files_written == 0

    with database.session() as session:
        assert session.query(Season).count() == 1
        assert session.query(Event).count() == 1
        assert session.query(Session).count() == 1
        assert session.query(SessionDriver).count() == 2
        assert session.query(Lap).count() == 4
        assert session.query(TelemetryDataset).count() == 4

        row = session.query(Session).one()
        assert row.id == session_id
        assert row.session_start == datetime(2024, 8, 31, 14, 0)
        assert row.session_end == datetime(2024, 8, 31, 15, 0)
        assert row.session_start == row.session_date

    assert {
        path.relative_to(store.root): path.read_bytes()
        for path in store.root.rglob("*.parquet")
    } == files_before


def test_unavailable_telemetry_produces_partial_run(
    database: Database, store, make_source
) -> None:
    source = make_source(
        snapshot=make_snapshot(laps_per_driver=2), unavailable={("16", 1)}
    )
    report = _service(database, store, source).ingest(_request())

    assert report.status == "partial"
    assert report.exit_code == 3
    assert report.unavailable_laps == 1
    assert report.telemetry_files_written == 3

    with database.session() as session:
        driver = session.query(SessionDriver).filter_by(driver_number="16").one()
        lap = session.query(Lap).filter_by(session_driver_id=driver.id, lap_number=1).one()
        assert lap.telemetry_status == "unavailable"
        assert "unavailable" in (lap.telemetry_failure_reason or "").lower()
        assert session.query(IngestionRun).one().status == "partial"


def test_invalid_telemetry_is_rejected_without_aborting_other_laps(
    database: Database, store, make_source
) -> None:
    source = make_source(
        snapshot=make_snapshot(laps_per_driver=2),
        frames={("16", 1): synthetic_telemetry(rows=0)},
    )
    report = _service(database, store, source).ingest(_request())

    assert report.status == "partial"
    assert report.failed_laps == 1
    assert report.telemetry_files_written == 3

    with database.session() as session:
        driver = session.query(SessionDriver).filter_by(driver_number="16").one()
        lap = session.query(Lap).filter_by(session_driver_id=driver.id, lap_number=1).one()
        assert lap.telemetry_status == "failed"
        assert "no samples" in (lap.telemetry_failure_reason or "").lower()
        assert session.query(TelemetryDataset).count() == 3


def test_corrupt_dataset_is_reported_and_not_silently_replaced(
    database: Database, store, make_source
) -> None:
    source = make_source(snapshot=make_snapshot(laps_per_driver=2))
    service = _service(database, store, source)
    service.ingest(_request())

    with database.session() as session:
        dataset = session.query(TelemetryDataset).first()
        assert dataset is not None
        relative_path = dataset.relative_path
        original_sha = dataset.sha256

    path = store.absolute_path(relative_path)
    path.write_bytes(b"tampered")

    report = service.ingest(_request())

    assert report.status == "partial"
    assert report.failed_laps == 1
    assert report.skipped_datasets == 3
    assert path.read_bytes() == b"tampered"

    with database.session() as session:
        dataset = session.query(TelemetryDataset).filter_by(relative_path=relative_path).one()
        assert dataset.sha256 == original_sha
        lap = session.query(Lap).filter_by(id=dataset.lap_id).one()
        assert lap.telemetry_status == "failed"
        assert "integrity" in (lap.telemetry_failure_reason or "").lower()


def test_force_rewrites_a_corrupt_dataset(database: Database, store, make_source) -> None:
    source = make_source(snapshot=make_snapshot(laps_per_driver=2))
    service = _service(database, store, source)
    service.ingest(_request())

    with database.session() as session:
        dataset = session.query(TelemetryDataset).first()
        assert dataset is not None
        relative_path = dataset.relative_path
        original_sha = dataset.sha256

    path = store.absolute_path(relative_path)
    path.write_bytes(b"tampered")

    report = service.ingest(_request(force=True))

    assert report.status == "completed"
    assert report.telemetry_files_written == 4
    assert report.skipped_datasets == 0
    assert path.stat().st_size > len(b"tampered")
    with database.session() as session:
        dataset = session.query(TelemetryDataset).filter_by(relative_path=relative_path).one()
        # The synthetic source is deterministic, so a forced rewrite of the same
        # lap legitimately produces byte-identical output (same checksum). What
        # matters is that the recorded metadata now matches a verifiable file.
        assert dataset.sha256 == original_sha
        assert store.verify(
            relative_path=dataset.relative_path,
            sha256=dataset.sha256,
            row_count=dataset.row_count,
            file_size_bytes=dataset.file_size_bytes,
        ).is_ok


def test_dry_run_writes_nothing(tmp_path: Path, store, make_source) -> None:
    database = Database(f"sqlite:///{(tmp_path / 'dry.sqlite3').as_posix()}")
    source = make_source(snapshot=make_snapshot(laps_per_driver=2))
    try:
        report = _service(database, store, source).ingest(_request(dry_run=True))

        assert report.dry_run
        assert report.status == "completed"
        assert report.laps_processed == 4
        assert report.telemetry_files_written == 0
        assert not list(store.root.rglob("*.parquet"))
        assert inspect(database.engine).get_table_names() == []
    finally:
        database.dispose()


def test_driver_filter_limits_ingestion(database: Database, store, make_source) -> None:
    source = make_source(snapshot=make_snapshot(laps_per_driver=2))
    report = _service(database, store, source).ingest(_request(driver_number="16"))

    assert report.drivers_processed == 1
    assert report.laps_processed == 2

    with database.session() as session:
        assert session.query(SessionDriver).count() == 1
        assert session.query(Lap).count() == 2
        assert session.query(IngestionRun).one().driver_filter == "16"


def test_unknown_driver_is_reported(database: Database, store, make_source) -> None:
    source = make_source()
    with pytest.raises(DriverNotFoundError):
        _service(database, store, source).ingest(_request(driver_number="99"))


def test_session_load_failure_leaves_no_metadata(
    database: Database, store, make_source
) -> None:
    source = make_source(load_error=SessionLoadError("no network"))

    with pytest.raises(SessionLoadError):
        _service(database, store, source).ingest(_request())

    with database.session() as session:
        assert session.query(Season).count() == 0
        assert session.query(IngestionRun).count() == 0


def test_aborted_run_is_recorded_and_retry_is_clean(
    database: Database, store, make_source, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = make_source(snapshot=make_snapshot(laps_per_driver=2))
    service = _service(database, store, source)
    original = service._process_lap
    calls = {"count": 0}

    def failing_process(**kwargs: object) -> object:
        calls["count"] += 1
        if calls["count"] == 2:
            raise RuntimeError("simulated crash")
        return original(**kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(service, "_process_lap", failing_process)

    with pytest.raises(IngestionAbortedError):
        service.ingest(_request())

    with database.session() as session:
        run = session.query(IngestionRun).one()
        assert run.status == "failed"
        assert "simulated crash" in (run.message or "")

    monkeypatch.setattr(service, "_process_lap", original)
    report = service.ingest(_request())

    assert report.status == "completed"
    assert report.skipped_datasets == 1
    assert report.telemetry_files_written == 3

    with database.session() as session:
        assert session.query(Season).count() == 1
        assert session.query(SessionDriver).count() == 2
        assert session.query(Lap).count() == 4
        assert session.query(TelemetryDataset).count() == 4
        assert session.query(IngestionRun).count() == 2
