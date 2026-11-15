"""Read-only session service: participant and lap listings.

Laps are reached through ``session_drivers``; there is no direct session-to-lap
relationship in the schema. The service makes that join explicit, loads the
driver for every lap eagerly, and resolves telemetry availability with one
grouped lookup.
"""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy.orm import Session

from apextrace.models import Lap, SessionDriver
from apextrace.models import Session as SessionModel
from apextrace.models.enums import TelemetryStatus
from apextrace.repositories.catalog import SessionRepository
from apextrace.repositories.datasets import TelemetryDatasetRepository
from apextrace.repositories.participants import LapRepository, SessionDriverRepository
from apextrace.services.errors import ResourceNotFound
from apextrace.services.pagination import PageResult


@dataclass(frozen=True, slots=True)
class LapRow:
    """A lap together with its driver identity and telemetry availability."""

    lap: Lap
    session_id: int
    driver_number: str
    driver_abbreviation: str
    has_telemetry: bool


class SessionService:
    """Session-scoped reads for drivers and laps."""

    def __init__(self, session: Session) -> None:
        self._sessions = SessionRepository(session)
        self._drivers = SessionDriverRepository(session)
        self._laps = LapRepository(session)
        self._datasets = TelemetryDatasetRepository(session)

    def get_session(self, session_id: int) -> SessionModel:
        """Return the session or raise :class:`ResourceNotFound`."""

        session = self._sessions.get_by_id(session_id)
        if session is None:
            raise ResourceNotFound("session", session_id)
        return session

    def list_drivers(
        self,
        session_id: int,
        *,
        limit: int,
        offset: int,
    ) -> PageResult[SessionDriver]:
        """Return one numerically ordered page of a session's drivers."""

        self.get_session(session_id)
        items = self._drivers.list_page(session_id, limit=limit, offset=offset)
        total = self._drivers.count_for_session(session_id)
        return PageResult(items=items, total=total, limit=limit, offset=offset)

    def list_laps(
        self,
        session_id: int,
        *,
        driver_number: str | None = None,
        telemetry_status: TelemetryStatus | None = None,
        limit: int,
        offset: int,
    ) -> PageResult[LapRow]:
        """Return one page of a session's laps, ordered by driver then lap.

        Raises:
            ResourceNotFound: when the session itself does not exist.
        """

        self.get_session(session_id)
        laps = self._laps.list_for_session(
            session_id,
            driver_number=driver_number,
            telemetry_status=telemetry_status,
            limit=limit,
            offset=offset,
        )
        total = self._laps.count_for_session(
            session_id,
            driver_number=driver_number,
            telemetry_status=telemetry_status,
        )
        dataset_ids = self._datasets.lap_ids_with_dataset([lap.id for lap in laps])
        items = [
            LapRow(
                lap=lap,
                session_id=session_id,
                driver_number=lap.session_driver.driver_number,
                driver_abbreviation=lap.session_driver.abbreviation,
                has_telemetry=lap.id in dataset_ids,
            )
            for lap in laps
        ]
        return PageResult(items=items, total=total, limit=limit, offset=offset)
