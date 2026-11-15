"""Boundary between ApexTrace and FastF1.

Everything FastF1-specific stops here: pandas Series field access, timedelta
conversion and exception translation. The ingestion service only sees the
dataclasses in :mod:`apextrace.ingestion.dto` and plain DataFrames, which is what
makes the orchestration layer testable without a network connection.

Verified against the installed FastF1 3.9.0:

- ``fastf1.Cache.enable_cache(directory: str)``
- ``fastf1.get_session(year, gp, identifier)``
- ``Session.load(*, laps, telemetry, weather, messages, ...)``
- ``Laps.pick_drivers(identifier)`` and ``Laps.get_telemetry(*, frequency=None)``
- ``Session.event`` is a ``Series``-like object (``Event``), ``Session.get_driver``
  returns a ``Series``-like ``DriverResult``.

Timestamps need one clarification because FastF1 mixes two conventions:

- ``Session.date`` comes from the event schedule already converted to **naive
  UTC**.
- ``session_info["StartDate"]``/``["EndDate"]`` are **naive local wall-clock**
  times; ``session_info["GmtOffset"]`` is the offset that turns them into UTC.

Every timestamp crossing this boundary is therefore normalised to naive UTC, the
convention the database models and the API's ``UtcDatetime`` already use.
"""

from __future__ import annotations

import math
from datetime import UTC, date, datetime, timedelta, timezone
from numbers import Real
from pathlib import Path
from typing import Any, Protocol

import fastf1
import pandas as pd

from apextrace.ingestion.dto import DriverInfo, LapInfo, SessionMetadata, SessionSnapshot
from apextrace.ingestion.errors import (
    DriverNotFoundError,
    SessionLoadError,
    TelemetryUnavailableError,
)


class TelemetrySource(Protocol):
    """The ingestion service's view of a telemetry provider.

    Implemented by :class:`FastF1Client` in production and by a synthetic source
    in tests; nothing above this protocol knows FastF1 exists.
    """

    def load_session(self, *, year: int, event: str, session_code: str) -> SessionSnapshot:
        """Load a session and return its metadata, drivers and lap timings."""

    def get_telemetry(self, *, driver_number: str, lap_number: int) -> pd.DataFrame:
        """Return the telemetry frame for one lap, or raise."""


def _optional_text(value: Any) -> str | None:
    """Return a stripped string, or ``None`` for missing/NaN values."""

    if value is None:
        return None
    if isinstance(value, float) and math.isnan(value):
        return None
    try:
        if pd.isna(value):
            return None
    except (TypeError, ValueError):
        pass
    text = str(value).strip()
    return text or None


def _optional_float(value: Any) -> float | None:
    """Return a float, preserving infinities and mapping NaN to ``None``.

    ``numbers.Real`` is used deliberately: FastF1 exposes NumPy scalar types
    (``np.int64``, ``np.float64``) inside pandas Series, and they are not
    instances of Python ``int``/``float``. Treating them as missing silently
    produced a round number of 0 for real sessions.
    """

    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, Real):
        number = float(value)
        return None if math.isnan(number) else number
    return None


def _optional_int(value: Any) -> int | None:
    number = _optional_float(value)
    if number is None or math.isinf(number):
        return None
    return int(round(number))


def _optional_bool(value: Any) -> bool | None:
    if value is None or isinstance(value, str):
        return None
    if isinstance(value, bool):
        return value
    try:
        if pd.isna(value):
            return None
    except (TypeError, ValueError):
        return None
    return bool(value)


def _seconds(value: Any) -> float | None:
    """Convert a FastF1 timedelta-like value to seconds.

    ``NaT``/``NaN`` becomes ``None``. Nothing becomes ``0.0``: a zero-second lap
    would be indistinguishable from a fabricated value.
    """

    if value is None:
        return None
    if isinstance(value, pd.Timedelta):
        return None if pd.isna(value) else float(value.total_seconds())
    if isinstance(value, timedelta):
        return float(value.total_seconds())
    return _optional_float(value)


def _timestamp(value: Any) -> datetime | None:
    if value is None:
        return None
    try:
        if pd.isna(value):
            return None
    except (TypeError, ValueError):
        return None
    if isinstance(value, pd.Timestamp):
        return value.to_pydatetime()
    if isinstance(value, datetime):
        return value
    return None


def _date(value: Any) -> date | None:
    stamp = _timestamp(value)
    return stamp.date() if stamp is not None else None


def _timedelta(value: Any) -> timedelta | None:
    """Return a FastF1 duration as ``timedelta``, or ``None`` when absent."""

    if value is None:
        return None
    try:
        if pd.isna(value):
            return None
    except (TypeError, ValueError):
        return None
    if isinstance(value, pd.Timedelta):
        return value.to_pytimedelta()
    if isinstance(value, timedelta):
        return value
    seconds = _optional_float(value)
    return None if seconds is None else timedelta(seconds=seconds)


def _utc_timestamp(value: Any) -> datetime | None:
    """Return an already-UTC timestamp as naive UTC.

    Naive input is taken as UTC: that is what ``Session.date`` and the event
    schedule mean. Aware input is converted, so a timezone-bearing value can
    never have its offset silently dropped on the way into SQLite.
    """

    stamp = _timestamp(value)
    if stamp is None:
        return None
    if stamp.tzinfo is None:
        return stamp
    return stamp.astimezone(UTC).replace(tzinfo=None)


def _local_to_utc(value: Any, offset: timedelta | None) -> datetime | None:
    """Convert a naive local wall-clock timestamp to naive UTC.

    ``session_info`` reports local times plus a separate ``GmtOffset``; storing
    the wall clock unchanged would label local time as UTC (the Monza defect was
    exactly two hours of that). A missing offset means the real instant cannot
    be established, so the value is left absent instead of stored 1-2 hours
    wrong; ``Session.date`` still carries the schedule time in UTC.
    """

    stamp = _timestamp(value)
    if stamp is None:
        return None
    if stamp.tzinfo is not None:
        return stamp.astimezone(UTC).replace(tzinfo=None)
    if offset is None:
        return None
    return stamp.replace(tzinfo=timezone(offset)).astimezone(UTC).replace(tzinfo=None)


class FastF1Client:
    """Loads Formula 1 sessions through FastF1 and normalises their metadata."""

    def __init__(self, cache_dir: Path) -> None:
        self._cache_dir = Path(cache_dir)
        self._session: Any | None = None
        self._snapshot: SessionSnapshot | None = None

    @property
    def fastf1_version(self) -> str:
        return str(fastf1.__version__)

    def configure_cache(self) -> Path:
        """Create and enable the on-disk FastF1 cache.

        FastF1 stores raw API responses here, which makes repeated ingestion runs
        local instead of network-bound. FastF1 3.9 deprecates ``enable_cache`` in
        favour of ``configure(cache_dir=...)``; the declared dependency range
        still allows older releases, so the supported call is preferred and the
        legacy one is the fallback.
        """

        self._cache_dir.mkdir(parents=True, exist_ok=True)
        configure = getattr(fastf1.Cache, "configure", None)
        if callable(configure):
            configure(cache_dir=str(self._cache_dir))
        else:  # pragma: no cover - exercised with a fake cache in unit tests
            fastf1.Cache.enable_cache(str(self._cache_dir))
        return self._cache_dir

    def load_session(self, *, year: int, event: str, session_code: str) -> SessionSnapshot:
        """Load a session (laps and telemetry) and return a normalised snapshot."""

        self.configure_cache()
        code = session_code.strip().upper()

        try:
            session = fastf1.get_session(year, event, code)
            session.load(laps=True, telemetry=True, weather=False, messages=False)
        except Exception as exc:
            raise SessionLoadError(
                f"FastF1 could not load {year} {event!r} session {code!r}: {exc}. "
                "Check the season, event name, session code and network access; "
                f"cached data is read from {self._cache_dir}."
            ) from exc

        self._session = session
        self._snapshot = self._build_snapshot(
            session, year=year, requested_event=event, session_code=code
        )
        return self._snapshot

    def get_telemetry(self, *, driver_number: str, lap_number: int) -> pd.DataFrame:
        """Return the telemetry frame for one driver's lap.

        Raises :class:`TelemetryUnavailableError` when FastF1 has no samples for
        that lap, which the service records per lap instead of aborting the run.
        """

        if self._session is None:
            raise TelemetryUnavailableError("No session has been loaded")

        try:
            laps = self._session.laps
        except Exception as exc:
            raise TelemetryUnavailableError(
                f"Lap data is not available for this session: {exc}"
            ) from exc

        try:
            driver_laps = laps.pick_drivers(driver_number)
        except Exception as exc:
            raise DriverNotFoundError(
                f"Driver {driver_number} has no laps in this session: {exc}"
            ) from exc

        target = driver_laps[driver_laps["LapNumber"] == lap_number]
        if target.empty:
            raise TelemetryUnavailableError(
                f"Lap {lap_number} is not present for driver {driver_number}"
            )

        try:
            telemetry = target.get_telemetry()
        except Exception as exc:
            raise TelemetryUnavailableError(
                f"Telemetry is unavailable for driver {driver_number} lap {lap_number}: {exc}"
            ) from exc

        if telemetry is None or len(telemetry) == 0:
            raise TelemetryUnavailableError(
                f"Telemetry is empty for driver {driver_number} lap {lap_number}"
            )
        return telemetry

    def _build_snapshot(
        self,
        session: Any,
        *,
        year: int,
        requested_event: str,
        session_code: str,
    ) -> SessionSnapshot:
        event = getattr(session, "event", None)

        def event_field(name: str) -> Any:
            if event is None:
                return None
            getter = getattr(event, "get", None)
            if callable(getter):
                try:
                    return getter(name)
                except Exception:
                    return None
            return None

        event_name = _optional_text(event_field("EventName")) or requested_event
        session_name = _optional_text(getattr(session, "name", None)) or session_code
        session_info = getattr(session, "session_info", None)

        def info_field(name: str) -> Any:
            if session_info is None:
                return None
            getter = getattr(session_info, "get", None)
            if callable(getter):
                try:
                    return getter(name)
                except Exception:
                    return None
            return None

        # ``session_info`` times are local wall clock; the offset is delivered
        # separately and must be applied before the values leave this boundary.
        gmt_offset = _timedelta(info_field("GmtOffset"))

        metadata = SessionMetadata(
            year=year,
            event_name=event_name,
            round_number=_optional_int(event_field("RoundNumber")) or 0,
            session_code=session_code,
            session_name=session_name,
            country=_optional_text(event_field("Country")),
            location=_optional_text(event_field("Location")),
            event_date=_date(event_field("EventDate")),
            session_date=_utc_timestamp(getattr(session, "date", None)),
            session_start=_local_to_utc(info_field("StartDate"), gmt_offset),
            session_end=_local_to_utc(info_field("EndDate"), gmt_offset),
            fastf1_version=self.fastf1_version,
        )

        driver_numbers = [str(number) for number in getattr(session, "drivers", []) or []]
        try:
            all_laps = getattr(session, "laps", None)
        except Exception as exc:
            # FastF1 raises DataNotLoadedError when lap timing failed during load
            # (for example when the timing feed is unavailable). Without laps
            # there is nothing to key telemetry to, so fail the boundary clearly
            # instead of letting a raw library error escape.
            raise SessionLoadError(
                "FastF1 loaded the session but lap timing data is unavailable, so no lap "
                f"metadata or telemetry can be ingested: {exc}"
            ) from exc
        has_laps = all_laps is not None and len(all_laps) > 0

        drivers: list[DriverInfo] = []
        laps_by_driver: dict[str, tuple[LapInfo, ...]] = {}
        for number in driver_numbers:
            drivers.append(self._build_driver(session, number))
            laps_by_driver[number] = self._extract_laps(all_laps, number) if has_laps else ()

        return SessionSnapshot(metadata=metadata, drivers=tuple(drivers), laps=laps_by_driver)

    def _build_driver(self, session: Any, number: str) -> DriverInfo:
        result = session.get_driver(number)

        def field(name: str) -> Any:
            getter = getattr(result, "get", None)
            if not callable(getter):
                return None
            try:
                return getter(name)
            except Exception:
                return None

        full_name = _optional_text(field("FullName"))
        if full_name is None:
            parts = (_optional_text(field("FirstName")), _optional_text(field("LastName")))
            full_name = " ".join(part for part in parts if part) or None

        return DriverInfo(
            number=_optional_text(field("DriverNumber")) or number,
            abbreviation=_optional_text(field("Abbreviation")) or number,
            full_name=full_name,
            team_name=_optional_text(field("TeamName")),
            team_color=_optional_text(field("TeamColor")),
        )

    @staticmethod
    def _extract_laps(all_laps: Any, number: str) -> tuple[LapInfo, ...]:
        try:
            driver_laps = all_laps.pick_drivers(number)
        except Exception:
            return ()

        laps: list[LapInfo] = []
        for _, row in driver_laps.iterrows():
            lap_number = _optional_int(row.get("LapNumber"))
            if lap_number is None:
                # A row without a lap number cannot be addressed or stored.
                continue
            laps.append(
                LapInfo(
                    number=lap_number,
                    lap_time_seconds=_seconds(row.get("LapTime")),
                    lap_start_time_seconds=_seconds(row.get("LapStartTime")),
                    sector1_seconds=_seconds(row.get("Sector1Time")),
                    sector2_seconds=_seconds(row.get("Sector2Time")),
                    sector3_seconds=_seconds(row.get("Sector3Time")),
                    stint_number=_optional_int(row.get("Stint")),
                    compound=_optional_text(row.get("Compound")),
                    tyre_life_laps=_optional_float(row.get("TyreLife")),
                    is_fresh_tyre=_optional_bool(row.get("FreshTyre")),
                    pit_in_time_seconds=_seconds(row.get("PitInTime")),
                    pit_out_time_seconds=_seconds(row.get("PitOutTime")),
                    is_personal_best=_optional_bool(row.get("IsPersonalBest")),
                    is_deleted=_optional_bool(row.get("Deleted")),
                )
            )
        return tuple(laps)
