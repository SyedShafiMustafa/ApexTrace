"""Errors raised by the application service layer.

Services describe *what* went wrong in domain terms. Turning that into an HTTP
status code and a JSON error envelope is the API layer's job, which keeps the
services usable from tests, scripts and future consumers that are not HTTP.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any


class ServiceError(Exception):
    """Base class for application service failures."""


class ResourceNotFound(ServiceError):
    """A requested catalogue resource does not exist.

    ``resource`` is a stable lowercase noun (``"session"``, ``"lap"``) that the
    API layer maps to an error code. ``identifier`` is the requested value and is
    only echoed in a safe, structured form. ``details`` is merged into the error
    envelope when a request needs to say *which* of several resources was missing.
    """

    def __init__(
        self,
        resource: str,
        identifier: Any,
        message: str | None = None,
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        self.resource = resource
        self.identifier = identifier
        self.details = details or {}
        super().__init__(message or f"{resource} {identifier!r} was not found")


class InvalidParameter(ServiceError):
    """A parameter is syntactically acceptable but semantically unusable.

    Carries ``location`` so the API can render the same ``details.errors`` shape
    the request-validation handler already produces.
    """

    def __init__(self, location: str, message: str) -> None:
        self.location = location
        self.message = message
        super().__init__(message)


class UnsupportedChannelRequest(ServiceError):
    """One or more requested channels are unknown or cannot be grid-aligned."""

    def __init__(self, unsupported: Sequence[str], alignable: Sequence[str]) -> None:
        self.unsupported = list(unsupported)
        self.alignable = list(alignable)
        super().__init__("Unsupported telemetry channel(s): " + ", ".join(self.unsupported))


class TelemetryUnavailable(ServiceError):
    """A lap has a registered dataset that cannot currently be read.

    This is a server-side storage problem, not a client error: the request was
    valid and the dataset is supposed to exist.
    """

    def __init__(self, lap_id: int, *, role: str | None = None) -> None:
        self.lap_id = lap_id
        self.role = role
        super().__init__(f"Telemetry for lap {lap_id} cannot be read")


class TelemetryUnusable(ServiceError):
    """Stored telemetry exists but cannot answer the requested analysis."""

    def __init__(self, reason: str, *, lap_id: int | None = None, role: str | None = None) -> None:
        self.reason = reason
        self.lap_id = lap_id
        self.role = role
        super().__init__(reason)


class CornerMetadataUnavailable(ServiceError):
    """No usable corner-marker snapshot exists for a session.

    ``reason`` is ``"missing"`` when no snapshot was published for the session's
    championship identity and ``"invalid"`` when one exists but fails validation.
    The location of the snapshot is never part of the message.
    """

    def __init__(
        self,
        *,
        year: int,
        round_number: int,
        session_code: str,
        reason: str,
    ) -> None:
        self.year = year
        self.round_number = round_number
        self.session_code = session_code
        self.reason = reason
        super().__init__(
            f"Corner metadata for {year} round {round_number} {session_code} is {reason}"
        )


class CornerNotFound(ServiceError):
    """The requested corner identity does not exist on this circuit."""

    def __init__(self, corner_number: int, corner_letter: str = "") -> None:
        self.corner_number = corner_number
        self.corner_letter = corner_letter
        super().__init__(f"Corner {corner_number}{corner_letter} was not found")


class OversizedRequest(ServiceError):
    """The response grid would exceed the requested point limit.

    The service refuses to decimate: the caller is told the grid size and either
    the smallest spacing that would fit, or -- when no permitted spacing fits --
    the point limit that would.
    """

    def __init__(
        self,
        *,
        point_count: int,
        max_points: int,
        span_m: float,
        minimum_spacing_m: float,
        required_max_points: int | None = None,
        message: str | None = None,
    ) -> None:
        self.point_count = point_count
        self.max_points = max_points
        self.span_m = span_m
        self.minimum_spacing_m = minimum_spacing_m
        self.required_max_points = required_max_points
        self.message = message or (
            f"Grid of {point_count} points exceeds the limit of {max_points}"
        )
        super().__init__(self.message)
