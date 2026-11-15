"""Corner-analysis service.

It coordinates the Phase 2 analytics engine and the circuit-metadata layer to
carry out a target/reference corner comparison. The service is the only place that
combines retrieval, loading, alignment and metrics; the pure metric functions remain
independent and testable.
"""

from __future__ import annotations

import numpy as np

from apextrace.analytics.alignment import (
    AlignmentConfig,
    build_grid,
)
from apextrace.analytics.loader import LoadedLap, SessionTelemetryLoader
from apextrace.analytics.preparation import prepare_lap
from apextrace.analytics.results import PreparedLap
from apextrace.corner import circuits
from apextrace.corner.circuits import (
    CircuitCorner,
    CircuitInfo,
    CircuitInfoSource,
    CircuitLayoutIdentity,
    load_circuit_info,
    resolve_corner,
)
from apextrace.corner.errors import (
    CornerComparisonError,
    CornerComparisonMissing,
    CornerError,
)
from apextrace.corner.model import (
    CornerResult,
    CornerWindow,
    CornerWindowConfig,
)


class CornerAnalysisService:
    """Orchestrate a corner analysis and a target/reference corner comparison.

    It retrieves session circuit metadata, resolves a corner marker, prepares and
    aligns the chosen laps, computes the four corner metrics for each lap, and
    compares the reference against the target. It does not expose any FastAPI
    endpoint; Phase 4 will map the typed result into a response schema.
    """

    def __init__(
        self,
        session_id: int,
        event: str,
        session_code: str,
        year: int,
        fastf1_version: str,
        circuit_name: str | None = None,
        circuit_id: int = 1,
    ) -> None:
        self._session_id = session_id
        self._event = event
        self._session_code = session_code
        self._year = year
        self._fastf1_version = fastf1_version
        self._circuit_name = circuit_name
        self._circuit_id = circuit_id
        self._source: CircuitInfoSource | None = None
        self._info: CircuitInfo | None = None
        self._layout: CircuitLayoutIdentity | None = None

    # ---- circuit metadata layer ----------------

    def retrieve_circuit_info(self) -> CircuitInfo:
        """Retrieve and process the session's circuit metadata from FastF1.

        Raises CircuitMetadataError if timing data has not been loaded yet or the
        retrieval fails.
        """
        self._source = circuits.get_circuit_info(
            session_id=self._session_id,
            year=self._year,
            event=self._event,
            session_code=self._session_code,
            fastf1_version=self._fastf1_version,
            circuit_name=self._circuit_name,
        )
        self._info = load_circuit_info(self._source, circuit_id=self._circuit_id)
        self._layout = CircuitLayoutIdentity(
            session_id=self._session_id,
            circuit_name=self._info.circuit_name or "",
            rotation=self._info.rotation,
        )
        return self._info

    def layout_identity(self) -> CircuitLayoutIdentity:
        if self._layout is None:
            self.retrieve_circuit_info()
        assert self._layout is not None
        return self._layout

    def corner(self, corner_number: int, *, corner_letter: str = "") -> CircuitCorner:
        if self._info is None:
            self.retrieve_circuit_info()
        assert self._info is not None
        return resolve_corner(self._info, corner_number, corner_letter=corner_letter)

    # ---- alignment + metrics layer -------------

    def _prepare_lap(self, loaded: LoadedLap, *, config: AlignmentConfig) -> PreparedLap:
        return prepare_lap(loaded.frame, loaded.identity, distance_tolerance_m=config.max_gap_m)

    def prepare_laps(
        self,
        loader: SessionTelemetryLoader,
        laps: list[LoadedLap],
        *,
        alignment_config: AlignmentConfig | None = None,
    ) -> list[PreparedLap]:
        cfg = alignment_config or AlignmentConfig()
        return [self._prepare_lap(lap, config=cfg) for lap in laps]

    def prepare_and_align(
        self,
        reference_loaded: LoadedLap,
        target_loaded: LoadedLap,
        corner: CircuitCorner,
        *,
        alignment_config: AlignmentConfig | None = None,
        window_config: CornerWindowConfig | None = None,
    ) -> tuple[PreparedLap, PreparedLap, CornerWindow, np.ndarray]:
        """Prepare two laps, build one shared grid, and return aligned laps plus
        the window used for the corner.

        Returns (reference_prepared, target_prepared, corner_window, grid).
        """
        cfg = alignment_config or AlignmentConfig()
        win = window_config or CornerWindowConfig()

        ref_prepared = self._prepare_lap(reference_loaded, config=cfg)
        tgt_prepared = self._prepare_lap(target_loaded, config=cfg)

        grid, _ = build_grid([ref_prepared, tgt_prepared], cfg)

        window = win.apply_start_finish_wrap(
            marker_distance_m=corner.marker_distance_m,
            lap_length_m=grid[-1] - grid[0],
        )

        return ref_prepared, tgt_prepared, window, grid

    # ---- corner comparison -------------------

    def compare_corner(
        self,
        reference_prepared: PreparedLap,
        target_prepared: PreparedLap,
        window: CornerWindow,
        corner_distance_m: float,
        config: AlignmentConfig | None = None,
    ) -> CornerResult:
        """Compare one configured corner across a reference and target lap.

        The single shared alignment is reused for the corner metrics.
        """
        cfg = config or AlignmentConfig()
        try:
            from apextrace.corner.comparison import compare_corner as do_compare

            return do_compare(
                reference_prepared,
                target_prepared,
                window,
                corner_distance_m,
                self._circuit_id,
                self._circuit_name,
                cfg,
            )
        except CornerComparisonMissing as exc:
            raise CornerComparisonMissing(
                f"Corner comparison incomplete: {exc}"
            ) from exc
        except CornerComparisonError as exc:
            raise CornerComparisonError(
                f"Corner comparison failed: {exc}"
            ) from exc
        except CornerError as exc:
            raise CornerError(
                f"Corner comparison failed: {exc}"
            ) from exc
