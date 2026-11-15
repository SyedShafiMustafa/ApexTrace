"""Mapping from service read models to HTTP response schemas.

Mapping lives here so routes stay declarative and services stay free of
transport concerns.
"""

from __future__ import annotations

import json
import math
from collections.abc import Iterable, Sequence
from typing import Any

from apextrace.analytics.results import (
    AlignedChannel,
    AlignmentMetadata,
    AnalysisWarning,
    DeltaResult,
    GainLossInterval,
    GainLossResult,
)
from apextrace.corner.circuits import CircuitCorner
from apextrace.corner.model import (
    CornerBrakingResult,
    CornerEntrySpeedResult,
    CornerExitSpeedResult,
    CornerMinimumSpeedResult,
    CornerWindowConfig,
)
from apextrace.models import Event, Season, SessionDriver, TelemetryDataset
from apextrace.schemas.catalog import (
    DriverSchema,
    EventSchema,
    LapSchema,
    SeasonSchema,
    SessionDetailSchema,
    SessionSchema,
)
from apextrace.schemas.common import AlignmentInfo, Page, PageMeta, Provenance, WarningSchema
from apextrace.schemas.corners import (
    BrakingMetricSchema,
    CircuitSchema,
    CornerCoordinateSchema,
    CornerDetailResponse,
    CornerListResponse,
    CornerMetricsSchema,
    CornerSchema,
    CornerWindowConfigSchema,
    CornerWindowSchema,
    DistanceSpanSchema,
    ReferenceLapSchema,
    SpeedMetricSchema,
)
from apextrace.schemas.telemetry import (
    ChannelRegistryResponse,
    ChannelSeriesSchema,
    ChannelSpecSchema,
    CompareLapSchema,
    CompareResponse,
    DeltaSeriesSchema,
    GainLossConfigSchema,
    IntervalSchema,
    IntervalsSchema,
    LapTelemetryResponse,
)
from apextrace.services.catalog_service import SessionDetailRow, SessionRow
from apextrace.services.corner_metadata import CornerSnapshot
from apextrace.services.corners_service import (
    CornerDetailView,
    CornerMetricsView,
    CornerPageView,
    CornerWindowView,
)
from apextrace.services.pagination import PageResult
from apextrace.services.session_service import LapRow
from apextrace.services.telemetry_service import ComparisonView, LapTelemetryView


def page_meta(result: PageResult[Any]) -> PageMeta:
    """Describe one page: bounds, total matches and returned count."""

    return PageMeta(
        limit=result.limit,
        offset=result.offset,
        total=result.total,
        returned=result.returned,
    )


def season_schema(season: Season) -> SeasonSchema:
    return SeasonSchema.model_validate(season)


def event_schema(event: Event) -> EventSchema:
    """Build an event payload including its season year.

    ``year`` lives on the joined season, so it is supplied explicitly rather than
    resolved with a per-row query.
    """

    return EventSchema(
        id=event.id,
        season_id=event.season_id,
        year=event.season.year,
        round_number=event.round_number,
        name=event.name,
        country=event.country,
        location=event.location,
        event_date=event.event_date,
    )


def driver_schema(driver: SessionDriver) -> DriverSchema:
    return DriverSchema.model_validate(driver)


def session_schema(row: SessionRow) -> SessionSchema:
    session = row.session
    return SessionSchema(
        id=session.id,
        event_id=session.event_id,
        code=session.code,
        name=session.name,
        session_date=session.session_date,
        session_start=session.session_start,
        session_end=session.session_end,
        status=session.status,
        fastf1_version=session.fastf1_version,
        last_ingested_at=session.last_ingested_at,
        driver_count=row.driver_count,
        lap_count=row.lap_count,
    )


def session_detail_schema(row: SessionDetailRow) -> SessionDetailSchema:
    base = session_schema(
        SessionRow(
            session=row.session,
            driver_count=row.driver_count,
            lap_count=row.lap_count,
        )
    )
    return SessionDetailSchema(
        **base.model_dump(),
        event=event_schema(row.event),
        season=season_schema(row.season),
    )


def lap_schema(row: LapRow) -> LapSchema:
    lap = row.lap
    return LapSchema(
        id=lap.id,
        session_id=row.session_id,
        driver_number=row.driver_number,
        driver_abbreviation=row.driver_abbreviation,
        lap_number=lap.lap_number,
        lap_time_seconds=lap.lap_time_seconds,
        sector1_seconds=lap.sector1_seconds,
        sector2_seconds=lap.sector2_seconds,
        sector3_seconds=lap.sector3_seconds,
        stint_number=lap.stint_number,
        compound=lap.compound,
        tyre_life_laps=lap.tyre_life_laps,
        is_fresh_tyre=lap.is_fresh_tyre,
        is_personal_best=lap.is_personal_best,
        is_deleted=lap.is_deleted,
        telemetry_status=lap.telemetry_status,
        telemetry_failure_reason=lap.telemetry_failure_reason,
        has_telemetry=row.has_telemetry,
    )


def season_page(result: PageResult[Season]) -> Page[SeasonSchema]:
    return Page[SeasonSchema](
        items=[season_schema(item) for item in result.items],
        meta=page_meta(result),
    )


def event_page(result: PageResult[Event]) -> Page[EventSchema]:
    return Page[EventSchema](
        items=[event_schema(item) for item in result.items],
        meta=page_meta(result),
    )


def session_page(result: PageResult[SessionRow]) -> Page[SessionSchema]:
    return Page[SessionSchema](
        items=[session_schema(item) for item in result.items],
        meta=page_meta(result),
    )


def driver_page(result: PageResult[SessionDriver]) -> Page[DriverSchema]:
    return Page[DriverSchema](
        items=[driver_schema(item) for item in result.items],
        meta=page_meta(result),
    )


def lap_page(result: PageResult[LapRow]) -> Page[LapSchema]:
    return Page[LapSchema](
        items=[lap_schema(item) for item in result.items],
        meta=page_meta(result),
    )


# -- telemetry ------------------------------------------------------------


def _finite(value: float) -> float | None:
    """One JSON-safe number: non-finite engine values become ``null``."""

    number = float(value)
    return number if math.isfinite(number) else None


def number_series(values: Iterable[float], valid: Iterable[bool]) -> list[float | None]:
    """Serialise one engine array as numbers or ``None``.

    A point is only a number when the engine marked it valid *and* the value is
    finite, so ``NaN``/``Infinity`` can never reach the JSON encoder.
    """

    return [
        _finite(value) if is_valid else None for value, is_valid in zip(values, valid, strict=True)
    ]


def quoted_series(values: Sequence[float]) -> list[float]:
    """Serialise a grid array that is finite by construction."""

    return [float(value) for value in values]


def warning_schema(warning: AnalysisWarning) -> WarningSchema:
    return WarningSchema(code=warning.code, message=warning.message)


def alignment_info(metadata: AlignmentMetadata) -> AlignmentInfo:
    return AlignmentInfo(
        algorithm=metadata.algorithm,
        spacing_m=metadata.spacing_m,
        start_m=metadata.start_m,
        end_m=metadata.end_m,
        point_count=metadata.point_count,
        max_gap_m=metadata.max_gap_m,
        lap_count=metadata.lap_count,
    )


def provenance_schema(dataset: TelemetryDataset) -> Provenance:
    """Describe the stored artefact without revealing its storage path."""

    try:
        parsed = json.loads(dataset.columns_json)
    except (TypeError, ValueError):
        parsed = []
    columns = [str(column) for column in parsed] if isinstance(parsed, list) else []
    return Provenance(
        dataset_id=dataset.id,
        row_count=dataset.row_count,
        columns=columns,
        storage_schema_version=dataset.storage_schema_version,
        checksum=dataset.sha256,
        fastf1_version=dataset.fastf1_version,
    )


def channel_series(channel: AlignedChannel) -> ChannelSeriesSchema:
    values = number_series(channel.values, channel.valid)
    return ChannelSeriesSchema(
        name=channel.name,
        unit=channel.unit,
        category=channel.category.value,
        values=values,
        valid_count=sum(1 for value in values if value is not None),
        point_count=len(values),
    )


def channel_registry_schema(
    specs: Sequence[Any], default_channels: Sequence[str]
) -> ChannelRegistryResponse:
    """Serialise the declared channel contract."""

    return ChannelRegistryResponse(
        channels=[
            ChannelSpecSchema(
                name=spec.name,
                unit=spec.unit,
                category=spec.category.value,
                resampling=spec.resampling.value,
                description=spec.description,
                alignable=spec.resampling.value != "unsupported",
                default_overlay=spec.name in default_channels,
            )
            for spec in specs
        ],
        default_channels=list(default_channels),
        alignable_count=sum(1 for spec in specs if spec.resampling.value != "unsupported"),
    )


def lap_telemetry_schema(view: LapTelemetryView) -> LapTelemetryResponse:
    return LapTelemetryResponse(
        session_id=view.session_id,
        lap=lap_schema(view.lap),
        provenance=provenance_schema(view.dataset),
        alignment=alignment_info(view.metadata),
        distance_m=quoted_series(view.distance_m),
        elapsed_seconds=number_series(view.aligned_elapsed_seconds, view.elapsed_valid),
        channels=[channel_series(view.aligned.channels[name]) for name in view.channels],
        warnings=[warning_schema(warning) for warning in view.warnings],
    )


def delta_schema(delta: DeltaResult) -> DeltaSeriesSchema:
    values = number_series(delta.delta_seconds, delta.valid)
    return DeltaSeriesSchema(
        sign_convention=(
            "delta_seconds = target_elapsed_seconds - reference_elapsed_seconds; "
            "positive means the target is behind"
        ),
        values=values,
        valid_count=sum(1 for value in values if value is not None),
        point_count=len(values),
    )


def interval_schema(interval: GainLossInterval) -> IntervalSchema:
    return IntervalSchema(
        start_m=interval.start_m,
        end_m=interval.end_m,
        distance_m=interval.distance_m,
        start_delta_seconds=interval.start_delta_seconds,
        end_delta_seconds=interval.end_delta_seconds,
        net_change_seconds=interval.net_change_seconds,
        classification=interval.classification.value,
        point_count=interval.point_count,
    )


def intervals_schema(result: GainLossResult) -> IntervalsSchema:
    return IntervalsSchema(
        config=GainLossConfigSchema(
            noise_seconds=result.config.noise_seconds,
            min_delta_seconds=result.config.min_delta_seconds,
            min_interval_distance_m=result.config.min_interval_distance_m,
        ),
        net_change_seconds=result.net_change_seconds,
        intervals=[interval_schema(interval) for interval in result.intervals],
    )


def comparison_schema(view: ComparisonView) -> CompareResponse:
    reference_id = view.reference.lap.id
    laps = [
        CompareLapSchema(
            role="reference" if lap.identity.lap_id == reference_id else "target",
            channels=[channel_series(channel) for channel in lap.channels.values()],
        )
        for lap in view.overlay.laps
    ]
    return CompareResponse(
        session_id=view.session_id,
        reference=lap_schema(view.reference),
        target=lap_schema(view.target),
        reference_provenance=provenance_schema(view.reference_dataset),
        target_provenance=provenance_schema(view.target_dataset),
        alignment=alignment_info(view.overlay.metadata),
        distance_m=quoted_series(view.overlay.distance_m),
        laps=laps,
        delta=delta_schema(view.delta) if view.delta is not None else None,
        intervals=intervals_schema(view.intervals) if view.intervals is not None else None,
        warnings=[warning_schema(warning) for warning in view.warnings],
    )


def window_config_schema(config: CornerWindowConfig) -> CornerWindowConfigSchema:
    """Serialise the read-only window configuration the engine used."""

    return CornerWindowConfigSchema(
        algorithm=config.algorithm,
        version=config.WINDOW_VERSION,
        source=config.source,
        approach_m=config.approach_m,
        entry_before_marker_m=config.entry_before_marker_m,
        min_speed_pre_marker_m=config.min_speed_pre_marker_m,
        min_speed_post_marker_m=config.min_speed_post_marker_m,
        exit_after_marker_m=config.exit_after_marker_m,
        max_gap_m=config.max_gap_m,
        min_valid_speed_samples=config.min_valid_speed_samples,
    )


def corner_window_schema(view: CornerWindowView) -> CornerWindowSchema:
    """Serialise the exact distances one corner analysis uses."""

    return CornerWindowSchema(
        algorithm=view.algorithm,
        version=view.version,
        marker_distance_m=view.marker_distance_m,
        entry_distance_m=view.entry_distance_m,
        exit_distance_m=view.exit_distance_m,
        min_speed_window=DistanceSpanSchema(
            start_m=view.min_speed_window[0], end_m=view.min_speed_window[1]
        ),
        braking_search_window=DistanceSpanSchema(
            start_m=view.braking_search_window[0], end_m=view.braking_search_window[1]
        ),
        max_gap_m=view.max_gap_m,
        min_valid_speed_samples=view.min_valid_speed_samples,
        wraps_start_finish=view.wraps_start_finish,
        lap_length_m=view.lap_length_m,
        wrapped_entry_distance_m=view.wrapped_entry_distance_m,
        wrapped_exit_distance_m=view.wrapped_exit_distance_m,
    )


def corner_schema(corner: CircuitCorner, window: CornerWindowView) -> CornerSchema:
    """Serialise one marker together with its window."""

    return CornerSchema(
        number=corner.number,
        letter=corner.letter,
        label=corner.source_label,
        source_index=corner.source_index,
        marker_distance_m=corner.marker_distance_m,
        coordinate=CornerCoordinateSchema(x=corner.x, y=corner.y),
        angle=corner.angle,
        window=corner_window_schema(window),
    )


def circuit_schema(snapshot: CornerSnapshot) -> CircuitSchema:
    """Serialise the circuit identity and provenance of a marker snapshot."""

    circuit = snapshot.circuit
    reference = snapshot.reference_lap
    return CircuitSchema(
        circuit_id=circuit.circuit_id,
        circuit_name=circuit.circuit_name or "",
        rotation=circuit.rotation,
        corner_count=circuit.corner_count,
        source=circuit.source_name,
        fastf1_version=circuit.fastf1_version,
        generated_at=snapshot.generated_at,
        reference_lap=(
            None
            if reference is None
            else ReferenceLapSchema(
                driver_number=reference.driver_number,
                lap_number=reference.lap_number,
                lap_time_seconds=reference.lap_time_seconds,
            )
        ),
    )


def _finite_or_none(value: float | None) -> float | None:
    if value is None or not math.isfinite(value):
        return None
    return float(value)


def braking_metric_schema(result: CornerBrakingResult) -> BrakingMetricSchema:
    return BrakingMetricSchema(
        distance_m=_finite_or_none(result.braking_distance),
        status=result.status.value,
        reason=result.reason,
        warnings=[
            WarningSchema(code=warning.code, message=warning.message) for warning in result.warnings
        ],
    )


def speed_metric_schema(
    result: CornerEntrySpeedResult | CornerMinimumSpeedResult | CornerExitSpeedResult,
    *,
    measurement: float | None,
    distance_m: float | None,
) -> SpeedMetricSchema:
    return SpeedMetricSchema(
        speed_kmh=_finite_or_none(measurement),
        distance_m=_finite_or_none(distance_m),
        status=result.status.value,
        reason=result.reason,
        warnings=[
            WarningSchema(code=warning.code, message=warning.message) for warning in result.warnings
        ],
    )


def corner_metrics_schema(metrics: CornerMetricsView) -> CornerMetricsSchema:
    """Map the engine's four results without recomputing anything."""

    return CornerMetricsSchema(
        braking=braking_metric_schema(metrics.braking),
        entry_speed=speed_metric_schema(
            metrics.entry_speed,
            measurement=metrics.entry_speed.measurement,
            distance_m=metrics.entry_speed.entry_distance,
        ),
        min_speed=speed_metric_schema(
            metrics.min_speed,
            measurement=metrics.min_speed.min_speed,
            distance_m=metrics.min_speed.min_speed_distance,
        ),
        exit_speed=speed_metric_schema(
            metrics.exit_speed,
            measurement=metrics.exit_speed.measurement,
            distance_m=metrics.exit_speed.exit_distance,
        ),
    )


def corner_list_schema(page: CornerPageView) -> CornerListResponse:
    """Serialise one page of corners with the circuit and window configuration."""

    items = [corner_schema(corner, window) for corner, window in page.items]
    return CornerListResponse(
        circuit=circuit_schema(page.snapshot),
        window_config=window_config_schema(page.window_config),
        items=items,
        meta=PageMeta(
            limit=page.limit,
            offset=page.offset,
            total=page.total,
            returned=len(items),
        ),
    )


def corner_detail_schema(view: CornerDetailView) -> CornerDetailResponse:
    return CornerDetailResponse(
        session_id=view.session_id,
        circuit=circuit_schema(view.snapshot),
        window_config=window_config_schema(view.window_config),
        corner=corner_schema(view.corner, view.window),
        lap=None if view.lap is None else lap_schema(view.lap),
        metrics=None if view.metrics is None else corner_metrics_schema(view.metrics),
        warnings=[warning_schema(warning) for warning in view.warnings],
    )
