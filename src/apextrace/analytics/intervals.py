"""Segment a delta series into gaining, losing and neutral intervals.

The algorithm, fixed here so results stay reproducible:

1. Split the grid into contiguous runs of valid delta points; a gap in the data
   ends an interval rather than being bridged.
2. Within each valid run, classify each adjacent step by the sign of the change,
   using ``noise_seconds`` as a deadband.
3. Group consecutive steps of the same class into a candidate interval.
4. Reclassify each candidate by its net change: smaller than
   ``min_delta_seconds`` is neutral, regardless of intermediate wiggles.
5. Merge adjacent candidates of the same class, then merge candidates shorter
   than ``min_interval_distance_m`` into a neighbour, repeating until stable.

Deltas are derived from interpolated elapsed time. Intervals therefore inherit
that interpolation error and are estimates, not measurements.
"""

from __future__ import annotations

import numpy as np

from apextrace.analytics.results import (
    AnalysisWarning,
    DeltaResult,
    GainLossConfig,
    GainLossInterval,
    GainLossResult,
    IntervalClassification,
)

_NOISE_EPS = 1e-12

_CLASSES: dict[int, IntervalClassification] = {
    -1: IntervalClassification.GAINING,
    1: IntervalClassification.LOSING,
    0: IntervalClassification.NEUTRAL,
}


def compute_gain_loss(
    result: DeltaResult,
    *,
    config: GainLossConfig | None = None,
) -> GainLossResult:
    """Classify the delta into intervals of relative time gained or lost."""

    settings = config or GainLossConfig()
    grid = np.asarray(result.distance_m, dtype="float64")
    delta = np.asarray(result.delta_seconds, dtype="float64")
    valid = np.asarray(result.valid, dtype=bool)

    warnings: list[AnalysisWarning] = []
    if valid.size < 2 or not bool(valid.any()):
        warnings.append(
            AnalysisWarning(
                "no_delta",
                "No grid point has a delta, so no gain/loss intervals can be produced",
            )
        )
        return GainLossResult(
            intervals=(),
            config=settings,
            net_change_seconds=0.0,
            warnings=tuple(warnings),
        )

    runs: list[list[int]] = []
    for segment_start, segment_end in _valid_segments(valid):
        if segment_end - segment_start < 1:
            continue
        segment = delta[segment_start : segment_end + 1]
        changes = np.diff(segment)
        pair_class = np.where(
            changes > settings.noise_seconds + _NOISE_EPS,
            1,
            np.where(changes < -settings.noise_seconds - _NOISE_EPS, -1, 0),
        )
        index = 0
        while index < pair_class.size:
            end = index
            while end + 1 < pair_class.size and pair_class[end + 1] == pair_class[index]:
                end += 1
            runs.append([segment_start + index, segment_start + end + 1, 0])
            index = end + 1

    if not runs:
        warnings.append(
            AnalysisWarning(
                "no_delta",
                "Valid delta points are too sparse to form an interval",
            )
        )
        return GainLossResult(
            intervals=(),
            config=settings,
            net_change_seconds=0.0,
            warnings=tuple(warnings),
        )

    runs = _merge_runs(runs, delta, grid, settings)

    intervals: list[GainLossInterval] = []
    for start, end, _ in runs:
        start_delta = float(delta[start])
        end_delta = float(delta[end])
        net = end_delta - start_delta
        intervals.append(
            GainLossInterval(
                start_m=float(grid[start]),
                end_m=float(grid[end]),
                start_delta_seconds=start_delta,
                end_delta_seconds=end_delta,
                net_change_seconds=net,
                classification=_classify(net, settings.min_delta_seconds),
                point_count=end - start + 1,
            )
        )

    if not bool(valid.all()):
        warnings.append(
            AnalysisWarning(
                "delta_gaps",
                "Some grid ranges have no valid delta; those ranges are not "
                "classified and are not bridged between intervals",
            )
        )

    return GainLossResult(
        intervals=tuple(intervals),
        config=settings,
        net_change_seconds=sum(interval.net_change_seconds for interval in intervals),
        warnings=tuple(warnings),
    )


def _classify(net_change: float, min_delta: float) -> IntervalClassification:
    if net_change < -min_delta:
        return IntervalClassification.GAINING
    if net_change > min_delta:
        return IntervalClassification.LOSING
    return IntervalClassification.NEUTRAL


def _valid_segments(valid: np.ndarray) -> list[tuple[int, int]]:
    segments: list[tuple[int, int]] = []
    start: int | None = None
    for index, ok in enumerate(valid):
        if bool(ok) and start is None:
            start = index
        elif not bool(ok) and start is not None:
            segments.append((start, index - 1))
            start = None
    if start is not None:
        segments.append((start, valid.size - 1))
    return segments


def _merge_same_class(
    runs: list[list[int]],
    delta: np.ndarray,
    settings: GainLossConfig,
) -> list[list[int]]:
    merged: list[list[int]] = []
    for run in runs:
        run[2] = _run_class(run, delta, settings)
        if merged and merged[-1][2] == run[2] and merged[-1][1] == run[0]:
            merged[-1][1] = run[1]
        else:
            merged.append(run)
    return merged


def _run_class(run: list[int], delta: np.ndarray, settings: GainLossConfig) -> int:
    net = float(delta[run[1]] - delta[run[0]])
    classification = _classify(net, settings.min_delta_seconds)
    if classification is IntervalClassification.GAINING:
        return -1
    if classification is IntervalClassification.LOSING:
        return 1
    return 0


def _merge_runs(
    runs: list[list[int]],
    delta: np.ndarray,
    grid: np.ndarray,
    settings: GainLossConfig,
) -> list[list[int]]:
    current = _merge_same_class(runs, delta, settings)

    while len(current) > 1:
        short = None
        for index, run in enumerate(current):
            if grid[run[1]] - grid[run[0]] >= settings.min_interval_distance_m - _NOISE_EPS:
                continue
            # Consecutive runs share their boundary grid point; runs separated by
            # a data gap do not, which is exactly what must not be merged.
            has_left = index > 0 and current[index - 1][1] == run[0]
            has_right = index + 1 < len(current) and run[1] == current[index + 1][0]
            if has_left or has_right:
                short = index
                break
        if short is None:
            # Any remaining short run touches a data gap, so it cannot be merged
            # without inventing continuity across missing samples.
            break

        has_left = short > 0 and current[short - 1][1] == current[short][0]
        neighbour = short - 1 if has_left else short + 1
        low, high = min(short, neighbour), max(short, neighbour)
        combined = [current[low][0], current[high][1], 0]
        current = current[:low] + [combined] + current[high + 1 :]
        current = _merge_same_class(current, delta, settings)

    return _merge_same_class(current, delta, settings)
