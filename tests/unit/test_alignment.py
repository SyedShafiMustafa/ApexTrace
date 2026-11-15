from __future__ import annotations

import numpy as np
import pytest
from analytics_support import prepared_lap

from apextrace.analytics.alignment import (
    AlignmentConfig,
    align_lap,
    build_grid,
    common_interval,
    interpolate_hold,
    interpolate_linear,
)


def test_common_interval_is_the_overlap() -> None:
    first = prepared_lap(distance=[0.0, 25.0, 50.0, 75.0, 100.0], elapsed=[0, 1, 2, 3, 4])
    second = prepared_lap(
        distance=[10.0, 30.0, 50.0, 70.0, 90.0],
        elapsed=[0, 1, 2, 3, 4],
        driver_number="1",
    )

    start, end = common_interval([first, second])

    assert (start, end) == (10.0, 90.0)


def test_grid_is_uniform_and_inside_the_overlap() -> None:
    first = prepared_lap(distance=[0.0, 50.0, 100.0], elapsed=[0, 5, 10])
    second = prepared_lap(
        distance=[10.0, 50.0, 90.0], elapsed=[0, 4, 8], driver_number="1"
    )

    grid, metadata = build_grid([first, second], AlignmentConfig(spacing_m=5.0))

    assert grid[0] == pytest.approx(10.0)
    assert grid[-1] == pytest.approx(90.0)
    assert metadata.point_count == 17
    assert np.allclose(np.diff(grid), 5.0)
    assert metadata.algorithm == "distance-grid-v1"
    assert metadata.lap_count == 2


def test_laps_without_overlap_are_rejected() -> None:
    first = prepared_lap(distance=[0.0, 50.0], elapsed=[0, 5])
    second = prepared_lap(distance=[60.0, 100.0], elapsed=[0, 4], driver_number="1")

    with pytest.raises(Exception, match="do not share"):
        build_grid([first, second], AlignmentConfig())


def test_window_outside_the_shared_interval_is_rejected() -> None:
    lap = prepared_lap(distance=[10.0, 50.0, 90.0], elapsed=[0, 4, 8])

    with pytest.raises(Exception, match="outside the shared interval"):
        build_grid([lap], AlignmentConfig(start_m=0.0, end_m=50.0))


def test_explicit_window_inside_the_interval_is_snapped_to_the_grid() -> None:
    lap = prepared_lap(distance=[0.0, 50.0, 100.0], elapsed=[0, 5, 10])

    grid, metadata = build_grid(
        [lap], AlignmentConfig(spacing_m=5.0, start_m=2.0, end_m=88.0)
    )

    assert grid[0] == pytest.approx(5.0)
    assert grid[-1] == pytest.approx(85.0)
    assert metadata.start_m == pytest.approx(5.0)
    assert metadata.end_m == pytest.approx(85.0)


def test_linear_interpolation_produces_known_values() -> None:
    distance = np.array([0.0, 10.0, 20.0])
    values = np.array([10.0, 20.0, 30.0])
    grid = np.array([0.0, 5.0, 10.0, 15.0, 20.0])

    interpolated, valid = interpolate_linear(distance, values, grid, max_gap_m=50.0)

    assert interpolated == pytest.approx([10.0, 15.0, 20.0, 25.0, 30.0])
    assert valid.all()


def test_linear_interpolation_never_extrapolates() -> None:
    distance = np.array([0.0, 10.0, 20.0])
    values = np.array([10.0, 20.0, 30.0])

    interpolated, valid = interpolate_linear(
        distance, values, np.array([-5.0, 25.0]), max_gap_m=100.0
    )

    assert not valid.any()
    assert np.isnan(interpolated).all()


def test_long_gap_is_not_bridged_but_a_short_gap_is() -> None:
    distance = np.array([0.0, 10.0, 200.0])
    values = np.array([0.0, 10.0, 20.0])

    narrow, narrow_valid = interpolate_linear(
        distance, values, np.array([100.0]), max_gap_m=50.0
    )
    wide, wide_valid = interpolate_linear(
        distance, values, np.array([100.0]), max_gap_m=250.0
    )

    assert not narrow_valid.any()
    assert np.isnan(narrow[0])
    assert wide_valid.all()
    # Linear between (10 m, 10) and (200 m, 20) at 100 m.
    assert wide[0] == pytest.approx(10.0 + (100.0 - 10.0) / (200.0 - 10.0) * 10.0)


def test_hold_resampling_preserves_discrete_states() -> None:
    distance = np.array([0.0, 10.0, 20.0])
    gears = np.array([3.0, 4.0, 5.0])

    held, valid = interpolate_hold(
        distance, gears, np.array([0.0, 5.0, 15.0, 20.0]), max_gap_m=50.0
    )

    assert held == pytest.approx([3.0, 3.0, 4.0, 5.0])
    assert valid.all()


def test_boolean_hold_never_produces_fractional_values() -> None:
    distance = np.array([0.0, 10.0, 20.0])
    brake = np.array([0.0, 1.0, 0.0])

    held, _ = interpolate_hold(
        distance, brake, np.array([0.0, 5.0, 15.0, 20.0]), max_gap_m=50.0
    )

    assert held == pytest.approx([0.0, 0.0, 1.0, 0.0])
    assert set(np.unique(held)) <= {0.0, 1.0}


def test_aligned_channel_reports_units_validity_and_masks_gaps() -> None:
    # A 190 m sampling gap in a lap, with 50 m bridging allowed.
    lap = prepared_lap(
        distance=[0.0, 10.0, 200.0, 210.0],
        elapsed=[0.0, 1.0, 20.0, 21.0],
        speed=[100.0, 110.0, 120.0, 130.0],
        gear=[3, 4, 5, 6],
    )
    grid, _ = build_grid([lap], AlignmentConfig(spacing_m=5.0, max_gap_m=50.0))

    aligned = align_lap(lap, grid, ["Speed", "nGear"], AlignmentConfig(max_gap_m=50.0))

    speed = aligned.channel("Speed")
    assert speed.unit == "km/h"
    assert speed.values.size == grid.size
    assert speed.valid[0]
    assert not speed.valid.all()
    assert np.isnan(speed.values[~speed.valid]).all()
    # Discrete channels are held, never averaged.
    gears = aligned.channel("nGear")
    assert set(np.unique(gears.values[gears.valid])) <= {3.0, 4.0, 5.0, 6.0}


def test_interpolation_requires_two_samples() -> None:
    with pytest.raises(Exception, match="At least two samples"):
        interpolate_linear(
            np.array([0.0]), np.array([1.0]), np.array([0.0]), max_gap_m=10.0
        )


def test_grid_rejects_invalid_parameters() -> None:
    with pytest.raises(ValueError):
        AlignmentConfig(spacing_m=0.0)
    with pytest.raises(ValueError):
        AlignmentConfig(max_gap_m=-1.0)
    with pytest.raises(ValueError):
        AlignmentConfig(start_m=10.0, end_m=5.0)
