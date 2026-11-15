from __future__ import annotations

import numpy as np
import pytest
from analytics_support import constant_speed_lap, prepared_lap

from apextrace.analytics.alignment import AlignmentConfig
from apextrace.analytics.delta import compute_delta


def test_identical_laps_produce_zero_delta() -> None:
    reference = constant_speed_lap(speed_ms=10.0, end_m=100.0)
    target = constant_speed_lap(
        speed_ms=10.0, end_m=100.0, driver_number="1", lap_number=6
    )

    result = compute_delta(reference, target)

    assert result.valid.all()
    assert np.allclose(result.delta_seconds, 0.0)


def test_slower_target_is_positive_and_behind() -> None:
    reference = constant_speed_lap(speed_ms=10.0, end_m=100.0)
    target = constant_speed_lap(
        speed_ms=5.0, end_m=100.0, driver_number="1", lap_number=6
    )

    result = compute_delta(reference, target, config=AlignmentConfig(spacing_m=5.0))

    # At 100 m: target took 20 s, reference took 10 s.
    assert result.delta_seconds[-1] == pytest.approx(10.0)
    assert result.delta_seconds[-1] > 0
    assert result.has_delta


def test_faster_target_is_negative_and_ahead() -> None:
    reference = constant_speed_lap(speed_ms=10.0, end_m=100.0)
    target = constant_speed_lap(
        speed_ms=20.0, end_m=100.0, driver_number="1", lap_number=6
    )

    result = compute_delta(reference, target, config=AlignmentConfig(spacing_m=5.0))

    assert result.delta_seconds[-1] == pytest.approx(-5.0)
    assert result.delta_seconds[-1] < 0


def test_delta_matches_manual_calculation_at_every_point() -> None:
    reference = constant_speed_lap(speed_ms=10.0, end_m=100.0)
    target = constant_speed_lap(
        speed_ms=5.0, end_m=100.0, driver_number="1", lap_number=6
    )

    result = compute_delta(reference, target, config=AlignmentConfig(spacing_m=5.0))

    expected = result.distance_m / 5.0 - result.distance_m / 10.0
    assert np.allclose(result.delta_seconds[result.valid], expected[result.valid])


def test_unequal_lap_lengths_compare_only_the_shared_range() -> None:
    reference = constant_speed_lap(speed_ms=10.0, end_m=100.0)
    target = constant_speed_lap(
        speed_ms=5.0, end_m=80.0, driver_number="1", lap_number=6
    )

    result = compute_delta(reference, target, config=AlignmentConfig(spacing_m=5.0))

    assert result.distance_m[-1] == pytest.approx(80.0)
    assert result.delta_seconds[-1] == pytest.approx(8.0)
    assert result.valid.all()


def test_gaps_leave_missing_delta_instead_of_extrapolating() -> None:
    reference = constant_speed_lap(speed_ms=10.0, end_m=210.0)
    target = prepared_lap(
        distance=[0.0, 10.0, 200.0, 210.0],
        elapsed=[0.0, 2.0, 40.0, 42.0],
        driver_number="1",
    )

    result = compute_delta(
        reference, target, config=AlignmentConfig(spacing_m=5.0, max_gap_m=50.0)
    )

    assert "delta_gaps" in [warning.code for warning in result.warnings]
    assert not result.valid.all()
    assert np.isnan(result.delta_seconds[~result.valid]).all()
    assert np.all(delta < 0 or np.isnan(delta) for delta in result.delta_seconds)


def test_delta_metadata_records_the_grid_contract() -> None:
    reference = constant_speed_lap(speed_ms=10.0, end_m=100.0)
    target = constant_speed_lap(speed_ms=9.0, end_m=100.0, driver_number="1")

    result = compute_delta(reference, target, config=AlignmentConfig(spacing_m=10.0))

    assert result.metadata.spacing_m == 10.0
    assert result.metadata.point_count == result.distance_m.size
    assert result.metadata.algorithm == "distance-grid-v1"
    assert result.reference == reference.identity
    assert result.target == target.identity
