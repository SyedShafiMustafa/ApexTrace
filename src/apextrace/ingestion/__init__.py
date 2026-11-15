"""FastF1 ingestion pipeline: source boundary, validation and orchestration."""

from apextrace.ingestion.dto import DriverInfo, LapInfo, SessionMetadata, SessionSnapshot
from apextrace.ingestion.errors import (
    DatasetIntegrityError,
    DriverNotFoundError,
    IngestionAbortedError,
    IngestionError,
    SessionLoadError,
    SourceError,
    TelemetryUnavailableError,
    ValidationError,
)
from apextrace.ingestion.fastf1_client import FastF1Client, TelemetrySource
from apextrace.ingestion.service import IngestionReport, IngestionRequest, IngestionService

__all__ = [
    "DatasetIntegrityError",
    "DriverInfo",
    "DriverNotFoundError",
    "FastF1Client",
    "IngestionAbortedError",
    "IngestionError",
    "IngestionReport",
    "IngestionRequest",
    "IngestionService",
    "LapInfo",
    "SessionLoadError",
    "SessionMetadata",
    "SessionSnapshot",
    "SourceError",
    "TelemetrySource",
    "TelemetryUnavailableError",
    "ValidationError",
]
