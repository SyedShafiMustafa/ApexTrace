"""Synthetic fixtures and fake telemetry sources for the offline test suite.

Nothing in this module is Formula 1 data. Frames are generated from arithmetic
sequences and snapshots use invented lap times, so tests can assert exact
behaviour without a network connection and without presenting fake numbers as
real session results.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from datetime import UTC, date, datetime

import pandas as pd

from apextrace.ingestion.dto import DriverInfo, LapInfo, SessionMetadata, SessionSnapshot
from apextrace.ingestion.errors import SessionLoadError, TelemetryUnavailableError

DEFAULT_RACE_START = datetime(2024, 8, 31, 14, 0, tzinfo=UTC)


def synthetic_telemetry(
    *,
    rows: int = 10,
    nan_rows: Iterable[int] = (),
    negative_speed: bool = False,
    include_drs: bool = True,
    include_position: bool = True,
    step_ms: int = 100,
) -> pd.DataFrame:
    """Build a deterministic telemetry frame with FastF1-like channels."""

    index = pd.date_range(
        DEFAULT_RACE_START, periods=rows, freq=f"{step_ms}ms", tz="UTC"
    )
    data: dict[str, object] = {
        "Speed": [100.0 + index_ * 7 for index_ in range(rows)],
        "Throttle": [40.0 + index_ * 2 for index_ in range(rows)],
        "Brake": [index_ % 3 == 0 for index_ in range(rows)],
        "RPM": [9000.0 + index_ * 100 for index_ in range(rows)],
        "nGear": [3 + (index_ % 5) for index_ in range(rows)],
        "Distance": [index_ * 12.5 for index_ in range(rows)],
        "RelativeDistance": [index_ / max(rows, 1) for index_ in range(rows)],
        "Time": pd.to_timedelta([index_ * step_ms for index_ in range(rows)], unit="ms"),
        "SessionTime": pd.to_timedelta(
            [index_ * step_ms for index_ in range(rows)], unit="ms"
        ),
        "Source": ["synthetic"] * rows,
        "Status": ["OK"] * rows,
    }
    if include_drs:
        data["DRS"] = [0] * rows
    if include_position:
        data["X"] = [100.0 + index_ for index_ in range(rows)]
        data["Y"] = [200.0 + index_ for index_ in range(rows)]
        data["Z"] = [0.0] * rows

    frame = pd.DataFrame(data, index=index)
    frame["Date"] = index

    for row in nan_rows:
        frame.iloc[row, frame.columns.get_loc("Speed")] = float("nan")
    if negative_speed:
        frame.iloc[1, frame.columns.get_loc("Speed")] = -5.0
    return frame


def make_lap(
    number: int,
    *,
    lap_time: float | None = 90.0,
    sector1: float | None = 30.0,
    sector2: float | None = 30.0,
    sector3: float | None = 30.0,
    stint: int | None = 1,
    compound: str | None = "SOFT",
    tyre_life: float | None = 1.0,
    deleted: bool | None = False,
    personal_best: bool | None = False,
) -> LapInfo:
    return LapInfo(
        number=number,
        lap_time_seconds=lap_time,
        lap_start_time_seconds=None if lap_time is None else number * 100.0,
        sector1_seconds=sector1,
        sector2_seconds=sector2,
        sector3_seconds=sector3,
        stint_number=stint,
        compound=compound,
        tyre_life_laps=tyre_life,
        is_fresh_tyre=True,
        pit_in_time_seconds=None,
        pit_out_time_seconds=None,
        is_personal_best=personal_best,
        is_deleted=deleted,
    )


def make_driver(
    number: str,
    abbreviation: str,
    *,
    full_name: str | None = None,
    team_name: str | None = "Synthetic Racing",
    team_color: str | None = "123456",
) -> DriverInfo:
    return DriverInfo(
        number=number,
        abbreviation=abbreviation,
        full_name=full_name or f"Driver {number}",
        team_name=team_name,
        team_color=team_color,
    )


def make_snapshot(
    *,
    year: int = 2024,
    event_name: str = "Italian Grand Prix",
    round_number: int = 16,
    session_code: str = "Q",
    session_name: str = "Qualifying",
    drivers: tuple[DriverInfo, ...] | None = None,
    laps_per_driver: int = 3,
    lap_time: float | None = 90.0,
) -> SessionSnapshot:
    """Build a synthetic session snapshot with ``laps_per_driver`` laps each."""

    resolved_drivers = drivers or (
        make_driver("16", "LEC", full_name="Charles Leclerc"),
        make_driver("1", "VER", full_name="Max Verstappen"),
    )
    laps: dict[str, tuple[LapInfo, ...]] = {}
    for driver in resolved_drivers:
        laps[driver.number] = tuple(
            make_lap(lap_number, lap_time=lap_time)
            for lap_number in range(1, laps_per_driver + 1)
        )

    metadata = SessionMetadata(
        year=year,
        event_name=event_name,
        round_number=round_number,
        session_code=session_code,
        session_name=session_name,
        country="Italy",
        location="Monza",
        event_date=date(2024, 8, 30),
        session_date=DEFAULT_RACE_START,
        session_start=DEFAULT_RACE_START,
        session_end=datetime(2024, 8, 31, 15, 0, tzinfo=UTC),
        fastf1_version="0.0.0-synthetic",
    )
    return SessionSnapshot(metadata=metadata, drivers=resolved_drivers, laps=laps)


class FakeTelemetrySource:
    """A :class:`TelemetrySource` backed entirely by synthetic frames."""

    def __init__(
        self,
        snapshot: SessionSnapshot | None = None,
        *,
        frames: Mapping[tuple[str, int], pd.DataFrame] | None = None,
        unavailable: Iterable[tuple[str, int]] = (),
        load_error: Exception | None = None,
        rows: int = 8,
    ) -> None:
        self.snapshot = snapshot or make_snapshot()
        self._frames = dict(frames or {})
        self._unavailable = set(unavailable)
        self._load_error = load_error
        self._rows = rows
        self.load_calls: list[tuple[int, str, str]] = []
        self.telemetry_calls: list[tuple[str, int]] = []

    def load_session(self, *, year: int, event: str, session_code: str) -> SessionSnapshot:
        self.load_calls.append((year, event, session_code))
        if self._load_error is not None:
            raise self._load_error
        return self.snapshot

    def get_telemetry(self, *, driver_number: str, lap_number: int) -> pd.DataFrame:
        self.telemetry_calls.append((driver_number, lap_number))
        key = (driver_number, lap_number)
        if key in self._unavailable:
            raise TelemetryUnavailableError(
                f"Synthetic telemetry unavailable for driver {driver_number} lap {lap_number}"
            )
        if key in self._frames:
            return self._frames[key].copy()
        return synthetic_telemetry(rows=self._rows)


def failing_source(message: str = "synthetic load failure") -> FakeTelemetrySource:
    return FakeTelemetrySource(load_error=SessionLoadError(message))
