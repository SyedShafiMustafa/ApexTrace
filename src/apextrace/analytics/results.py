"""Typed result contracts for the analytics layer.

These dataclasses are deliberately independent of FastAPI and of any charting
library: Phase 4 converts them into response schemas, and the dashboard receives
their serialised form, without either layer re-running the mathematics.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum

import numpy as np

from apextrace.analytics.channels import ChannelCategory

#: Bumped when the alignment mathematics changes in a way that alters results.
ALIGNMENT_ALGORITHM = "distance-grid-v1"


@dataclass(frozen=True, slots=True)
class AnalysisWarning:
    """A data-quality observation attached to a result."""

    code: str
    message: str


@dataclass(frozen=True, slots=True)
class LapIdentity:
    """Everything needed to name and trace the compared lap."""

    lap_id: int
    session_id: int
    driver_number: str
    driver_abbreviation: str
    lap_number: int
    lap_time_seconds: float | None
    relative_path: str
    lap_start_time_seconds: float | None = None

    @property
    def label(self) -> str:
        return f"{self.driver_abbreviation} lap {self.lap_number}"


@dataclass(frozen=True, slots=True)
class PreparedLap:
    """One lap normalised to a chronological, monotonic distance series.

    ``elapsed_seconds`` is lap-relative; ``distance_m`` is cumulative metres.
    ``channels`` holds only alignable channels, as float arrays (booleans appear
    as 0.0/1.0 and discrete states as their exact source values).
    """

    identity: LapIdentity
    elapsed_seconds: np.ndarray
    distance_m: np.ndarray
    channels: Mapping[str, np.ndarray]
    distance_source: str
    time_source: str
    warnings: tuple[AnalysisWarning, ...]
    sample_count: int

    @property
    def distance_start_m(self) -> float:
        return float(self.distance_m[0])

    @property
    def distance_end_m(self) -> float:
        return float(self.distance_m[-1])


@dataclass(frozen=True, slots=True)
class AlignmentMetadata:
    """How a shared distance grid was produced; carried with every result."""

    spacing_m: float
    start_m: float
    end_m: float
    point_count: int
    max_gap_m: float
    lap_count: int
    algorithm: str = ALIGNMENT_ALGORITHM


@dataclass(frozen=True, slots=True)
class AlignedChannel:
    """One channel resampled onto the shared distance grid.

    ``valid`` marks grid points where a real source value (or an interpolation
    between acceptably close neighbours) existed. Invalid points are ``NaN`` and
    are never extrapolated values.
    """

    name: str
    unit: str
    category: ChannelCategory
    values: np.ndarray
    valid: np.ndarray


@dataclass(frozen=True, slots=True)
class AlignedLap:
    """One lap aligned to the shared grid, with per-channel validity."""

    identity: LapIdentity
    channels: Mapping[str, AlignedChannel]

    def channel(self, name: str) -> AlignedChannel:
        try:
            return self.channels[name]
        except KeyError:
            raise KeyError(f"Lap {self.identity.label} has no aligned channel {name!r}") from None


@dataclass(frozen=True, slots=True)
class OverlayResult:
    """Multi-lap, multi-channel overlay on one shared distance axis."""

    reference: LapIdentity
    laps: tuple[AlignedLap, ...]
    distance_m: np.ndarray
    channels: tuple[str, ...]
    metadata: AlignmentMetadata
    warnings: tuple[AnalysisWarning, ...]


@dataclass(frozen=True, slots=True)
class DeltaResult:
    """Target-versus-reference elapsed-time difference on the shared grid.

    Sign convention, fixed for the whole platform::

        delta_seconds = target_elapsed - reference_elapsed

    Positive means the target is behind the reference at that distance.
    """

    reference: LapIdentity
    target: LapIdentity
    distance_m: np.ndarray
    reference_elapsed_seconds: np.ndarray
    target_elapsed_seconds: np.ndarray
    delta_seconds: np.ndarray
    valid: np.ndarray
    metadata: AlignmentMetadata
    warnings: tuple[AnalysisWarning, ...]

    @property
    def has_delta(self) -> bool:
        return bool(np.any(self.valid))


class IntervalClassification(StrEnum):
    GAINING = "gaining"
    LOSING = "losing"
    NEUTRAL = "neutral"


@dataclass(frozen=True, slots=True)
class GainLossInterval:
    """A contiguous distance range over which the delta moved one way."""

    start_m: float
    end_m: float
    start_delta_seconds: float
    end_delta_seconds: float
    net_change_seconds: float
    classification: IntervalClassification
    point_count: int

    @property
    def distance_m(self) -> float:
        return self.end_m - self.start_m


@dataclass(frozen=True, slots=True)
class GainLossConfig:
    """Thresholds that decide what counts as a meaningful change.

    ``noise_seconds`` is the per-step deadband: smaller steps are treated as
    unchanged. ``min_delta_seconds`` is the net change a run must accumulate to
    be called gaining or losing. ``min_interval_distance_m`` merges runs too
    short to be worth reporting into their neighbour.

    Defaults were measured on the real 2022 Monza comparison (LEC vs VER):
    10 m / 0.01 s produced 113 fragments, while 50 m / 0.02 s produced 26
    intervals (15 significant, median 175 m) with an identical net delta. A
    corner-scale interval is roughly 50-150 m, so the latter is the useful
    default. Intervals separated by a data gap are never merged across it.
    """

    noise_seconds: float = 0.0005
    min_delta_seconds: float = 0.02
    min_interval_distance_m: float = 50.0

    def __post_init__(self) -> None:
        if self.noise_seconds < 0:
            raise ValueError("noise_seconds must be >= 0")
        if self.min_delta_seconds < 0:
            raise ValueError("min_delta_seconds must be >= 0")
        if self.min_interval_distance_m <= 0:
            raise ValueError("min_interval_distance_m must be > 0")


@dataclass(frozen=True, slots=True)
class GainLossResult:
    """Classified delta intervals plus the thresholds that produced them."""

    intervals: tuple[GainLossInterval, ...]
    config: GainLossConfig
    net_change_seconds: float
    warnings: tuple[AnalysisWarning, ...] = ()
