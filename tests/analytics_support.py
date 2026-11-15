"""Synthetic lap builders for analytics tests.

Every value here is arithmetic. None of it is Formula 1 data.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence

import numpy as np
import pandas as pd

from apextrace.analytics.preparation import prepare_lap
from apextrace.analytics.results import (
    AlignmentMetadata,
    DeltaResult,
    LapIdentity,
    PreparedLap,
)


def lap_identity(
    *,
    lap_id: int = 1,
    driver_number: str = "16",
    abbreviation: str = "LEC",
    lap_number: int = 6,
    lap_time_seconds: float | None = 90.0,
    lap_start_time_seconds: float | None = None,
    session_id: int = 1,
) -> LapIdentity:
    return LapIdentity(
        lap_id=lap_id,
        session_id=session_id,
        driver_number=driver_number,
        driver_abbreviation=abbreviation,
        lap_number=lap_number,
        lap_time_seconds=lap_time_seconds,
        relative_path=(
            f"2022/16_italian_grand_prix/q/{driver_number}/lap_{lap_number:03d}.parquet"
        ),
        lap_start_time_seconds=lap_start_time_seconds,
    )


def lap_frame(
    *,
    elapsed: Sequence[float],
    distance: Sequence[float] | None = None,
    speed: Sequence[float] | None = None,
    throttle: Sequence[float] | None = None,
    brake: Sequence[bool] | None = None,
    gear: Sequence[int] | None = None,
    drs: Sequence[int] | None = None,
    rpm: Sequence[float] | None = None,
    include_time: bool = True,
    include_distance: bool = True,
    include_speed: bool = True,
    include_session_time: bool = False,
    include_date: bool = False,
    session_time: Sequence[float] | None = None,
    date_start: str = "2022-09-10 14:00:00",
    include_default_channels: bool = True,
    extra: Mapping[str, Sequence[object]] | None = None,
) -> pd.DataFrame:
    """Build a frame with explicit time, distance and channels."""

    count = len(elapsed)
    data: dict[str, object] = {}

    if include_time:
        data["Time"] = pd.to_timedelta(list(elapsed), unit="s")
    if include_session_time:
        session_values = session_time if session_time is not None else elapsed
        data["SessionTime"] = pd.to_timedelta(list(session_values), unit="s")
    if include_date:
        origin = pd.Timestamp(date_start)
        data["Date"] = origin + pd.to_timedelta(list(elapsed), unit="s")
    if include_distance:
        distances = distance if distance is not None else np.arange(count) * 10.0
        data["Distance"] = np.asarray(distances, dtype="float64")
    if include_speed:
        speeds = speed if speed is not None else np.full(count, 100.0)
        data["Speed"] = np.asarray(speeds, dtype="float64")

    if include_default_channels:
        data["Throttle"] = np.asarray(
            throttle if throttle is not None else np.full(count, 50.0), dtype="float64"
        )
        data["Brake"] = np.asarray(
            brake if brake is not None else [False] * count, dtype=bool
        )
        data["nGear"] = np.asarray(
            gear if gear is not None else np.full(count, 5), dtype="int64"
        )
        data["DRS"] = np.asarray(
            drs if drs is not None else np.full(count, 8), dtype="int64"
        )
        data["RPM"] = np.asarray(
            rpm if rpm is not None else np.full(count, 10000.0), dtype="float64"
        )

    if extra:
        for name, values in extra.items():
            data[name] = list(values)

    return pd.DataFrame(data)


def prepared_lap(
    *,
    distance: Sequence[float],
    elapsed: Sequence[float],
    driver_number: str = "16",
    lap_number: int = 6,
    **frame_options: object,
) -> PreparedLap:
    frame = lap_frame(
        elapsed=elapsed,
        distance=distance,
        **frame_options,
    )
    return prepare_lap(
        frame,
        lap_identity(driver_number=driver_number, lap_number=lap_number),
    )


def constant_speed_lap(
    *,
    speed_ms: float,
    end_m: float,
    step_m: float = 1.0,
    driver_number: str = "16",
    lap_number: int = 6,
) -> PreparedLap:
    """A lap whose elapsed time is exactly ``distance / speed``."""

    distance = np.arange(0.0, end_m + step_m * 0.5, step_m)
    elapsed = distance / speed_ms
    return prepared_lap(
        distance=distance,
        elapsed=elapsed,
        driver_number=driver_number,
        lap_number=lap_number,
    )


def delta_result(
    delta: Sequence[float],
    *,
    spacing_m: float = 5.0,
    valid: Sequence[bool] | None = None,
    reference: LapIdentity | None = None,
    target: LapIdentity | None = None,
) -> DeltaResult:
    """Build a delta result directly, for interval-segmentation tests."""

    values = np.asarray(delta, dtype="float64")
    grid = np.arange(values.size, dtype="float64") * spacing_m
    valid_mask = (
        np.isfinite(values) if valid is None else np.asarray(valid, dtype=bool)
    )
    metadata = AlignmentMetadata(
        spacing_m=spacing_m,
        start_m=float(grid[0]),
        end_m=float(grid[-1]),
        point_count=int(values.size),
        max_gap_m=50.0,
        lap_count=2,
    )
    return DeltaResult(
        reference=reference or lap_identity(driver_number="16", lap_number=6),
        target=target or lap_identity(driver_number="1", abbreviation="VER", lap_number=6),
        distance_m=grid,
        reference_elapsed_seconds=np.zeros_like(grid),
        target_elapsed_seconds=values,
        delta_seconds=values,
        valid=valid_mask,
        metadata=metadata,
        warnings=(),
    )
