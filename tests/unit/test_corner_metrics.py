"""Unit tests for corner metrics."""

from __future__ import annotations

import numpy as np
import pytest

from apextrace.analytics.alignment import AlignmentConfig
from apextrace.analytics.results import LapIdentity
from apextrace.corner.metrics import (
    braking_point,
    entry_speed,
    exit_speed,
    min_speed,
)
from apextrace.corner.model import (
    CornerWindow,
)


def _prepared_lap(distance, elapsed, speed, *, brake=None, gear=None, **kwargs):
    from apextrace.analytics.results import PreparedLap

    identity = LapIdentity(
        lap_id=1,
        session_id=1,
        driver_number="16",
        driver_abbreviation="LEC",
        lap_number=6,
        lap_time_seconds=80.0,
        relative_path="2022/16_italian_grand_prix/q/16/lap_006.parquet",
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

    # Dummy lap length: only used by window.apply_start_finish_wrap when it is
    # passed an actual marker distance and a lap length.
    lap_length = 6000.0
    return CornerWindow(
        marker_distance_m=marker_distance_m,
        entry_distance=marker_distance_m - entry_before_marker_m,
        exit_distance=marker_distance_m + exit_after_marker_m,
        min_speed_window=(
            marker_distance_m - min_speed_pre_marker_m,
            marker_distance_m + min_speed_post_marker_m,
        ),
        braking_search_window=(marker_distance_m - approach_m, marker_distance_m),
        lap_length_m=lap_length,
        max_gap_m=max_gap_m,
        min_valid_speed_samples=min_valid_speed_samples,
    )


def test_braking_point_detects_transition_in_window() -> None:
    # marker at 200 m; approach 60 m => search (140,200); speed decreasing near end
    distance = np.array([100, 120, 140, 150, 160, 180, 190, 195, 200])
    brake = np.array([0, 0, 0, 0, 0, 0, 0, 1, 1])  # transition at 195 m
    speed = np.ones_like(distance) * 150
    window = make_window(200)
    lap = _prepared_lap(distance, [i * 0.5 for i in range(len(distance))], speed, brake=brake)
    result = braking_point(lap, window, AlignmentConfig(max_gap_m=40))
    assert result.status.value == "available"
    assert result.braking_distance == pytest.approx(195.0)


def test_braking_point_already_applied_at_window_start() -> None:
    distance = np.array([180, 190, 200])
    brake = np.array([1, 1, 1])
    speed = np.ones_like(distance) * 150
    window = make_window(200)
    lap = _prepared_lap(distance, [2, 4, 6], speed, brake=brake)
    result = braking_point(lap, window, AlignmentConfig(max_gap_m=40))
    assert result.status.value == "not_observed"
    assert result.braking_distance is None
    assert "already applied" in result.reason


def test_braking_point_no_transition_in_window() -> None:
    distance = np.array([180, 190, 200])
    brake = np.array([0, 0, 0])
    speed = np.ones_like(distance) * 150
    window = make_window(200)
    lap = _prepared_lap(distance, [2, 4, 6], speed, brake=brake)
    result = braking_point(lap, window, AlignmentConfig(max_gap_m=40))
    assert result.status.value == "not_observed"


def test_braking_point_missing_brake_channel() -> None:
    distance = np.array([180, 200])
    speed = np.ones(2) * 150
    window = make_window(200)
    lap = _prepared_lap(distance, [0, 1], speed)
    with pytest.raises(Exception, match="missing_brake_channel"):
        braking_point(lap, window, AlignmentConfig(max_gap_m=40))


def test_braking_point_window_outside_lap() -> None:
    distance = np.array([10, 20])
    brake = np.array([0, 0])
    speed = np.ones(2) * 150
    window = make_window(200)  # marker 200 m, lap only covers 10-20
    lap = _prepared_lap(distance, [0, 1], speed, brake=brake)
    result = braking_point(lap, window, AlignmentConfig(max_gap_m=40))
    assert result.status.value == "unavailable"
    assert result.braking_distance is None


def test_entry_speed_exact_boundary() -> None:
    distance = np.array([100, 180, 200])
    speed = np.array([100.0, 110.0, 120.0])
    window = make_window(200, entry_before_marker_m=20)
    lap = _prepared_lap(distance, [0, 1, 2], speed)
    result = entry_speed(lap, window, AlignmentConfig(max_gap_m=40))
    assert result.status.value == "available"
    assert result.entry_distance == pytest.approx(180.0)
    assert result.measurement == pytest.approx(110.0)


def test_entry_speed_interpolated() -> None:
    distance = np.array([170, 190])
    speed = np.array([100.0, 120.0])
    window = make_window(200, entry_before_marker_m=20)
    lap = _prepared_lap(distance, [0, 1], speed)
    result = entry_speed(lap, window, AlignmentConfig(max_gap_m=40))
    assert result.status.value == "available"
    assert result.entry_distance == pytest.approx(180.0)
    assert result.measurement == pytest.approx(110.0)


def test_entry_speed_unavailable_outside_range() -> None:
    distance = np.array([10, 20])
    speed = np.array([100, 120])
    window = make_window(20, entry_before_marker_m=30)  # entry dist 20-30 = -10 outside lap
    lap = _prepared_lap(distance, [0, 1], speed)
    result = entry_speed(lap, window, AlignmentConfig(max_gap_m=40))
    assert result.status.value == "unavailable"


def test_entry_speed_no_extrapolation_despite_gap() -> None:
    distance = np.array([10, 20, 170, 180])
    speed = np.array([100, 110, np.nan, 130])
    window = make_window(200, entry_before_marker_m=25)
    lap = _prepared_lap(distance, [0, 1, 2, 3], speed)
    result = entry_speed(lap, window, AlignmentConfig(max_gap_m=30))
    assert result.status.value == "unavailable"


def test_min_speed_detected() -> None:
    distance = np.array([170, 175, 180, 185, 190])
    speed = np.array([250, 240, 200, 220, 260])
    window = make_window(
        200,
        min_speed_pre_marker_m=30,
        min_speed_post_marker_m=30,
        min_valid_speed_samples=2,
    )
    lap = _prepared_lap(distance, [0, 1, 2, 3, 4], speed)
    result = min_speed(lap, window, AlignmentConfig(max_gap_m=40))
    assert result.status.value == "available"
    assert result.min_speed == pytest.approx(200.0)
    assert result.min_speed_distance == pytest.approx(180.0)


def test_min_speed_with_valid_gap() -> None:
    distance = np.array([170, 175, 180, 191, 195])  # gap from 180 to 191 = 11 within 40
    speed = np.array([250, np.nan, 200, 220, 230])
    window = make_window(
        200,
        min_speed_pre_marker_m=30,
        min_speed_post_marker_m=30,
        min_valid_speed_samples=2,
    )
    lap = _prepared_lap(distance, [0, 1, 2, 3, 4], speed)
    result = min_speed(lap, window, AlignmentConfig(max_gap_m=40))
    assert result.status.value == "available"
    assert result.min_speed == pytest.approx(200.0)
    assert result.min_speed_distance == pytest.approx(180.0)


def test_min_speed_insufficient_valid_samples() -> None:
    distance = np.array([170, 180])
    speed = np.array([250, 250])
    window = make_window(
        200,
        min_speed_pre_marker_m=30,
        min_speed_post_marker_m=30,
        min_valid_speed_samples=4,
    )
    lap = _prepared_lap(distance, [0, 1], speed)
    result = min_speed(lap, window, AlignmentConfig(max_gap_m=40))
    assert result.status.value == "incomplete"


def test_min_speed_no_valid_samples() -> None:
    distance = np.array([170, 180])
    speed = np.array([np.nan, np.nan])
    window = make_window(
        200,
        min_speed_pre_marker_m=30,
        min_speed_post_marker_m=30,
        min_valid_speed_samples=2,
    )
    lap = _prepared_lap(distance, [0, 1], speed)
    result = min_speed(lap, window, AlignmentConfig(max_gap_m=40))
    assert result.status.value == "incomplete"


def test_min_speed_window_edge_sample() -> None:
    distance = np.array([170, 190, 210])
    speed = np.array([200, 220, 250])
    window = make_window(
        200,
        min_speed_pre_marker_m=30,
        min_speed_post_marker_m=10,
        min_valid_speed_samples=1,
    )
    lap = _prepared_lap(distance, [0, 1, 2], speed)
    result = min_speed(lap, window, AlignmentConfig(max_gap_m=40))
    assert result.status.value == "available"
    assert result.min_speed == pytest.approx(200.0)
    assert result.min_speed_distance == pytest.approx(170.0)


def test_exit_speed_exact() -> None:
    distance = np.array([100, 200, 220])
    speed = np.array([100, 120, 130])
    window = make_window(200, exit_after_marker_m=20)
    lap = _prepared_lap(distance, [0, 1, 2], speed)
    result = exit_speed(lap, window, AlignmentConfig(max_gap_m=40))
    assert result.status.value == "available"
    assert result.exit_distance == pytest.approx(220.0)
    assert result.measurement == pytest.approx(130.0)


def test_exit_speed_interpolated() -> None:
    distance = np.array([200, 220])
    speed = np.array([100, 140])
    window = make_window(200, exit_after_marker_m=10)
    lap = _prepared_lap(distance, [0, 1], speed)
    result = exit_speed(lap, window, AlignmentConfig(max_gap_m=40))
    assert result.status.value == "available"
    assert result.exit_distance == pytest.approx(210.0)
    assert result.measurement == pytest.approx(120.0)


def test_exit_speed_unavailable_beyond_lap() -> None:
    distance = np.array([10, 20])
    speed = np.array([100, 120])
    window = make_window(200, exit_after_marker_m=30)
    lap = _prepared_lap(distance, [0, 1], speed)
    result = exit_speed(lap, window, AlignmentConfig(max_gap_m=40))
    assert result.status.value == "unavailable"


def test_braking_all_gear_and_speed_channels_present() -> None:
    distance = np.array([140, 150, 160, 180, 190, 200])
    speed = np.array([150, 145, 140, 130, 135, 140])
    brake = np.array([0, 0, 0, 0, 0, 1])
    gear = np.array([7, 7, 6, 5, 4, 4])
    window = make_window(200)
    lap = _prepared_lap(distance, [0, 5, 10, 15, 20, 25], speed, brake=brake, gear=gear)
    braking = braking_point(lap, window, AlignmentConfig(max_gap_m=40))
    assert braking.status.value == "available"
    assert braking.braking_distance == pytest.approx(200.0)
    # other channels unaffected
    assert "nGear" in lap.channels
    assert "Brake" in lap.channels


def test_braking_point_does_not_infer_transition_across_a_large_gap() -> None:
    distance = np.array([140, 185, 200])
    brake = np.array([0, 1, 1])
    speed = np.ones_like(distance) * 150
    lap = _prepared_lap(distance, [0, 1, 2], speed, brake=brake)

    result = braking_point(lap, make_window(200), AlignmentConfig(max_gap_m=50))

    assert result.status.value == "unavailable"
    assert result.braking_distance is None
    assert "distance gap" in result.reason


def test_entry_speed_uses_the_tighter_corner_window_gap_limit() -> None:
    window = make_window(200, entry_before_marker_m=20, max_gap_m=40)
    lap = _prepared_lap([160, 205], [0, 1], [100.0, 120.0])

    result = entry_speed(lap, window, AlignmentConfig(max_gap_m=50))

    assert result.status.value == "unavailable"
    assert result.measurement is None


def test_exit_speed_uses_the_tighter_corner_window_gap_limit() -> None:
    window = make_window(200, exit_after_marker_m=20, max_gap_m=40)
    lap = _prepared_lap([200, 245], [0, 1], [100.0, 140.0])

    result = exit_speed(lap, window, AlignmentConfig(max_gap_m=50))

    assert result.status.value == "unavailable"
    assert result.measurement is None


def test_braking_transition_at_the_gap_limit_is_still_resolved() -> None:
    # The approach window starts at the first sample, so the only candidate gap
    # is 185 - 145 = 40 m: exactly the window limit. The comparison is strict,
    # so a gap equal to the limit is bridgeable and the transition is reported.
    distance = np.array([145, 185, 200])
    brake = np.array([0, 1, 1])
    speed = np.ones_like(distance) * 150
    lap = _prepared_lap(distance, [0, 1, 2], speed, brake=brake)

    result = braking_point(lap, make_window(200), AlignmentConfig(max_gap_m=50))

    assert result.status.value == "available"
    assert result.braking_distance == pytest.approx(185.0)
    assert "first brake-on transition" in result.reason


def test_entry_speed_at_the_gap_limit_is_resolved() -> None:
    # Bracket 160-200 m is exactly the 40 m window limit; the 50 m alignment
    # limit is looser, so only the strict-vs-inclusive comparison decides.
    window = make_window(200, entry_before_marker_m=20, max_gap_m=40)
    lap = _prepared_lap([160, 200], [0, 1], [100.0, 140.0])

    result = entry_speed(lap, window, AlignmentConfig(max_gap_m=50))

    assert result.status.value == "available"
    assert result.measurement == pytest.approx(120.0)


def test_exit_speed_at_the_gap_limit_is_resolved() -> None:
    window = make_window(200, exit_after_marker_m=20, max_gap_m=40)
    lap = _prepared_lap([200, 240], [0, 1], [100.0, 140.0])

    result = exit_speed(lap, window, AlignmentConfig(max_gap_m=50))

    assert result.status.value == "available"
    assert result.measurement == pytest.approx(120.0)
