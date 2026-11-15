"""Shared HTTP contracts: pagination, timestamps and the error envelope."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Annotated, Any, Generic, TypeVar

from pydantic import BaseModel, Field, PlainSerializer

ItemT = TypeVar("ItemT")


def utc_isoformat(value: datetime) -> str:
    """Render a datetime as UTC with an explicit ``Z`` suffix.

    SQLite hands back naive datetimes even though ingestion stores UTC. The API
    therefore treats a naive value as UTC rather than guessing a local zone, and
    normalises aware values into UTC before formatting.
    """

    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    return value.astimezone(UTC).isoformat().replace("+00:00", "Z")


#: A datetime serialised as UTC with an explicit ``Z``; naive input means UTC.
UtcDatetime = Annotated[
    datetime,
    PlainSerializer(utc_isoformat, return_type=str, when_used="json"),
]


class PageMeta(BaseModel):
    """Pagination metadata returned with every list response."""

    limit: int = Field(
        description="Maximum number of items requested for this page.", examples=[50]
    )
    offset: int = Field(
        description="Number of matching items skipped before this page.", examples=[0]
    )
    total: int = Field(description="Total number of items matching the query.", examples=[260])
    returned: int = Field(description="Number of items present in this response.", examples=[50])


class Page(BaseModel, Generic[ItemT]):
    """One bounded page of results."""

    items: list[ItemT] = Field(description="Items in this page, in the documented order.")
    meta: PageMeta


class ErrorDetail(BaseModel):
    """Machine-readable description of one failure."""

    code: str = Field(description="Stable error code.", examples=["SESSION_NOT_FOUND"])
    message: str = Field(
        description="Human-readable explanation safe to show to a client.",
        examples=["The requested session was not found."],
    )
    details: dict[str, Any] = Field(
        default_factory=dict,
        description="Optional structured context; never contains paths, SQL or tracebacks.",
    )


class ErrorResponse(BaseModel):
    """The single error envelope used by every failing endpoint."""

    error: ErrorDetail


class WarningSchema(BaseModel):
    """A data-quality observation attached to an analytics result."""

    code: str = Field(description="Stable warning code.", examples=["channel_unavailable"])
    message: str = Field(description="Human-readable explanation of the data-quality observation.")


class Provenance(BaseModel):
    """The stored telemetry artefact a response was computed from.

    The storage-relative path is deliberately not exposed; ``dataset_id`` and
    ``checksum`` identify the artefact without revealing server layout.
    """

    dataset_id: int = Field(description="Telemetry dataset record identifier.")
    row_count: int = Field(description="Rows stored in the dataset.", examples=[1287])
    columns: list[str] = Field(description="Columns present in the dataset.")
    storage_schema_version: int = Field(description="On-disk schema version.", examples=[1])
    checksum: str = Field(description="SHA-256 recorded for the dataset file.")
    fastf1_version: str = Field(description="FastF1 version recorded at ingestion.")


class AlignmentInfo(BaseModel):
    """The shared distance grid a response was resampled onto."""

    algorithm: str = Field(
        description="Alignment algorithm identity.", examples=["distance-grid-v1"]
    )
    spacing_m: float = Field(description="Grid step in metres.", examples=[5.0])
    start_m: float = Field(description="First grid distance in metres.")
    end_m: float = Field(description="Last grid distance in metres.")
    point_count: int = Field(description="Number of grid points returned.")
    max_gap_m: float = Field(description="Largest source gap bridged by interpolation.")
    lap_count: int = Field(description="Laps aligned onto this grid.", examples=[1])
