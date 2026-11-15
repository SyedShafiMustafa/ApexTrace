"""Read-only telemetry service over the Phase 2 analytics engine.

The service validates request-level semantics, resolves catalogue resources and
then calls the existing engine functions. It re-implements no interpolation,
delta or interval mathematics: every returned number comes from
``apextrace.analytics``. A request whose response would breach the caller's point
limit fails rather than being decimated.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
from sqlalchemy.orm import Session

from apextrace.analytics.alignment import (
    AlignmentConfig,
    align_lap,
    build_grid,
    elapsed_on_grid,
)
from apextrace.analytics.channels import (
    CHANNEL_SPECS,
    DEFAULT_OVERLAY_CHANNELS,
    ChannelSpec,
    Resampling,
    alignable_channels,
)
from apextrace.analytics.delta import compute_delta
from apextrace.analytics.errors import (
    AlignmentError,
    LapPreparationError,
    TelemetryLoadError,
)
from apextrace.analytics.intervals import compute_gain_loss
from apextrace.analytics.loader import LoadedLap, SessionTelemetryLoader, prepare_loaded
from apextrace.analytics.overlay import build_overlay
from apextrace.analytics.results import (
    AlignedLap,
    AlignmentMetadata,
    AnalysisWarning,
    DeltaResult,
    GainLossResult,
    OverlayResult,
    PreparedLap,
)
from apextrace.models import Lap, TelemetryDataset
from apextrace.repositories.catalog import SessionRepository
from apextrace.repositories.datasets import TelemetryDatasetRepository
from apextrace.repositories.participants import LapRepository
from apextrace.services.errors import (
    InvalidParameter,
    OversizedRequest,
    ResourceNotFound,
    TelemetryUnavailable,
    TelemetryUnusable,
    UnsupportedChannelRequest,
)
from apextrace.services.session_service import LapRow
from apextrace.storage.telemetry_store import TelemetryStore

#: Smallest grid step the API accepts; also the floor reported for oversized grids.
MIN_GRID_SPACING_M = 1.0
#: Largest grid step the API accepts; the fallback advice when spacing cannot fit.
MAX_GRID_SPACING_M = 50.0
#: Largest number of channels one request may select (the full registry).
MAX_CHANNEL_SELECTION = len(CHANNEL_SPECS)


def parse_channel_selection(raw: Sequence[str] | None) -> list[str]:
    """Normalise the ``channels`` request parameter.

    Names are matched case-sensitively. Repeated parameters and comma-separated
    values are both accepted, order is preserved, duplicates are dropped, empty
    entries are rejected and the selection may not exceed the registry size.
    """

    if raw is None:
        return list(DEFAULT_OVERLAY_CHANNELS)

    names: list[str] = []
    for entry in raw:
        for part in entry.split(","):
            name = part.strip()
            if not name:
                raise InvalidParameter("query.channels", "Channel names must be non-empty.")
            if name not in names:
                names.append(name)

    if len(names) > MAX_CHANNEL_SELECTION:
        raise InvalidParameter(
            "query.channels",
            f"At most {MAX_CHANNEL_SELECTION} distinct channels may be requested.",
        )
    return names


def enforce_max_points(metadata: AlignmentMetadata, max_points: int) -> None:
    """Reject a grid larger than ``max_points``, with a reachable way forward.

    Nothing is subsampled. When a coarser spacing fits within the permitted
    range, ``minimum_spacing_m`` is rounded *up* to a millimetre so a retry cannot
    land one point over the limit through rounding. When even the coarsest
    permitted spacing would still be too dense, the advice becomes the point
    limit that fits instead of an unusable spacing.
    """

    if metadata.point_count <= max_points:
        return

    span_m = max(metadata.end_m - metadata.start_m, 0.0)
    denominator = max(max_points - 1, 1)
    required = span_m / denominator

    if required <= MAX_GRID_SPACING_M:
        raise OversizedRequest(
            point_count=metadata.point_count,
            max_points=max_points,
            span_m=round(span_m, 3),
            minimum_spacing_m=max(MIN_GRID_SPACING_M, math.ceil(required * 1000.0) / 1000.0),
        )

    required_points = int(math.floor(span_m / MAX_GRID_SPACING_M)) + 1
    raise OversizedRequest(
        point_count=metadata.point_count,
        max_points=max_points,
        span_m=round(span_m, 3),
        minimum_spacing_m=MAX_GRID_SPACING_M,
        required_max_points=required_points,
        message=(
            "The requested telemetry response would exceed the point limit, and "
            f"no permitted grid spacing fits: raise max_points to at least "
            f"{required_points}."
        ),
    )


@dataclass(frozen=True, slots=True)
class LapTelemetryView:
    """One prepared and aligned lap, ready to serialise."""

    session_id: int
    lap: LapRow
    dataset: TelemetryDataset
    prepared: PreparedLap
    aligned: AlignedLap
    aligned_elapsed_seconds: np.ndarray
    elapsed_valid: np.ndarray
    distance_m: np.ndarray
    metadata: AlignmentMetadata
    channels: tuple[str, ...]
    warnings: tuple[AnalysisWarning, ...]


@dataclass(frozen=True, slots=True)
class ComparisonView:
    """Two prepared laps and the optional delta/interval results."""

    session_id: int
    reference: LapRow
    target: LapRow
    reference_dataset: TelemetryDataset
    target_dataset: TelemetryDataset
    overlay: OverlayResult
    delta: DeltaResult | None
    intervals: GainLossResult | None
    warnings: tuple[AnalysisWarning, ...]


class TelemetryService:
    """Telemetry reads bound to one request-scoped database session."""

    def __init__(self, session: Session, store: TelemetryStore) -> None:
        self._session = session
        self._store = store
        self._sessions = SessionRepository(session)
        self._laps = LapRepository(session)
        self._datasets = TelemetryDatasetRepository(session)

    def channel_registry(self) -> tuple[ChannelSpec, ...]:
        """Return every declared channel spec, in registry order."""

        return tuple(CHANNEL_SPECS.values())

    # -- single lap -------------------------------------------------------

    def lap_telemetry(
        self,
        session_id: int,
        lap_id: int,
        *,
        channels: Sequence[str] | None,
        spacing_m: float,
        max_gap_m: float,
        max_points: int,
        verify_integrity: bool,
    ) -> LapTelemetryView:
        """Align one lap's channels onto a distance grid."""

        lap = self._resolve_lap(session_id, lap_id)
        dataset = self._resolve_dataset(lap_id)
        loaded = self._load(lap_id, verify_integrity=verify_integrity)
        prepared = self._prepare(loaded, lap_id=lap_id)
        names = self._resolve_channels(channels)
        config = self._alignment_config(spacing_m, max_gap_m)

        try:
            grid, metadata = build_grid([prepared], config)
        except AlignmentError as exc:
            raise TelemetryUnusable(str(exc), lap_id=lap_id) from exc

        enforce_max_points(metadata, max_points)

        aligned = align_lap(prepared, grid, names, config)
        elapsed, elapsed_valid = elapsed_on_grid(prepared, grid, config)

        missing = [name for name in names if name not in aligned.channels]
        if len(missing) == len(names):
            raise TelemetryUnusable(
                "None of the requested channels is present in this lap",
                lap_id=lap_id,
            )

        warnings = tuple(prepared.warnings) + tuple(
            AnalysisWarning(
                "channel_unavailable",
                f"Channel {name!r} is missing from this lap and was omitted",
            )
            for name in missing
        )
        present = tuple(name for name in names if name in aligned.channels)

        return LapTelemetryView(
            session_id=session_id,
            lap=self._lap_row(lap),
            dataset=dataset,
            prepared=prepared,
            aligned=aligned,
            aligned_elapsed_seconds=elapsed,
            elapsed_valid=elapsed_valid,
            distance_m=np.asarray(grid, dtype="float64"),
            metadata=metadata,
            channels=present,
            warnings=warnings,
        )

    # -- comparison -------------------------------------------------------

    def compare(
        self,
        session_id: int,
        reference_lap_id: int,
        target_lap_id: int,
        *,
        channels: Sequence[str] | None,
        spacing_m: float,
        max_gap_m: float,
        max_points: int,
        include_delta: bool,
        include_intervals: bool,
        verify_integrity: bool,
    ) -> ComparisonView:
        """Overlay two laps and, optionally, compute delta and intervals."""

        if include_intervals and not include_delta:
            raise InvalidParameter(
                "query.include_intervals",
                "include_intervals requires include_delta=true.",
            )

        reference_lap = self._resolve_lap(session_id, reference_lap_id, role="reference")
        target_lap = self._resolve_lap(session_id, target_lap_id, role="target")
        reference_dataset = self._resolve_dataset(reference_lap_id, role="reference")
        target_dataset = self._resolve_dataset(target_lap_id, role="target")

        reference = self._prepare(
            self._load(reference_lap_id, verify_integrity=verify_integrity, role="reference"),
            lap_id=reference_lap_id,
            role="reference",
        )
        target = self._prepare(
            self._load(target_lap_id, verify_integrity=verify_integrity, role="target"),
            lap_id=target_lap_id,
            role="target",
        )

        names = self._resolve_channels(channels)
        config = self._alignment_config(spacing_m, max_gap_m)

        try:
            overlay = build_overlay(reference, [target], channels=names, config=config)
        except AlignmentError as exc:
            raise TelemetryUnusable(str(exc), lap_id=reference_lap_id) from exc

        # The gate measures the shared grid of both laps, before any resampling.
        enforce_max_points(overlay.metadata, max_points)

        delta = compute_delta(reference, target, config=config) if include_delta else None
        intervals = compute_gain_loss(delta) if include_intervals and delta is not None else None

        warnings = list(overlay.warnings)
        if delta is not None:
            warnings.extend(delta.warnings)
        if intervals is not None:
            warnings.extend(intervals.warnings)

        return ComparisonView(
            session_id=session_id,
            reference=self._lap_row(reference_lap),
            target=self._lap_row(target_lap),
            reference_dataset=reference_dataset,
            target_dataset=target_dataset,
            overlay=overlay,
            delta=delta,
            intervals=intervals,
            warnings=tuple(warnings),
        )

    # -- internals --------------------------------------------------------

    def _resolve_lap(self, session_id: int, lap_id: int, *, role: str | None = None) -> Lap:
        if self._sessions.get_by_id(session_id) is None:
            raise ResourceNotFound("session", session_id)
        lap = self._laps.get_in_session(session_id, lap_id)
        if lap is None:
            details: dict[str, object] = {"lap_id": lap_id}
            if role is not None:
                details["role"] = role
            raise ResourceNotFound("lap", lap_id, details=details)
        return lap

    def _resolve_dataset(self, lap_id: int, *, role: str | None = None) -> TelemetryDataset:
        dataset = self._datasets.get_for_lap(lap_id)
        if dataset is None:
            details: dict[str, object] = {"lap_id": lap_id}
            if role is not None:
                details["role"] = role
            raise ResourceNotFound("telemetry", lap_id, details=details)
        return dataset

    def _load(self, lap_id: int, *, verify_integrity: bool, role: str | None = None) -> LoadedLap:
        try:
            return SessionTelemetryLoader(self._session, self._store).load_lap(
                lap_id, verify_integrity=verify_integrity
            )
        except TelemetryLoadError as exc:
            # The message may name a storage path, so it stays in the log only.
            raise TelemetryUnavailable(lap_id, role=role) from exc

    def _prepare(self, loaded: LoadedLap, *, lap_id: int, role: str | None = None) -> PreparedLap:
        try:
            return prepare_loaded(loaded)
        except LapPreparationError as exc:
            raise TelemetryUnusable(str(exc), lap_id=lap_id, role=role) from exc

    def _resolve_channels(self, channels: Sequence[str] | None) -> list[str]:
        names = parse_channel_selection(channels)
        alignable = [
            spec.name
            for spec in CHANNEL_SPECS.values()
            if spec.resampling is not Resampling.UNSUPPORTED
        ]
        unsupported = [name for name in names if name not in alignable]
        if unsupported:
            raise UnsupportedChannelRequest(unsupported, alignable)
        # Ask the engine to confirm the contract; this raises if it ever drifts.
        alignable_channels(names)
        return names

    def _alignment_config(self, spacing_m: float, max_gap_m: float) -> AlignmentConfig:
        try:
            return AlignmentConfig(spacing_m=spacing_m, max_gap_m=max_gap_m)
        except ValueError as exc:
            location = "query.max_gap_m" if "max_gap_m" in str(exc) else "query.spacing_m"
            raise InvalidParameter(location, str(exc)) from exc

    def _lap_row(self, lap: Lap) -> LapRow:
        driver = lap.session_driver
        return LapRow(
            lap=lap,
            session_id=driver.session_id,
            driver_number=driver.driver_number,
            driver_abbreviation=driver.abbreviation,
            # Reaching this point means a dataset was resolved for the lap.
            has_telemetry=True,
        )
