"""Prepare one stored lap for distance-based comparison.

The stored frames are FastF1 output as Parquet preserved it: an integer row
index, a naive session-local ``Date`` column, lap-relative ``Time`` and
``SessionTime`` timedeltas, and a cumulative ``Distance`` channel in metres.

Preparation is deliberately conservative. It sorts samples chronologically,
establishes a lap-relative time basis, validates or derives distance, and
reports every adjustment it makes. It never fills missing measurements.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from apextrace.analytics.channels import CHANNEL_SPECS, ChannelCategory
from apextrace.analytics.distance import derive_distance, validate_source_distance
from apextrace.analytics.errors import LapPreparationError
from apextrace.analytics.results import AnalysisWarning, LapIdentity, PreparedLap

#: Columns consumed as the time/distance basis rather than as overlay channels.
_BASIS_COLUMNS = frozenset({"Distance", "Time", "SessionTime", "Date"})


def prepare_lap(
    frame: pd.DataFrame,
    identity: LapIdentity,
    *,
    distance_tolerance_m: float = 1.0,
) -> PreparedLap:
    """Normalise one lap's telemetry into a chronological, monotonic series."""

    if frame is None or len(frame) < 2:
        raise LapPreparationError(
            f"Lap {identity.label} has fewer than two telemetry samples"
        )

    warnings: list[AnalysisWarning] = []

    time_all, time_source = _elapsed_seconds(frame, identity, warnings)
    order = np.argsort(time_all, kind="stable")
    if not np.array_equal(order, np.arange(time_all.size)):
        warnings.append(
            AnalysisWarning(
                "time_reordered",
                "Samples were not in chronological order and were sorted by timestamp",
            )
        )
    time_s = time_all[order]

    finite_time = np.isfinite(time_s)
    if not finite_time.all():
        dropped = int(np.count_nonzero(~finite_time))
        warnings.append(
            AnalysisWarning(
                "missing_timestamps",
                f"Dropped {dropped} sample(s) without a usable timestamp",
            )
        )
        order = order[finite_time]
        time_s = time_s[finite_time]
    if time_s.size < 2:
        raise LapPreparationError(
            f"Lap {identity.label} has fewer than two samples with usable timestamps"
        )

    duplicate_time = np.concatenate(([False], np.diff(time_s) == 0.0))
    if duplicate_time.any():
        dropped = int(np.count_nonzero(duplicate_time))
        warnings.append(
            AnalysisWarning(
                "duplicate_timestamps",
                f"Dropped {dropped} sample(s) sharing an identical timestamp (kept the first)",
            )
        )
        order = order[~duplicate_time]
        time_s = time_s[~duplicate_time]
    if time_s.size < 2:
        raise LapPreparationError(
            f"Lap {identity.label} has fewer than two distinct timestamps"
        )

    if "Distance" in frame.columns:
        raw_distance = _float_column(frame["Distance"], identity, "Distance")[order]
        distance, distance_warnings = validate_source_distance(
            raw_distance, tolerance_m=distance_tolerance_m
        )
        warnings.extend(distance_warnings)
        distance_source = "source"
    else:
        if "Speed" not in frame.columns:
            raise LapPreparationError(
                f"Lap {identity.label} has neither Distance nor Speed; "
                "distance cannot be established"
            )
        speed = _float_column(frame["Speed"], identity, "Speed")[order]
        distance = derive_distance(speed, time_s, tolerance_m=distance_tolerance_m)
        distance_source = "derived"
        warnings.append(
            AnalysisWarning(
                "distance_derived",
                "Distance channel was absent; distance was integrated from Speed "
                "and elapsed time for this lap alone",
            )
        )

    channels, channel_warnings = _extract_channels(frame, order)
    warnings.extend(channel_warnings)

    time_s, distance, channels, collapsed = _collapse_duplicate_distances(
        time_s, distance, channels
    )
    if collapsed:
        warnings.append(
            AnalysisWarning(
                "duplicate_distances",
                f"Collapsed {collapsed} sample(s) sharing a distance: continuous "
                "channels averaged, discrete and boolean channels kept their last state",
            )
        )

    if np.any(np.diff(distance) < 0):
        raise LapPreparationError(
            f"Lap {identity.label} distance is not monotonic after preparation"
        )

    return PreparedLap(
        identity=identity,
        elapsed_seconds=time_s,
        distance_m=distance,
        channels=channels,
        distance_source=distance_source,
        time_source=time_source,
        warnings=tuple(warnings),
        sample_count=int(time_s.size),
    )


def _float_column(series: pd.Series, identity: LapIdentity, name: str) -> np.ndarray:
    try:
        return series.to_numpy(dtype="float64")
    except (TypeError, ValueError) as exc:
        raise LapPreparationError(
            f"Lap {identity.label} channel {name!r} is not numeric: {exc}"
        ) from exc


def _timedelta_seconds(series: pd.Series) -> np.ndarray:
    values = pd.to_timedelta(series).to_numpy(dtype="timedelta64[ns]")
    missing = np.isnat(values)
    seconds = values.astype("int64").astype("float64") / 1e9
    seconds[missing] = np.nan
    return seconds


def _datetime_seconds(series: pd.Series) -> np.ndarray:
    values = pd.to_datetime(series).to_numpy(dtype="datetime64[ns]")
    missing = np.isnat(values)
    seconds = values.astype("int64").astype("float64") / 1e9
    seconds[missing] = np.nan
    return seconds


def _elapsed_seconds(
    frame: pd.DataFrame,
    identity: LapIdentity,
    warnings: list[AnalysisWarning],
) -> tuple[np.ndarray, str]:
    """Establish a lap-relative elapsed-time basis, preferring the lap channel."""

    if "Time" in frame.columns:
        seconds = _timedelta_seconds(frame["Time"])
        if np.count_nonzero(np.isfinite(seconds)) >= 2:
            return seconds, "lap_time_channel"
        warnings.append(
            AnalysisWarning(
                "unusable_time_channel",
                "Time column has fewer than two usable samples; a fallback basis is used",
            )
        )

    if "SessionTime" in frame.columns:
        seconds = _timedelta_seconds(frame["SessionTime"])
        if np.count_nonzero(np.isfinite(seconds)) >= 2:
            if identity.lap_start_time_seconds is not None:
                return seconds - identity.lap_start_time_seconds, "session_time_lap_start"
            first = float(seconds[np.isfinite(seconds)][0])
            warnings.append(
                AnalysisWarning(
                    "session_relative_fallback",
                    "No lap-start reference is recorded for this lap; elapsed time is "
                    "relative to its first session-time sample, not the true lap start",
                )
            )
            return seconds - first, "session_time_first_sample"

    if "Date" in frame.columns:
        seconds = _datetime_seconds(frame["Date"])
        if np.count_nonzero(np.isfinite(seconds)) >= 2:
            first = float(seconds[np.isfinite(seconds)][0])
            warnings.append(
                AnalysisWarning(
                    "absolute_time_fallback",
                    "Only absolute timestamps are available; elapsed time is relative to "
                    "the first sample and is not a measured lap start",
                )
            )
            return seconds - first, "date_first_sample"

    raise LapPreparationError(
        f"Lap {identity.label} has no usable Time, SessionTime or Date channel"
    )


def _extract_channels(
    frame: pd.DataFrame,
    order: np.ndarray,
) -> tuple[dict[str, np.ndarray], list[AnalysisWarning]]:
    channels: dict[str, np.ndarray] = {}
    unknown: list[str] = []
    with_missing: list[str] = []

    for column in frame.columns:
        if column in _BASIS_COLUMNS:
            continue
        spec = CHANNEL_SPECS.get(column)
        if spec is None:
            unknown.append(str(column))
            continue
        if spec.category is ChannelCategory.CATEGORICAL:
            continue

        series = frame[column]
        if pd.api.types.is_bool_dtype(series):
            values = series.to_numpy(dtype="bool").astype("float64")
        elif pd.api.types.is_numeric_dtype(series):
            values = series.to_numpy(dtype="float64")
        else:
            unknown.append(str(column))
            continue

        ordered = values[order]
        if np.isnan(ordered).any():
            with_missing.append(str(column))
        channels[str(column)] = ordered

    warnings: list[AnalysisWarning] = []
    if unknown:
        warnings.append(
            AnalysisWarning(
                "unknown_channels",
                "Ignored channel(s) without a documented contract: "
                + ", ".join(sorted(set(unknown))),
            )
        )
    if with_missing:
        warnings.append(
            AnalysisWarning(
                "missing_channel_values",
                "Channel(s) contain missing values that will remain missing after "
                "alignment: " + ", ".join(sorted(with_missing)),
            )
        )
    return channels, warnings


def _collapse_duplicate_distances(
    time_s: np.ndarray,
    distance: np.ndarray,
    channels: dict[str, np.ndarray],
) -> tuple[np.ndarray, np.ndarray, dict[str, np.ndarray], int]:
    """Collapse samples that share a distance, respecting channel semantics."""

    count = distance.size
    if count < 2:
        return time_s, distance, channels, 0

    group_starts_mask = np.concatenate(([True], np.diff(distance) != 0.0))
    group_id = np.cumsum(group_starts_mask) - 1
    group_count = int(group_id[-1]) + 1
    if group_count == count:
        return time_s, distance, channels, 0

    starts = np.searchsorted(group_id, np.arange(group_count), side="left")
    counts = np.diff(np.append(starts, count)).astype("float64")
    removed = count - group_count

    new_distance = distance[starts]
    new_time = np.add.reduceat(time_s, starts) / counts
    new_channels: dict[str, np.ndarray] = {}

    for name, values in channels.items():
        spec = CHANNEL_SPECS[name]
        if spec.category is ChannelCategory.CONTINUOUS:
            finite = np.isfinite(values)
            totals = np.add.reduceat(np.where(finite, values, 0.0), starts)
            valid_counts = np.add.reduceat(finite.astype("float64"), starts)
            averaged = np.full(group_count, np.nan)
            np.divide(totals, valid_counts, out=averaged, where=valid_counts > 0)
            new_channels[name] = averaged
        else:
            last = starts + counts.astype("int64") - 1
            new_channels[name] = values[last]

    return new_time, new_distance, new_channels, int(removed)
