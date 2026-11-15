"""Telemetry channel contract.

This registry is the single place that decides what a channel means, what unit
it carries and how it may be resampled onto a distance grid. Alignment refuses
any channel without a documented rule instead of inventing one.

Categories and their resampling:

- ``CONTINUOUS``: linearly interpolated between neighbouring samples.
- ``DISCRETE``: zero-order hold; only values that exist in the source appear.
- ``BOOLEAN``: zero-order hold; never interpolated, never fractional.
- ``TEMPORAL``: carries absolute or session-relative time; not grid-aligned.
- ``CATEGORICAL``: labels, not measurements; not grid-aligned.

Units are the units FastF1 publishes in the stored frames; no conversion is
applied during alignment.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from apextrace.analytics.errors import UnsupportedChannelError


class ChannelCategory(StrEnum):
    CONTINUOUS = "continuous"
    DISCRETE = "discrete"
    BOOLEAN = "boolean"
    TEMPORAL = "temporal"
    CATEGORICAL = "categorical"


class Resampling(StrEnum):
    LINEAR = "linear"
    ZERO_ORDER_HOLD = "zero_order_hold"
    UNSUPPORTED = "unsupported"


@dataclass(frozen=True, slots=True)
class ChannelSpec:
    """Declared semantics of one telemetry channel."""

    name: str
    unit: str
    category: ChannelCategory
    resampling: Resampling
    description: str


CHANNEL_SPECS: dict[str, ChannelSpec] = {
    "Distance": ChannelSpec(
        name="Distance",
        unit="m",
        category=ChannelCategory.CONTINUOUS,
        resampling=Resampling.UNSUPPORTED,
        description=(
            "Cumulative lap distance reported by the source. It is the comparison "
            "axis, so it is never itself resampled onto a grid."
        ),
    ),
    "RelativeDistance": ChannelSpec(
        name="RelativeDistance",
        unit="fraction",
        category=ChannelCategory.CONTINUOUS,
        resampling=Resampling.LINEAR,
        description="Lap distance as a 0-1 fraction of the lap length.",
    ),
    "Time": ChannelSpec(
        name="Time",
        unit="s",
        category=ChannelCategory.CONTINUOUS,
        resampling=Resampling.LINEAR,
        description=(
            "Lap-relative elapsed time from the FastF1 timing feed. Stored as a "
            "timedelta and converted to seconds at the analytics boundary."
        ),
    ),
    "SessionTime": ChannelSpec(
        name="SessionTime",
        unit="s",
        category=ChannelCategory.TEMPORAL,
        resampling=Resampling.UNSUPPORTED,
        description="Elapsed time since the session started; not lap-relative.",
    ),
    "Date": ChannelSpec(
        name="Date",
        unit="session-local datetime",
        category=ChannelCategory.TEMPORAL,
        resampling=Resampling.UNSUPPORTED,
        description=(
            "Wall-clock timestamp as published by the timing feed. It is naive "
            "and session-local, so it is never compared directly to UTC metadata."
        ),
    ),
    "Speed": ChannelSpec(
        name="Speed",
        unit="km/h",
        category=ChannelCategory.CONTINUOUS,
        resampling=Resampling.LINEAR,
        description="Car speed.",
    ),
    "Throttle": ChannelSpec(
        name="Throttle",
        unit="%",
        category=ChannelCategory.CONTINUOUS,
        resampling=Resampling.LINEAR,
        description="Throttle pedal position, 0-100.",
    ),
    "Brake": ChannelSpec(
        name="Brake",
        unit="state (0/1)",
        category=ChannelCategory.BOOLEAN,
        resampling=Resampling.ZERO_ORDER_HOLD,
        description=(
            "Brake state. FastF1 3.9 stores this as a boolean, so it is held, "
            "never interpolated; a fractional brake value would be invented."
        ),
    ),
    "RPM": ChannelSpec(
        name="RPM",
        unit="rev/min",
        category=ChannelCategory.CONTINUOUS,
        resampling=Resampling.LINEAR,
        description="Engine speed.",
    ),
    "nGear": ChannelSpec(
        name="nGear",
        unit="gear",
        category=ChannelCategory.DISCRETE,
        resampling=Resampling.ZERO_ORDER_HOLD,
        description="Selected gear; an integer state, never interpolated.",
    ),
    "DRS": ChannelSpec(
        name="DRS",
        unit="code",
        category=ChannelCategory.DISCRETE,
        resampling=Resampling.ZERO_ORDER_HOLD,
        description="DRS state code published by the feed.",
    ),
    "X": ChannelSpec(
        name="X",
        unit="m",
        category=ChannelCategory.CONTINUOUS,
        resampling=Resampling.LINEAR,
        description="Track position coordinate.",
    ),
    "Y": ChannelSpec(
        name="Y",
        unit="m",
        category=ChannelCategory.CONTINUOUS,
        resampling=Resampling.LINEAR,
        description="Track position coordinate.",
    ),
    "Z": ChannelSpec(
        name="Z",
        unit="m",
        category=ChannelCategory.CONTINUOUS,
        resampling=Resampling.LINEAR,
        description="Track position coordinate (elevation).",
    ),
    "DistanceToDriverAhead": ChannelSpec(
        name="DistanceToDriverAhead",
        unit="m",
        category=ChannelCategory.CONTINUOUS,
        resampling=Resampling.LINEAR,
        description="Gap to the car ahead in metres.",
    ),
    "DriverAhead": ChannelSpec(
        name="DriverAhead",
        unit="driver number",
        category=ChannelCategory.CATEGORICAL,
        resampling=Resampling.UNSUPPORTED,
        description="Identifier of the car ahead; a label, not a measurement.",
    ),
    "Source": ChannelSpec(
        name="Source",
        unit="label",
        category=ChannelCategory.CATEGORICAL,
        resampling=Resampling.UNSUPPORTED,
        description="Which FastF1 data source produced the sample.",
    ),
    "Status": ChannelSpec(
        name="Status",
        unit="label",
        category=ChannelCategory.CATEGORICAL,
        resampling=Resampling.UNSUPPORTED,
        description="Driver status label such as OnTrack.",
    ),
}

#: Channels exposed by a multi-lap overlay when the caller does not choose.
DEFAULT_OVERLAY_CHANNELS: tuple[str, ...] = (
    "Speed",
    "Throttle",
    "Brake",
    "nGear",
    "RPM",
    "DRS",
)


def channel_spec(name: str) -> ChannelSpec:
    """Return the declared spec for ``name``.

    Unknown names raise :class:`UnsupportedChannelError` instead of silently
    receiving an interpolation rule.
    """

    try:
        return CHANNEL_SPECS[name]
    except KeyError:
        raise UnsupportedChannelError(
            f"Unknown telemetry channel {name!r}; no resampling rule is defined for it"
        ) from None


def alignable_channels(names: tuple[str, ...] | list[str]) -> tuple[ChannelSpec, ...]:
    """Resolve ``names`` to specs, rejecting any channel that cannot be aligned."""

    specs: list[ChannelSpec] = []
    for name in names:
        spec = channel_spec(name)
        if spec.resampling is Resampling.UNSUPPORTED:
            raise UnsupportedChannelError(
                f"Channel {name!r} ({spec.category.value}) has no distance-grid "
                "resampling rule"
            )
        specs.append(spec)
    return tuple(specs)


def is_boolean(name: str) -> bool:
    """Whether ``name`` must retain boolean 0/1 semantics."""

    return channel_spec(name).category is ChannelCategory.BOOLEAN
