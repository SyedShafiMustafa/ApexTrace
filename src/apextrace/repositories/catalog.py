"""Repositories for the season -> event -> session hierarchy."""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import Select, func, select
from sqlalchemy.orm import joinedload

from apextrace.models import Event, Season
from apextrace.models import Session as SessionModel
from apextrace.repositories.base import Repository


class SeasonRepository(Repository):
    """Persistence operations for :class:`Season`."""

    def get_by_year(self, year: int) -> Season | None:
        return self.session.scalar(select(Season).where(Season.year == year))

    def list_all(self, *, limit: int | None = None, offset: int = 0) -> list[Season]:
        """Return seasons newest first; ``limit``/``offset`` keep reads bounded."""

        statement = select(Season).order_by(Season.year.desc(), Season.id).offset(offset)
        if limit is not None:
            statement = statement.limit(limit)
        return list(self.session.scalars(statement))

    def count(self) -> int:
        """Count seasons in one aggregate statement."""

        total = self.session.scalar(select(func.count()).select_from(Season))
        return int(total or 0)

    def get_or_create(self, year: int) -> Season:
        """Return the season for ``year``, creating it only when absent."""

        season = self.get_by_year(year)
        if season is not None:
            return season
        season = Season(year=year)
        self.session.add(season)
        self.session.flush()
        return season


class EventRepository(Repository):
    """Persistence operations for :class:`Event`."""

    def get(self, season_id: int, round_number: int) -> Event | None:
        return self.session.scalar(
            select(Event).where(
                Event.season_id == season_id,
                Event.round_number == round_number,
            )
        )

    def list(
        self,
        *,
        season_id: int | None = None,
        year: int | None = None,
        limit: int | None = None,
        offset: int = 0,
    ) -> list[Event]:
        """Return events newest season first, then by round number."""

        statement = (
            self._filtered_statement(season_id=season_id, year=year)
            # ``year`` is reported per event; loading the season with the row keeps
            # that a fixed number of statements regardless of page size.
            .options(joinedload(Event.season))
            .order_by(Season.year.desc(), Event.round_number, Event.id)
            .offset(offset)
        )
        if limit is not None:
            statement = statement.limit(limit)
        return list(self.session.scalars(statement))

    def count(self, *, season_id: int | None = None, year: int | None = None) -> int:
        """Count matching events in one aggregate statement."""

        statement = (
            select(func.count()).select_from(Event).join(Season, Event.season_id == Season.id)
        )
        if season_id is not None:
            statement = statement.where(Event.season_id == season_id)
        if year is not None:
            statement = statement.where(Season.year == year)
        total = self.session.scalar(statement)
        return int(total or 0)

    def _filtered_statement(self, *, season_id: int | None, year: int | None) -> Select[Event]:
        statement = select(Event).join(Season, Event.season_id == Season.id)
        if season_id is not None:
            statement = statement.where(Event.season_id == season_id)
        if year is not None:
            statement = statement.where(Season.year == year)
        return statement

    def get_or_create(
        self,
        season_id: int,
        round_number: int,
        *,
        name: str,
        country: str | None,
        location: str | None,
        event_date: date | None,
    ) -> Event:
        """Return an existing event, refreshing descriptive fields.

        Round number identifies the event within a season. FastF1 occasionally
        renames events, so descriptive fields are refreshed while identity is
        preserved.
        """

        event = self.get(season_id, round_number)
        if event is None:
            event = Event(
                season_id=season_id,
                round_number=round_number,
                name=name,
                country=country,
                location=location,
                event_date=event_date,
            )
            self.session.add(event)
            self.session.flush()
            return event

        event.name = name
        event.country = country
        event.location = location
        event.event_date = event_date
        self.session.flush()
        return event


class SessionRepository(Repository):
    """Persistence operations for :class:`Session`."""

    def get(self, event_id: int, code: str) -> SessionModel | None:
        return self.session.scalar(
            select(SessionModel).where(
                SessionModel.event_id == event_id,
                SessionModel.code == code,
            )
        )

    def get_by_id(self, session_id: int) -> SessionModel | None:
        """Return the session with ``session_id``, or ``None``."""

        return self.session.get(SessionModel, session_id)

    def get_with_event(self, session_id: int) -> SessionModel | None:
        """Return the session together with its event and season.

        Callers that need the championship identity (year, round, code) get it
        from one statement instead of three lazy loads.
        """

        return self.session.scalar(
            select(SessionModel)
            .where(SessionModel.id == session_id)
            .options(joinedload(SessionModel.event).joinedload(Event.season))
        )

    def list(
        self,
        *,
        event_id: int | None = None,
        year: int | None = None,
        code: str | None = None,
        limit: int | None = None,
        offset: int = 0,
    ) -> list[SessionModel]:
        """Return sessions newest season first, then round and session code."""

        statement = (
            self._filtered_statement(event_id=event_id, year=year, code=code)
            .order_by(
                Season.year.desc(),
                Event.round_number,
                SessionModel.code,
                SessionModel.id,
            )
            .offset(offset)
        )
        if limit is not None:
            statement = statement.limit(limit)
        return list(self.session.scalars(statement))

    def count(
        self,
        *,
        event_id: int | None = None,
        year: int | None = None,
        code: str | None = None,
    ) -> int:
        """Count matching sessions in one aggregate statement."""

        statement = self._filtered_count_statement(event_id=event_id, year=year, code=code)
        total = self.session.scalar(statement)
        return int(total or 0)

    def _filtered_statement(
        self,
        *,
        event_id: int | None,
        year: int | None,
        code: str | None,
    ) -> Select[SessionModel]:
        statement = (
            select(SessionModel)
            .join(Event, SessionModel.event_id == Event.id)
            .join(Season, Event.season_id == Season.id)
        )
        if event_id is not None:
            statement = statement.where(SessionModel.event_id == event_id)
        if year is not None:
            statement = statement.where(Season.year == year)
        if code is not None:
            statement = statement.where(SessionModel.code == code)
        return statement

    def _filtered_count_statement(
        self,
        *,
        event_id: int | None,
        year: int | None,
        code: str | None,
    ) -> Select[int]:
        statement = (
            select(func.count())
            .select_from(SessionModel)
            .join(Event, SessionModel.event_id == Event.id)
            .join(Season, Event.season_id == Season.id)
        )
        if event_id is not None:
            statement = statement.where(SessionModel.event_id == event_id)
        if year is not None:
            statement = statement.where(Season.year == year)
        if code is not None:
            statement = statement.where(SessionModel.code == code)
        return statement

    def get_or_create(
        self,
        event_id: int,
        code: str,
        *,
        name: str,
        session_date: datetime | None,
        session_start: datetime | None,
        session_end: datetime | None,
        fastf1_version: str | None,
    ) -> SessionModel:
        """Return the session for ``(event_id, code)``, creating it when absent.

        Ingestion status and ``last_ingested_at`` are owned by the ingestion
        service, so they are deliberately not touched here.
        """

        existing = self.get(event_id, code)
        if existing is None:
            existing = SessionModel(
                event_id=event_id,
                code=code,
                name=name,
                session_date=session_date,
                session_start=session_start,
                session_end=session_end,
                fastf1_version=fastf1_version,
            )
            self.session.add(existing)
            self.session.flush()
            return existing

        existing.name = name
        existing.session_date = session_date
        existing.session_start = session_start
        existing.session_end = session_end
        if fastf1_version is not None:
            existing.fastf1_version = fastf1_version
        self.session.flush()
        return existing
