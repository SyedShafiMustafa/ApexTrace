"""Corner-analysis error hierarchy.

Every error here is an analytics failure, not a data-corruption signal: the
caller should display the reason rather than substitute a value.
"""

from __future__ import annotations


class CornerError(Exception):
    """Base class for deterministic corner-analysis failures."""


class CircuitMetadataError(CornerError):
    """Circuit or corner metadata could not be retrieved or validated."""


class CircuitLayoutMismatch(CornerError):
    """The session's circuit layout differs from the metadata used for analysis."""


class CornerSelectionError(CornerError):
    """A requested corner cannot be selected for the current context."""


class CornerMetricError(CornerError):
    """A corner metric could not be computed for the given data and configuration.

    ``reason`` is a stable machine-readable code; it is appended to the message so
    callers that only inspect ``str(exc)`` still see the cause.
    """

    def __init__(self, message: str, *, reason: str = "") -> None:
        self.reason = reason
        super().__init__(f"{message} ({reason})" if reason else message)


class MetricUnavailable(CornerMetricError):
    """A requested metric is unavailable because the required data is missing."""


class MetricNotObserved(CornerMetricError):
    """A requested transition could not be observed in the defined search window."""


class MetricIncomplete(CornerMetricError):
    """A metric was computed but the result is incomplete or provisional."""


class MetricInvalid(CornerMetricError):
    """A metric is invalid because the underlying data fails its own rules."""


class CornerResultError(CornerError):
    """A corner result could not be assembled from its metric components."""


class CornerWindowError(CornerError):
    """A corner-window configuration is invalid or incompatible with the data."""


class CornerComparisonError(CornerError):
    """A target/reference corner comparison failed."""


class CornerComparisonMissing(CornerComparisonError):
    """A corner comparison is incomplete because at least one metric is missing."""
