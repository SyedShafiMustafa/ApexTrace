"""Unit tests for corner-analysis service orchestration."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from apextrace.analytics.results import LapIdentity, PreparedLap
from apextrace.corner.circuits import (
    CircuitInfoSource,
)
from apextrace.corner.errors import (
    CornerComparisonError,
    CornerSelectionError,
)
from apextrace.corner.metrics import (
    CornerWindow,
)
from apextrace.corner.service import CornerAnalysisService


def _fake_session(id_, year, event, session_code):
    class S:
        id = id_

        @property
        def event(self):
            return type("E", (), {"year": year})()

        @property
        def session_code(self):
            return session_code

    return S()


def _circuit_info_source(
    *,
    session_id,
    year,
    event,
    session_code,
    fastf1_version,
    circuit_name=None,
    corners_df=None,
    rotation=0.0,
):
    class FakeCI:
        def __init__(self, corners_df, rotation):
            object.__setattr__(self, "corners", corners_df)
            object.__setattr__(self, "rotation", rotation)

    fake_session = _fake_session(session_id, year, event, session_code)
    return CircuitInfoSource(
        fastf1_session=fake_session,
        circuit_info=corners_df_to_circuit_info(corners_df, rotation),
        fastf1_version=fastf1_version,
        circuit_name=circuit_name,
    )


def corners_df_to_circuit_info(df, rotation=0.0):

    ci = type("CI", (), {"corners": df, "rotation": rotation})()
    return ci


def _corners_df(numbers, letters, distances, **kw):
    import numpy as np

    n = len(numbers)
    return pd.DataFrame(
        {
            "X": np.full(n, 0.0),
            "Y": np.full(n, 0.0),
            "Number": list(numbers),
            "Letter": list(letters),
            "Angle": np.full(n, 0.0),
            "Distance": list(distances),
        }
    )


def _prepared(distance, elapsed, speed, *, brake=None, gear=None, **kwargs):
    identity = LapIdentity(
        lap_id=kwargs.pop("lap_id", 1),
        session_id=kwargs.pop("session_id", 1),
        driver_number=kwargs.pop("driver_number", "16"),
        driver_abbreviation=kwargs.pop("driver_abbreviation", "LEC"),
        lap_number=kwargs.pop("lap_number", 6),
        lap_time_seconds=kwargs.pop("lap_time_seconds", 80.0),
        relative_path=kwargs.pop("relative_path", "x.parquet"),
    )
    channels = {"Speed": np.asarray(speed, dtype="float64")}
    if brake is not None:
        channels["Brake"] = np.asarray(brake, dtype="float64")
    if gear is not None:
        channels["nGear"] = np.asarray(gear, dtype="float64")
    return PreparedLap(
        identity=identity,
        elapsed_seconds=np.asarray(elapsed, dtype="float64"),
        distance_m=np.asarray(distance, dtype="float64"),
        channels=channels,
        distance_source="source",
        time_source="lap_time_channel",
        warnings=(),
        sample_count=len(distance),
    )


def test_service_retrieves_and_persists_circuit_info() -> None:
    with pytest.MonkeyPatch().context() as mp:
        mp.setattr(
            "apextrace.corner.circuits.get_circuit_info",
            lambda **kw: CircuitInfoSource(
                fastf1_session=_fake_session(1, 2022, "Italian Grand Prix", "Q"),
                circuit_info=corners_df_to_circuit_info(
                    _corners_df(
                        numbers=[1],
                        letters=["A"],
                        distances=[885.4830653100571],
                    ),
                    rotation=95.0,
                ),
                fastf1_version="3.9.0",
                circuit_name="Monza",
            ),
        )
        service = CornerAnalysisService(
            session_id=1,
            event="Italian Grand Prix",
            session_code="Q",
            year=2022,
            fastf1_version="3.9.0",
            circuit_name="Monza",
            circuit_id=1,
        )
        info = service.retrieve_circuit_info()
    assert info.circuit_id == 1
    assert info.circuit_name == "Monza"
    assert info.rotation == 95.0
    assert info.corner_count == 1
    assert info.corners[0].number == 1
    assert info.corners[0].letter == "A"
    assert info.corners[0].marker_distance_m == pytest.approx(885.4830653100571)
    assert info.corners[0].x == pytest.approx(0.0)
    assert info.corners[0].y == pytest.approx(0.0)
    assert info.corners[0].angle == pytest.approx(0.0)
    assert info.corners[0].identity.source_label == "1A"


def test_service_resolve_corner() -> None:
    with pytest.MonkeyPatch().context() as mp:
        mp.setattr(
            "apextrace.corner.circuits.get_circuit_info",
            lambda **kw: CircuitInfoSource(
                fastf1_session=_fake_session(1, 2022, "Italian Grand Prix", "Q"),
                circuit_info=corners_df_to_circuit_info(
                    _corners_df(
                        numbers=[1, 2],
                        letters=["A", "B"],
                        distances=[100.0, 200.0],
                    ),
                    rotation=95.0,
                ),
                fastf1_version="3.9.0",
                circuit_name="Monza",
            ),
        )
        service = CornerAnalysisService(
            session_id=1,
            event="Italian Grand Prix",
            session_code="Q",
            year=2022,
            fastf1_version="3.9.0",
            circuit_name="Monza",
            circuit_id=1,
        )
        service.retrieve_circuit_info()
        corner = service.corner(2, corner_letter="B")
    assert corner.number == 2
    assert corner.letter == "B"
    assert corner.identity.source_label == "2B"


def test_service_corner_missing_raises() -> None:
    with pytest.MonkeyPatch().context() as mp:
        mp.setattr(
            "apextrace.corner.circuits.get_circuit_info",
            lambda **kw: CircuitInfoSource(
                fastf1_session=_fake_session(1, 2022, "Italian Grand Prix", "Q"),
                circuit_info=corners_df_to_circuit_info(
                    _corners_df(numbers=[1], letters=["A"], distances=[100.0]),
                    rotation=95.0,
                ),
                fastf1_version="3.9.0",
                circuit_name="Monza",
            ),
        )
        service = CornerAnalysisService(
            session_id=1,
            event="Italian Grand Prix",
            session_code="Q",
            year=2022,
            fastf1_version="3.9.0",
            circuit_name="Monza",
            circuit_id=1,
        )
        service.retrieve_circuit_info()
        with pytest.raises(CornerSelectionError):
            service.corner(3, corner_letter="A")


def test_service_compare_corner_returns_result() -> None:
    ref = _prepared(
        [140, 150, 160, 170, 180, 190, 200],
        [0, 5, 10, 15, 20, 25, 30],
        [200] * 7,
        brake=[0, 0, 0, 0, 0, 0, 1],
        lap_id=1,
        driver_number="16",
        driver_abbreviation="LEC",
        lap_number=6,
    )
    tgt = _prepared(
        [140, 150, 160, 170, 180, 190, 200],
        [0, 5, 10, 15, 20, 25, 30],
        [200] * 7,
        brake=[0, 0, 0, 0, 0, 0, 1],
        lap_id=2,
        driver_number="1",
        driver_abbreviation="VER",
        lap_number=6,
    )

    service = CornerAnalysisService(
        session_id=1,
        event="Italian Grand Prix",
        session_code="Q",
        year=2022,
        fastf1_version="3.9.0",
        circuit_name="Monza",
        circuit_id=1,
    )

    # Build a minimal grid by monkeypatching build_grid to return a tiny 3-point grid
    with pytest.MonkeyPatch().context() as mp:
        mp.setattr(
            "apextrace.analytics.alignment.build_grid",
            lambda laps, cfg: (
                np.array([140.0, 180.0, 220.0]),
                type("M", (), {
                    "spacing_m": cfg.spacing_m,
                    "start_m": 140.0,
                    "end_m": 220.0,
                    "point_count": 3,
                    "max_gap_m": cfg.max_gap_m,
                    "lap_count": 2,
                    "algorithm": cfg.algorithm,
                })(),
            ),
        )
        result = service.compare_corner(ref, tgt, CornerWindow(
            marker_distance_m=200,
            entry_distance=180,
            exit_distance=220,
            min_speed_window=(170, 230),
            braking_search_window=(140, 200),
            lap_length_m=6000,
        ), 200.0)
    assert result.corner_distance_m == pytest.approx(200.0)
    assert result.braking_distance.diff == pytest.approx(0.0)
    assert result.reference_braking_status.value == "available"
    assert result.target_braking_status.value == "available"


def test_service_compare_corner_intermediates_used() -> None:
    ref = _prepared(
        [120, 140, 160, 180, 200, 220],
        [0, 2, 4, 6, 8, 10],
        [150, 180, 200, 180, 200, 200],
        brake=[0, 0, 0, 1, 1, 1],
        lap_id=1,
        driver_number="16",
        driver_abbreviation="LEC",
        lap_number=6,
    )
    tgt = _prepared(
        [120, 140, 160, 180, 200, 220],
        [0, 2, 4, 6, 8, 10],
        [150, 180, 200, 220, 180, 200],
        brake=[0, 0, 0, 1, 1, 1],
        lap_id=2,
        driver_number="1",
        driver_abbreviation="VER",
        lap_number=6,
    )

    service = CornerAnalysisService(
        session_id=1,
        event="Italian Grand Prix",
        session_code="Q",
        year=2022,
        fastf1_version="3.9.0",
        circuit_name="Monza",
        circuit_id=1,
    )
    with pytest.MonkeyPatch().context() as mp:
        mp.setattr(
            "apextrace.analytics.alignment.build_grid",
            lambda laps, cfg: (
                np.array([120.0, 160.0, 200.0, 220.0]),
                type("M", (), {
                    "spacing_m": cfg.spacing_m,
                    "start_m": 120.0,
                    "end_m": 220.0,
                    "point_count": 4,
                    "max_gap_m": cfg.max_gap_m,
                    "lap_count": 2,
                    "algorithm": cfg.algorithm,
                })(),
            ),
        )
        result = service.compare_corner(ref, tgt, CornerWindow(
            marker_distance_m=200,
            entry_distance=180,
            exit_distance=220,
            min_speed_window=(185, 230),
            braking_search_window=(140, 200),
            lap_length_m=800,
            min_valid_speed_samples=1,
        ), 200.0)
    assert result.entry_speed.diff == pytest.approx(220.0 - 180.0)
    assert result.min_speed.diff == pytest.approx(-20.0)
    assert result.exit_speed.diff == pytest.approx(0.0)


def test_service_compare_corner_fails_without_lap_length() -> None:
    ref = _prepared([140], [0], [200])
    tgt = _prepared([140], [0], [200])
    service = CornerAnalysisService(
        session_id=1,
        event="Italian Grand Prix",
        session_code="Q",
        year=2022,
        fastf1_version="3.9.0",
        circuit_name="Monza",
        circuit_id=1,
    )
    with pytest.raises(CornerComparisonError, match="cannot determine a usable lap length"):
        service.compare_corner(
            ref,
            tgt,
            CornerWindow(
                marker_distance_m=200,
                entry_distance=180,
                exit_distance=220,
                min_speed_window=(170, 230),
                braking_search_window=(140, 200),
                lap_length_m=0.0,
            ),
            200.0,
        )


def test_service_compare_corner_difference_sign_speed() -> None:
    ref = _prepared(
        [140, 150, 160, 170, 180, 190, 200],
        [0, 5, 10, 15, 20, 25, 30],
        [180] * 7,
        brake=[0, 0, 0, 0, 1, 1, 1],
        lap_id=1,
        driver_number="16",
        driver_abbreviation="LEC",
        lap_number=6,
    )
    tgt = _prepared(
        [140, 150, 160, 170, 180, 190, 200],
        [0, 5, 10, 15, 20, 25, 30],
        [180] * 7,
        brake=[0, 0, 0, 0, 0, 1, 1],
        lap_id=2,
        driver_number="1",
        driver_abbreviation="VER",
        lap_number=6,
    )
    service = CornerAnalysisService(
        session_id=1,
        event="Italian Grand Prix",
        session_code="Q",
        year=2022,
        fastf1_version="3.9.0",
        circuit_name="Monza",
        circuit_id=1,
    )
    with pytest.MonkeyPatch().context() as mp:
        mp.setattr(
            "apextrace.analytics.alignment.build_grid",
            lambda laps, cfg: (
                np.array([140.0, 180.0, 220.0]),
                type(
                    "M",
                    (),
                    {
                        "spacing_m": cfg.spacing_m,
                        "start_m": 140.0,
                        "end_m": 220.0,
                        "point_count": 3,
                        "max_gap_m": cfg.max_gap_m,
                        "lap_count": 2,
                        "algorithm": cfg.algorithm,
                    },
                )(),
            ),
        )
        result = service.compare_corner(ref, tgt, CornerWindow(
            marker_distance_m=200,
            entry_distance=180,
            exit_distance=220,
            min_speed_window=(170, 230),
            braking_search_window=(140, 200),
            lap_length_m=6000,
        ), 200.0)
    assert result.entry_speed.diff == pytest.approx(0.0)
    assert result.braking_distance.diff == pytest.approx(10.0)


def test_service_compare_corner_min_speed_passes_when_kmt() -> None:
    ref = _prepared(
        [140, 150, 160, 170, 180, 190, 200],
        [0, 5, 10, 15, 20, 25, 30],
        [300, 200, 250, 250, 200, 350, 350],
    )
    tgt = _prepared(
        [140, 150, 160, 170, 180, 190, 200],
        [0, 5, 10, 15, 20, 25, 30],
        [300, 200, 240, 300, 190, 350, 350],
        lap_id=2,
        driver_number="1",
        driver_abbreviation="VER",
        lap_number=6,
    )
    service = CornerAnalysisService(
        session_id=1,
        event="Italian Grand Prix",
        session_code="Q",
        year=2022,
        fastf1_version="3.9.0",
        circuit_name="Monza",
        circuit_id=1,
    )
    with pytest.MonkeyPatch().context() as mp:
        mp.setattr(
            "apextrace.analytics.alignment.build_grid",
            lambda laps, cfg: (
                np.array([140.0, 180.0, 220.0]),
                type(
                    "M",
                    (),
                    {
                        "spacing_m": cfg.spacing_m,
                        "start_m": 140.0,
                        "end_m": 220.0,
                        "point_count": 3,
                        "max_gap_m": cfg.max_gap_m,
                        "lap_count": 2,
                        "algorithm": cfg.algorithm,
                    },
                )(),
            ),
        )
        result = service.compare_corner(ref, tgt, CornerWindow(
            marker_distance_m=200,
            entry_distance=180,
            exit_distance=220,
            min_speed_window=(170, 230),
            braking_search_window=(140, 200),
            lap_length_m=6000,
        ), 200.0)
    assert result.min_speed.diff == pytest.approx(-10.0)


def test_service_compare_corner_target_min_speed_location_different() -> None:
    ref = _prepared(
        [140, 150, 160, 170, 180, 190, 200],
        [0, 5, 10, 15, 20, 25, 30],
        [300, 200, 250, 250, 200, 350, 350],
    )
    tgt = _prepared(
        [140, 155, 170, 185, 200],
        [0, 5, 10, 15, 20],
        [300, 200, 250, 210, 350],
        lap_id=2,
        driver_number="1",
        driver_abbreviation="VER",
        lap_number=6,
    )
    service = CornerAnalysisService(
        session_id=1,
        event="Italian Grand Prix",
        session_code="Q",
        year=2022,
        fastf1_version="3.9.0",
        circuit_name="Monza",
        circuit_id=1,
    )
    with pytest.MonkeyPatch().context() as mp:
        mp.setattr(
            "apextrace.analytics.alignment.build_grid",
            lambda laps, cfg: (
                np.array([140.0, 155.0, 170.0, 180.0, 185.0, 200.0]),
                type(
                    "M",
                    (),
                    {
                        "spacing_m": cfg.spacing_m,
                        "start_m": 140.0,
                        "end_m": 200.0,
                        "point_count": 6,
                        "max_gap_m": cfg.max_gap_m,
                        "lap_count": 2,
                        "algorithm": cfg.algorithm,
                    },
                )(),
            ),
        )
        result = service.compare_corner(ref, tgt, CornerWindow(
            marker_distance_m=200,
            entry_distance=180,
            exit_distance=220,
            min_speed_window=(170, 230),
            braking_search_window=(140, 200),
            lap_length_m=6000,
            min_valid_speed_samples=1,
        ), 200.0)
    assert result.min_speed_location.diff == pytest.approx(185.0 - 180.0)
