from __future__ import annotations

import numpy as np
import pytest
from analytics_support import delta_result

from apextrace.analytics.intervals import compute_gain_loss
from apextrace.analytics.results import GainLossConfig, IntervalClassification


def test_increasing_delta_is_a_single_losing_interval() -> None:
    result = delta_result(np.linspace(0.0, 1.0, 21))

    gain_loss = compute_gain_loss(result)

    assert len(gain_loss.intervals) == 1
    interval = gain_loss.intervals[0]
    assert interval.classification is IntervalClassification.LOSING
    assert interval.net_change_seconds == pytest.approx(1.0)
    assert gain_loss.net_change_seconds == pytest.approx(1.0)


def test_decreasing_delta_is_a_single_gaining_interval() -> None:
    result = delta_result(np.linspace(0.0, -1.0, 21))

    gain_loss = compute_gain_loss(result)

    assert len(gain_loss.intervals) == 1
    assert gain_loss.intervals[0].classification is IntervalClassification.GAINING
    assert gain_loss.intervals[0].net_change_seconds == pytest.approx(-1.0)


def test_flat_delta_is_neutral() -> None:
    result = delta_result(np.zeros(21))

    gain_loss = compute_gain_loss(result)

    assert len(gain_loss.intervals) == 1
    assert gain_loss.intervals[0].classification is IntervalClassification.NEUTRAL
    assert gain_loss.net_change_seconds == pytest.approx(0.0)


def test_known_gain_between_two_neutral_regions() -> None:
    delta = np.concatenate(
        [
            np.zeros(41),  # 0-200 m
            np.linspace(-0.05, -1.0, 20),  # 205-300 m
            np.full(40, -1.0),  # 305-500 m
        ]
    )
    result = delta_result(delta, spacing_m=5.0)

    gain_loss = compute_gain_loss(result)

    assert [interval.classification for interval in gain_loss.intervals] == [
        IntervalClassification.NEUTRAL,
        IntervalClassification.GAINING,
        IntervalClassification.NEUTRAL,
    ]
    gaining = gain_loss.intervals[1]
    assert gaining.start_m == pytest.approx(200.0)
    assert gaining.end_m == pytest.approx(300.0)
    assert gaining.net_change_seconds == pytest.approx(-1.0)


def test_change_below_minimum_is_neutral() -> None:
    result = delta_result(np.linspace(0.0, 0.005, 21))

    gain_loss = compute_gain_loss(
        result, config=GainLossConfig(min_delta_seconds=0.01)
    )

    assert len(gain_loss.intervals) == 1
    assert gain_loss.intervals[0].classification is IntervalClassification.NEUTRAL


def test_small_wiggles_below_the_noise_floor_stay_neutral() -> None:
    delta = np.array([0.0 if index % 2 == 0 else 0.0002 for index in range(21)])
    result = delta_result(delta)

    gain_loss = compute_gain_loss(
        result, config=GainLossConfig(noise_seconds=0.0005, min_delta_seconds=0.01)
    )

    assert len(gain_loss.intervals) == 1
    assert gain_loss.intervals[0].classification is IntervalClassification.NEUTRAL


def test_short_intervals_are_merged_into_a_neighbour() -> None:
    delta = np.full(21, -0.005)
    delta[0] = 0.0
    result = delta_result(delta, spacing_m=5.0)

    gain_loss = compute_gain_loss(
        result,
        config=GainLossConfig(
            min_delta_seconds=0.001, min_interval_distance_m=10.0
        ),
    )

    assert len(gain_loss.intervals) == 1
    assert gain_loss.intervals[0].classification is IntervalClassification.GAINING
    assert gain_loss.intervals[0].point_count == 21


def test_intervals_do_not_span_missing_delta_regions() -> None:
    delta = np.zeros(21)
    delta[10] = np.nan
    valid = np.isfinite(delta)
    result = delta_result(delta, valid=valid)

    gain_loss = compute_gain_loss(result)

    assert len(gain_loss.intervals) == 2
    assert gain_loss.intervals[0].end_m <= result.distance_m[9]
    assert gain_loss.intervals[1].start_m >= result.distance_m[11]
    assert "delta_gaps" in [warning.code for warning in gain_loss.warnings]


def test_no_valid_delta_yields_no_intervals() -> None:
    result = delta_result(np.full(21, np.nan))

    gain_loss = compute_gain_loss(result)

    assert gain_loss.intervals == ()
    assert gain_loss.net_change_seconds == 0.0
    assert "no_delta" in [warning.code for warning in gain_loss.warnings]


def test_threshold_configuration_is_validated() -> None:
    with pytest.raises(ValueError):
        GainLossConfig(noise_seconds=-0.1)
    with pytest.raises(ValueError):
        GainLossConfig(min_delta_seconds=-0.1)
    with pytest.raises(ValueError):
        GainLossConfig(min_interval_distance_m=0.0)


def test_result_carries_the_thresholds_that_produced_it() -> None:
    result = delta_result(np.linspace(0.0, 1.0, 21))
    config = GainLossConfig(min_delta_seconds=0.02)

    gain_loss = compute_gain_loss(result, config=config)

    assert gain_loss.config == config
    assert gain_loss.config.min_delta_seconds == 0.02
