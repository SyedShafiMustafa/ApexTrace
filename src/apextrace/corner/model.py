"""Corner-window configuration and shared corner-analysis model.

The window is defined around the source marker distance and is fully configurable
so different corners (or different analytical intentions) can use different offsets
without scattering constants through the code. The configuration is versioned so a
change to the window definitions is distinguishable from previously generated
analytical results.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from enum import StrEnum

from apextrace.corner.errors import CornerWindowError


class CornerMetricStatus(StrEnum):
    """The outcome state of one corner metric."""

    DETECTED = "detected"
    AVAILABLE = "available"
    UNAVAILABLE = "unavailable"
    NOT_OBSERVED = "not_observed"
    INCOMPLETE = "incomplete"
    INVALID = "invalid"


@dataclass(frozen=True, slots=True)
class CornerWindowConfig:
    """Configurable analytical window around a corner marker.

    Default values: 60 m approach, 20 m before marker, 30 m after marker, 20 m exit
    offset, 40 m max gap, and 4 minimum valid speed samples. On the real 2022 Monza
    data, the smallest adjacent corner gap between markers is about 57 m (corners 4
    and 5), so the 60 m approach is chosen to avoid the next marker on the tightest
    corner. The defaults are documented as initial analytical windows, not universal
    corner definitions.
    """

    WINDOW_VERSION = "corner-window-v1"

    algorithm: str = "corner-analysis-v1"
    source: str = "FastF1_MultiViewer_markers"
    min_valid_speed_samples: int = 4
    max_gap_m: float = 40.0
    exit_after_marker_m: float = 20.0
    entry_before_marker_m: float = 20.0
    min_speed_post_marker_m: float = 30.0
    min_speed_pre_marker_m: float = 30.0
    approach_m: float = 60.0

    def __post_init__(self) -> None:
        for attr, value in (
            ("approach_m", self.approach_m),
            ("entry_before_marker_m", self.entry_before_marker_m),
            ("min_speed_pre_marker_m", self.min_speed_pre_marker_m),
            ("min_speed_post_marker_m", self.min_speed_post_marker_m),
            ("exit_after_marker_m", self.exit_after_marker_m),
            ("max_gap_m", self.max_gap_m),
        ):
            numeric = float(value)
            if not math.isfinite(numeric) or numeric <= 0:
                raise CornerWindowError(
                    f"{attr} must be a positive finite number, got {value}"
                )
        if self.min_valid_speed_samples < 1:
            raise CornerWindowError(
                f"min_valid_speed_samples must be >= 1, got {self.min_valid_speed_samples}"
            )

    def entry_distance(self, marker_distance_m: float) -> float:
        return marker_distance_m - self.entry_before_marker_m

    def exit_distance(self, marker_distance_m: float) -> float:
        return marker_distance_m + self.exit_after_marker_m

    def min_speed_window(self, marker_distance_m: float) -> tuple[float, float]:
        return (
            marker_distance_m - self.min_speed_pre_marker_m,
            marker_distance_m + self.min_speed_post_marker_m,
        )

    def braking_search_window(self, marker_distance_m: float) -> tuple[float, float]:
        return (
            marker_distance_m - self.approach_m,
            marker_distance_m,
        )

    def apply_start_finish_wrap(
        self, marker_distance_m: float, lap_length_m: float
    ) -> CornerWindow:
        return CornerWindow(
            marker_distance_m=marker_distance_m,
            entry_distance=self.entry_distance(marker_distance_m),
            exit_distance=self.exit_distance(marker_distance_m),
            min_speed_window=self.min_speed_window(marker_distance_m),
            braking_search_window=self.braking_search_window(marker_distance_m),
            lap_length_m=lap_length_m,
            max_gap_m=self.max_gap_m,
            min_valid_speed_samples=self.min_valid_speed_samples,
        )


@dataclass(frozen=True, slots=True)
class CornerWindow:
    """The exact distances used by one corner analysis."""

    marker_distance_m: float
    entry_distance: float
    exit_distance: float
    min_speed_window: tuple[float, float]
    braking_search_window: tuple[float, float]
    lap_length_m: float
    max_gap_m: float = 40.0
    min_valid_speed_samples: int = 4

    @property
    def max_speed_gap_m(self) -> float:
        return float(self.max_gap_m)

    def wrapping_entry_distance(self) -> float:
        return self.entry_distance % self.lap_length_m

    def wrapping_exit_distance(self) -> float:
        return self.exit_distance % self.lap_length_m


@dataclass(frozen=True, slots=True)
class CornerMetricWarning:
    """A data-quality observation attached to a corner metric."""

    code: str
    message: str


@dataclass(frozen=True, slots=True)
class CornerMetricResult:
    """One corner metric for one lap."""

    corner_distance_m: float
    lap_identity_fingerprint: tuple
    measurement: float | None = None
    status: CornerMetricStatus = CornerMetricStatus.UNAVAILABLE
    units: str = "m"
    reason: str = ""
    warnings: tuple[CornerMetricWarning, ...] = ()


@dataclass(frozen=True, slots=True)
class CornerEntrySpeedResult(CornerMetricResult):
    entry_distance: float = 0.0


@dataclass(frozen=True, slots=True)
class CornerMinimumSpeedResult(CornerMetricResult):
    min_speed_distance: float | None = None
    min_speed: float | None = None


@dataclass(frozen=True, slots=True)
class CornerExitSpeedResult(CornerMetricResult):
    exit_distance: float = 0.0


@dataclass(frozen=True, slots=True)
class CornerBrakingResult(CornerMetricResult):
    braking_distance: float | None = None


@dataclass(frozen=True, slots=True)
class CornerComparisonEntry:
    """One reference/target measure pair for a single corner metric."""

    reference: float | None
    target: float | None
    diff: float | None
    units: str
    reason: str = ""


@dataclass(frozen=True, slots=True)
class CornerResult:
    """The complete target/reference comparison for one corner.

    This is the canonical result contract shared by the comparison function and
    the corner-analysis service. It carries the window and algorithm provenance
    alongside every metric so a comparison can be reproduced.
    """

    session_id: int
    circuit_id: int
    circuit_name: str | None
    corner_distance_m: float
    corner_window: CornerWindow
    configuration_algorithm: str
    reference_lap_fingerprint: tuple
    target_lap_fingerprint: tuple
    braking_distance: CornerComparisonEntry
    entry_speed: CornerComparisonEntry
    min_speed: CornerComparisonEntry
    min_speed_location: CornerComparisonEntry
    exit_speed: CornerComparisonEntry
    reference_braking_status: CornerMetricStatus
    target_braking_status: CornerMetricStatus
    reference_entry_status: CornerMetricStatus
    target_entry_status: CornerMetricStatus
    reference_min_speed_status: CornerMetricStatus
    target_min_speed_status: CornerMetricStatus
    reference_exit_status: CornerMetricStatus
    target_exit_status: CornerMetricStatus
    reference_warnings: tuple[CornerMetricWarning, ...] = ()
    target_warnings: tuple[CornerMetricWarning, ...] = ()
    warnings: tuple[CornerMetricWarning, ...] = ()
