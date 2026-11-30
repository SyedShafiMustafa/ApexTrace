"""Unit tests for corner-window configuration and model."""

from __future__ import annotations

import pytest

from apextrace.corner.errors import CornerWindowError
from apextrace.corner.model import (
    CornerBrakingResult,
    CornerComparisonEntry,
    CornerEntrySpeedResult,
    CornerExitSpeedResult,
    CornerMetricStatus,
    CornerMinimumSpeedResult,
    CornerWindow,
    CornerWindowConfig,
)


def test_window_config_defaults_are_reasonable() -> None:
    cfg = CornerWindowConfig()
    assert cfg.approach_m == 60.0
    assert cfg.entry_before_marker_m == 20.0
    assert cfg.min_speed_pre_marker_m == 30.0
    assert cfg.min_speed_post_marker_m == 30.0
    assert cfg.exit_after_marker_m == 20.0
    assert cfg.max_gap_m == 40.0
    assert cfg.min_valid_speed_samples == 4
    assert cfg.WINDOW_VERSION == "corner-window-v1"


def test_window_config_rejects_negative_offsets() -> None:
    with pytest.raises(CornerWindowError, match="must be a positive finite number"):
        CornerWindowConfig(approach_m=-10.0)


def test_window_config_rejects_non_positive_min_samples() -> None:
    with pytest.raises(CornerWindowError, match="must be >= 1"):
        CornerWindowConfig(min_valid_speed_samples=0)


def test_window_offsets() -> None:
    cfg = CornerWindowConfig(
        approach_m=60.0,
        entry_before_marker_m=20.0,
        min_speed_pre_marker_m=30.0,
        min_speed_post_marker_m=30.0,
        exit_after_marker_m=20.0,
    )
    assert cfg.entry_distance(200.0) == 180.0
    assert cfg.exit_distance(200.0) == 220.0
    assert cfg.min_speed_window(200.0) == (170.0, 230.0)
    assert cfg.braking_search_window(200.0) == (140.0, 200.0)


def test_window_apply_start_finish_wrap() -> None:
    cfg = CornerWindowConfig(
        approach_m=60.0,
        entry_before_marker_m=20.0,
        min_speed_pre_marker_m=30.0,
        min_speed_post_marker_m=30.0,
        exit_after_marker_m=20.0,
    )
    window = cfg.apply_start_finish_wrap(marker_distance_m=250.0, lap_length_m=6000.0)
    assert window.marker_distance_m == 250.0
    assert window.entry_distance == 230.0
    assert window.exit_distance == 270.0
    assert window.min_speed_window == (220.0, 280.0)
    assert window.braking_search_window == (190.0, 250.0)
    assert window.lap_length_m == 6000.0


def test_apply_start_finish_wrap_wrapping_at_start_finish() -> None:
    cfg = CornerWindowConfig(
        approach_m=60.0,
        entry_before_marker_m=20.0,
        min_speed_pre_marker_m=30.0,
        min_speed_post_marker_m=30.0,
        exit_after_marker_m=20.0,
    )
    window = cfg.apply_start_finish_wrap(marker_distance_m=6490.0, lap_length_m=6000.0)
    assert window.entry_distance == 6470.0
    assert window.wrapping_entry_distance() == 470.0
    assert window.exit_distance == 6510.0
    assert window.wrapping_exit_distance() == 510.0


def test_corner_window_equality() -> None:
    a = CornerWindow(
        marker_distance_m=200,
        entry_distance=180,
        exit_distance=220,
        min_speed_window=(170, 230),
        braking_search_window=(140, 200),
        lap_length_m=6000,
    )
    b = CornerWindow(
        marker_distance_m=200,
        entry_distance=180,
        exit_distance=220,
        min_speed_window=(170, 230),
        braking_search_window=(140, 200),
        lap_length_m=6000,
    )
    assert a == b


def test_corner_metric_status_values() -> None:
    assert CornerMetricStatus.DETECTED.value == "detected"
    assert CornerMetricStatus.AVAILABLE.value == "available"
    assert CornerMetricStatus.UNAVAILABLE.value == "unavailable"
    assert CornerMetricStatus.NOT_OBSERVED.value == "not_observed"
    assert CornerMetricStatus.INCOMPLETE.value == "incomplete"
    assert CornerMetricStatus.INVALID.value == "invalid"


def test_corner_entry_speed_result() -> None:
    r = CornerEntrySpeedResult(
        corner_distance_m=200,
        lap_identity_fingerprint=(1, "16", "LEC", 6),
        entry_distance=180,
        measurement=180.0,
        status=CornerMetricStatus.DETECTED,
        units="km/h",
    )
    assert r.entry_distance == 180.0
    assert r.measurement == 180.0


def test_corner_minimum_speed_result() -> None:
    r = CornerMinimumSpeedResult(
        corner_distance_m=200,
        lap_identity_fingerprint=(1, "16", "LEC", 6),
        min_speed=200.0,
        min_speed_distance=185.0,
        status=CornerMetricStatus.DETECTED,
        units="km/h",
    )
    assert r.min_speed == 200.0


def test_corner_exit_speed_result() -> None:
    r = CornerExitSpeedResult(
        corner_distance_m=200,
        lap_identity_fingerprint=(1, "16", "LEC", 6),
        exit_distance=220,
        measurement=220.0,
        status=CornerMetricStatus.DETECTED,
        units="km/h",
    )
    assert r.exit_distance == 220.0


def test_corner_braking_result() -> None:
    r = CornerBrakingResult(
        corner_distance_m=200,
        lap_identity_fingerprint=(1, "16", "LEC", 6),
        braking_distance=195.0,
        status=CornerMetricStatus.AVAILABLE,
        units="m",
    )
    assert r.braking_distance == 195.0


def test_corner_result_immutability() -> None:
    entry = CornerComparisonEntry(reference=180.0, target=200.0, diff=20.0, units="km/h")
    assert entry.diff == 20.0
    _ = entry.reference
    assert entry.reference == 180.0
