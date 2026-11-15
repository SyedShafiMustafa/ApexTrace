"""Exceptions for the analytics engine.

The analytics layer is self-contained: it defines its own hierarchy and does not
depend on a project-wide error module. Analytic failures are descriptive, not
data-corruption signals, and callers are expected to surface the reason rather
than substitute a value.
"""

from __future__ import annotations


class AnalyticsError(Exception):
    """A telemetry analytics operation failed."""


class AlignmentError(AnalyticsError):
    """Two laps could not be aligned to a common distance grid."""


class UnsupportedChannelError(AnalyticsError):
    """A channel has no documented resampling rule, so it cannot be aligned."""


class LapPreparationError(AnalyticsError):
    """A lap could not be prepared for comparison."""


class TelemetryLoadError(AnalyticsError):
    """A requested lap or dataset cannot be loaded from storage."""
