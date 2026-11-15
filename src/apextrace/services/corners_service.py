"""Read-only corner service over the Phase 3 corner engine.

The service resolves a session's championship identity, loads the offline
corner-marker snapshot for it and either pages through the markers or evaluates
the engine's four metrics for one lap. It re-implements no metric, no window
arithmetic and no interpolation: windows come from ``CornerWindowConfig`` and the
values from ``apextrace.corner.metrics``.
"""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy.orm import Session

from apextrace.analytics.alignment import AlignmentConfig, build_grid
from apextrace.analytics.errors import AlignmentError, LapPreparationError, TelemetryLoadError
from apextrace.analytics.loader import SessionTelemetryLoader, prepare_loaded
from apextrace.analytics.results import AnalysisWarning, PreparedLap
from apextrace.corner.circuits import CircuitCorner, CircuitInfo, resolve_corner
from apextrace.corner.errors import (
    CornerMetricError,
    CornerSelectionError,
    CornerWindowError,
)
from apextrace.corner.metrics import braking_point, entry_speed, exit_speed, min_speed
from apextrace.corner.model import (
    CornerBrakingResult,
    CornerEntrySpeedResult,
    CornerExitSpeedResult,
    CornerMetricStatus,
    CornerMinimumSpeedResult,
    CornerWindow,
    CornerWindowConfig,
)
from apextrace.models import Lap
from apextrace.repositories.catalog import SessionRepository
from apextrace.repositories.datasets import TelemetryDatasetRepository
from apextrace.repositories.participants import LapRepository
from apextrace.services.corner_metadata import CornerSnapshot, CornerSnapshotStore
from apextrace.services.errors import (
    CornerNotFound,
    InvalidParameter,
    ResourceNotFound,
    TelemetryUnavailable,
    TelemetryUnusable,
)
from apextrace.services.session_service import LapRow
from apextrace.storage.telemetry_store import TelemetryStore


@dataclass(frozen=True, slots=True)
class CornerWindowView:
    """The distances a corner analysis uses, with or without a lap."""

    algorithm: str
    version: str
    marker_distance_m: float
    entry_distance_m: float
    exit_distance_m: float
    min_speed_window: tuple[float, float]
    braking_search_window: tuple[float, float]
    max_gap_m: float
    min_valid_speed_samples: int
    wraps_start_finish: bool
    lap_length_m: float | None = None
    wrapped_entry_distance_m: float | None = None
    wrapped_exit_distance_m: float | None = None


@dataclass(frozen=True, slots=True)
class CornerMetricsView:
    """The four engine metrics for one lap."""

    braking: CornerBrakingResult
    entry_speed: CornerEntrySpeedResult
    min_speed: CornerMinimumSpeedResult
    exit_speed: CornerExitSpeedResult


@dataclass(frozen=True, slots=True)
class CornerPageView:
    """One page of one session's corner markers."""

    session_id: int
    snapshot: CornerSnapshot
    window_config: CornerWindowConfig
    items: tuple[tuple[CircuitCorner, CornerWindowView], ...]
    total: int
    limit: int
    offset: int


@dataclass(frozen=True, slots=True)
class CornerDetailView:
    """One corner with its window and, optionally, one lap's metrics."""

    session_id: int
    snapshot: CornerSnapshot
    window_config: CornerWindowConfig
    corner: CircuitCorner
    window: CornerWindowView
    lap: LapRow | None
    metrics: CornerMetricsView | None
    warnings: tuple[AnalysisWarning, ...]


class CornerService:
    """Corner metadata, windows and optional per-lap metrics."""

    def __init__(
        self,
        session: Session,
        store: TelemetryStore,
        snapshots: CornerSnapshotStore,
        *,
        window_config: CornerWindowConfig | None = None,
        alignment_config: AlignmentConfig | None = None,
    ) -> None:
        self._session = session
        self._store = store
        self._snapshots = snapshots
        self._window_config = window_config or CornerWindowConfig()
        self._alignment_config = alignment_config or AlignmentConfig()

    # -- metadata layer ---------------------------------------------------

    def list_corners(self, session_id: int, *, limit: int, offset: int) -> CornerPageView:
        """Return one page of a session's corner markers in source order."""

        snapshot = self._snapshot(session_id)
        corners = snapshot.circuit.corners
        items = tuple(
            (corner, self._window_view(corner.marker_distance_m, lap_length_m=None))
            for corner in corners[offset : offset + limit]
        )
        return CornerPageView(
            session_id=session_id,
            snapshot=snapshot,
            window_config=self._window_config,
            items=items,
            total=len(corners),
            limit=limit,
            offset=offset,
        )

    def corner_detail(
        self,
        session_id: int,
        corner_number: int,
        *,
        corner_letter: str = "",
        driver_number: str | None = None,
        lap_number: int | None = None,
    ) -> CornerDetailView:
        """Return one corner, its window and optional metrics for one lap."""

        if (driver_number is None) != (lap_number is None):
            raise InvalidParameter(
                "query",
                "driver_number and lap_number must be supplied together.",
            )

        snapshot = self._snapshot(session_id)
        corner = self._resolve_corner(snapshot.circuit, corner_number, corner_letter)

        if driver_number is None or lap_number is None:
            return CornerDetailView(
                session_id=session_id,
                snapshot=snapshot,
                window_config=self._window_config,
                corner=corner,
                window=self._window_view(corner.marker_distance_m, lap_length_m=None),
                lap=None,
                metrics=None,
                warnings=(),
            )

        lap = self._resolve_lap(session_id, driver_number, lap_number)
        prepared = self._prepare_lap(lap)
        lap_length_m = self._lap_length(prepared, lap_id=lap.id)
        window = self._engine_window(corner.marker_distance_m, lap_length_m)
        metrics, warnings = self._metrics(prepared, window)
        driver = lap.session_driver

        return CornerDetailView(
            session_id=session_id,
            snapshot=snapshot,
            window_config=self._window_config,
            corner=corner,
            window=self._window_view(
                corner.marker_distance_m,
                lap_length_m=lap_length_m,
                window=window,
            ),
            lap=LapRow(
                lap=lap,
                session_id=driver.session_id,
                driver_number=driver.driver_number,
                driver_abbreviation=driver.abbreviation,
                has_telemetry=True,
            ),
            metrics=metrics,
            warnings=warnings,
        )

    # -- internals --------------------------------------------------------

    def _snapshot(self, session_id: int) -> CornerSnapshot:
        session = SessionRepository(self._session).get_with_event(session_id)
        if session is None:
            raise ResourceNotFound("session", session_id)
        event = session.event
        return self._snapshots.load(
            year=int(event.season.year),
            round_number=int(event.round_number),
            session_code=session.code,
            session_id=session.id,
        )

    def _resolve_corner(
        self,
        circuit: CircuitInfo,
        corner_number: int,
        corner_letter: str,
    ) -> CircuitCorner:
        try:
            return resolve_corner(circuit, corner_number, corner_letter=corner_letter)
        except CornerSelectionError as exc:
            raise CornerNotFound(corner_number, corner_letter) from exc

    def _resolve_lap(self, session_id: int, driver_number: str, lap_number: int) -> Lap:
        lap = LapRepository(self._session).find_in_session(
            session_id, driver_number=driver_number, lap_number=lap_number
        )
        if lap is None:
            raise ResourceNotFound(
                "lap",
                lap_number,
                details={"driver_number": driver_number, "lap_number": lap_number},
            )
        return lap

    def _prepare_lap(self, lap: Lap) -> PreparedLap:
        dataset = TelemetryDatasetRepository(self._session).get_for_lap(lap.id)
        if dataset is None:
            raise ResourceNotFound("telemetry", lap.id, details={"lap_id": lap.id})
        try:
            loaded = SessionTelemetryLoader(self._session, self._store).load_lap(lap.id)
        except TelemetryLoadError as exc:
            # The engine's message may name a storage path, so it stays internal.
            raise TelemetryUnavailable(lap.id) from exc
        try:
            return prepare_loaded(loaded)
        except LapPreparationError as exc:
            raise TelemetryUnusable(str(exc), lap_id=lap.id) from exc

    def _lap_length(self, prepared: PreparedLap, *, lap_id: int) -> float:
        try:
            grid, _ = build_grid([prepared], self._alignment_config)
        except AlignmentError as exc:
            raise TelemetryUnusable(str(exc), lap_id=lap_id) from exc
        span = float(grid[-1] - grid[0])
        if span <= 0:
            raise TelemetryUnusable("the lap has no usable distance interval", lap_id=lap_id)
        return span

    def _engine_window(self, marker_distance_m: float, lap_length_m: float) -> CornerWindow:
        try:
            return self._window_config.apply_start_finish_wrap(
                marker_distance_m=marker_distance_m,
                lap_length_m=lap_length_m,
            )
        except CornerWindowError as exc:
            raise InvalidParameter("query", str(exc)) from exc

    def _window_view(
        self,
        marker_distance_m: float,
        *,
        lap_length_m: float | None,
        window: CornerWindow | None = None,
    ) -> CornerWindowView:
        config = self._window_config
        if window is None:
            entry = config.entry_distance(marker_distance_m)
            exit_distance = config.exit_distance(marker_distance_m)
            return CornerWindowView(
                algorithm=config.algorithm,
                version=config.WINDOW_VERSION,
                marker_distance_m=marker_distance_m,
                entry_distance_m=entry,
                exit_distance_m=exit_distance,
                min_speed_window=config.min_speed_window(marker_distance_m),
                braking_search_window=config.braking_search_window(marker_distance_m),
                max_gap_m=config.max_gap_m,
                min_valid_speed_samples=config.min_valid_speed_samples,
                wraps_start_finish=entry < 0,
            )

        return CornerWindowView(
            algorithm=config.algorithm,
            version=config.WINDOW_VERSION,
            marker_distance_m=window.marker_distance_m,
            entry_distance_m=window.entry_distance,
            exit_distance_m=window.exit_distance,
            min_speed_window=window.min_speed_window,
            braking_search_window=window.braking_search_window,
            max_gap_m=window.max_gap_m,
            min_valid_speed_samples=window.min_valid_speed_samples,
            wraps_start_finish=(
                window.entry_distance < 0 or window.exit_distance > window.lap_length_m
            ),
            lap_length_m=lap_length_m,
            wrapped_entry_distance_m=window.wrapping_entry_distance(),
            wrapped_exit_distance_m=window.wrapping_exit_distance(),
        )

    def _metrics(
        self,
        prepared: PreparedLap,
        window: CornerWindow,
    ) -> tuple[CornerMetricsView, tuple[AnalysisWarning, ...]]:
        braking = self._braking(prepared, window)
        entry = entry_speed(prepared, window, self._alignment_config)
        minimum = min_speed(prepared, window, self._alignment_config)
        exit_result = exit_speed(prepared, window, self._alignment_config)

        views = (
            braking,
            entry,
            minimum,
            exit_result,
        )
        warnings: list[AnalysisWarning] = []
        seen: set[tuple[str, str]] = set()
        for metric in views:
            for warning in metric.warnings:
                key = (warning.code, warning.message)
                if key not in seen:
                    seen.add(key)
                    warnings.append(AnalysisWarning(warning.code, warning.message))

        if braking.status is not CornerMetricStatus.AVAILABLE:
            key = (
                "corner_braking_unavailable",
                "braking point is not available for this lap",
            )
            if key not in seen:
                warnings.append(AnalysisWarning(key[0], key[1]))

        return (
            CornerMetricsView(
                braking=braking,
                entry_speed=entry,
                min_speed=minimum,
                exit_speed=exit_result,
            ),
            tuple(warnings),
        )

    def _braking(self, prepared: PreparedLap, window: CornerWindow) -> CornerBrakingResult:
        """Compute braking, converting a missing channel into an unavailable result."""

        try:
            return braking_point(prepared, window, self._alignment_config)
        except CornerMetricError as exc:
            identity = prepared.identity
            return CornerBrakingResult(
                corner_distance_m=window.marker_distance_m,
                lap_identity_fingerprint=(
                    identity.lap_id,
                    identity.driver_number,
                    identity.lap_number,
                ),
                braking_distance=None,
                status=CornerMetricStatus.UNAVAILABLE,
                units="m",
                reason=str(exc),
            )
