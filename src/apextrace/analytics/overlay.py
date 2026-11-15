"""Multi-lap telemetry overlay.

The overlay is a reusable data structure, not a chart: each lap exposes one
aligned series per channel plus a validity mask, all on identical distance
coordinates.
"""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np

from apextrace.analytics.alignment import AlignmentConfig, align_lap, build_grid
from apextrace.analytics.channels import DEFAULT_OVERLAY_CHANNELS, alignable_channels
from apextrace.analytics.errors import AlignmentError
from apextrace.analytics.results import (
    AnalysisWarning,
    OverlayResult,
    PreparedLap,
)


def build_overlay(
    reference: PreparedLap,
    compared: Sequence[PreparedLap],
    *,
    channels: Sequence[str] = DEFAULT_OVERLAY_CHANNELS,
    config: AlignmentConfig | None = None,
) -> OverlayResult:
    """Align ``reference`` and every compared lap onto one distance grid.

    All requested channels are resolved to declared specs first, so an unknown or
    non-alignable channel fails before any data is resampled. A channel missing
    from any lap is omitted with a warning rather than fabricated.
    """

    settings = config or AlignmentConfig()
    if not compared:
        raise AlignmentError("The overlay requires at least one compared lap")

    laps: tuple[PreparedLap, ...] = (reference, *compared)
    specs = alignable_channels(list(channels))

    warnings: list[AnalysisWarning] = []
    available: list[str] = []
    for spec in specs:
        missing = [lap.identity.label for lap in laps if spec.name not in lap.channels]
        if missing:
            warnings.append(
                AnalysisWarning(
                    "channel_unavailable",
                    f"Channel {spec.name!r} is missing from {', '.join(missing)} "
                    "and was omitted from the overlay",
                )
            )
        else:
            available.append(spec.name)

    if not available:
        raise AlignmentError(
            "None of the requested channels is present in every compared lap"
        )

    grid, metadata = build_grid(laps, settings)
    aligned = tuple(
        align_lap(lap, grid, available, settings) for lap in laps
    )

    for prepared in laps:
        for warning in prepared.warnings:
            warnings.append(
                AnalysisWarning(
                    warning.code, f"{prepared.identity.label}: {warning.message}"
                )
            )

    total_points = grid.size * len(available) * len(laps)
    unavailable = 0
    for aligned_lap in aligned:
        for channel in aligned_lap.channels.values():
            unavailable += int(np.count_nonzero(~channel.valid))
    if unavailable:
        share = 100.0 * unavailable / total_points if total_points else 0.0
        warnings.append(
            AnalysisWarning(
                "alignment_gaps",
                f"{unavailable} of {total_points} aligned values ({share:.2f}%) are "
                f"unavailable because no source sample covered them within "
                f"{metadata.max_gap_m:g} m",
            )
        )

    return OverlayResult(
        reference=reference.identity,
        laps=aligned,
        distance_m=grid,
        channels=tuple(available),
        metadata=metadata,
        warnings=tuple(warnings),
    )
