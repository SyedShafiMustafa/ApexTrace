from __future__ import annotations

import numpy as np
import pytest

from apextrace.analytics.distance import derive_distance, validate_source_distance
from apextrace.analytics.errors import LapPreparationError


def test_constant_speed_integrates_exactly() -> None:
    # 100 km/h = 27.777... m/s, held for 10 s.
    time = np.arange(0.0, 11.0, 1.0)
    speed = np.full(time.size, 100.0)

    distance = derive_distance(speed, time)

    assert distance[0] == 0.0
    assert distance[-1] == pytest.approx(100.0 / 3.6 * 10.0)
    assert np.all(np.diff(distance) > 0)


def test_changing_speed_uses_trapezoidal_area() -> None:
    # 0 km/h then 36 km/h (10 m/s) for one second, then constant.
    time = np.array([0.0, 1.0, 2.0])
    speed = np.array([0.0, 36.0, 36.0])

    distance = derive_distance(speed, time)

    # Mean of 0 and 10 m/s over 1 s = 5 m, then 10 m/s for 1 s.
    assert distance == pytest.approx([0.0, 5.0, 15.0])


def test_speed_is_converted_from_kilometres_per_hour() -> None:
    distance = derive_distance(np.array([36.0, 36.0]), np.array([0.0, 1.0]))

    assert distance[-1] == pytest.approx(10.0)


def test_missing_speed_is_rejected() -> None:
    with pytest.raises(LapPreparationError, match="missing values"):
        derive_distance(np.array([10.0, np.nan, 10.0]), np.array([0.0, 1.0, 2.0]))


def test_missing_time_is_rejected() -> None:
    with pytest.raises(LapPreparationError, match="non-finite timestamps"):
        derive_distance(np.array([10.0, 10.0, 10.0]), np.array([0.0, np.nan, 2.0]))


def test_negative_speed_is_rejected() -> None:
    with pytest.raises(LapPreparationError, match="negative speed"):
        derive_distance(np.array([10.0, -1.0, 10.0]), np.array([0.0, 1.0, 2.0]))


def test_decreasing_time_is_rejected() -> None:
    with pytest.raises(LapPreparationError, match="decreasing elapsed time"):
        derive_distance(np.array([10.0, 10.0, 10.0]), np.array([0.0, 2.0, 1.0]))


def test_mismatched_array_lengths_are_rejected() -> None:
    with pytest.raises(LapPreparationError, match="differ in length"):
        derive_distance(np.array([10.0, 10.0]), np.array([0.0, 1.0, 2.0]))


def test_valid_distance_passes_unchanged() -> None:
    values, warnings = validate_source_distance(np.array([0.0, 5.0, 10.0]))

    assert values == pytest.approx([0.0, 5.0, 10.0])
    assert warnings == ()


def test_small_negative_start_is_tolerated() -> None:
    values, warnings = validate_source_distance(np.array([-0.004, 5.0, 10.0]))

    assert values[0] == pytest.approx(-0.004)
    assert warnings == ()


def test_numerical_decrease_is_flattened_and_reported() -> None:
    values, warnings = validate_source_distance(
        np.array([0.0, 10.0, 9.9995, 20.0]), tolerance_m=0.01
    )

    assert values == pytest.approx([0.0, 10.0, 10.0, 20.0])
    assert [warning.code for warning in warnings] == ["distance_jitter"]


def test_large_decrease_is_rejected_as_invalid_data() -> None:
    with pytest.raises(LapPreparationError, match="not monotonic"):
        validate_source_distance(np.array([0.0, 10.0, 5.0, 20.0]))


def test_negative_distance_beyond_tolerance_is_rejected() -> None:
    with pytest.raises(LapPreparationError, match="negative values"):
        validate_source_distance(np.array([-5.0, 0.0, 10.0]))


def test_missing_distance_values_are_rejected() -> None:
    with pytest.raises(LapPreparationError, match="missing or infinite"):
        validate_source_distance(np.array([0.0, np.nan, 10.0]))


def test_distance_that_does_not_span_an_interval_is_rejected() -> None:
    with pytest.raises(LapPreparationError, match="positive interval"):
        validate_source_distance(np.array([5.0, 5.0]))
