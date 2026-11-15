from __future__ import annotations

import pytest

from apextrace.analytics.channels import (
    CHANNEL_SPECS,
    DEFAULT_OVERLAY_CHANNELS,
    ChannelCategory,
    Resampling,
    alignable_channels,
    channel_spec,
    is_boolean,
)
from apextrace.analytics.errors import UnsupportedChannelError


def test_speed_is_continuous_and_linearly_interpolated() -> None:
    spec = channel_spec("Speed")

    assert spec.category is ChannelCategory.CONTINUOUS
    assert spec.resampling is Resampling.LINEAR
    assert spec.unit == "km/h"


def test_brake_is_boolean_and_never_interpolated() -> None:
    spec = channel_spec("Brake")

    assert spec.category is ChannelCategory.BOOLEAN
    assert spec.resampling is Resampling.ZERO_ORDER_HOLD
    assert spec.resampling is not Resampling.LINEAR
    assert is_boolean("Brake")


def test_gear_and_drs_are_discrete_states() -> None:
    for name in ("nGear", "DRS"):
        spec = channel_spec(name)
        assert spec.category is ChannelCategory.DISCRETE
        assert spec.resampling is Resampling.ZERO_ORDER_HOLD


def test_temporal_channels_are_not_grid_alignable() -> None:
    for name in ("Date", "SessionTime"):
        spec = channel_spec(name)
        assert spec.category is ChannelCategory.TEMPORAL
        assert spec.resampling is Resampling.UNSUPPORTED


def test_distance_is_the_axis_not_a_resampled_channel() -> None:
    spec = channel_spec("Distance")

    assert spec.unit == "m"
    assert spec.resampling is Resampling.UNSUPPORTED
    with pytest.raises(UnsupportedChannelError):
        alignable_channels(["Distance"])


def test_categorical_channels_are_not_alignable() -> None:
    for name in ("Status", "Source", "DriverAhead"):
        assert channel_spec(name).category is ChannelCategory.CATEGORICAL

    with pytest.raises(UnsupportedChannelError):
        alignable_channels(["Status"])


def test_unknown_channel_is_rejected_rather_than_guessed() -> None:
    with pytest.raises(UnsupportedChannelError, match="Unknown telemetry channel"):
        channel_spec("DownforceLevel")


def test_default_overlay_channels_are_all_alignable() -> None:
    specs = alignable_channels(list(DEFAULT_OVERLAY_CHANNELS))

    assert [spec.name for spec in specs] == list(DEFAULT_OVERLAY_CHANNELS)
    assert all(spec.resampling is not Resampling.UNSUPPORTED for spec in specs)


def test_every_registered_channel_has_a_documented_unit() -> None:
    assert CHANNEL_SPECS
    for name, spec in CHANNEL_SPECS.items():
        assert spec.name == name
        assert spec.unit
        assert spec.description
