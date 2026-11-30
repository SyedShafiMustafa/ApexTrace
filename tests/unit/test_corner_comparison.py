"""Unit tests for corner comparison (target/reference, speed and braking differences)."""

from __future__ import annotations

import numpy as np
import pytest

from apextrace.analytics.alignment import AlignmentConfig
from apextrace.analytics.results import LapIdentity
from apextrace.corner.comparison import compare_corner
from apextrace.corner.model import CornerWindow


def _prepared(distance, elapsed, speed, *, brake=None, gear=None, **kwargs):
    from apextrace.analytics.results import PreparedLap

    identity = LapIdentity(
        lap_id=kwargs.pop("lap_id", 1),
        session_id=kwargs.pop("session_id", 1),
        driver_number=kwargs.pop("driver_number", "16"),
        driver_abbreviation=kwargs.pop("driver_abbreviation", "LEC"),
        lap_number=kwargs.pop("lap_number", 6),
        lap_time_seconds=kwargs.pop("lap_time_seconds", 80.0),
        relative_path=kwargs.pop(
            "relative_path", "2022/16_italian_grand_prix/q/16/lap_006.parquet"
        ),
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


def make_window(
    marker_distance_m,
    *,
    approach_m=60.0,
    entry_before_marker_m=20.0,
    min_speed_pre_marker_m=30.0,
    min_speed_post_marker_m=30.0,
    exit_after_marker_m=20.0,
    max_gap_m=40.0,
    min_valid_speed_samples: int = 4,
):

    return CornerWindow(
        marker_distance_m=marker_distance_m,
        entry_distance=marker_distance_m - entry_before_marker_m,
        exit_distance=marker_distance_m + exit_after_marker_m,
        min_speed_window=(
            marker_distance_m - min_speed_pre_marker_m,
            marker_distance_m + min_speed_post_marker_m,
        ),
        braking_search_window=(marker_distance_m - approach_m, marker_distance_m),
        lap_length_m=6000.0,
        max_gap_m=max_gap_m,
        min_valid_speed_samples=min_valid_speed_samples,
    )


def compare_simple(*, reference_speed, target_speed, **kwargs):
    # A full-lap profile is used for constant/120-sample cases; a short profile is
    # placed symmetrically around the 600 m marker so it exercises the corner window.
    if len(reference_speed) == 120:
        distance = [k for k in range(0, 1200, 10)]
    else:
        start = 600 - (len(reference_speed) // 2) * 10
        distance = [start + i * 10 for i in range(len(reference_speed))]
    elapsed = [i * 0.5 for i in range(len(distance))]
    ref = _prepared(distance, elapsed, reference_speed, **kwargs)
    tgt = _prepared(distance, elapsed, target_speed, **kwargs)
    window = make_window(
        600,
        approach_m=60,
        entry_before_marker_m=20,
        min_speed_pre_marker_m=30,
        min_speed_post_marker_m=30,
        exit_after_marker_m=20,
        max_gap_m=40,
        min_valid_speed_samples=4,
    )
    return compare_corner(
        ref,
        tgt,
        window,
        600,
        circuit_id=1,
        circuit_name="Monza",
        configuration=AlignmentConfig(max_gap_m=40),
    )


def test_identical_laps_produce_zero_speed_differences() -> None:
    result = compare_simple(reference_speed=[200] * 120, target_speed=[200] * 120)
    assert result.entry_speed.diff == pytest.approx(0.0)
    assert result.min_speed.diff == pytest.approx(0.0)
    assert result.exit_speed.diff == pytest.approx(0.0)


def test_target_entry_speed_higher_than_reference() -> None:
    result = compare_simple(reference_speed=[150] * 120, target_speed=[180] * 120)
    assert result.entry_speed.diff == pytest.approx(30.0)


def test_target_entry_speed_lower_than_reference() -> None:
    result = compare_simple(reference_speed=[180] * 120, target_speed=[150] * 120)
    assert result.entry_speed.diff == pytest.approx(-30.0)


def test_target_min_speed_higher_than_reference() -> None:
    result = compare_simple(
        reference_speed=[250, 200, 250, 250, 250],
        target_speed=[250, 220, 250, 250, 250],
    )
    assert result.min_speed.diff == pytest.approx(20.0)


def test_target_min_speed_lower_than_reference() -> None:
    result = compare_simple(
        reference_speed=[250, 200, 250, 250, 250],
        target_speed=[250, 180, 250, 250, 250],
    )
    assert result.min_speed.diff == pytest.approx(-20.0)


def test_target_exit_speed_higher_than_reference() -> None:
    result = compare_simple(reference_speed=[100, 110, 120] * 40, target_speed=[100, 110, 130] * 40)
    assert result.exit_speed.diff == pytest.approx(10.0)


def test_target_exit_speed_lower_than_reference() -> None:
    result = compare_simple(reference_speed=[100, 110, 130] * 40, target_speed=[100, 110, 120] * 40)
    assert result.exit_speed.diff == pytest.approx(-10.0)


def test_braking_distance_later_target() -> None:
    # reference brakes at 190 m, target brakes at 200 m (later along circuit)
    ref = _prepared(
        [140, 150, 160, 170, 180, 190, 200, 210],
        [0, 5, 10, 15, 20, 25, 30, 35],
        [200] * 8,
        brake=[0, 0, 0, 0, 0, 1, 1, 1],
        lap_id=1,
        driver_number="16",
        lap_number=6,
    )
    tgt = _prepared(
        [140, 150, 160, 170, 180, 190, 200, 210],
        [0, 5, 10, 15, 20, 25, 30, 35],
        [200] * 8,
        brake=[0, 0, 0, 0, 0, 0, 1, 1],
        lap_id=2,
        driver_number="1",
        lap_number=6,
        driver_abbreviation="VER",
    )
    window = make_window(200, approach_m=60)
    result = compare_corner(
        ref,
        tgt,
        window,
        200.0,
        circuit_id=1,
        circuit_name="Monza",
        configuration=AlignmentConfig(max_gap_m=40),
    )
    assert result.braking_distance.diff == pytest.approx(10.0)


def test_braking_distance_earlier_target() -> None:
    ref = _prepared(
        [140, 150, 160, 170, 180, 190, 200],
        [0, 5, 10, 15, 20, 25, 30],
        [200] * 7,
        brake=[0, 0, 0, 0, 1, 1, 1],
        lap_id=1,
        driver_number="16",
        lap_number=6,
    )
    tgt = _prepared(
        [140, 150, 160, 170, 180, 190, 200],
        [0, 5, 10, 15, 20, 25, 30],
        [200] * 7,
        brake=[0, 0, 0, 1, 1, 1, 1],
        lap_id=2,
        driver_number="1",
        lap_number=6,
        driver_abbreviation="VER",
    )
    window = make_window(200, approach_m=60)
    result = compare_corner(
        ref,
        tgt,
        window,
        200.0,
        circuit_id=1,
        circuit_name="Monza",
        configuration=AlignmentConfig(max_gap_m=40),
    )
    assert result.braking_distance.diff == pytest.approx(-10.0)


def test_braking_unavailable_target() -> None:
    ref = _prepared(
        [140, 150, 160, 170, 180, 190, 200],
        [0, 5, 10, 15, 20, 25, 30],
        [200] * 7,
        brake=[0, 0, 0, 0, 0, 1, 1],
        lap_id=1,
        driver_number="16",
        lap_number=6,
    )
    tgt = _prepared(
        [140, 150, 160, 170, 180, 190, 200],
        [0, 5, 10, 15, 20, 25, 30],
        [200] * 7,
        brake=[0, 0, 0, 0, 0, 0, 0],  # no transition
        lap_id=2,
        driver_number="1",
        lap_number=6,
        driver_abbreviation="VER",
    )
    window = make_window(200, approach_m=60)
    result = compare_corner(
        ref,
        tgt,
        window,
        200.0,
        circuit_id=1,
        circuit_name="Monza",
        configuration=AlignmentConfig(max_gap_m=40),
    )
    assert result.braking_distance.diff is None
    assert result.target_braking_status.value == "not_observed"


def test_braking_missing_channel() -> None:
    ref = _prepared(
        [100, 200],
        [0, 10],
        [150, 180],
        brake=[0, 0],
    )
    tgt = _prepared(
        [100, 200],
        [0, 10],
        [150, 180],  # no brake
    )
    window = make_window(200, approach_m=60)
    result = compare_corner(
        ref,
        tgt,
        window,
        200.0,
        circuit_id=1,
        circuit_name="Monza",
        configuration=AlignmentConfig(max_gap_m=40),
    )
    assert result.braking_distance.diff is None
    assert result.target_braking_status.value == "unavailable"


def test_comparison_exposes_config_used() -> None:
    result = compare_simple(reference_speed=[200] * 120, target_speed=[200] * 120)
    assert result.configuration_algorithm == "distance-grid-v1"
    assert result.corner_distance_m == pytest.approx(600.0)
    assert result.corner_window.marker_distance_m == pytest.approx(600.0)


def test_comparison_warns_when_braking_unavailable_on_both() -> None:
    ref = _prepared(
        [140, 150, 160, 170, 180, 190, 200],
        [0, 5, 10, 15, 20, 25, 30],
        [200] * 7,
        brake=[0, 0, 0, 0, 1, 1, 1],
    )
    tgt = _prepared(
        [140, 150, 160, 170, 180, 190, 200],
        [0, 5, 10, 15, 20, 25, 30],
        [200] * 7,
        brake=[0, 0, 0, 0, 0, 0, 0],
    )
    window = make_window(200, approach_m=60)
    result = compare_corner(
        ref,
        tgt,
        window,
        200.0,
        circuit_id=1,
        circuit_name="Monza",
        configuration=AlignmentConfig(max_gap_m=40),
    )
    reference_gap = any(w.code == "corner_comparison_gap" for w in result.reference_warnings)
    target_gap = any(w.code == "corner_comparison_gap" for w in result.target_warnings)
    assert reference_gap or target_gap


def test_comparison_min_speed_different_locations() -> None:
    ref = _prepared(
        [170, 180, 190],
        [0, 10, 20],
        [250, 200, 250],
    )
    tgt = _prepared(
        [170, 185, 200],
        [0, 10, 20],
        [250, 210, 250],
    )
    window = make_window(
        200,
        min_speed_pre_marker_m=30,
        min_speed_post_marker_m=30,
        min_valid_speed_samples=1,
    )
    result = compare_corner(
        ref,
        tgt,
        window,
        200.0,
        circuit_id=1,
        circuit_name="Monza",
        configuration=AlignmentConfig(max_gap_m=40),
    )
    assert result.min_speed_location.diff is not None
    assert result.min_speed_location.reference == pytest.approx(180.0)
    assert result.min_speed_location.target == pytest.approx(185.0)
