"""Read-only corner endpoints.

Handlers are synchronous: the corner engine is CPU-bound, so FastAPI runs them in
its thread pool instead of on the event loop. Each handler resolves the corner
service, calls one method and serialises the result. Markers come from the
offline snapshot, so serving a request performs no network access and no writes.
"""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Path, Query

from apextrace.api.dependencies import CornerServiceDep
from apextrace.api.serializers import corner_detail_schema, corner_list_schema
from apextrace.schemas.common import ErrorResponse
from apextrace.schemas.corners import CornerDetailResponse, CornerListResponse

router = APIRouter()

DEFAULT_CORNER_LIMIT = 50
MAX_CORNER_LIMIT = 200

SessionIdPath = Annotated[int, Path(ge=1, description="Session identifier.")]
CornerNumberPath = Annotated[int, Path(ge=1, description="Source corner number.")]

LimitQuery = Annotated[
    int,
    Query(ge=1, le=MAX_CORNER_LIMIT, description="Maximum number of corners to return."),
]
OffsetQuery = Annotated[int, Query(ge=0, description="Number of corners to skip before this page.")]
CornerLetterQuery = Annotated[
    str,
    Query(
        max_length=1,
        description=(
            "Source corner letter, matched exactly and case-sensitively. Leave "
            "empty for a corner the source does not letter."
        ),
        examples=["A"],
    ),
]
DriverNumberQuery = Annotated[
    str | None,
    Query(
        min_length=1,
        max_length=8,
        description="Driver number for per-lap metrics; requires lap_number.",
    ),
]
LapNumberQuery = Annotated[
    int | None,
    Query(ge=1, description="Lap number for per-lap metrics; requires driver_number."),
]

Responses = dict[int | str, dict[str, Any]]

_NOT_FOUND: Responses = {404: {"model": ErrorResponse, "description": "Resource not found."}}
_INVALID: Responses = {422: {"model": ErrorResponse, "description": "Invalid request parameters."}}
_UNAVAILABLE: Responses = {
    503: {"model": ErrorResponse, "description": "Corner metadata cannot be read."}
}


@router.get(
    "/sessions/{session_id}/corners",
    response_model=CornerListResponse,
    summary="List a session's corners",
    responses={**_NOT_FOUND, **_UNAVAILABLE},
)
def list_corners(
    service: CornerServiceDep,
    session_id: SessionIdPath,
    limit: LimitQuery = DEFAULT_CORNER_LIMIT,
    offset: OffsetQuery = 0,
) -> CornerListResponse:
    """Return a page of a session's corner markers, in source order."""

    page = service.list_corners(session_id, limit=limit, offset=offset)
    return corner_list_schema(page)


@router.get(
    "/sessions/{session_id}/corners/{corner_number}",
    response_model=CornerDetailResponse,
    summary="Get one corner",
    responses={**_NOT_FOUND, **_INVALID, **_UNAVAILABLE},
)
def get_corner(
    service: CornerServiceDep,
    session_id: SessionIdPath,
    corner_number: CornerNumberPath,
    corner_letter: CornerLetterQuery = "",
    driver_number: DriverNumberQuery = None,
    lap_number: LapNumberQuery = None,
) -> CornerDetailResponse:
    """Return one corner, its window and optional metrics for one lap.

    Metrics are computed only when both ``driver_number`` and ``lap_number`` are
    supplied; supplying just one is rejected rather than guessed.
    """

    view = service.corner_detail(
        session_id,
        corner_number,
        corner_letter=corner_letter,
        driver_number=driver_number,
        lap_number=lap_number,
    )
    return corner_detail_schema(view)
