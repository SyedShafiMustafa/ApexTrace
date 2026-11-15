from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pytest
from support import synthetic_telemetry

from apextrace.ingestion import fastf1_client
from apextrace.ingestion.dto import SessionMetadata
from apextrace.ingestion.errors import (
    DriverNotFoundError,
    SessionLoadError,
    TelemetryUnavailableError,
)
from apextrace.ingestion.fastf1_client import FastF1Client


def _td(seconds: float) -> pd.Timedelta:
    """Build a timedelta without the deprecated generic NumPy unit path."""

    return pd.to_timedelta(seconds, unit="s")


class FakeLaps:
    """Minimal stand-in for ``fastf1.core.Laps`` used by the client."""

    def __init__(self, frame: pd.DataFrame) -> None:
        self._frame = frame

    @property
    def empty(self) -> bool:
        return bool(self._frame.empty)

    def __len__(self) -> int:
        return len(self._frame)

    def __getitem__(self, key: Any) -> Any:
        result = self._frame[key]
        return FakeLaps(result) if isinstance(result, pd.DataFrame) else result

    def pick_drivers(self, number: str) -> FakeLaps:
        if str(number) not in set(self._frame["DriverNumber"]):
            raise KeyError(f"unknown driver {number}")
        return FakeLaps(self._frame[self._frame["DriverNumber"] == str(number)])

    def iterrows(self) -> Any:
        return self._frame.iterrows()

    def get_telemetry(self, *, frequency: Any = None) -> pd.DataFrame:
        return synthetic_telemetry(rows=5)


def _laps_frame() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "DriverNumber": ["16", "16", "1", "16"],
            "LapNumber": [1.0, 2.0, 1.0, float("nan")],
            "LapTime": [
                _td(80.5),
                pd.NaT,
                _td(81.0),
                _td(60.0),
            ],
            "LapStartTime": [
                _td(0.0),
                _td(80.5),
                _td(0.0),
                _td(0.0),
            ],
            "Sector1Time": [_td(26.0), pd.NaT, pd.NaT, pd.NaT],
            "Sector2Time": [_td(27.0), pd.NaT, pd.NaT, pd.NaT],
            "Sector3Time": [_td(27.5), pd.NaT, pd.NaT, pd.NaT],
            "Stint": [1.0, 1.0, 1.0, 1.0],
            "Compound": ["SOFT", "SOFT", "MEDIUM", "SOFT"],
            "TyreLife": [1.0, 2.0, 1.0, 0.0],
            "FreshTyre": [True, False, True, False],
            "PitInTime": [pd.NaT, pd.NaT, pd.NaT, pd.NaT],
            "PitOutTime": [pd.NaT, pd.NaT, pd.NaT, pd.NaT],
            "IsPersonalBest": [False, True, False, False],
            "Deleted": [False, False, True, False],
        }
    )


#: The real Monza 2022 Qualifying values from the cached session payload:
#: ``StartDate``/``EndDate`` are local wall clock (CEST) and ``GmtOffset`` is
#: +02:00, so the session began at 14:00 UTC.
MONZA_2022_SESSION_INFO: dict[str, Any] = {
    "StartDate": pd.Timestamp("2022-09-10 16:00"),
    "EndDate": pd.Timestamp("2022-09-10 17:00"),
    "GmtOffset": _td(7200),
}


class FakeSession:
    def __init__(
        self,
        *,
        fail_load: bool = False,
        laps_error: Exception | None = None,
        date: Any | None = None,
        session_info: dict[str, Any] | None = None,
    ) -> None:
        self.name = "Qualifying"
        # FastF1 3.9 exposes ``Session.date`` as naive UTC (from the schedule) and
        # ``session_info`` times as naive local wall clock plus ``GmtOffset``.
        self.date = pd.Timestamp("2024-08-31 14:00:00") if date is None else date
        self.event = pd.Series(
            {
                "EventName": "Italian Grand Prix",
                "RoundNumber": np.int64(16),
                "Country": "Italy",
                "Location": "Monza",
                "EventDate": pd.Timestamp("2024-08-30"),
            }
        )
        self.session_info = (
            {
                "StartDate": pd.Timestamp("2024-08-31 14:00"),
                "EndDate": pd.Timestamp("2024-08-31 15:00"),
                "GmtOffset": _td(0),
            }
            if session_info is None
            else session_info
        )
        self.drivers = ["16", "1"]
        self._laps = FakeLaps(_laps_frame())
        self._laps_error = laps_error
        self.load_kwargs: dict[str, Any] | None = None
        self._fail_load = fail_load

    @property
    def laps(self) -> FakeLaps:
        if self._laps_error is not None:
            raise self._laps_error
        return self._laps

    def load(self, **kwargs: Any) -> None:
        self.load_kwargs = kwargs
        if self._fail_load:
            raise RuntimeError("network unreachable")

    def get_driver(self, number: str) -> pd.Series:
        drivers = {
            "16": {
                "DriverNumber": "16",
                "Abbreviation": "LEC",
                "FullName": "Charles Leclerc",
                "TeamName": "Ferrari",
                "TeamColor": "DC0000",
            },
            "1": {
                "DriverNumber": "1",
                "Abbreviation": "VER",
                "FirstName": "Max",
                "LastName": "Verstappen",
                "TeamName": "Red Bull Racing",
                "TeamColor": "3671C6",
            },
        }
        return pd.Series(drivers[str(number)])


class FakeCache:
    def __init__(self) -> None:
        self.enabled: list[str] = []
        self.configured: list[str | None] = []

    def configure(self, *, cache_dir: str | None = None, **kwargs: Any) -> None:
        self.configured.append(cache_dir)

    def enable_cache(self, path: str, **kwargs: Any) -> None:
        self.enabled.append(path)


class LegacyCache:
    """FastF1 releases before 3.9 expose only ``enable_cache``."""

    def __init__(self) -> None:
        self.enabled: list[str] = []

    def enable_cache(self, path: str, **kwargs: Any) -> None:
        self.enabled.append(path)


class FakeFastF1:
    __version__ = "0.0.0-test"

    def __init__(self, session: FakeSession, cache: Any | None = None) -> None:
        self._session = session
        self.Cache = cache if cache is not None else FakeCache()
        self.calls: list[tuple[int, str, str]] = []

    def get_session(self, year: int, gp: str, identifier: str) -> FakeSession:
        self.calls.append((year, gp, identifier))
        return self._session


@pytest.fixture
def install_fake(monkeypatch: pytest.MonkeyPatch):
    def _install(session: FakeSession, *, cache: Any | None = None) -> FakeFastF1:
        fake = FakeFastF1(session, cache=cache)
        monkeypatch.setattr(fastf1_client, "fastf1", fake)
        return fake

    return _install


def test_cache_is_enabled_and_session_is_loaded(
    install_fake, tmp_path: Path
) -> None:
    session = FakeSession()
    fake = install_fake(session)
    cache_dir = tmp_path / "cache"

    snapshot = FastF1Client(cache_dir).load_session(
        year=2024, event="Italian Grand Prix", session_code="q"
    )

    assert fake.Cache.configured == [str(cache_dir)]
    assert fake.Cache.enabled == []
    assert cache_dir.is_dir()
    assert fake.calls == [(2024, "Italian Grand Prix", "Q")]
    assert session.load_kwargs is not None
    assert session.load_kwargs["laps"] is True
    assert session.load_kwargs["telemetry"] is True
    assert snapshot.metadata.session_code == "Q"
    assert snapshot.metadata.round_number == 16
    assert snapshot.metadata.country == "Italy"
    assert snapshot.metadata.event_date is not None
    assert snapshot.metadata.event_date.isoformat() == "2024-08-30"
    assert snapshot.metadata.fastf1_version == "0.0.0-test"


def test_legacy_cache_api_is_used_when_configure_is_absent(
    install_fake, tmp_path: Path
) -> None:
    legacy = LegacyCache()
    install_fake(FakeSession(), cache=legacy)
    cache_dir = tmp_path / "cache"

    FastF1Client(cache_dir).load_session(
        year=2024, event="Italian Grand Prix", session_code="Q"
    )

    assert legacy.enabled == [str(cache_dir)]


def _metadata(
    install_fake, session: FakeSession, tmp_path: Path
) -> SessionMetadata:
    install_fake(session)
    snapshot = FastF1Client(tmp_path / "cache").load_session(
        year=2022, event="Italian Grand Prix", session_code="Q"
    )
    return snapshot.metadata


def test_monza_2022_local_session_times_become_utc(
    install_fake, tmp_path: Path
) -> None:
    """16:00 CEST is 14:00 UTC; storing the wall clock was the reported defect."""

    metadata = _metadata(
        install_fake,
        FakeSession(
            date=pd.Timestamp("2022-09-10 14:00:00"), session_info=MONZA_2022_SESSION_INFO
        ),
        tmp_path,
    )

    assert metadata.session_start == datetime(2022, 9, 10, 14, 0)
    assert metadata.session_end == datetime(2022, 9, 10, 15, 0)
    assert metadata.session_start.tzinfo is None
    assert metadata.session_end.tzinfo is None
    # session_date comes from the schedule for the same instant.
    assert metadata.session_start == metadata.session_date
    assert metadata.session_end - metadata.session_start == timedelta(hours=1)


def test_negative_gmt_offset_is_applied_across_a_date_boundary(
    install_fake, tmp_path: Path
) -> None:
    metadata = _metadata(
        install_fake,
        FakeSession(
            date=pd.Timestamp("2022-11-20 05:00:00"),
            session_info={
                "StartDate": pd.Timestamp("2022-11-19 22:00"),
                "EndDate": pd.Timestamp("2022-11-19 23:00"),
                "GmtOffset": _td(-25200),
            },
        ),
        tmp_path,
    )

    assert metadata.session_start == datetime(2022, 11, 20, 5, 0)
    assert metadata.session_end == datetime(2022, 11, 20, 6, 0)
    assert metadata.session_start == metadata.session_date


def test_timezone_aware_session_info_is_converted_to_naive_utc(
    install_fake, tmp_path: Path
) -> None:
    """An offset-bearing value must not have its offset silently dropped."""

    metadata = _metadata(
        install_fake,
        FakeSession(
            session_info={
                "StartDate": pd.Timestamp("2024-08-31 16:00", tz=timezone(timedelta(hours=2))),
                "EndDate": pd.Timestamp("2024-08-31 17:00", tz=timezone(timedelta(hours=2))),
                "GmtOffset": _td(7200),
            }
        ),
        tmp_path,
    )

    assert metadata.session_start == datetime(2024, 8, 31, 14, 0)
    assert metadata.session_end == datetime(2024, 8, 31, 15, 0)
    assert metadata.session_start.tzinfo is None


def test_timezone_aware_session_date_is_normalised_to_naive_utc(
    install_fake, tmp_path: Path
) -> None:
    metadata = _metadata(
        install_fake,
        FakeSession(
            date=pd.Timestamp("2024-08-31 16:00", tz=timezone(timedelta(hours=2)))
        ),
        tmp_path,
    )

    assert metadata.session_date == datetime(2024, 8, 31, 14, 0)
    assert metadata.session_date.tzinfo is None


def test_missing_gmt_offset_leaves_session_times_unknown(
    install_fake, tmp_path: Path
) -> None:
    """Without an offset the instant is unknowable; an absent value is honest."""

    metadata = _metadata(
        install_fake,
        FakeSession(
            session_info={
                "StartDate": pd.Timestamp("2024-08-31 16:00"),
                "EndDate": pd.Timestamp("2024-08-31 17:00"),
            }
        ),
        tmp_path,
    )

    assert metadata.session_start is None
    assert metadata.session_end is None
    assert metadata.session_date == datetime(2024, 8, 31, 14, 0)


def test_driver_metadata_and_laps_are_normalised(install_fake, tmp_path: Path) -> None:
    install_fake(FakeSession())

    snapshot = FastF1Client(tmp_path / "cache").load_session(
        year=2024, event="Italian Grand Prix", session_code="Q"
    )

    assert [driver.number for driver in snapshot.drivers] == ["16", "1"]
    assert snapshot.driver("16").full_name == "Charles Leclerc"
    assert snapshot.driver("1").full_name == "Max Verstappen"

    laps = snapshot.laps_for("16")
    assert [lap.number for lap in laps] == [1, 2]
    assert laps[0].lap_time_seconds == pytest.approx(80.5)
    assert laps[1].lap_time_seconds is None
    assert laps[0].compound == "SOFT"
    assert laps[0].is_deleted is False
    assert snapshot.laps_for("1")[0].is_deleted is True


def test_load_failure_is_translated(install_fake, tmp_path: Path) -> None:
    install_fake(FakeSession(fail_load=True))

    with pytest.raises(SessionLoadError) as excinfo:
        FastF1Client(tmp_path / "cache").load_session(
            year=2024, event="Italian Grand Prix", session_code="Q"
        )

    message = str(excinfo.value)
    assert "2024" in message
    assert "Italian Grand Prix" in message


def test_unavailable_lap_data_is_translated(install_fake, tmp_path: Path) -> None:
    install_fake(FakeSession(laps_error=RuntimeError("lap timing feed missing")))

    with pytest.raises(SessionLoadError) as excinfo:
        FastF1Client(tmp_path / "cache").load_session(
            year=2024, event="Italian Grand Prix", session_code="Q"
        )

    assert "lap timing data is unavailable" in str(excinfo.value)


def test_telemetry_for_existing_lap(install_fake, tmp_path: Path) -> None:
    install_fake(FakeSession())
    client = FastF1Client(tmp_path / "cache")
    client.load_session(year=2024, event="Italian Grand Prix", session_code="Q")

    frame = client.get_telemetry(driver_number="16", lap_number=1)

    assert len(frame) == 5
    assert "Speed" in frame.columns


def test_telemetry_for_missing_lap_raises(install_fake, tmp_path: Path) -> None:
    install_fake(FakeSession())
    client = FastF1Client(tmp_path / "cache")
    client.load_session(year=2024, event="Italian Grand Prix", session_code="Q")

    with pytest.raises(TelemetryUnavailableError):
        client.get_telemetry(driver_number="16", lap_number=99)


def test_telemetry_for_unknown_driver_raises(install_fake, tmp_path: Path) -> None:
    install_fake(FakeSession())
    client = FastF1Client(tmp_path / "cache")
    client.load_session(year=2024, event="Italian Grand Prix", session_code="Q")

    with pytest.raises(DriverNotFoundError):
        client.get_telemetry(driver_number="99", lap_number=1)


def test_telemetry_before_loading_raises(tmp_path: Path) -> None:
    with pytest.raises(TelemetryUnavailableError):
        FastF1Client(tmp_path / "cache").get_telemetry(driver_number="16", lap_number=1)
