"""Corner intelligence (Phase 3).

Corner analysis uses FastF1 circuit metadata and ApexTrace's existing distance-
aligned telemetry engine to compare how two drivers execute the same corner.

It is deliberately independent of FastAPI and of any charting library. Phase 4
converts the typed results into HTTP response schemas without re-running the
mathematics.
"""

from apextrace.analytics.results import PreparedLap
from apextrace.corner.circuits import (
    CircuitCoordinate,
    CircuitCorner,
    CircuitCornerIdentity,
    CircuitInfo,
    CircuitInfoSource,
    CircuitLayoutIdentity,
    get_circuit_info,
    get_circuit_layout_identity,
    load_circuit_info,
    resolve_corner,
)
from apextrace.corner.comparison import compare_corner
from apextrace.corner.errors import (
    CircuitLayoutMismatch,
    CircuitMetadataError,
    CornerComparisonError,
    CornerComparisonMissing,
    CornerError,
    CornerMetricError,
    CornerSelectionError,
    CornerWindowError,
    MetricIncomplete,
    MetricInvalid,
    MetricNotObserved,
    MetricUnavailable,
)
from apextrace.corner.model import (
    CornerBrakingResult,
    CornerComparisonEntry,
    CornerEntrySpeedResult,
    CornerExitSpeedResult,
    CornerMetricResult,
    CornerMetricStatus,
    CornerMetricWarning,
    CornerMinimumSpeedResult,
    CornerResult,
    CornerWindow,
    CornerWindowConfig,
)
from apextrace.corner.service import CornerAnalysisService

__all__ = [
    "CircuitCoordinate",
    "CircuitCorner",
    "CircuitCornerIdentity",
    "CircuitInfo",
    "CircuitInfoSource",
    "CircuitLayoutIdentity",
    "CircuitLayoutMismatch",
    "CircuitMetadataError",
    "CornerAnalysisService",
    "CornerBrakingResult",
    "CornerComparisonEntry",
    "CornerComparisonError",
    "CornerComparisonMissing",
    "CornerEntrySpeedResult",
    "CornerError",
    "CornerExitSpeedResult",
    "CornerMetricError",
    "CornerMetricResult",
    "CornerMetricStatus",
    "CornerMetricWarning",
    "CornerMinimumSpeedResult",
    "CornerResult",
    "CornerSelectionError",
    "CornerWindow",
    "CornerWindowConfig",
    "CornerWindowError",
    "MetricIncomplete",
    "MetricInvalid",
    "MetricNotObserved",
    "MetricUnavailable",
    "PreparedLap",
    "compare_corner",
    "get_circuit_info",
    "get_circuit_layout_identity",
    "load_circuit_info",
    "resolve_corner",
]
