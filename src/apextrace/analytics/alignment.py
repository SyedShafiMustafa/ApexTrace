"""Shared distance grid and channel-aware resampling.

Two laps are comparable only at the same point on the track, so every comparison
resamples both laps onto one distance axis. Grid points always lie inside every
lap's valid distance interval: a value is produced only where a real sample, or
an interpolation between acceptably close neighbours, exists. Nothing is
extrapolated past a lap's first or last sample.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

from apextrace.analytics.channels import (
    ChannelCategory,
    Resampling,
    channel_spec,
)
from apextrace.analytics.errors import AlignmentError, UnsupportedChannelError
from apextrace.analytics.results import (
    ALIGNMENT_ALGORITHM,
    AlignedChannel,
    AlignedLap,
    AlignmentMetadata,
    PreparedLap,
)

_TOL = 1e-9


@dataclass(frozen=True, slots=True)
class AlignmentConfig:
    """Grid parameters. Defaults were chosen from the real 2022 Monza data.

    Source sampling there has a median spacing of 6-8 m and a 99th percentile of
    23-26 m, so a 5 m grid is a modest, documented oversampling rather than a
    claim of new physical resolution. ``max_gap_m`` caps interpolation across
    sampling gaps at roughly half a second at 340 km/h; longer gaps stay missing.
    """

    spacing_m: float = 5.0
    max_gap_m: float = 50.0
    start_m: float | None = None
    end_m: float | None = None

    def __post_init__(self) -> None:
        if not math.isfinite(self.spacing_m) or self.spacing_m <= 0:
            raise ValueError("spacing_m must be a positive finite number")
        if not math.isfinite(self.max_gap_m) or self.max_gap_m <= 0:
            raise ValueError("max_gap_m must be a positive finite number")
        if self.start_m is not None and not math.isfinite(self.start_m):
            raise ValueError("start_m must be finite when provided")
        if self.end_m is not None and not math.isfinite(self.end_m):
            raise ValueError("end_m must be finite when provided")
        if self.start_m is not None and self.end_m is not None and self.end_m <= self.start_m:
            raise ValueError("end_m must be greater than start_m")

    @property
    def algorithm(self) -> str:
        """The alignment algorithm identity recorded with every grid."""

        return ALIGNMENT_ALGORITHM


def common_interval(laps: Sequence[PreparedLap]) -> tuple[float, float]:
    """Return the distance range covered by every lap."""

    if not laps:
        raise AlignmentError("At least one lap is required to build an alignment")
    starts = [lap.distance_start_m for lap in laps]
    ends = [lap.distance_end_m for lap in laps]
    return max(starts), min(ends)


def build_grid(
    laps: Sequence[PreparedLap],
    config: AlignmentConfig,
) -> tuple[np.ndarray, AlignmentMetadata]:
    """Build the shared, monotonically increasing distance grid."""

    common_start, common_end = common_interval(laps)

    start = common_start if config.start_m is None else config.start_m
    end = common_end if config.end_m is None else config.end_m

    if start < common_start - _TOL or end > common_end + _TOL:
        raise AlignmentError(
            f"Requested window [{start:.3f}, {end:.3f}] m lies outside the shared "
            f"interval [{common_start:.3f}, {common_end:.3f}] m"
        )
    if end - start <= 0:
        raise AlignmentError(
            f"Laps do not share a usable distance interval "
            f"([{common_start:.3f}, {common_end:.3f}] m)"
        )

    spacing = config.spacing_m
    snapped_start = math.ceil((start - _TOL) / spacing) * spacing
    snapped_end = math.floor((end + _TOL) / spacing) * spacing
    snapped_start = round(snapped_start, 9)
    snapped_end = round(snapped_end, 9)

    if snapped_end - snapped_start < spacing - _TOL:
        raise AlignmentError(
            "Shared distance interval is shorter than one grid step "
            f"({spacing:g} m)"
        )

    point_count = int(round((snapped_end - snapped_start) / spacing)) + 1
    grid = snapped_start + spacing * np.arange(point_count, dtype="float64")
    grid = grid[grid <= common_end + _TOL]
    grid = grid[grid >= common_start - _TOL]

    if grid.size < 2:
        raise AlignmentError("Shared distance interval yields fewer than two grid points")

    metadata = AlignmentMetadata(
        spacing_m=spacing,
        start_m=float(grid[0]),
        end_m=float(grid[-1]),
        point_count=int(grid.size),
        max_gap_m=config.max_gap_m,
        lap_count=len(laps),
        algorithm=ALIGNMENT_ALGORITHM,
    )
    return grid, metadata


def interpolate_linear(
    distance: np.ndarray,
    values: np.ndarray,
    grid: np.ndarray,
    max_gap_m: float,
) -> tuple[np.ndarray, np.ndarray]:
    """Linearly interpolate ``values`` onto ``grid`` without extrapolating.

    Returns the interpolated array (``NaN`` where unavailable) and a boolean
    validity mask. Interpolation is refused when either bracketing sample is
    missing or when the gap between them exceeds ``max_gap_m``.
    """

    d = np.asarray(distance, dtype="float64")
    v = np.asarray(values, dtype="float64")
    g = np.asarray(grid, dtype="float64")
    if d.shape != v.shape:
        raise AlignmentError(
            f"Distance and value arrays differ in length: {d.size} vs {v.size}"
        )
    if d.size < 2:
        raise AlignmentError("At least two samples are required for interpolation")

    n = d.size
    right = np.searchsorted(d, g, side="left")
    right_safe = np.clip(right, 0, n - 1)
    exact = (right < n) & (np.abs(d[right_safe] - g) <= _TOL)
    left = np.clip(right - 1, 0, n - 1)
    candidate = (~exact) & (right > 0) & (right < n)
    gap = np.where(candidate, d[right_safe] - d[left], np.inf)
    bridge = candidate & (gap > 0) & (gap <= max_gap_m)

    out = np.full(g.size, np.nan)
    out[exact] = v[right_safe[exact]]

    weight = np.zeros(g.size)
    np.divide(g - d[left], gap, out=weight, where=bridge)
    out[bridge] = v[left[bridge]] * (1.0 - weight[bridge]) + v[right_safe[bridge]] * weight[bridge]

    valid = (exact | bridge) & np.isfinite(out)
    out[~valid] = np.nan
    return out, valid


def interpolate_hold(
    distance: np.ndarray,
    values: np.ndarray,
    grid: np.ndarray,
    max_gap_m: float,
) -> tuple[np.ndarray, np.ndarray]:
    """Hold the previous value onto ``grid`` (zero-order hold).

    Used for discrete and boolean channels: no intermediate value is invented,
    so gear and brake traces only ever contain states that existed in the source.
    """

    d = np.asarray(distance, dtype="float64")
    v = np.asarray(values, dtype="float64")
    g = np.asarray(grid, dtype="float64")
    if d.shape != v.shape:
        raise AlignmentError(
            f"Distance and value arrays differ in length: {d.size} vs {v.size}"
        )
    if d.size < 2:
        raise AlignmentError("At least two samples are required for resampling")

    n = d.size
    right = np.searchsorted(d, g, side="left")
    right_safe = np.clip(right, 0, n - 1)
    exact = (right < n) & (np.abs(d[right_safe] - g) <= _TOL)
    left = np.clip(right - 1, 0, n - 1)
    candidate = (~exact) & (right > 0) & (right < n)
    gap = np.where(candidate, d[right_safe] - d[left], np.inf)
    hold = candidate & (gap > 0) & (gap <= max_gap_m)

    out = np.full(g.size, np.nan)
    out[exact] = v[right_safe[exact]]
    out[hold] = v[left[hold]]

    valid = (exact | hold) & np.isfinite(out)
    out[~valid] = np.nan
    return out, valid


def align_lap(
    lap: PreparedLap,
    grid: np.ndarray,
    channel_names: Sequence[str],
    config: AlignmentConfig,
) -> AlignedLap:
    """Resample one prepared lap's requested channels onto ``grid``."""

    aligned: dict[str, AlignedChannel] = {}

    for name in channel_names:
        if name not in lap.channels:
            continue
        spec = channel_spec(name)
        if spec.resampling is Resampling.LINEAR:
            values, valid = interpolate_linear(
                lap.distance_m, lap.channels[name], grid, config.max_gap_m
            )
        elif spec.resampling is Resampling.ZERO_ORDER_HOLD:
            values, valid = interpolate_hold(
                lap.distance_m, lap.channels[name], grid, config.max_gap_m
            )
        else:  # pragma: no cover - guarded by alignable_channels upstream
            raise UnsupportedChannelError(
                f"Channel {name!r} cannot be aligned onto a distance grid"
            )

        if spec.category is ChannelCategory.BOOLEAN:
            # Zero-order hold already guarantees this; make the contract explicit.
            values = np.where(valid, np.round(values), np.nan)

        aligned[name] = AlignedChannel(
            name=name,
            unit=spec.unit,
            category=spec.category,
            values=values,
            valid=valid,
        )

    return AlignedLap(identity=lap.identity, channels=aligned)


def elapsed_on_grid(
    lap: PreparedLap,
    grid: np.ndarray,
    config: AlignmentConfig,
) -> tuple[np.ndarray, np.ndarray]:
    """Interpolate lap-relative elapsed time onto ``grid``."""

    return interpolate_linear(
        lap.distance_m, lap.elapsed_seconds, grid, config.max_gap_m
    )
