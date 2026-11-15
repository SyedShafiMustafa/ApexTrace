"""Target-versus-reference elapsed-time delta.

Sign convention, fixed for the whole platform::

    delta_seconds = target_elapsed - reference_elapsed

Positive means the target is behind the reference at that distance, negative
means it is ahead. Elapsed time is interpolated with the same distance-grid
machinery and the same no-extrapolation rule as every aligned channel, so a
delta exists only where both laps have real samples nearby.
"""

from __future__ import annotations

import numpy as np

from apextrace.analytics.alignment import (
    AlignmentConfig,
    build_grid,
    elapsed_on_grid,
)
from apextrace.analytics.results import AnalysisWarning, DeltaResult, PreparedLap


def compute_delta(
    reference: PreparedLap,
    target: PreparedLap,
    *,
    config: AlignmentConfig | None = None,
) -> DeltaResult:
    """Compute the elapsed-time difference at every shared distance point."""

    settings = config or AlignmentConfig()
    grid, metadata = build_grid((reference, target), settings)

    reference_elapsed, reference_valid = elapsed_on_grid(reference, grid, settings)
    target_elapsed, target_valid = elapsed_on_grid(target, grid, settings)

    valid = reference_valid & target_valid
    delta = np.where(valid, target_elapsed - reference_elapsed, np.nan)

    warnings: list[AnalysisWarning] = []
    missing = int(np.count_nonzero(~valid))
    if missing:
        share = 100.0 * missing / grid.size
        warnings.append(
            AnalysisWarning(
                "delta_gaps",
                f"{missing} of {grid.size} grid points ({share:.2f}%) have no delta "
                "because elapsed time is unavailable there; nothing was extrapolated",
            )
        )

    for lap in (reference, target):
        for warning in lap.warnings:
            warnings.append(
                AnalysisWarning(warning.code, f"{lap.identity.label}: {warning.message}")
            )

    return DeltaResult(
        reference=reference.identity,
        target=target.identity,
        distance_m=grid,
        reference_elapsed_seconds=reference_elapsed,
        target_elapsed_seconds=target_elapsed,
        delta_seconds=delta,
        valid=valid,
        metadata=metadata,
        warnings=tuple(warnings),
    )
