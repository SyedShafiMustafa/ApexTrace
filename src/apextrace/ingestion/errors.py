"""Errors raised by the ingestion boundary and orchestration layer."""

from __future__ import annotations


class IngestionError(Exception):
    """Base class for every ingestion failure ApexTrace reports to a caller."""


class SourceError(IngestionError):
    """The upstream FastF1 source could not provide the requested data."""


class SessionLoadError(SourceError):
    """A session could not be located or loaded."""


class DriverNotFoundError(SourceError):
    """The requested driver is not present in the loaded session."""


class TelemetryUnavailableError(SourceError):
    """FastF1 has no telemetry for a specific lap."""


class ValidationError(IngestionError):
    """Data failed validation and must not be persisted."""


class DatasetIntegrityError(IngestionError):
    """A stored dataset exists but cannot be trusted."""


class IngestionAbortedError(IngestionError):
    """The run stopped before it could complete."""
