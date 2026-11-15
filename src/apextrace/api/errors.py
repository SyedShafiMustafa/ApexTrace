"""The single JSON error envelope and the handlers that produce it.

Every failure leaves the API as ``{"error": {"code", "message", "details"}}``.
Messages are written for clients: no tracebacks, filesystem paths, SQL text or
internal exception strings are ever placed in a response.
"""

from __future__ import annotations

import logging
from enum import StrEnum
from http import HTTPStatus
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from apextrace.services.errors import (
    CornerMetadataUnavailable,
    CornerNotFound,
    InvalidParameter,
    OversizedRequest,
    ResourceNotFound,
    TelemetryUnavailable,
    TelemetryUnusable,
    UnsupportedChannelRequest,
)

logger = logging.getLogger(__name__)


class ErrorCode(StrEnum):
    """Stable error codes clients may branch on."""

    INVALID_PARAMETER = "INVALID_PARAMETER"
    NOT_FOUND = "NOT_FOUND"
    METHOD_NOT_ALLOWED = "METHOD_NOT_ALLOWED"
    SESSION_NOT_FOUND = "SESSION_NOT_FOUND"
    LAP_NOT_FOUND = "LAP_NOT_FOUND"
    TELEMETRY_NOT_FOUND = "TELEMETRY_NOT_FOUND"
    TELEMETRY_UNAVAILABLE = "TELEMETRY_UNAVAILABLE"
    TELEMETRY_INSUFFICIENT = "TELEMETRY_INSUFFICIENT"
    TELEMETRY_TOO_LARGE = "TELEMETRY_TOO_LARGE"
    UNSUPPORTED_CHANNEL = "UNSUPPORTED_CHANNEL"
    CORNER_NOT_FOUND = "CORNER_NOT_FOUND"
    CORNER_METADATA_UNAVAILABLE = "CORNER_METADATA_UNAVAILABLE"
    HTTP_ERROR = "HTTP_ERROR"
    INTERNAL_ERROR = "INTERNAL_ERROR"


class ApiError(Exception):
    """An error that already knows its status code and envelope contents."""

    def __init__(
        self,
        code: ErrorCode,
        message: str,
        *,
        status_code: int,
        details: dict[str, Any] | None = None,
    ) -> None:
        self.code = code
        self.message = message
        self.status_code = status_code
        self.details = details or {}
        super().__init__(message)


_RESOURCE_CODES: dict[str, ErrorCode] = {
    "session": ErrorCode.SESSION_NOT_FOUND,
    "lap": ErrorCode.LAP_NOT_FOUND,
    "telemetry": ErrorCode.TELEMETRY_NOT_FOUND,
}

_RESOURCE_MESSAGES: dict[str, str] = {
    "session": "The requested session was not found.",
    "lap": "The requested lap was not found.",
    "telemetry": "No telemetry dataset is registered for this lap.",
}


def _envelope(
    code: str,
    message: str,
    details: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return {"error": {"code": code, "message": message, "details": details or {}}}


def _json(
    status_code: int,
    code: ErrorCode,
    message: str,
    details: dict[str, Any] | None = None,
) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content=_envelope(code.value, message, details),
    )


async def api_error_handler(request: Request, exc: ApiError) -> JSONResponse:
    """Render an :class:`ApiError` exactly as declared."""

    return _json(exc.status_code, exc.code, exc.message, exc.details)


async def resource_not_found_handler(request: Request, exc: ResourceNotFound) -> JSONResponse:
    """Map a service ``ResourceNotFound`` onto a 404 envelope."""

    code = _RESOURCE_CODES.get(exc.resource, ErrorCode.NOT_FOUND)
    message = _RESOURCE_MESSAGES.get(exc.resource, "The requested resource was not found.")
    return _json(HTTPStatus.NOT_FOUND, code, message, exc.details)


async def invalid_parameter_handler(request: Request, exc: InvalidParameter) -> JSONResponse:
    """Map a service-level parameter failure onto the validation envelope."""

    return _json(
        HTTPStatus.UNPROCESSABLE_ENTITY,
        ErrorCode.INVALID_PARAMETER,
        "One or more request parameters are invalid.",
        {
            "errors": [
                {
                    "location": exc.location,
                    "message": exc.message,
                    "type": "value_error",
                }
            ]
        },
    )


async def unsupported_channel_handler(
    request: Request, exc: UnsupportedChannelRequest
) -> JSONResponse:
    """Report channels that are unknown or cannot be resampled."""

    return _json(
        HTTPStatus.UNPROCESSABLE_ENTITY,
        ErrorCode.UNSUPPORTED_CHANNEL,
        "One or more requested telemetry channels cannot be aligned.",
        {"unsupported": exc.unsupported, "alignable": exc.alignable},
    )


async def telemetry_unavailable_handler(
    request: Request, exc: TelemetryUnavailable
) -> JSONResponse:
    """Report an unreadable stored dataset without leaking its location."""

    details: dict[str, Any] = {"lap_id": exc.lap_id}
    if exc.role is not None:
        details["role"] = exc.role
    return _json(
        HTTPStatus.SERVICE_UNAVAILABLE,
        ErrorCode.TELEMETRY_UNAVAILABLE,
        "Telemetry for this lap cannot be read.",
        details,
    )


async def telemetry_unusable_handler(request: Request, exc: TelemetryUnusable) -> JSONResponse:
    """Report stored telemetry that cannot answer the requested analysis."""

    details: dict[str, Any] = {"reason": exc.reason}
    if exc.lap_id is not None:
        details["lap_id"] = exc.lap_id
    if exc.role is not None:
        details["role"] = exc.role
    return _json(
        HTTPStatus.UNPROCESSABLE_ENTITY,
        ErrorCode.TELEMETRY_INSUFFICIENT,
        "The stored telemetry cannot answer this request.",
        details,
    )


async def oversized_request_handler(request: Request, exc: OversizedRequest) -> JSONResponse:
    """Refuse to decimate: report the size and the spacing that would fit."""

    details: dict[str, Any] = {
        "point_count": exc.point_count,
        "max_points": exc.max_points,
        "span_m": exc.span_m,
        "minimum_spacing_m": exc.minimum_spacing_m,
    }
    if exc.required_max_points is not None:
        details["required_max_points"] = exc.required_max_points
    return _json(
        HTTPStatus.UNPROCESSABLE_ENTITY,
        ErrorCode.TELEMETRY_TOO_LARGE,
        exc.message,
        details,
    )


async def corner_not_found_handler(request: Request, exc: CornerNotFound) -> JSONResponse:
    """Report an unknown corner identity on a circuit that was found."""

    details: dict[str, Any] = {"corner_number": exc.corner_number}
    if exc.corner_letter:
        details["corner_letter"] = exc.corner_letter
    return _json(
        HTTPStatus.NOT_FOUND,
        ErrorCode.CORNER_NOT_FOUND,
        "The requested corner was not found on this circuit.",
        details,
    )


async def corner_metadata_unavailable_handler(
    request: Request, exc: CornerMetadataUnavailable
) -> JSONResponse:
    """Report a missing or unusable corner snapshot without exposing its location."""

    return _json(
        HTTPStatus.SERVICE_UNAVAILABLE,
        ErrorCode.CORNER_METADATA_UNAVAILABLE,
        "Corner metadata is not available for this session.",
        {
            "year": exc.year,
            "round_number": exc.round_number,
            "session_code": exc.session_code,
            "reason": exc.reason,
        },
    )


async def validation_error_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    """Report invalid parameters without echoing raw request content."""

    errors = [
        {
            "location": ".".join(str(part) for part in error.get("loc", ())),
            "message": error.get("msg", "invalid value"),
            "type": error.get("type", "value_error"),
        }
        for error in exc.errors()
    ]
    return _json(
        HTTPStatus.UNPROCESSABLE_ENTITY,
        ErrorCode.INVALID_PARAMETER,
        "One or more request parameters are invalid.",
        {"errors": errors},
    )


async def http_exception_handler(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    """Give framework-raised HTTP errors the same envelope."""

    if exc.status_code == HTTPStatus.NOT_FOUND:
        return _json(
            HTTPStatus.NOT_FOUND, ErrorCode.NOT_FOUND, "The requested resource was not found."
        )
    if exc.status_code == HTTPStatus.METHOD_NOT_ALLOWED:
        return _json(
            HTTPStatus.METHOD_NOT_ALLOWED,
            ErrorCode.METHOD_NOT_ALLOWED,
            "This method is not allowed for the requested resource.",
        )
    try:
        phrase = HTTPStatus(exc.status_code).phrase
    except ValueError:
        phrase = "HTTP error"
    return _json(exc.status_code, ErrorCode.HTTP_ERROR, phrase)


async def unhandled_error_handler(request: Request, exc: Exception) -> JSONResponse:
    """Log the failure and return a generic message instead of internals."""

    logger.exception("Unhandled API error")
    return _json(
        HTTPStatus.INTERNAL_SERVER_ERROR,
        ErrorCode.INTERNAL_ERROR,
        "An unexpected error occurred.",
    )


def register_error_handlers(application: FastAPI) -> None:
    """Install every handler on ``application``."""

    application.add_exception_handler(ApiError, api_error_handler)  # type: ignore[arg-type]
    application.add_exception_handler(ResourceNotFound, resource_not_found_handler)  # type: ignore[arg-type]
    application.add_exception_handler(InvalidParameter, invalid_parameter_handler)  # type: ignore[arg-type]
    application.add_exception_handler(UnsupportedChannelRequest, unsupported_channel_handler)  # type: ignore[arg-type]
    application.add_exception_handler(CornerNotFound, corner_not_found_handler)  # type: ignore[arg-type]
    application.add_exception_handler(
        CornerMetadataUnavailable,
        corner_metadata_unavailable_handler,  # type: ignore[arg-type]
    )
    application.add_exception_handler(TelemetryUnavailable, telemetry_unavailable_handler)  # type: ignore[arg-type]
    application.add_exception_handler(TelemetryUnusable, telemetry_unusable_handler)  # type: ignore[arg-type]
    application.add_exception_handler(OversizedRequest, oversized_request_handler)  # type: ignore[arg-type]
    application.add_exception_handler(RequestValidationError, validation_error_handler)  # type: ignore[arg-type]
    application.add_exception_handler(StarletteHTTPException, http_exception_handler)  # type: ignore[arg-type]
    application.add_exception_handler(Exception, unhandled_error_handler)
