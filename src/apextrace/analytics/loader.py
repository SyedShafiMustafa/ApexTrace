"""Load stored lap telemetry for analysis.

Calculations never query the database. This loader is the single place that
turns lap identifiers into prepared inputs, so the analytics functions stay pure
and Phase 4 can reuse the same path for HTTP resources.
"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd
from sqlalchemy import Select, select
from sqlalchemy.orm import Session as OrmSession

from apextrace.analytics.errors import TelemetryLoadError
from apextrace.analytics.preparation import prepare_lap
from apextrace.analytics.results import LapIdentity, PreparedLap
from apextrace.models import Lap, SessionDriver, TelemetryDataset
from apextrace.storage.errors import TelemetryStorageError
from apextrace.storage.telemetry_store import TelemetryStore


@dataclass(frozen=True, slots=True)
class LoadedLap:
    """One lap's identity together with its stored telemetry frame."""

    identity: LapIdentity
    frame: pd.DataFrame


class SessionTelemetryLoader:
    """Reads lap telemetry through the Phase 1 store, without writing anything."""

    def __init__(self, session: OrmSession, store: TelemetryStore) -> None:
        self._session = session
        self._store = store

    @property
    def store(self) -> TelemetryStore:
        return self._store

    def load_lap(self, lap_id: int, *, verify_integrity: bool = False) -> LoadedLap:
        """Load one lap by identifier.

        ``verify_integrity`` re-checks the dataset against its recorded SHA-256,
        size and row count before the frame is returned.
        """

        row = self._session.execute(self._lap_query().where(Lap.id == lap_id)).first()
        if row is None:
            raise TelemetryLoadError(f"Lap {lap_id} does not exist")
        return self._load_row(*row, verify_integrity=verify_integrity)

    def load_laps(
        self,
        lap_ids: list[int] | tuple[int, ...],
        *,
        verify_integrity: bool = False,
    ) -> list[LoadedLap]:
        return [
            self.load_lap(lap_id, verify_integrity=verify_integrity) for lap_id in lap_ids
        ]

    def load_driver_laps(
        self,
        session_id: int,
        driver_number: str,
        *,
        require_lap_time: bool = False,
        verify_integrity: bool = False,
    ) -> list[LoadedLap]:
        return self._load_many(
            session_id,
            driver_number,
            require_lap_time=require_lap_time,
            verify_integrity=verify_integrity,
        )

    def load_session_laps(
        self,
        session_id: int,
        *,
        require_lap_time: bool = False,
        verify_integrity: bool = False,
    ) -> list[LoadedLap]:
        return self._load_many(
            session_id,
            None,
            require_lap_time=require_lap_time,
            verify_integrity=verify_integrity,
        )

    def _lap_query(self) -> Select[Lap, SessionDriver, TelemetryDataset]:
        """Only laps with a registered dataset are analysable."""

        return (
            select(Lap, SessionDriver, TelemetryDataset)
            .join(SessionDriver, Lap.session_driver_id == SessionDriver.id)
            .outerjoin(TelemetryDataset, TelemetryDataset.lap_id == Lap.id)
        )

    def _load_many(
        self,
        session_id: int,
        driver_number: str | None,
        *,
        require_lap_time: bool,
        verify_integrity: bool,
    ) -> list[LoadedLap]:
        query = (
            self._lap_query()
            .where(
                SessionDriver.session_id == session_id,
                TelemetryDataset.id.is_not(None),
            )
            .order_by(SessionDriver.driver_number, Lap.lap_number)
        )
        if driver_number is not None:
            query = query.where(SessionDriver.driver_number == driver_number)
        if require_lap_time:
            query = query.where(Lap.lap_time_seconds.is_not(None))

        rows = self._session.execute(query).all()
        if not rows:
            scope = (
                f"driver {driver_number} in session {session_id}"
                if driver_number is not None
                else f"session {session_id}"
            )
            raise TelemetryLoadError(f"No laps with stored telemetry for {scope}")

        return [
            self._load_row(*row, verify_integrity=verify_integrity) for row in rows
        ]

    def _load_row(
        self,
        lap: Lap,
        driver: SessionDriver,
        dataset: TelemetryDataset | None,
        *,
        verify_integrity: bool,
    ) -> LoadedLap:
        if dataset is None:
            raise TelemetryLoadError(
                f"Lap {lap.lap_number} for driver {driver.driver_number} has no "
                "registered telemetry dataset"
            )

        if verify_integrity:
            report = self._store.verify(
                relative_path=dataset.relative_path,
                sha256=dataset.sha256,
                row_count=dataset.row_count,
                file_size_bytes=dataset.file_size_bytes,
            )
            if not report.is_ok:
                raise TelemetryLoadError(
                    f"Telemetry for lap {lap.id} failed integrity verification: "
                    f"{report.status.value}: {report.detail}"
                )

        try:
            frame = self._store.read(dataset.relative_path)
        except TelemetryStorageError as exc:
            raise TelemetryLoadError(str(exc)) from exc

        identity = LapIdentity(
            lap_id=lap.id,
            session_id=driver.session_id,
            driver_number=driver.driver_number,
            driver_abbreviation=driver.abbreviation,
            lap_number=lap.lap_number,
            lap_time_seconds=lap.lap_time_seconds,
            relative_path=dataset.relative_path,
            lap_start_time_seconds=lap.lap_start_time_seconds,
        )
        return LoadedLap(identity=identity, frame=frame)


def prepare_loaded(loaded: LoadedLap, *, distance_tolerance_m: float = 1.0) -> PreparedLap:
    """Prepare a loaded lap for comparison."""

    return prepare_lap(
        loaded.frame,
        loaded.identity,
        distance_tolerance_m=distance_tolerance_m,
    )
