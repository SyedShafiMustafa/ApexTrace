"""Deterministic telemetry analytics.

Phase 2 provides lap preparation, a shared distance grid, channel-aware
resampling, multi-lap overlays, target-versus-reference time deltas and gain/loss
intervals. Nothing here performs I/O except the explicit storage loader, and
nothing here depends on FastAPI or a charting library.
"""

from apextrace.analytics.alignment import (
    AlignmentConfig,
    align_lap,
    build_grid,
    common_interval,
    elapsed_on_grid,
    interpolate_hold,
    interpolate_linear,
)
from apextrace.analytics.channels import (
    CHANNEL_SPECS,
    DEFAULT_OVERLAY_CHANNELS,
    ChannelCategory,
    ChannelSpec,
    Resampling,
    alignable_channels,
    channel_spec,
    is_boolean,
)
from apextrace.analytics.delta import compute_delta
from apextrace.analytics.distance import derive_distance, validate_source_distance
from apextrace.analytics.errors import (
    AlignmentError,
    AnalyticsError,
    LapPreparationError,
    TelemetryLoadError,
    UnsupportedChannelError,
)
from apextrace.analytics.intervals import compute_gain_loss
from apextrace.analytics.loader import (
    LoadedLap,
    SessionTelemetryLoader,
    prepare_loaded,
)
from apextrace.analytics.overlay import build_overlay
from apextrace.analytics.preparation import prepare_lap
from apextrace.analytics.results import (
    ALIGNMENT_ALGORITHM,
    AlignedChannel,
    AlignedLap,
    AlignmentMetadata,
    AnalysisWarning,
    DeltaResult,
    GainLossConfig,
    GainLossInterval,
    GainLossResult,
    IntervalClassification,
    LapIdentity,
    OverlayResult,
    PreparedLap,
)

__all__ = [
    "ALIGNMENT_ALGORITHM",
    "CHANNEL_SPECS",
    "DEFAULT_OVERLAY_CHANNELS",
    "AlignedChannel",
    "AlignedLap",
    "AlignmentConfig",
    "AlignmentError",
    "AlignmentMetadata",
    "AnalysisWarning",
    "AnalyticsError",
    "ChannelCategory",
    "ChannelSpec",
    "DeltaResult",
    "GainLossConfig",
    "GainLossInterval",
    "GainLossResult",
    "IntervalClassification",
    "LapIdentity",
    "LapPreparationError",
    "LoadedLap",
    "OverlayResult",
    "PreparedLap",
    "Resampling",
    "SessionTelemetryLoader",
    "TelemetryLoadError",
    "UnsupportedChannelError",
    "align_lap",
    "alignable_channels",
    "build_grid",
    "build_overlay",
    "channel_spec",
    "common_interval",
    "compute_delta",
    "compute_gain_loss",
    "derive_distance",
    "elapsed_on_grid",
    "interpolate_hold",
    "interpolate_linear",
    "is_boolean",
    "prepare_lap",
    "prepare_loaded",
    "validate_source_distance",
]
