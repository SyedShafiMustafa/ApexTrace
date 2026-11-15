"""Repositories for session participants and their laps."""

from __future__ import annotations

from collections.abc import Sequence

from sqlalchemy import Integer, Select, cast, func, select
from sqlalchemy.orm import joinedload

from apextrace.models import Lap, SessionDriver
from apextrace.models.enums import TelemetryStatus
from apextrace.repositories.base import Repository


class SessionDriverRepository(Repository):
    """Persistence operations for :class:`SessionDriver`."""

    def get(self, session_id: int, driver_number: str) -> SessionDriver | None:
        return self.session.scalar(
            select(SessionDriver).where(
                SessionDriver.session_id == session_id,
                SessionDriver.driver_number == driver_number,
            )
        )

    def list_for_session(self, session_id: int) -> list[SessionDriver]:
        return list(
            self.session.scalars(
                select(SessionDriver)
                .where(SessionDriver.session_id == session_id)
                .order_by(SessionDriver.driver_number)
            )
        )

    def list_page(
        self,
        session_id: int,
        *,
        limit: int | None = None,
        offset: int = 0,
    ) -> list[SessionDriver]:
        """Return a bounded, numerically ordered page of one session's drivers.

        ``driver_number`` is a text column, so the leading cast orders it
        numerically (1, 2, ... 16) with the text value as a stable tie-break.
        """

        statement = (
            select(SessionDriver)
            .where(SessionDriver.session_id == session_id)
            .order_by(
                cast(SessionDriver.driver_number, Integer),
                SessionDriver.driver_number,
                SessionDriver.id,
            )
            .offset(offset)
        )
        if limit is not None:
            statement = statement.limit(limit)
        return list(self.session.scalars(statement))

    def count_for_session(self, session_id: int) -> int:
        """Count one session's drivers in a single aggregate statement."""

        total = self.session.scalar(
            select(func.count())
            .select_from(SessionDriver)
            .where(SessionDriver.session_id == session_id)
        )
        return int(total or 0)

    def count_by_session(self, session_ids: Sequence[int]) -> dict[int, int]:
        """Return driver counts for ``session_ids`` in one aggregate query.

        Session listing needs a count per session; grouping keeps that a single
        statement regardless of how many sessions are on the page.
        """

        if not session_ids:
            return {}
        rows = self.session.execute(
            select(SessionDriver.session_id, func.count(SessionDriver.id))
            .where(SessionDriver.session_id.in_(session_ids))
            .group_by(SessionDriver.session_id)
        ).all()
        return {int(session_id): int(total) for session_id, total in rows}

    def upsert(
        self,
        session_id: int,
        *,
        driver_number: str,
        abbreviation: str,
        full_name: str | None,
        team_name: str | None,
        team_color: str | None,
    ) -> SessionDriver:
        """Create or refresh one driver entry; identity is the driver number."""

        driver = self.get(session_id, driver_number)
        if driver is None:
            driver = SessionDriver(
                session_id=session_id,
                driver_number=driver_number,
                abbreviation=abbreviation,
                full_name=full_name,
                team_name=team_name,
                team_color=team_color,
            )
            self.session.add(driver)
            self.session.flush()
            return driver

        driver.abbreviation = abbreviation
        driver.full_name = full_name
        driver.team_name = team_name
        driver.team_color = team_color
        self.session.flush()
        return driver


class LapRepository(Repository):
    """Persistence operations for :class:`Lap` metadata."""

    def get(self, session_driver_id: int, lap_number: int) -> Lap | None:
        return self.session.scalar(
            select(Lap).where(
                Lap.session_driver_id == session_driver_id,
                Lap.lap_number == lap_number,
            )
        )

    def get_in_session(self, session_id: int, lap_id: int) -> Lap | None:
        """Return ``lap_id`` only when it belongs to ``session_id``.

        Combining identity and membership in one statement means a caller
        cannot distinguish a lap that belongs to another session from one that
        does not exist, and the driver is loaded for serialisation.
        """

        return self.session.scalar(
            select(Lap)
            .join(SessionDriver, Lap.session_driver_id == SessionDriver.id)
            .where(
                Lap.id == lap_id,
                SessionDriver.session_id == session_id,
            )
            .options(joinedload(Lap.session_driver))
        )

    def find_in_session(
        self,
        session_id: int,
        *,
        driver_number: str,
        lap_number: int,
    ) -> Lap | None:
        """Return a lap by its session, driver number and lap number.

        Resolving all three in one statement means a lap from another session can
        never be selected by number, and the driver is eagerly loaded so the
        response can be serialised without a per-row query.
        """

        return self.session.scalar(
            select(Lap)
            .join(SessionDriver, Lap.session_driver_id == SessionDriver.id)
            .where(
                SessionDriver.session_id == session_id,
                SessionDriver.driver_number == driver_number,
                Lap.lap_number == lap_number,
            )
            .options(joinedload(Lap.session_driver))
        )

    def list_for_driver(self, session_driver_id: int) -> list[Lap]:
        return list(
            self.session.scalars(
                select(Lap)
                .where(Lap.session_driver_id == session_driver_id)
                .order_by(Lap.lap_number)
            )
        )

    def list_for_session(
        self,
        session_id: int,
        *,
        driver_number: str | None = None,
        telemetry_status: TelemetryStatus | None = None,
        limit: int | None = None,
        offset: int = 0,
    ) -> list[Lap]:
        """Return a session's laps ordered by driver number, then lap number.

        ``driver_number`` is a text column, so the leading cast orders it
        numerically (1, 2, ... 16) with the text value as a stable tie-break.
        The driver is eagerly loaded so serialising a page never issues one query
        per lap.
        """

        statement = (
            self._session_statement(
                session_id,
                driver_number=driver_number,
                telemetry_status=telemetry_status,
            )
            .options(joinedload(Lap.session_driver))
            .order_by(
                cast(SessionDriver.driver_number, Integer),
                SessionDriver.driver_number,
                Lap.lap_number,
                Lap.id,
            )
            .offset(offset)
        )
        if limit is not None:
            statement = statement.limit(limit)
        return list(self.session.scalars(statement))

    def count_for_session(
        self,
        session_id: int,
        *,
        driver_number: str | None = None,
        telemetry_status: TelemetryStatus | None = None,
    ) -> int:
        """Count a session's laps in one aggregate statement."""

        statement = (
            select(func.count())
            .select_from(Lap)
            .join(SessionDriver, Lap.session_driver_id == SessionDriver.id)
            .where(SessionDriver.session_id == session_id)
        )
        if driver_number is not None:
            statement = statement.where(SessionDriver.driver_number == driver_number)
        if telemetry_status is not None:
            statement = statement.where(Lap.telemetry_status == telemetry_status.value)
        total = self.session.scalar(statement)
        return int(total or 0)

    def count_by_session(self, session_ids: Sequence[int]) -> dict[int, int]:
        """Return lap counts for ``session_ids`` in one aggregate query."""

        if not session_ids:
            return {}
        rows = self.session.execute(
            select(SessionDriver.session_id, func.count(Lap.id))
            .select_from(Lap)
            .join(SessionDriver, Lap.session_driver_id == SessionDriver.id)
            .where(SessionDriver.session_id.in_(session_ids))
            .group_by(SessionDriver.session_id)
        ).all()
        return {int(session_id): int(total) for session_id, total in rows}

    def _session_statement(
        self,
        session_id: int,
        *,
        driver_number: str | None,
        telemetry_status: TelemetryStatus | None,
    ) -> Select[Lap]:
        statement = (
            select(Lap)
            .join(SessionDriver, Lap.session_driver_id == SessionDriver.id)
            .where(SessionDriver.session_id == session_id)
        )
        if driver_number is not None:
            statement = statement.where(SessionDriver.driver_number == driver_number)
        if telemetry_status is not None:
            statement = statement.where(Lap.telemetry_status == telemetry_status.value)
        return statement

    def upsert(
        self,
        session_driver_id: int,
        *,
        lap_number: int,
        lap_start_time_seconds: float | None,
        lap_time_seconds: float | None,
        sector1_seconds: float | None,
        sector2_seconds: float | None,
        sector3_seconds: float | None,
        stint_number: int | None,
        compound: str | None,
        tyre_life_laps: float | None,
        is_fresh_tyre: bool | None,
        pit_in_time_seconds: float | None,
        pit_out_time_seconds: float | None,
        is_personal_best: bool | None,
        is_deleted: bool | None,
    ) -> Lap:
        """Create or refresh lap metadata without touching telemetry state.

        Telemetry availability is owned by the ingestion service through
        :meth:`set_telemetry_status`, so re-reading lap timing never resets a
        previously recorded dataset to ``pending``.
        """

        lap = self.get(session_driver_id, lap_number)
        if lap is None:
            lap = Lap(session_driver_id=session_driver_id, lap_number=lap_number)
            self.session.add(lap)

        lap.lap_start_time_seconds = lap_start_time_seconds
        lap.lap_time_seconds = lap_time_seconds
        lap.sector1_seconds = sector1_seconds
        lap.sector2_seconds = sector2_seconds
        lap.sector3_seconds = sector3_seconds
        lap.stint_number = stint_number
        lap.compound = compound
        lap.tyre_life_laps = tyre_life_laps
        lap.is_fresh_tyre = is_fresh_tyre
        lap.pit_in_time_seconds = pit_in_time_seconds
        lap.pit_out_time_seconds = pit_out_time_seconds
        lap.is_personal_best = is_personal_best
        lap.is_deleted = is_deleted
        self.session.flush()
        return lap

    def set_telemetry_status(
        self,
        lap_id: int,
        status: TelemetryStatus,
        *,
        reason: str | None = None,
    ) -> Lap:
        """Record telemetry availability and, when relevant, why it failed."""

        lap = self.session.get(Lap, lap_id)
        if lap is None:
            raise LookupError(f"Lap {lap_id} does not exist")
        lap.telemetry_status = status.value
        lap.telemetry_failure_reason = reason
        self.session.flush()
        return lap
