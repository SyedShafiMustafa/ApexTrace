"""Transport objects describing a loaded session.

These are plain dataclasses on purpose: the ingestion service and its tests never
need pandas, FastF1 or an open network connection to reason about a session. Only
telemetry remains a DataFrame, because it is inherently tabular and stored as-is.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date, datetime

from apextrace.ingestion.errors import DriverNotFoundError


@dataclass(frozen=True, slots=True)
class DriverInfo:
    """A driver participating in a session."""

    number: str
    abbreviation: str
    full_name: str | None = None
    team_name: str | None = None
    team_color: str | None = None


@dataclass(frozen=True, slots=True)
class LapInfo:
    """One lap of one driver.

    Missing timing stays ``None``. FastF1 represents unset times as ``NaT`` or
    ``NaN``; converting those to ``0.0`` would fabricate a lap time that never
    existed, so the conversion layer maps them to ``None`` instead.
    """

    number: int
    lap_time_seconds: float | None
    lap_start_time_seconds: float | None = None
    sector1_seconds: float | None = None
    sector2_seconds: float | None = None
    sector3_seconds: float | None = None
    stint_number: int | None = None
    compound: str | None = None
    tyre_life_laps: float | None = None
    is_fresh_tyre: bool | None = None
    pit_in_time_seconds: float | None = None
    pit_out_time_seconds: float | None = None
    is_personal_best: bool | None = None
    is_deleted: bool | None = None


@dataclass(frozen=True, slots=True)
class SessionMetadata:
    """Descriptive and scheduling metadata for a session."""

    year: int
    event_name: str
    round_number: int
    session_code: str
    session_name: str
    country: str | None = None
    location: str | None = None
    event_date: date | None = None
    session_date: datetime | None = None
    session_start: datetime | None = None
    session_end: datetime | None = None
    fastf1_version: str | None = None


@dataclass(frozen=True, slots=True)
class SessionSnapshot:
    """Everything the ingestion service needs from one loaded session.

    ``laps`` is keyed by driver number, which is the only stable identifier
    within a session: abbreviations can change and names are not identifiers.
    """

    metadata: SessionMetadata
    drivers: tuple[DriverInfo, ...]
    laps: Mapping[str, tuple[LapInfo, ...]] = field(default_factory=dict)

    def driver(self, number: str) -> DriverInfo:
        for driver in self.drivers:
            if driver.number == number:
                return driver
        raise DriverNotFoundError(
            f"Driver {number} is not part of this session; "
            f"available: {', '.join(sorted(d.number for d in self.drivers)) or 'none'}"
        )

    def laps_for(self, number: str) -> tuple[LapInfo, ...]:
        return tuple(self.laps.get(number, ()))
