"""Read-only catalogue endpoints.

Every handler resolves a service, calls one service method and maps the result
through a serializer. No handler builds SQL, and no handler writes.
"""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Path, Query

from apextrace.api.dependencies import CatalogServiceDep, SessionServiceDep
from apextrace.api.serializers import (
    driver_page,
    event_page,
    lap_page,
    season_page,
    session_detail_schema,
    session_page,
)
from apextrace.models.enums import TelemetryStatus
from apextrace.schemas.catalog import (
    DriverSchema,
    EventSchema,
    LapSchema,
    SeasonSchema,
    SessionDetailSchema,
    SessionSchema,
)
from apextrace.schemas.common import ErrorResponse, Page

router = APIRouter()

DEFAULT_LIMIT = 50

LimitQuery = Annotated[
    int,
    Query(ge=1, le=200, description="Maximum number of items to return."),
]
OffsetQuery = Annotated[
    int,
    Query(ge=0, description="Number of matching items to skip."),
]
YearQuery = Annotated[
    int | None,
    Query(ge=1950, le=2100, description="Filter by season year."),
]
SeasonIdQuery = Annotated[
    int | None,
    Query(ge=1, description="Filter by season identifier."),
]
SessionIdPath = Annotated[
    int,
    Path(ge=1, description="Session identifier."),
]

Responses = dict[int | str, dict[str, Any]]

_NOT_FOUND: Responses = {404: {"model": ErrorResponse, "description": "Resource not found."}}
_INVALID: Responses = {422: {"model": ErrorResponse, "description": "Invalid request parameters."}}


@router.get(
    "/seasons",
    response_model=Page[SeasonSchema],
    summary="List seasons",
    responses={**_INVALID},
)
def list_seasons(
    service: CatalogServiceDep,
    limit: LimitQuery = DEFAULT_LIMIT,
    offset: OffsetQuery = 0,
) -> Page[SeasonSchema]:
    """Return seasons newest first."""

    return season_page(service.list_seasons(limit=limit, offset=offset))


@router.get(
    "/events",
    response_model=Page[EventSchema],
    summary="List events",
    responses={**_INVALID},
)
def list_events(
    service: CatalogServiceDep,
    year: YearQuery = None,
    season_id: SeasonIdQuery = None,
    limit: LimitQuery = DEFAULT_LIMIT,
    offset: OffsetQuery = 0,
) -> Page[EventSchema]:
    """Return events, newest season first and then by round number."""

    return event_page(
        service.list_events(
            year=year,
            season_id=season_id,
            limit=limit,
            offset=offset,
        )
    )


@router.get(
    "/sessions",
    response_model=Page[SessionSchema],
    summary="List sessions",
    responses={**_INVALID},
)
def list_sessions(
    service: CatalogServiceDep,
    year: YearQuery = None,
    event_id: Annotated[
        int | None,
        Query(ge=1, description="Filter by event identifier."),
    ] = None,
    session_code: Annotated[
        str | None,
        Query(min_length=1, max_length=8, description="Filter by session code, e.g. Q."),
    ] = None,
    limit: LimitQuery = DEFAULT_LIMIT,
    offset: OffsetQuery = 0,
) -> Page[SessionSchema]:
    """Return sessions with their driver and lap totals."""

    return session_page(
        service.list_sessions(
            event_id=event_id,
            year=year,
            session_code=session_code,
            limit=limit,
            offset=offset,
        )
    )


@router.get(
    "/sessions/{session_id}",
    response_model=SessionDetailSchema,
    summary="Get one session",
    responses={**_NOT_FOUND, **_INVALID},
)
def get_session(service: CatalogServiceDep, session_id: SessionIdPath) -> SessionDetailSchema:
    """Return one session with its event and season context."""

    return session_detail_schema(service.get_session(session_id))


@router.get(
    "/sessions/{session_id}/drivers",
    response_model=Page[DriverSchema],
    summary="List a session's drivers",
    responses={**_NOT_FOUND, **_INVALID},
)
def list_drivers(
    service: SessionServiceDep,
    session_id: SessionIdPath,
    limit: LimitQuery = DEFAULT_LIMIT,
    offset: OffsetQuery = 0,
) -> Page[DriverSchema]:
    """Return drivers ordered by numeric driver number."""

    return driver_page(service.list_drivers(session_id, limit=limit, offset=offset))


@router.get(
    "/sessions/{session_id}/laps",
    response_model=Page[LapSchema],
    summary="List a session's laps",
    responses={**_NOT_FOUND, **_INVALID},
)
def list_laps(
    service: SessionServiceDep,
    session_id: SessionIdPath,
    driver_number: Annotated[
        str | None,
        Query(min_length=1, max_length=8, description="Filter by driver number."),
    ] = None,
    telemetry_status: Annotated[
        TelemetryStatus | None,
        Query(description="Filter by telemetry availability."),
    ] = None,
    limit: LimitQuery = DEFAULT_LIMIT,
    offset: OffsetQuery = 0,
) -> Page[LapSchema]:
    """Return laps ordered by numeric driver number, then lap number."""

    return lap_page(
        service.list_laps(
            session_id,
            driver_number=driver_number,
            telemetry_status=telemetry_status,
            limit=limit,
            offset=offset,
        )
    )
