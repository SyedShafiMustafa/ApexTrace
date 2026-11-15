"""Read-only telemetry endpoints.

Handlers are synchronous: the analytics engine is CPU-bound, so FastAPI runs
them in its thread pool rather than blocking the event loop. Each handler
resolves the telemetry service, calls one method and serialises the result.
"""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Path, Query

from apextrace.analytics.channels import DEFAULT_OVERLAY_CHANNELS
from apextrace.api.dependencies import TelemetryServiceDep
from apextrace.api.serializers import (
    channel_registry_schema,
    comparison_schema,
    lap_telemetry_schema,
)
from apextrace.schemas.common import ErrorResponse
from apextrace.schemas.telemetry import (
    ChannelRegistryResponse,
    CompareResponse,
    LapTelemetryResponse,
)

router = APIRouter()

DEFAULT_SPACING_M = 5.0
DEFAULT_MAX_GAP_M = 50.0
DEFAULT_MAX_POINTS = 2000

SessionIdPath = Annotated[int, Path(ge=1, description="Session identifier.")]
LapIdPath = Annotated[int, Path(ge=1, description="Lap identifier.")]
SpacingQuery = Annotated[
    float,
    Query(ge=1.0, le=50.0, description="Distance-grid step in metres."),
]
MaxGapQuery = Annotated[
    float,
    Query(
        gt=0,
        le=500.0,
        description="Longest source gap, in metres, that interpolation may bridge.",
    ),
]
MaxPointsQuery = Annotated[
    int,
    Query(
        ge=100,
        le=10000,
        description=(
            "Maximum number of grid points. An oversized request is rejected "
            "with 422 rather than decimated."
        ),
    ),
]
ChannelsQuery = Annotated[
    list[str] | None,
    Query(
        description=(
            "Channel names, repeated or comma-separated. Defaults to the overlay "
            "selection; case-sensitive."
        ),
        examples=[["Speed", "Throttle"]],
    ),
]
VerifyQuery = Annotated[
    bool,
    Query(description="Re-check the stored dataset against its recorded checksum."),
]

Responses = dict[int | str, dict[str, Any]]

_NOT_FOUND: Responses = {404: {"model": ErrorResponse, "description": "Resource not found."}}
_INVALID: Responses = {422: {"model": ErrorResponse, "description": "Invalid request parameters."}}
_UNAVAILABLE: Responses = {
    503: {"model": ErrorResponse, "description": "Stored telemetry cannot be read."}
}


@router.get(
    "/telemetry/channels",
    response_model=ChannelRegistryResponse,
    summary="List telemetry channels",
)
def list_channels(service: TelemetryServiceDep) -> ChannelRegistryResponse:
    """Return every declared channel and its alignment contract."""

    return channel_registry_schema(service.channel_registry(), DEFAULT_OVERLAY_CHANNELS)


@router.get(
    "/sessions/{session_id}/laps/{lap_id}/telemetry",
    response_model=LapTelemetryResponse,
    summary="Get one lap's telemetry",
    responses={**_NOT_FOUND, **_INVALID, **_UNAVAILABLE},
)
def get_lap_telemetry(
    service: TelemetryServiceDep,
    session_id: SessionIdPath,
    lap_id: LapIdPath,
    channels: ChannelsQuery = None,
    spacing_m: SpacingQuery = DEFAULT_SPACING_M,
    max_gap_m: MaxGapQuery = DEFAULT_MAX_GAP_M,
    max_points: MaxPointsQuery = DEFAULT_MAX_POINTS,
    verify_integrity: VerifyQuery = False,
) -> LapTelemetryResponse:
    """Return one lap's channels and elapsed time on a distance grid."""

    view = service.lap_telemetry(
        session_id,
        lap_id,
        channels=channels,
        spacing_m=spacing_m,
        max_gap_m=max_gap_m,
        max_points=max_points,
        verify_integrity=verify_integrity,
    )
    return lap_telemetry_schema(view)


@router.get(
    "/telemetry/compare",
    response_model=CompareResponse,
    summary="Compare two laps",
    responses={**_NOT_FOUND, **_INVALID, **_UNAVAILABLE},
)
def compare_laps(
    service: TelemetryServiceDep,
    session_id: Annotated[int, Query(ge=1, description="Session identifier.")],
    reference_lap_id: Annotated[int, Query(ge=1, description="Reference lap identifier.")],
    target_lap_id: Annotated[int, Query(ge=1, description="Target lap identifier.")],
    channels: ChannelsQuery = None,
    spacing_m: SpacingQuery = DEFAULT_SPACING_M,
    max_gap_m: MaxGapQuery = DEFAULT_MAX_GAP_M,
    max_points: MaxPointsQuery = DEFAULT_MAX_POINTS,
    include_delta: Annotated[
        bool, Query(description="Include the signed elapsed-time delta.")
    ] = True,
    include_intervals: Annotated[
        bool,
        Query(description="Include gain/loss intervals; requires include_delta."),
    ] = True,
    verify_integrity: VerifyQuery = False,
) -> CompareResponse:
    """Overlay two laps from one session onto a shared distance grid."""

    view = service.compare(
        session_id,
        reference_lap_id,
        target_lap_id,
        channels=channels,
        spacing_m=spacing_m,
        max_gap_m=max_gap_m,
        max_points=max_points,
        include_delta=include_delta,
        include_intervals=include_intervals,
        verify_integrity=verify_integrity,
    )
    return comparison_schema(view)
