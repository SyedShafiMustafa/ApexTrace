"""Corner response contracts: circuit metadata, windows and optional lap metrics.

Every value here is produced by the Phase 3 corner engine from an offline marker
snapshot. The API chooses no window: it reports the engine's configured offsets
and the exact boundaries those offsets produce, so a response can be reproduced
from the documented configuration alone.
"""

from __future__ import annotations

from pydantic import BaseModel, Field

from apextrace.schemas.catalog import LapSchema
from apextrace.schemas.common import PageMeta, UtcDatetime, WarningSchema


class CornerCoordinateSchema(BaseModel):
    """The source's map coordinate for one marker, untransformed."""

    x: float = Field(description="Source marker X coordinate.", examples=[-569.6])
    y: float = Field(description="Source marker Y coordinate.", examples=[8153.7])


class DistanceSpanSchema(BaseModel):
    """A closed distance interval on the lap's own distance axis."""

    start_m: float = Field(description="Start of the interval in metres.")
    end_m: float = Field(description="End of the interval in metres.")


class CornerWindowConfigSchema(BaseModel):
    """The read-only window configuration the engine used."""

    algorithm: str = Field(
        description="Window algorithm identity.", examples=["corner-analysis-v1"]
    )
    version: str = Field(description="Window configuration version.", examples=["corner-window-v1"])
    source: str = Field(description="Where the marker distances came from.")
    approach_m: float = Field(description="Braking-search approach distance before the marker.")
    entry_before_marker_m: float = Field(description="Entry boundary offset before the marker.")
    min_speed_pre_marker_m: float = Field(description="Min-speed window start before the marker.")
    min_speed_post_marker_m: float = Field(description="Min-speed window end after the marker.")
    exit_after_marker_m: float = Field(description="Exit boundary offset after the marker.")
    max_gap_m: float = Field(description="Largest source gap the metrics may interpolate across.")
    min_valid_speed_samples: int = Field(description="Fewest valid speed samples a metric accepts.")


class CornerWindowSchema(BaseModel):
    """The exact distances one corner analysis uses."""

    algorithm: str = Field(description="Window algorithm identity.")
    version: str = Field(description="Window configuration version.")
    marker_distance_m: float = Field(description="Marker distance from the lap's start line.")
    entry_distance_m: float = Field(description="Entry boundary on the lap's distance axis.")
    exit_distance_m: float = Field(description="Exit boundary on the lap's distance axis.")
    min_speed_window: DistanceSpanSchema = Field(
        description="Distance interval the minimum speed uses."
    )
    braking_search_window: DistanceSpanSchema = Field(
        description="Distance interval searched for the first brake-on transition."
    )
    max_gap_m: float = Field(description="Largest source gap the metrics may interpolate across.")
    min_valid_speed_samples: int = Field(description="Fewest valid speed samples a metric accepts.")
    wraps_start_finish: bool = Field(
        description="Whether a boundary falls outside the lap and therefore wraps the start/finish."
    )
    lap_length_m: float | None = Field(
        default=None,
        description="Lap length used to resolve wrapping; null when no lap was supplied.",
    )
    wrapped_entry_distance_m: float | None = Field(
        default=None, description="Entry boundary after wrapping; null when no lap was supplied."
    )
    wrapped_exit_distance_m: float | None = Field(
        default=None, description="Exit boundary after wrapping; null when no lap was supplied."
    )


class CornerSchema(BaseModel):
    """One corner marker with the window its default configuration produces."""

    number: int = Field(description="Source corner number.", examples=[1])
    letter: str = Field(description="Source corner letter; empty when the source has none.")
    label: str = Field(description="Number and letter as the source writes them.", examples=["1"])
    source_index: int = Field(description="Position of the marker in the source sequence.")
    marker_distance_m: float = Field(description="Marker distance from the lap's start line.")
    coordinate: CornerCoordinateSchema = Field(description="Source map coordinate.")
    angle: float = Field(description="Source marker angle in degrees.")
    window: CornerWindowSchema = Field(description="Window boundaries for this corner.")


class ReferenceLapSchema(BaseModel):
    """The lap whose telemetry the snapshot's marker distances were measured on."""

    driver_number: str = Field(description="Driver number of the reference lap.")
    lap_number: int = Field(description="Lap number of the reference lap.")
    lap_time_seconds: float | None = Field(description="Reference lap time, when recorded.")


class CircuitSchema(BaseModel):
    """Circuit identity and provenance for the snapshot in use."""

    circuit_id: int = Field(description="Source circuit key.", examples=[39])
    circuit_name: str = Field(
        description="Circuit name as recorded by the source.", examples=["Monza"]
    )
    rotation: float = Field(description="Source map rotation in degrees.", examples=[95.0])
    corner_count: int = Field(description="Number of markers in the snapshot.", examples=[11])
    source: str = Field(description="Marker source identity.")
    fastf1_version: str = Field(description="FastF1 version that produced the snapshot.")
    generated_at: UtcDatetime = Field(description="When the snapshot was captured, in UTC.")
    reference_lap: ReferenceLapSchema | None = Field(
        default=None, description="Lap used to measure marker distances, when recorded."
    )


class CornerListResponse(BaseModel):
    """One page of a session's corner markers."""

    circuit: CircuitSchema = Field(description="Circuit identity for this session.")
    window_config: CornerWindowConfigSchema = Field(description="Window configuration in use.")
    items: list[CornerSchema] = Field(description="Corners in source order.")
    meta: PageMeta


class BrakingMetricSchema(BaseModel):
    """The first observed brake-on transition for one lap and corner."""

    distance_m: float | None = Field(description="Detected braking distance, or null.")
    status: str = Field(description="Engine status for this metric.", examples=["available"])
    reason: str = Field(description="Why the metric has this value or status.", examples=[""])
    warnings: list[WarningSchema] = Field(description="Data-quality observations for this metric.")


class SpeedMetricSchema(BaseModel):
    """A corner speed for one lap and corner."""

    speed_kmh: float | None = Field(description="Speed in km/h, or null when unavailable.")
    distance_m: float | None = Field(description="Distance the speed refers to, when meaningful.")
    status: str = Field(description="Engine status for this metric.", examples=["available"])
    reason: str = Field(description="Why the metric has this value or status.", examples=[""])
    warnings: list[WarningSchema] = Field(description="Data-quality observations for this metric.")


class CornerMetricsSchema(BaseModel):
    """The four corner metrics for one lap."""

    braking: BrakingMetricSchema = Field(description="Brake-on transition in the approach window.")
    entry_speed: SpeedMetricSchema = Field(description="Interpolated speed at the entry boundary.")
    min_speed: SpeedMetricSchema = Field(
        description="Lowest valid speed inside the min-speed window."
    )
    exit_speed: SpeedMetricSchema = Field(description="Interpolated speed at the exit boundary.")


class CornerDetailResponse(BaseModel):
    """One corner, its window and, optionally, metrics for one lap."""

    session_id: int = Field(description="Session the corner belongs to.")
    circuit: CircuitSchema = Field(description="Circuit identity for this session.")
    window_config: CornerWindowConfigSchema = Field(description="Window configuration in use.")
    corner: CornerSchema = Field(description="The requested corner.")
    lap: LapSchema | None = Field(
        default=None, description="The lap the metrics were computed for, when supplied."
    )
    metrics: CornerMetricsSchema | None = Field(
        default=None,
        description="Per-lap metrics; null unless both driver_number and lap_number were supplied.",
    )
    warnings: list[WarningSchema] = Field(
        description="Data-quality observations for this response."
    )
