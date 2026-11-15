"""Errors and integrity outcomes for telemetry storage."""

from __future__ import annotations

from enum import StrEnum


class TelemetryStorageError(Exception):
    """A telemetry file could not be written, read or safely located."""


class DatasetIntegrityError(TelemetryStorageError):
    """A stored file does not match the metadata recorded for it."""


class IntegrityStatus(StrEnum):
    """Outcome of verifying a stored dataset against its metadata."""

    OK = "ok"
    MISSING = "missing"
    UNREADABLE = "unreadable"
    SIZE_MISMATCH = "size_mismatch"
    CHECKSUM_MISMATCH = "checksum_mismatch"
    ROW_COUNT_MISMATCH = "row_count_mismatch"
