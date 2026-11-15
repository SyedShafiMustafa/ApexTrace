"""Distance derivation and validation.

FastF1 normally publishes a cumulative ``Distance`` channel in metres. When it is
missing, distance is integrated from speed and elapsed time for that lap alone.
Distances are never carried over from another lap, and never adjusted to make a
comparison work.
"""

from __future__ import annotations

import math

import numpy as np

from apextrace.analytics.errors import LapPreparationError
from apextrace.analytics.results import AnalysisWarning

#: Metres per second in one kilometre per hour.
KMH_TO_MS = 1000.0 / 3600.0


def derive_distance(
    speed_kmh: np.ndarray,
    elapsed_seconds: np.ndarray,
    *,
    tolerance_m: float = 1.0,
) -> np.ndarray:
    """Integrate distance from speed with the trapezoidal rule.

    ``D[i] = D[i-1] + ((v[i-1] + v[i]) / 2) * (t[i] - t[i-1])``

    Speed is converted from km/h to m/s first. The input is one lap; this
    function never concatenates laps, so the integration cannot bridge a pit stop
    or a session gap.
    """

    speed = np.asarray(speed_kmh, dtype="float64")
    time = np.asarray(elapsed_seconds, dtype="float64")
    if speed.shape != time.shape:
        raise LapPreparationError(
            f"Speed and elapsed-time arrays differ in length: {speed.size} vs {time.size}"
        )
    if speed.size < 2:
        raise LapPreparationError("At least two samples are required to derive distance")
    if not np.all(np.isfinite(time)):
        raise LapPreparationError("Cannot derive distance from non-finite timestamps")
    if not np.all(np.isfinite(speed)):
        raise LapPreparationError("Cannot derive distance while speed contains missing values")
    if np.any(speed < 0):
        raise LapPreparationError("Cannot derive distance from negative speed")

    delta_t = np.diff(time)
    if np.any(delta_t < 0):
        raise LapPreparationError("Cannot derive distance from decreasing elapsed time")

    speeds_ms = speed * KMH_TO_MS
    increments = 0.5 * (speeds_ms[:-1] + speeds_ms[1:]) * delta_t
    if np.any(increments < -tolerance_m):
        raise LapPreparationError("Derived distance decreases; speed data is inconsistent")

    return np.concatenate(([0.0], np.cumsum(np.maximum(increments, 0.0))))


def validate_source_distance(
    distance: np.ndarray,
    *,
    tolerance_m: float = 1.0,
) -> tuple[np.ndarray, tuple[AnalysisWarning, ...]]:
    """Validate a source-provided cumulative distance channel.

    A decrease larger than ``tolerance_m`` is treated as invalid data and
    rejected. Numerical jitter within the tolerance is flattened by a cumulative
    maximum and reported, because a comparison axis must not go backwards.
    """

    values = np.asarray(distance, dtype="float64")
    if values.size < 2:
        raise LapPreparationError("At least two distance samples are required")
    if not np.all(np.isfinite(values)):
        missing = int(np.count_nonzero(~np.isfinite(values)))
        raise LapPreparationError(f"Distance contains {missing} missing or infinite values")
    if np.any(values < -tolerance_m):
        raise LapPreparationError("Distance contains negative values")

    warnings: list[AnalysisWarning] = []
    steps = np.diff(values)
    worst = float(np.min(steps)) if steps.size else 0.0
    if worst < -tolerance_m:
        raise LapPreparationError(
            f"Distance is not monotonic: a decrease of {abs(worst):.3f} m exceeds the "
            f"{tolerance_m:.3f} m tolerance"
        )
    if worst < 0:
        values = np.maximum.accumulate(values)
        warnings.append(
            AnalysisWarning(
                "distance_jitter",
                f"Flattened a {abs(worst):.6f} m numerical distance decrease within tolerance",
            )
        )
    if not math.isfinite(float(values[-1])) or float(values[-1]) <= float(values[0]):
        raise LapPreparationError("Distance does not span a positive interval")
    return values, tuple(warnings)
