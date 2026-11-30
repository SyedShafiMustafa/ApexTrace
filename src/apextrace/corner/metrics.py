"""Corner metrics built on top of Phase 2 alignment.

Each metric reuses the existing alignment functions so the corner layer does not
reimplement interpolation or gap rules. The marker is a reference point from
FastF1/MultiViewer, not a physical braking point, turn-in or apex: every result
reports the exact window it used and never names a marker a braking point.
"""

from __future__ import annotations

from typing import Any

import numpy as np

from apextrace.analytics.alignment import (
    interpolate_linear,
)
from apextrace.analytics.results import PreparedLap
from apextrace.corner.errors import (
    MetricUnavailable,
)
from apextrace.corner.model import (
    CornerBrakingResult,
    CornerEntrySpeedResult,
    CornerExitSpeedResult,
    CornerMetricStatus,
    CornerMetricWarning,
    CornerMinimumSpeedResult,
    CornerWindow,
)


def _fingerprint(lap: PreparedLap) -> tuple[int, str, int]:
    """Identify the lap a corner metric was computed for."""
    return (lap.identity.lap_id, lap.identity.driver_number, lap.identity.lap_number)


def max_gap_for_window(config: Any, window: CornerWindow) -> float:
    """Use the tighter of the window max gap and the alignment max gap."""
    return min(window.max_speed_gap_m, float(getattr(config, "max_gap_m", window.max_gap_m)))


def _first_in_approach(
    brake_values: np.ndarray,
    distances: np.ndarray,
    window: CornerWindow,
    max_gap_m: float,
) -> tuple[int | None, float | None, str]:
    """Return (index, distance, reason) for the first brake-on in the approach window.

    If brake is already on at the start of the window, returns (None, distance, "already_applied").
    If a transition is found within the window, returns (idx, distance, "detected").
    If the sample before the transition is farther away than ``max_gap_m``, the
    exact transition distance cannot be resolved, so it returns
    (None, None, "gap_exceeded").
    If no transition within window and brake not on at start, returns (None, None, "not_observed").
    """
    search_start, search_end = window.braking_search_window
    # Clamp search to actual data range within window
    start_idx = int(np.searchsorted(distances, search_start, side="left"))
    end_idx = int(np.searchsorted(distances, search_end, side="right"))
    if start_idx >= end_idx:
        return None, None, "not_observed"
    window_brake = brake_values[start_idx:end_idx]
    window_distances = distances[start_idx:end_idx]
    # Boolean brake as 0.0/1.0
    if len(window_brake) == 0:
        return None, None, "not_observed"

    # Check if brake already on at window start
    if window_brake[0] >= 0.5:
        return None, window_distances[0], "already_applied"

    # Find first transition to brake-on in window
    for i, val in enumerate(window_brake):
        if val >= 0.5:
            # A transition inside a distance gap wider than the declared limit
            # cannot be placed honestly: the brake-on sample is real, but the
            # transition happened somewhere across a gap this analysis refuses
            # to bridge.
            if window_distances[i] - window_distances[i - 1] > max_gap_m:
                return None, None, "gap_exceeded"
            distance_at_transition = window_distances[i]
            return i + start_idx, distance_at_transition, "detected"

    return None, None, "not_observed"


def braking_point(
    lap: PreparedLap,
    window: CornerWindow,
    config: Any,
) -> CornerBrakingResult:
    """Detect the first observed transition into an applied-brake state within the
    defined corner approach/search interval.

    The marker is a reference point, not the braking point. The brake channel is
    treated as Boolean 0.0/1.0 and is used directly: braking behaviour is never
    inferred from speed when the brake channel is available.
    """

    window_clone = window
    if "Brake" not in lap.channels:
        raise MetricUnavailable("Brake channel missing for corner", reason="missing_brake_channel")

    brake_values = np.asarray(lap.channels["Brake"], dtype="float64")
    distances = lap.distance_m

    search_start, search_end = window.braking_search_window
    if search_end < distances[0] or search_start > distances[-1]:
        # Window outside lap entirely: report unavailable rather than fabricating
        # a braking point from samples that do not exist.
        return CornerBrakingResult(
            corner_distance_m=window.marker_distance_m,
            lap_identity_fingerprint=_fingerprint(lap),
            braking_distance=None,
            status=CornerMetricStatus.UNAVAILABLE,
            units="m",
            reason="corner window lies outside the lap distance range",
        )

    idx, distance, reason = _first_in_approach(
        brake_values,
        distances,
        window_clone,
        max_gap_for_window(config, window),
    )

    if reason == "not_observed":
        # No transition was found in the search window: report the absence
        # rather than inferring a braking point.
        return CornerBrakingResult(
            corner_distance_m=window.marker_distance_m,
            lap_identity_fingerprint=_fingerprint(lap),
            braking_distance=None,
            status=CornerMetricStatus.NOT_OBSERVED,
            units="m",
            reason="no braking transition observed within the corner approach window",
        )

    if reason == "already_applied":
        return CornerBrakingResult(
            corner_distance_m=window.marker_distance_m,
            lap_identity_fingerprint=_fingerprint(lap),
            braking_distance=None,
            status=CornerMetricStatus.NOT_OBSERVED,
            units="m",
            reason=(
                "brake was already applied at the start of the observable window "
                f"({distance:.1f} m)"
            ),
        )

    if reason == "gap_exceeded":
        return CornerBrakingResult(
            corner_distance_m=window.marker_distance_m,
            lap_identity_fingerprint=_fingerprint(lap),
            braking_distance=None,
            status=CornerMetricStatus.UNAVAILABLE,
            units="m",
            reason="braking transition cannot be resolved across a distance gap",
        )

    # detected
    assert distance is not None
    return CornerBrakingResult(
        corner_distance_m=window.marker_distance_m,
        lap_identity_fingerprint=_fingerprint(lap),
        braking_distance=float(distance),
        status=CornerMetricStatus.AVAILABLE,
        units="m",
        reason="first brake-on transition observed within the corner approach window",
    )


def entry_speed(
    lap: PreparedLap,
    window: CornerWindow,
    config: Any,
) -> CornerEntrySpeedResult:
    """Interpolate speed at the defined entry distance, using linear interpolation
    within the maximum-gap policy. No extrapolation.
    """

    entry_dist = window.entry_distance

    if entry_dist < lap.distance_m[0] or entry_dist > lap.distance_m[-1]:
        return CornerEntrySpeedResult(
            corner_distance_m=window.marker_distance_m,
            lap_identity_fingerprint=_fingerprint(lap),
            entry_distance=entry_dist,
            measurement=None,
            status=CornerMetricStatus.UNAVAILABLE,
            units="km/h",
            reason="entry boundary lies outside the lap's valid distance range",
        )

    speed, valid = interpolate_linear(
        lap.distance_m,
        lap.channels["Speed"],
        np.array([entry_dist], dtype="float64"),
        max_gap_for_window(config, window),
    )
    if not bool(valid[0]):
        return CornerEntrySpeedResult(
            corner_distance_m=window.marker_distance_m,
            lap_identity_fingerprint=_fingerprint(lap),
            entry_distance=entry_dist,
            measurement=None,
            status=CornerMetricStatus.UNAVAILABLE,
            units="km/h",
            reason="speed unavailable at the entry boundary within the gap policy",
        )
    if not np.isfinite(speed[0]):
        return CornerEntrySpeedResult(
            corner_distance_m=window.marker_distance_m,
            lap_identity_fingerprint=_fingerprint(lap),
            entry_distance=entry_dist,
            measurement=None,
            status=CornerMetricStatus.INCOMPLETE,
            units="km/h",
            reason="speed at the entry boundary is not finite",
            warnings=(
                CornerMetricWarning(
                    code="non_finite_entry_speed",
                    message="Interpolated entry speed is not a finite value.",
                ),
            ),
        )

    return CornerEntrySpeedResult(
        corner_distance_m=window.marker_distance_m,
        lap_identity_fingerprint=_fingerprint(lap),
        entry_distance=entry_dist,
        measurement=float(speed[0]),
        status=CornerMetricStatus.AVAILABLE,
        units="km/h",
        reason=f"interpolated speed at {entry_dist:.2f} m",
    )


def min_speed(
    lap: PreparedLap,
    window: CornerWindow,
    config: Any,
) -> CornerMinimumSpeedResult:
    """Minimum valid speed within the configured min-speed window, ignoring invalid
    and unavailable samples. The min-speed location is the distance of that sample,
    not an interpolated apex.
    """

    w_start, w_end = window.min_speed_window
    start_idx = int(np.searchsorted(lap.distance_m, w_start, side="left"))
    end_idx = int(np.searchsorted(lap.distance_m, w_end, side="right"))
    if start_idx >= end_idx:
        return CornerMinimumSpeedResult(
            corner_distance_m=window.marker_distance_m,
            lap_identity_fingerprint=_fingerprint(lap),
            min_speed=None,
            min_speed_distance=None,
            status=CornerMetricStatus.NOT_OBSERVED,
            units="km/h",
            reason="corner min-speed window has no samples within the lap range",
        )

    speeds = lap.channels["Speed"][start_idx:end_idx]
    distances = lap.distance_m[start_idx:end_idx]
    valid = np.isfinite(speeds)

    if valid.sum() < window.min_valid_speed_samples:
        return CornerMinimumSpeedResult(
            corner_distance_m=window.marker_distance_m,
            lap_identity_fingerprint=_fingerprint(lap),
            min_speed=None,
            min_speed_distance=None,
            status=CornerMetricStatus.INCOMPLETE,
            units="km/h",
            reason=(
                f"only {int(valid.sum())} valid speed samples in the min-speed "
                f"window (minimum required {window.min_valid_speed_samples})"
            ),
            warnings=(
                CornerMetricWarning(
                    code="insufficient_min_speed_samples",
                    message=(
                        f"{int(valid.sum())} valid speed samples available, fewer than "
                        f"the required {window.min_valid_speed_samples}"
                    ),
                ),
            ),
        )

    # min valid speed ignoring NaNs
    min_val = np.min(speeds[valid])
    # distance of that sample (first occurrence)
    idx_min = np.where(valid)[0][np.argmin(speeds[valid])]
    min_distance = distances[idx_min]
    if not np.isfinite(min_val):
        return CornerMinimumSpeedResult(
            corner_distance_m=window.marker_distance_m,
            lap_identity_fingerprint=_fingerprint(lap),
            min_speed=None,
            min_speed_distance=None,
            status=CornerMetricStatus.INCOMPLETE,
            units="km/h",
            reason="minimum valid speed is not finite",
        )

    return CornerMinimumSpeedResult(
        corner_distance_m=window.marker_distance_m,
        lap_identity_fingerprint=_fingerprint(lap),
        min_speed=float(min_val),
        min_speed_distance=float(min_distance),
        status=CornerMetricStatus.AVAILABLE,
        units="km/h",
        reason="minimum valid speed within the min-speed window",
    )


def exit_speed(
    lap: PreparedLap,
    window: CornerWindow,
    config: Any,
) -> CornerExitSpeedResult:
    """Interpolate speed at the defined exit distance, within the gap policy and
    without extrapolation. If the exit boundary lies beyond the lap's valid distance,
    the metric is unavailable.
    """

    exit_dist = window.exit_distance
    if exit_dist > lap.distance_m[-1] + 1e-9 or exit_dist < lap.distance_m[0] - 1e-9:
        return CornerExitSpeedResult(
            corner_distance_m=window.marker_distance_m,
            lap_identity_fingerprint=_fingerprint(lap),
            exit_distance=exit_dist,
            measurement=None,
            status=CornerMetricStatus.UNAVAILABLE,
            units="km/h",
            reason="exit boundary lies outside the lap's valid distance range",
        )

    speed, valid = interpolate_linear(
        lap.distance_m,
        lap.channels["Speed"],
        np.array([exit_dist], dtype="float64"),
        max_gap_for_window(config, window),
    )
    if not bool(valid[0]):
        return CornerExitSpeedResult(
            corner_distance_m=window.marker_distance_m,
            lap_identity_fingerprint=_fingerprint(lap),
            exit_distance=exit_dist,
            measurement=None,
            status=CornerMetricStatus.UNAVAILABLE,
            units="km/h",
            reason="speed unavailable at the exit boundary within the gap policy",
        )
    if not np.isfinite(speed[0]):
        return CornerExitSpeedResult(
            corner_distance_m=window.marker_distance_m,
            lap_identity_fingerprint=_fingerprint(lap),
            exit_distance=exit_dist,
            measurement=None,
            status=CornerMetricStatus.INCOMPLETE,
            units="km/h",
            reason="speed at the exit boundary is not finite",
        )

    return CornerExitSpeedResult(
        corner_distance_m=window.marker_distance_m,
        lap_identity_fingerprint=_fingerprint(lap),
        exit_distance=exit_dist,
        measurement=float(speed[0]),
        status=CornerMetricStatus.AVAILABLE,
        units="km/h",
        reason=f"interpolated speed at {exit_dist:.2f} m",
    )


def lap_length_m(lap: PreparedLap) -> float:
    return float(lap.distance_end_m - lap.distance_start_m)
