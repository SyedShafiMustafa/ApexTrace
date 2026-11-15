"""Relational metadata schema.

SQLite stores identities, timing and provenance. Dense telemetry samples live in
Parquet files referenced by :class:`TelemetryDataset`; no telemetry row is ever
stored as an individual database row.

Units and nullability:

- All ``*_seconds`` columns are floating-point seconds. FastF1 timedeltas are
  converted once, at the ingestion boundary, and never fabricated: an absent
  lap time stays ``None`` instead of becoming ``0``.
- ``tyre_life_laps`` is FastF1's ``TyreLife`` value, which is expressed in laps
  and may be fractional for laps that were not completed on that set.
- ``telemetry_status`` describes whether a dataset exists, not whether the lap
  itself was valid; a deleted or out-lap can still have usable telemetry.
"""

from __future__ import annotations

from datetime import UTC, date, datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from apextrace.db.database import Base
from apextrace.models.enums import IngestionStatus, SessionIngestionStatus, TelemetryStatus


def utcnow() -> datetime:
    """Return the current UTC timestamp (timezone-aware)."""

    return datetime.now(UTC)


def _quoted(values: tuple[str, ...]) -> str:
    return ", ".join(f"'{value}'" for value in values)


_TELEMETRY_STATUS_SQL = _quoted(tuple(status.value for status in TelemetryStatus))
_INGESTION_STATUS_SQL = _quoted(tuple(status.value for status in IngestionStatus))
_SESSION_STATUS_SQL = _quoted(tuple(status.value for status in SessionIngestionStatus))


class Season(Base):
    """A Formula 1 season, identified by its calendar year."""

    __tablename__ = "seasons"
    __table_args__ = (UniqueConstraint("year", name="uq_seasons_year"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    year: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )

    events: Mapped[list[Event]] = relationship(
        back_populates="season",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class Event(Base):
    """A Grand Prix (or testing event) within a season."""

    __tablename__ = "events"
    __table_args__ = (
        UniqueConstraint("season_id", "round_number", name="uq_events_season_round"),
        Index("ix_events_season_id", "season_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    season_id: Mapped[int] = mapped_column(
        ForeignKey("seasons.id", ondelete="CASCADE"), nullable=False
    )
    round_number: Mapped[int] = mapped_column(Integer, nullable=False)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    country: Mapped[str | None] = mapped_column(String(64))
    location: Mapped[str | None] = mapped_column(String(128))
    event_date: Mapped[date | None] = mapped_column(Date)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )

    season: Mapped[Season] = relationship(back_populates="events")
    sessions: Mapped[list[Session]] = relationship(
        back_populates="event",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class Session(Base):
    """A single timed session: practice, qualifying, sprint or race."""

    __tablename__ = "sessions"
    __table_args__ = (
        UniqueConstraint("event_id", "code", name="uq_sessions_event_code"),
        Index("ix_sessions_event_id", "event_id"),
        CheckConstraint(f"status IN ({_SESSION_STATUS_SQL})", name="ck_sessions_status"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    event_id: Mapped[int] = mapped_column(
        ForeignKey("events.id", ondelete="CASCADE"), nullable=False
    )
    code: Mapped[str] = mapped_column(String(8), nullable=False)
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    session_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    session_start: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    session_end: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default=SessionIngestionStatus.PENDING.value
    )
    fastf1_version: Mapped[str | None] = mapped_column(String(32))
    last_ingested_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )

    event: Mapped[Event] = relationship(back_populates="sessions")
    drivers: Mapped[list[SessionDriver]] = relationship(
        back_populates="session",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    ingestion_runs: Mapped[list[IngestionRun]] = relationship(
        back_populates="session",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class SessionDriver(Base):
    """A driver's participation in one session.

    Driver numbers and abbreviations are only unique within a session, not across
    seasons: numbers have been shared and reassigned over time.
    """

    __tablename__ = "session_drivers"
    __table_args__ = (
        UniqueConstraint("session_id", "driver_number", name="uq_session_drivers_number"),
        Index("ix_session_drivers_session_id", "session_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    session_id: Mapped[int] = mapped_column(
        ForeignKey("sessions.id", ondelete="CASCADE"), nullable=False
    )
    driver_number: Mapped[str] = mapped_column(String(8), nullable=False)
    abbreviation: Mapped[str] = mapped_column(String(8), nullable=False)
    full_name: Mapped[str | None] = mapped_column(String(64))
    team_name: Mapped[str | None] = mapped_column(String(64))
    team_color: Mapped[str | None] = mapped_column(String(16))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )

    session: Mapped[Session] = relationship(back_populates="drivers")
    laps: Mapped[list[Lap]] = relationship(
        back_populates="session_driver",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="Lap.lap_number",
    )


class Lap(Base):
    """Lap metadata for one driver in one session."""

    __tablename__ = "laps"
    __table_args__ = (
        UniqueConstraint("session_driver_id", "lap_number", name="uq_laps_driver_lap"),
        Index("ix_laps_session_driver_id", "session_driver_id"),
        CheckConstraint(
            f"telemetry_status IN ({_TELEMETRY_STATUS_SQL})",
            name="ck_laps_telemetry_status",
        ),
        CheckConstraint(
            "lap_time_seconds IS NULL OR lap_time_seconds > 0",
            name="ck_laps_lap_time_positive",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    session_driver_id: Mapped[int] = mapped_column(
        ForeignKey("session_drivers.id", ondelete="CASCADE"), nullable=False
    )
    lap_number: Mapped[int] = mapped_column(Integer, nullable=False)
    lap_start_time_seconds: Mapped[float | None] = mapped_column(Float)
    lap_time_seconds: Mapped[float | None] = mapped_column(Float)
    sector1_seconds: Mapped[float | None] = mapped_column(Float)
    sector2_seconds: Mapped[float | None] = mapped_column(Float)
    sector3_seconds: Mapped[float | None] = mapped_column(Float)
    stint_number: Mapped[int | None] = mapped_column(Integer)
    compound: Mapped[str | None] = mapped_column(String(24))
    tyre_life_laps: Mapped[float | None] = mapped_column(Float)
    is_fresh_tyre: Mapped[bool | None] = mapped_column(Boolean)
    pit_in_time_seconds: Mapped[float | None] = mapped_column(Float)
    pit_out_time_seconds: Mapped[float | None] = mapped_column(Float)
    is_personal_best: Mapped[bool | None] = mapped_column(Boolean)
    is_deleted: Mapped[bool | None] = mapped_column(Boolean)
    telemetry_status: Mapped[str] = mapped_column(
        String(16), nullable=False, default=TelemetryStatus.PENDING.value
    )
    telemetry_failure_reason: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )

    session_driver: Mapped[SessionDriver] = relationship(back_populates="laps")
    telemetry_dataset: Mapped[TelemetryDataset | None] = relationship(
        back_populates="lap",
        cascade="all, delete-orphan",
        passive_deletes=True,
        uselist=False,
    )


class TelemetryDataset(Base):
    """Reference to one Parquet telemetry file and its integrity metadata."""

    __tablename__ = "telemetry_datasets"
    __table_args__ = (
        UniqueConstraint("lap_id", name="uq_telemetry_datasets_lap"),
        UniqueConstraint("relative_path", name="uq_telemetry_datasets_path"),
        CheckConstraint("row_count >= 0", name="ck_telemetry_datasets_row_count"),
        CheckConstraint("file_size_bytes >= 0", name="ck_telemetry_datasets_size"),
        CheckConstraint("length(sha256) = 64", name="ck_telemetry_datasets_sha256"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    lap_id: Mapped[int] = mapped_column(ForeignKey("laps.id", ondelete="CASCADE"), nullable=False)
    relative_path: Mapped[str] = mapped_column(String(512), nullable=False)
    row_count: Mapped[int] = mapped_column(Integer, nullable=False)
    columns_json: Mapped[str] = mapped_column(Text, nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    storage_schema_version: Mapped[int] = mapped_column(Integer, nullable=False)
    fastf1_version: Mapped[str] = mapped_column(String(32), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )

    lap: Mapped[Lap] = relationship(back_populates="telemetry_dataset")


class IngestionRun(Base):
    """Audit record for one CLI or service invocation."""

    __tablename__ = "ingestion_runs"
    __table_args__ = (
        Index("ix_ingestion_runs_session_id", "session_id"),
        CheckConstraint(f"status IN ({_INGESTION_STATUS_SQL})", name="ck_ingestion_runs_status"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    session_id: Mapped[int] = mapped_column(
        ForeignKey("sessions.id", ondelete="CASCADE"), nullable=False
    )
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default=IngestionStatus.RUNNING.value
    )
    driver_filter: Mapped[str | None] = mapped_column(String(16))
    drivers_processed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    laps_processed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    telemetry_files_written: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    telemetry_rows_stored: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    message: Mapped[str | None] = mapped_column(Text)

    session: Mapped[Session] = relationship(back_populates="ingestion_runs")
