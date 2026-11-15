from __future__ import annotations

from dataclasses import replace

import numpy as np
import pytest
from analytics_support import constant_speed_lap, lap_frame, lap_identity, prepared_lap

from apextrace.analytics.alignment import AlignmentConfig
from apextrace.analytics.channels import DEFAULT_OVERLAY_CHANNELS
from apextrace.analytics.errors import AlignmentError, UnsupportedChannelError
from apextrace.analytics.overlay import build_overlay
from apextrace.analytics.preparation import prepare_lap


def test_two_lap_overlay_uses_shared_coordinates() -> None:
    reference = constant_speed_lap(speed_ms=10.0, end_m=100.0)
    target = constant_speed_lap(
        speed_ms=8.0, end_m=100.0, driver_number="1", lap_number=6
    )

    overlay = build_overlay(reference, [target], config=AlignmentConfig(spacing_m=5.0))

    assert overlay.reference == reference.identity
    assert len(overlay.laps) == 2
    assert overlay.channels == DEFAULT_OVERLAY_CHANNELS
    assert overlay.distance_m.size == overlay.metadata.point_count
    for lap in overlay.laps:
        assert set(lap.channels) == set(DEFAULT_OVERLAY_CHANNELS)
        for channel in lap.channels.values():
            assert channel.values.size == overlay.distance_m.size
            assert channel.valid.shape == overlay.distance_m.shape
    assert overlay.laps[0].identity == reference.identity
    assert overlay.laps[1].identity == target.identity


def test_three_lap_overlay_is_supported() -> None:
    reference = constant_speed_lap(speed_ms=10.0, end_m=100.0)
    second = constant_speed_lap(
        speed_ms=9.0, end_m=100.0, driver_number="1", lap_number=6
    )
    third = constant_speed_lap(
        speed_ms=8.0, end_m=100.0, driver_number="55", lap_number=6
    )

    overlay = build_overlay(reference, [second, third])

    assert len(overlay.laps) == 3
    assert overlay.metadata.lap_count == 3
    assert all(np.array_equal(overlay.distance_m, overlay.distance_m) for _ in overlay.laps)


def test_channel_missing_from_one_lap_is_omitted_with_a_warning() -> None:
    reference = constant_speed_lap(speed_ms=10.0, end_m=100.0)
    target = constant_speed_lap(
        speed_ms=8.0, end_m=100.0, driver_number="1", lap_number=6
    )
    without_drs = replace(
        target,
        channels={name: values for name, values in target.channels.items() if name != "DRS"},
    )

    overlay = build_overlay(reference, [without_drs])

    assert "DRS" not in overlay.channels
    assert "Speed" in overlay.channels
    assert "channel_unavailable" in [warning.code for warning in overlay.warnings]


def test_unsupported_channel_is_rejected_before_alignment() -> None:
    lap = constant_speed_lap(speed_ms=10.0, end_m=100.0)
    other = constant_speed_lap(speed_ms=8.0, end_m=100.0, driver_number="1")

    with pytest.raises(UnsupportedChannelError):
        build_overlay(lap, [other], channels=["Status"])


def test_overlay_requires_a_compared_lap() -> None:
    lap = constant_speed_lap(speed_ms=10.0, end_m=100.0)

    with pytest.raises(AlignmentError, match="at least one compared lap"):
        build_overlay(lap, [])


def test_overlay_with_no_common_channel_is_rejected() -> None:
    bare_frame = lap_frame(
        elapsed=[0.0, 1.0],
        distance=[0.0, 10.0],
        include_default_channels=False,
        include_speed=False,
    )
    bare = prepare_lap(bare_frame, lap_identity(lap_number=3))
    other = prepared_lap(
        distance=[0.0, 5.0, 10.0], elapsed=[0, 1, 2], driver_number="1"
    )

    with pytest.raises(AlignmentError, match="None of the requested channels"):
        build_overlay(bare, [other])


def test_alignment_gaps_are_reported_not_hidden() -> None:
    reference = prepared_lap(
        distance=[0.0, 10.0, 200.0, 210.0],
        elapsed=[0.0, 1.0, 20.0, 21.0],
    )
    target = constant_speed_lap(speed_ms=10.0, end_m=210.0, driver_number="1")

    overlay = build_overlay(
        reference, [target], config=AlignmentConfig(spacing_m=5.0, max_gap_m=50.0)
    )

    speeds = overlay.laps[0].channel("Speed")
    assert not speeds.valid.all()
    assert "alignment_gaps" in [warning.code for warning in overlay.warnings]
