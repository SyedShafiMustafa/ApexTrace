"""Target/reference corner comparison.

Distance-aligned metrics for one corner are compared between a reference lap and a
target lap. Speed differences use ``target - reference``; a braking-distance
difference uses the same convention (positive means the target's detected braking
transition is farther along the circuit).

Nothing here re-implements alignment or interpolation; the existing Phase 2 engine
is reused to validate that both laps share a usable distance interval.
"""

from __future__ import annotations

from apextrace.analytics import alignment
from apextrace.analytics.alignment import AlignmentConfig
from apextrace.analytics.results import PreparedLap
from apextrace.corner.errors import (
    CornerComparisonError,
    CornerMetricError,
)
from apextrace.corner.metrics import (
    braking_point,
    entry_speed,
    exit_speed,
    min_speed,
)
from apextrace.corner.model import (
    CornerBrakingResult,
    CornerComparisonEntry,
    CornerMetricStatus,
    CornerMetricWarning,
    CornerResult,
    CornerWindow,
)


def _diff(
    reference: float | None,
    target: float | None,
    units: str,
) -> CornerComparisonEntry:
    if reference is None or target is None:
        return CornerComparisonEntry(
            reference=reference,
            target=target,
            diff=None,
            units=units,
            reason="one measure is unavailable",
        )
    return CornerComparisonEntry(
        reference=reference,
        target=target,
        diff=target - reference,
        units=units,
    )


def _fingerprint(lap: PreparedLap) -> tuple:
    return (
        lap.identity.lap_id,
        lap.identity.driver_number,
        lap.identity.lap_number,
    )


def _braking_or_unavailable(
    lap: PreparedLap,
    window: CornerWindow,
    configuration: AlignmentConfig,
) -> CornerBrakingResult:
    """Compute braking, converting a missing channel into an unavailable result."""

    try:
        return braking_point(lap, window, configuration)
    except CornerMetricError as exc:
        return CornerBrakingResult(
            corner_distance_m=window.marker_distance_m,
            lap_identity_fingerprint=_fingerprint(lap),
            braking_distance=None,
            status=CornerMetricStatus.UNAVAILABLE,
            units="m",
            reason=str(exc),
        )


def _side_warnings(
    braking: CornerBrakingResult,
    entry: object,
    minimum: object,
    exit_result: object,
) -> tuple[CornerMetricWarning, ...]:
    warnings = tuple(
        CornerMetricWarning(code=warning.code, message=warning.message)
        for metric in (braking, entry, minimum, exit_result)
        for warning in getattr(metric, "warnings", ())
    )
    if braking.status is not CornerMetricStatus.AVAILABLE:
        warnings += (
            CornerMetricWarning(
                code="corner_comparison_gap",
                message="braking point is not available for this lap",
            ),
        )
    return warnings


def compare_corner(
    reference: PreparedLap,
    target: PreparedLap,
    window: CornerWindow,
    corner_distance_m: float,
    circuit_id: int,
    circuit_name: str | None,
    configuration: AlignmentConfig,
) -> CornerResult:
    """Compare one configured corner across a reference and target lap.

    The reference is the first argument; the target is the second. The shared
    distance grid is built once to validate overlap and to record the alignment
    algorithm; each metric is then evaluated on the lap's own monotonic distance
    axis, which is the same axis the window boundaries refer to.
    """

    if window.lap_length_m <= 0:
        raise CornerComparisonError(
            "cannot determine a usable lap length from the corner window"
        )

    _, metadata = alignment.build_grid([reference, target], configuration)

    ref_braking = _braking_or_unavailable(reference, window, configuration)
    tgt_braking = _braking_or_unavailable(target, window, configuration)

    ref_entry = entry_speed(reference, window, configuration)
    tgt_entry = entry_speed(target, window, configuration)

    ref_min = min_speed(reference, window, configuration)
    tgt_min = min_speed(target, window, configuration)

    ref_exit = exit_speed(reference, window, configuration)
    tgt_exit = exit_speed(target, window, configuration)

    return CornerResult(
        session_id=reference.identity.session_id,
        circuit_id=circuit_id,
        circuit_name=circuit_name,
        corner_distance_m=corner_distance_m,
        corner_window=window,
        configuration_algorithm=metadata.algorithm,
        reference_lap_fingerprint=_fingerprint(reference),
        target_lap_fingerprint=_fingerprint(target),
        braking_distance=_diff(
            ref_braking.braking_distance,
            tgt_braking.braking_distance,
            "m",
        ),
        entry_speed=_diff(
            ref_entry.measurement,
            tgt_entry.measurement,
            "km/h",
        ),
        min_speed=_diff(
            ref_min.min_speed,
            tgt_min.min_speed,
            "km/h",
        ),
        min_speed_location=_diff(
            ref_min.min_speed_distance,
            tgt_min.min_speed_distance,
            "m",
        ),
        exit_speed=_diff(
            ref_exit.measurement,
            tgt_exit.measurement,
            "km/h",
        ),
        reference_braking_status=ref_braking.status,
        target_braking_status=tgt_braking.status,
        reference_entry_status=ref_entry.status,
        target_entry_status=tgt_entry.status,
        reference_min_speed_status=ref_min.status,
        target_min_speed_status=tgt_min.status,
        reference_exit_status=ref_exit.status,
        target_exit_status=tgt_exit.status,
        reference_warnings=_side_warnings(
            ref_braking,
            ref_entry,
            ref_min,
            ref_exit,
        ),
        target_warnings=_side_warnings(
            tgt_braking,
            tgt_entry,
            tgt_min,
            tgt_exit,
        ),
        warnings=(
            CornerMetricWarning(
                code="corner_comparison_gap"
                if (
                    ref_braking.status is not CornerMetricStatus.AVAILABLE
                    or tgt_braking.status is not CornerMetricStatus.AVAILABLE
                )
                else "corner_comparison_complete",
                message="corner metrics computed for both laps where available",
            ),
        ),
    )
