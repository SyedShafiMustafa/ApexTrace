"""Telemetry response contracts: channel registry, lap series and comparisons.

These schemas describe values produced by the Phase 2 analytics engine. They
carry the engine's validity mask as ``null`` entries: a grid point with no real
source value is never reported as ``0`` or as an extrapolated number.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from apextrace.schemas.catalog import LapSchema
from apextrace.schemas.common import AlignmentInfo, Provenance, WarningSchema


class ChannelSpecSchema(BaseModel):
    """One channel's declared contract."""

    name: str = Field(description="Channel name as stored.", examples=["Speed"])
    unit: str = Field(description="Unit of the channel's values.", examples=["km/h"])
    category: str = Field(description="Value category.", examples=["continuous"])
    resampling: str = Field(description="Resampling rule used for alignment.", examples=["linear"])
    description: str = Field(description="What the channel represents.")
    alignable: bool = Field(
        description="Whether the channel can be resampled onto a distance grid."
    )
    default_overlay: bool = Field(
        description="Whether the channel is part of the default overlay selection."
    )


class ChannelRegistryResponse(BaseModel):
    """The complete channel contract, as a document rather than a page."""

    channels: list[ChannelSpecSchema] = Field(description="Every declared channel.")
    default_channels: list[str] = Field(
        description="Channels returned when no explicit selection is requested."
    )
    alignable_count: int = Field(description="Number of channels that can be aligned.")


class ChannelSeriesSchema(BaseModel):
    """One channel resampled onto the response's distance grid."""

    name: str = Field(description="Channel name.", examples=["Speed"])
    unit: str = Field(description="Unit of the values.", examples=["km/h"])
    category: str = Field(description="Value category.", examples=["continuous"])
    values: list[float | None] = Field(
        description="One entry per grid point; ``null`` where no source value exists."
    )
    valid_count: int = Field(description="Number of grid points with a real value.")
    point_count: int = Field(description="Number of grid points in ``values``.")


class LapTelemetryResponse(BaseModel):
    """One lap's channels and elapsed time on a shared distance grid."""

    session_id: int = Field(description="Session the lap belongs to.")
    lap: LapSchema
    provenance: Provenance
    alignment: AlignmentInfo
    distance_m: list[float] = Field(description="Grid distance for every returned value.")
    elapsed_seconds: list[float | None] = Field(
        description="Lap-relative elapsed time per grid point; ``null`` where unknown."
    )
    channels: list[ChannelSeriesSchema]
    warnings: list[WarningSchema] = Field(
        default_factory=list, description="Data-quality observations from the engine."
    )


class CompareLapSchema(BaseModel):
    """One side of a comparison, aligned onto the shared grid."""

    role: Literal["reference", "target"] = Field(description="Which side this lap is.")
    channels: list[ChannelSeriesSchema]


class DeltaSeriesSchema(BaseModel):
    """Target-minus-reference elapsed time at every shared grid point."""

    sign_convention: str = Field(
        description=(
            "delta_seconds = target_elapsed_seconds - reference_elapsed_seconds; "
            "positive means the target is behind."
        )
    )
    values: list[float | None] = Field(
        description="Signed seconds per grid point; ``null`` where either side is unknown."
    )
    valid_count: int = Field(description="Grid points with a delta.")
    point_count: int = Field(description="Grid points in the shared grid.")


class IntervalSchema(BaseModel):
    """One distance interval classified as gaining, losing or neutral."""

    start_m: float
    end_m: float
    distance_m: float
    start_delta_seconds: float
    end_delta_seconds: float
    net_change_seconds: float
    classification: str = Field(description="gaining, losing or neutral.")
    point_count: int


class GainLossConfigSchema(BaseModel):
    """Thresholds that decided which intervals are reported."""

    noise_seconds: float
    min_delta_seconds: float
    min_interval_distance_m: float


class IntervalsSchema(BaseModel):
    """Classified gain/loss intervals with the thresholds that produced them."""

    config: GainLossConfigSchema
    net_change_seconds: float
    intervals: list[IntervalSchema]


class CompareResponse(BaseModel):
    """Two laps overlaid on one grid, with the delta and its intervals."""

    session_id: int
    reference: LapSchema
    target: LapSchema
    reference_provenance: Provenance
    target_provenance: Provenance
    alignment: AlignmentInfo
    distance_m: list[float]
    laps: list[CompareLapSchema]
    delta: DeltaSeriesSchema | None = Field(description="Absent only when the caller disabled it.")
    intervals: IntervalsSchema | None = Field(
        description="Absent only when the caller disabled it."
    )
    warnings: list[WarningSchema] = Field(default_factory=list)
