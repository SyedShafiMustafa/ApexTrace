"""Read-only catalogue service: seasons, events and sessions.

The service owns query orchestration and the aggregate lookups that keep a list
page independent of its size. It returns ORM rows and small read models; turning
them into HTTP contracts happens in ``apextrace.api.serializers``.
"""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy.orm import Session

from apextrace.models import Event, Season
from apextrace.models import Session as SessionModel
from apextrace.repositories.catalog import (
    EventRepository,
    SeasonRepository,
    SessionRepository,
)
from apextrace.repositories.participants import LapRepository, SessionDriverRepository
from apextrace.services.errors import ResourceNotFound
from apextrace.services.pagination import PageResult


@dataclass(frozen=True, slots=True)
class SessionRow:
    """A session plus the driver and lap totals reported with it."""

    session: SessionModel
    driver_count: int
    lap_count: int


@dataclass(frozen=True, slots=True)
class SessionDetailRow:
    """A session with its event and season context."""

    session: SessionModel
    event: Event
    season: Season
    driver_count: int
    lap_count: int


class CatalogService:
    """Bounded catalogue reads with aggregate counts."""

    def __init__(self, session: Session) -> None:
        self._seasons = SeasonRepository(session)
        self._events = EventRepository(session)
        self._sessions = SessionRepository(session)
        self._drivers = SessionDriverRepository(session)
        self._laps = LapRepository(session)

    def list_seasons(self, *, limit: int, offset: int) -> PageResult[Season]:
        """Return seasons newest first, with the total number of seasons."""

        items = self._seasons.list_all(limit=limit, offset=offset)
        total = self._seasons.count()
        return PageResult(items=items, total=total, limit=limit, offset=offset)

    def list_events(
        self,
        *,
        year: int | None = None,
        season_id: int | None = None,
        limit: int,
        offset: int,
    ) -> PageResult[Event]:
        """Return events filtered by season year and/or season id."""

        items = self._events.list(
            season_id=season_id,
            year=year,
            limit=limit,
            offset=offset,
        )
        total = self._events.count(season_id=season_id, year=year)
        return PageResult(items=items, total=total, limit=limit, offset=offset)

    def list_sessions(
        self,
        *,
        event_id: int | None = None,
        year: int | None = None,
        session_code: str | None = None,
        limit: int,
        offset: int,
    ) -> PageResult[SessionRow]:
        """Return sessions filtered by event, season year and/or session code.

        Driver and lap totals for the whole page are read with two grouped
        statements, so the query count does not grow with the page size.
        """

        code = session_code.upper() if session_code else None
        sessions = self._sessions.list(
            event_id=event_id,
            year=year,
            code=code,
            limit=limit,
            offset=offset,
        )
        total = self._sessions.count(event_id=event_id, year=year, code=code)
        return PageResult(
            items=self._with_counts(sessions),
            total=total,
            limit=limit,
            offset=offset,
        )

    def get_session(self, session_id: int) -> SessionDetailRow:
        """Return one session with its event, season and totals.

        Raises:
            ResourceNotFound: when no session has ``session_id``.
        """

        session = self._sessions.get_by_id(session_id)
        if session is None:
            raise ResourceNotFound("session", session_id)

        driver_counts = self._drivers.count_by_session([session_id])
        lap_counts = self._laps.count_by_session([session_id])
        return SessionDetailRow(
            session=session,
            event=session.event,
            season=session.event.season,
            driver_count=driver_counts.get(session_id, 0),
            lap_count=lap_counts.get(session_id, 0),
        )

    def _with_counts(self, sessions: list[SessionModel]) -> list[SessionRow]:
        ids = [session.id for session in sessions]
        driver_counts = self._drivers.count_by_session(ids)
        lap_counts = self._laps.count_by_session(ids)
        return [
            SessionRow(
                session=session,
                driver_count=driver_counts.get(session.id, 0),
                lap_count=lap_counts.get(session.id, 0),
            )
            for session in sessions
        ]
