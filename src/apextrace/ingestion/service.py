"""Ingestion orchestration.

The service is the only component that knows the whole pipeline. It owns
transaction boundaries and decides what a failure means for the run:

1. Load the session through the injected :class:`TelemetrySource` (no database
   transaction is held during network I/O).
2. Validate session, driver and lap metadata.
3. Persist metadata in one short transaction and open an audit run.
4. Process each lap: fetch telemetry, validate it, write Parquet atomically, then
   register the dataset and update the lap in another short transaction.
5. Finalise the run and the session status.

A single lap without telemetry never aborts the run. Only a session-level failure
(load error, invalid session identity) or an unexpected exception does.
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field

from apextrace.db.database import Database
from apextrace.ingestion.dto import DriverInfo, LapInfo, SessionMetadata, SessionSnapshot
from apextrace.ingestion.errors import (
    IngestionAbortedError,
    IngestionError,
    ValidationError,
)
from apextrace.ingestion.fastf1_client import TelemetrySource
from apextrace.ingestion.validation import (
    validate_driver,
    validate_lap,
    validate_session_metadata,
    validate_telemetry,
)
from apextrace.models import Session as SessionModel
from apextrace.models.enums import IngestionStatus, SessionIngestionStatus, TelemetryStatus
from apextrace.models.metadata import utcnow
from apextrace.repositories import (
    EventRepository,
    IngestionRunRepository,
    LapRepository,
    SeasonRepository,
    SessionDriverRepository,
    SessionRepository,
    TelemetryDatasetRepository,
)
from apextrace.storage.errors import TelemetryStorageError
from apextrace.storage.telemetry_store import TelemetryStore, columns_to_json

logger = logging.getLogger(__name__)

_MAX_REPORTED_WARNINGS = 25


@dataclass(frozen=True, slots=True)
class IngestionRequest:
    """A requested ingestion, as supplied by the CLI or another caller."""

    year: int
    event: str
    session_code: str
    driver_number: str | None = None
    force: bool = False
    dry_run: bool = False


@dataclass(frozen=True, slots=True)
class LapOutcome:
    """What happened to one lap during a run."""

    driver_number: str
    lap_number: int
    status: str
    detail: str | None = None
    row_count: int = 0


@dataclass(frozen=True, slots=True)
class IngestionReport:
    """Outcome of an ingestion request."""

    status: str
    drivers_processed: int = 0
    laps_processed: int = 0
    telemetry_files_written: int = 0
    telemetry_rows_stored: int = 0
    skipped_datasets: int = 0
    unavailable_laps: int = 0
    failed_laps: int = 0
    warnings: tuple[str, ...] = field(default_factory=tuple)
    duration_seconds: float = 0.0
    dry_run: bool = False
    run_id: int | None = None
    session_id: int | None = None
    metadata: SessionMetadata | None = None
    outcomes: tuple[LapOutcome, ...] = field(default_factory=tuple)

    @property
    def exit_code(self) -> int:
        """Process exit code: 0 complete, 3 partial, 1 failed."""

        if self.status == IngestionStatus.COMPLETED.value:
            return 0
        if self.status == IngestionStatus.PARTIAL.value:
            return 3
        return 1


@dataclass(frozen=True, slots=True)
class _ExistingDataset:
    relative_path: str
    sha256: str
    row_count: int
    file_size_bytes: int


class IngestionService:
    """Coordinates FastF1 retrieval, validation, persistence and storage."""

    def __init__(
        self,
        *,
        database: Database,
        store: TelemetryStore,
        source: TelemetrySource,
    ) -> None:
        self._database = database
        self._store = store
        self._source = source

    def ingest(self, request: IngestionRequest) -> IngestionReport:
        """Run one ingestion and return a full report.

        Idempotency: re-running the same request re-verifies existing datasets and
        skips them, so no duplicate metadata and no duplicate files are created.
        ``force=True`` is the only way an existing dataset is rewritten.
        """

        started = time.monotonic()
        _validate_request(request)

        snapshot = self._load_snapshot(request)
        metadata_report = validate_session_metadata(snapshot.metadata)
        if metadata_report.has_errors:
            messages = "; ".join(issue.message for issue in metadata_report.errors)
            raise ValidationError(f"Session metadata is invalid: {messages}")

        drivers = self._select_drivers(snapshot, request.driver_number)
        warnings = [issue.message for issue in metadata_report.warnings]

        if request.dry_run:
            planned_laps = sum(len(snapshot.laps_for(driver.number)) for driver in drivers)
            return IngestionReport(
                status=IngestionStatus.COMPLETED.value,
                drivers_processed=len(drivers),
                laps_processed=planned_laps,
                warnings=tuple(warnings[:_MAX_REPORTED_WARNINGS]),
                duration_seconds=time.monotonic() - started,
                dry_run=True,
                metadata=snapshot.metadata,
            )

        self._database.create_schema()
        session_id, run_id, targets = self._persist_metadata(
            snapshot, drivers, warnings, driver_filter=request.driver_number
        )

        outcomes: list[LapOutcome] = []
        written = skipped = unavailable = failed = rows_stored = 0

        try:
            for driver, lap, lap_id in targets:
                outcome = self._process_lap(
                    lap_id=lap_id,
                    driver_number=driver.number,
                    lap=lap,
                    metadata=snapshot.metadata,
                    force=request.force,
                )
                outcomes.append(outcome)
                if outcome.status == "written":
                    written += 1
                    rows_stored += outcome.row_count
                elif outcome.status == "skipped_existing":
                    skipped += 1
                elif outcome.status == "unavailable":
                    unavailable += 1
                else:
                    failed += 1
                    warnings.append(
                        f"Lap {outcome.lap_number} ({driver.number}): {outcome.detail}"
                    )
        except Exception as exc:
            self._finalize_run(
                run_id=run_id,
                session_id=session_id,
                status=IngestionStatus.FAILED,
                drivers_processed=len(drivers),
                laps_processed=len(targets),
                written=written,
                rows_stored=rows_stored,
                message=f"Aborted: {exc}",
            )
            raise IngestionAbortedError(f"Ingestion aborted: {exc}") from exc

        status = _run_status(
            written=written, skipped=skipped, unavailable=unavailable, failed=failed
        )
        summary = (
            f"written={written} skipped={skipped} unavailable={unavailable} failed={failed} "
            f"rows={rows_stored}"
        )
        self._finalize_run(
            run_id=run_id,
            session_id=session_id,
            status=status,
            drivers_processed=len(drivers),
            laps_processed=len(targets),
            written=written,
            rows_stored=rows_stored,
            message=summary,
        )

        duration = time.monotonic() - started
        logger.info("Ingestion %s in %.1fs (%s)", status.value, duration, summary)
        return IngestionReport(
            status=status.value,
            drivers_processed=len(drivers),
            laps_processed=len(targets),
            telemetry_files_written=written,
            telemetry_rows_stored=rows_stored,
            skipped_datasets=skipped,
            unavailable_laps=unavailable,
            failed_laps=failed,
            warnings=tuple(warnings[:_MAX_REPORTED_WARNINGS]),
            duration_seconds=duration,
            run_id=run_id,
            session_id=session_id,
            metadata=snapshot.metadata,
            outcomes=tuple(outcomes),
        )

    # ------------------------------------------------------------------ helpers

    def _load_snapshot(self, request: IngestionRequest) -> SessionSnapshot:
        logger.info(
            "Loading %s %r session %s from FastF1",
            request.year,
            request.event,
            request.session_code,
        )
        return self._source.load_session(
            year=request.year,
            event=request.event,
            session_code=request.session_code,
        )

    @staticmethod
    def _select_drivers(snapshot: SessionSnapshot, driver_number: str | None) -> list[DriverInfo]:
        if driver_number is None:
            return list(snapshot.drivers)
        return [snapshot.driver(driver_number)]

    def _persist_metadata(
        self,
        snapshot: SessionSnapshot,
        drivers: list[DriverInfo],
        warnings: list[str],
        *,
        driver_filter: str | None,
    ) -> tuple[int, int, list[tuple[DriverInfo, LapInfo, int]]]:
        """Persist season/event/session/driver/lap metadata in one transaction.

        Returns the session id, the run id and the laps to process, in a stable
        order so repeated runs behave identically.
        """

        metadata = snapshot.metadata
        targets: list[tuple[DriverInfo, LapInfo, int]] = []

        with self._database.session() as session:
            season = SeasonRepository(session).get_or_create(metadata.year)
            event = EventRepository(session).get_or_create(
                season.id,
                metadata.round_number,
                name=metadata.event_name,
                country=metadata.country,
                location=metadata.location,
                event_date=metadata.event_date,
            )
            session_row = SessionRepository(session).get_or_create(
                event.id,
                metadata.session_code,
                name=metadata.session_name,
                session_date=metadata.session_date,
                session_start=metadata.session_start,
                session_end=metadata.session_end,
                fastf1_version=metadata.fastf1_version,
            )
            run = IngestionRunRepository(session).start(
                session_row.id, driver_filter=driver_filter
            )
            driver_repository = SessionDriverRepository(session)
            lap_repository = LapRepository(session)

            for driver in drivers:
                driver_report = validate_driver(driver)
                if driver_report.has_errors:
                    warnings.extend(issue.message for issue in driver_report.errors)
                    logger.warning(
                        "Skipping driver %s: %s",
                        driver.number,
                        "; ".join(issue.message for issue in driver_report.errors),
                    )
                    continue
                warnings.extend(issue.message for issue in driver_report.warnings)

                driver_row = driver_repository.upsert(
                    session_row.id,
                    driver_number=driver.number,
                    abbreviation=driver.abbreviation,
                    full_name=driver.full_name,
                    team_name=driver.team_name,
                    team_color=driver.team_color,
                )

                for lap in snapshot.laps_for(driver.number):
                    lap_report = validate_lap(lap)
                    if lap_report.has_errors:
                        messages = "; ".join(issue.message for issue in lap_report.errors)
                        warnings.append(f"Lap {lap.number} ({driver.number}) rejected: {messages}")
                        continue
                    warnings.extend(
                        f"Lap {lap.number} ({driver.number}): {issue.message}"
                        for issue in lap_report.warnings
                    )
                    lap_row = lap_repository.upsert(
                        driver_row.id,
                        lap_number=lap.number,
                        lap_start_time_seconds=lap.lap_start_time_seconds,
                        lap_time_seconds=lap.lap_time_seconds,
                        sector1_seconds=lap.sector1_seconds,
                        sector2_seconds=lap.sector2_seconds,
                        sector3_seconds=lap.sector3_seconds,
                        stint_number=lap.stint_number,
                        compound=lap.compound,
                        tyre_life_laps=lap.tyre_life_laps,
                        is_fresh_tyre=lap.is_fresh_tyre,
                        pit_in_time_seconds=lap.pit_in_time_seconds,
                        pit_out_time_seconds=lap.pit_out_time_seconds,
                        is_personal_best=lap.is_personal_best,
                        is_deleted=lap.is_deleted,
                    )
                    targets.append((driver, lap, lap_row.id))

            session_id = session_row.id
            run_id = run.id

        logger.info(
            "Persisted metadata: session=%s drivers=%s laps=%s",
            session_id,
            len(drivers),
            len(targets),
        )
        return session_id, run_id, targets

    def _process_lap(
        self,
        *,
        lap_id: int,
        driver_number: str,
        lap: LapInfo,
        metadata: SessionMetadata,
        force: bool,
    ) -> LapOutcome:
        existing = self._existing_dataset(lap_id)

        if existing is not None and not force:
            verification = self._store.verify(
                relative_path=existing.relative_path,
                sha256=existing.sha256,
                row_count=existing.row_count,
                file_size_bytes=existing.file_size_bytes,
            )
            if verification.is_ok:
                self._set_lap_status(lap_id, TelemetryStatus.AVAILABLE)
                return LapOutcome(driver_number, lap.number, "skipped_existing")
            reason = (
                f"stored dataset failed integrity check ({verification.status.value}): "
                f"{verification.detail}"
            )
            self._set_lap_status(lap_id, TelemetryStatus.FAILED, reason)
            logger.error("Lap %s (%s): %s", lap.number, driver_number, reason)
            return LapOutcome(driver_number, lap.number, "failed", reason)

        try:
            frame = self._source.get_telemetry(
                driver_number=driver_number, lap_number=lap.number
            )
        except IngestionError as exc:
            self._set_lap_status(lap_id, TelemetryStatus.UNAVAILABLE, str(exc))
            logger.info("Lap %s (%s): telemetry unavailable", lap.number, driver_number)
            return LapOutcome(driver_number, lap.number, "unavailable", str(exc))

        validation = validate_telemetry(frame)
        if not validation.is_usable:
            reason = "; ".join(issue.message for issue in validation.report.errors)
            self._set_lap_status(lap_id, TelemetryStatus.FAILED, reason)
            logger.warning("Lap %s (%s) rejected: %s", lap.number, driver_number, reason)
            return LapOutcome(driver_number, lap.number, "failed", reason)

        relative_path = self._store.relative_path(
            year=metadata.year,
            round_number=metadata.round_number,
            event_name=metadata.event_name,
            session_code=metadata.session_code,
            driver_number=driver_number,
            lap_number=lap.number,
        )

        try:
            stored = self._store.write(frame, relative_path)
        except TelemetryStorageError as exc:
            self._set_lap_status(lap_id, TelemetryStatus.FAILED, str(exc))
            logger.error("Lap %s (%s): storage failed: %s", lap.number, driver_number, exc)
            return LapOutcome(driver_number, lap.number, "failed", str(exc))

        with self._database.session() as session:
            TelemetryDatasetRepository(session).register(
                lap_id,
                relative_path=stored.relative_path,
                row_count=stored.row_count,
                columns_json=columns_to_json(stored.columns),
                file_size_bytes=stored.file_size_bytes,
                sha256=stored.sha256,
                storage_schema_version=stored.storage_schema_version,
                fastf1_version=metadata.fastf1_version or "unknown",
            )
            LapRepository(session).set_telemetry_status(lap_id, TelemetryStatus.AVAILABLE)

        return LapOutcome(
            driver_number,
            lap.number,
            "written",
            f"{stored.row_count} rows -> {stored.relative_path}",
            row_count=stored.row_count,
        )

    def _existing_dataset(self, lap_id: int) -> _ExistingDataset | None:
        with self._database.session() as session:
            dataset = TelemetryDatasetRepository(session).get_for_lap(lap_id)
            if dataset is None:
                return None
            return _ExistingDataset(
                relative_path=dataset.relative_path,
                sha256=dataset.sha256,
                row_count=dataset.row_count,
                file_size_bytes=dataset.file_size_bytes,
            )

    def _set_lap_status(
        self, lap_id: int, status: TelemetryStatus, reason: str | None = None
    ) -> None:
        with self._database.session() as session:
            LapRepository(session).set_telemetry_status(lap_id, status, reason=reason)

    def _finalize_run(
        self,
        *,
        run_id: int,
        session_id: int,
        status: IngestionStatus,
        drivers_processed: int,
        laps_processed: int,
        written: int,
        rows_stored: int,
        message: str,
    ) -> None:
        with self._database.session() as session:
            IngestionRunRepository(session).finalize(
                run_id,
                status=status,
                drivers_processed=drivers_processed,
                laps_processed=laps_processed,
                telemetry_files_written=written,
                telemetry_rows_stored=rows_stored,
                message=message,
            )
            if status is IngestionStatus.FAILED:
                # A failed run did not ingest anything worth advertising; keep the
                # session's previous successful state instead of overwriting it.
                return
            session_row = session.get(SessionModel, session_id)
            if session_row is not None:
                session_row.status = _session_status(status).value
                session_row.last_ingested_at = utcnow()


def _validate_request(request: IngestionRequest) -> None:
    if not 1950 <= request.year <= 2100:
        raise ValidationError(f"Season year {request.year} is outside 1950-2100")
    if not request.event.strip():
        raise ValidationError("An event name or round number is required")
    if not request.session_code.strip():
        raise ValidationError("A session code is required")
    if request.driver_number is not None and not request.driver_number.strip():
        raise ValidationError("A driver number filter must not be empty")


def _run_status(
    *, written: int, skipped: int, unavailable: int, failed: int
) -> IngestionStatus:
    if failed == 0 and unavailable == 0:
        return IngestionStatus.COMPLETED
    if written + skipped == 0:
        return IngestionStatus.FAILED
    return IngestionStatus.PARTIAL


def _session_status(status: IngestionStatus) -> SessionIngestionStatus:
    if status is IngestionStatus.COMPLETED:
        return SessionIngestionStatus.COMPLETED
    return SessionIngestionStatus.PARTIAL
