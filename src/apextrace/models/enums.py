"""Enumerations shared by the metadata schema and ingestion pipeline."""

from enum import StrEnum


class TelemetryStatus(StrEnum):
    """Per-lap telemetry availability after an ingestion attempt."""

    PENDING = "pending"
    AVAILABLE = "available"
    UNAVAILABLE = "unavailable"
    FAILED = "failed"


class IngestionStatus(StrEnum):
    """Lifecycle of a single ingestion run."""

    RUNNING = "running"
    COMPLETED = "completed"
    PARTIAL = "partial"
    FAILED = "failed"


class SessionIngestionStatus(StrEnum):
    """Aggregate ingestion state recorded on a session."""

    PENDING = "pending"
    COMPLETED = "completed"
    PARTIAL = "partial"
