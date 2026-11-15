from __future__ import annotations

from dataclasses import replace

import pandas as pd
from support import make_driver, make_lap, make_snapshot, synthetic_telemetry

from apextrace.ingestion.validation import (
    Severity,
    validate_driver,
    validate_lap,
    validate_session_metadata,
    validate_telemetry,
)


def _codes(report) -> set[str]:
    return {issue.code for issue in report.issues}


# ------------------------------------------------------------------ session metadata


def test_valid_session_metadata_has_no_errors() -> None:
    report = validate_session_metadata(make_snapshot().metadata)
    assert not report.has_errors


def test_out_of_range_year_is_an_error() -> None:
    metadata = replace(make_snapshot().metadata, year=1900)
    report = validate_session_metadata(metadata)
    assert report.has_errors
    assert "session.year_out_of_range" in _codes(report)


def test_empty_event_name_is_an_error() -> None:
    metadata = replace(make_snapshot().metadata, event_name="   ")
    assert validate_session_metadata(metadata).has_errors


def test_missing_optional_metadata_is_a_warning_not_an_error() -> None:
    metadata = replace(
        make_snapshot().metadata, country=None, location=None, event_date=None
    )
    report = validate_session_metadata(metadata)
    assert not report.has_errors
    assert {"session.country_missing", "session.location_missing"} <= _codes(report)
    assert all(issue.severity is Severity.WARNING for issue in report.issues)


# ------------------------------------------------------------------------- drivers


def test_driver_requires_number_and_abbreviation() -> None:
    report = validate_driver(make_driver("", ""))
    assert report.has_errors
    assert {"driver.number_missing", "driver.abbreviation_missing"} <= _codes(report)


def test_driver_missing_team_is_a_warning() -> None:
    report = validate_driver(make_driver("16", "LEC", team_name=None))
    assert not report.has_errors
    assert "driver.team_missing" in _codes(report)


# ---------------------------------------------------------------------------- laps


def test_valid_lap_has_no_findings() -> None:
    assert validate_lap(make_lap(1)).issues == ()


def test_missing_lap_time_is_recorded_as_missing_not_zero() -> None:
    lap = make_lap(1, lap_time=None, sector1=None, sector2=None, sector3=None)
    report = validate_lap(lap)
    assert not report.has_errors
    assert "lap.time_missing" in _codes(report)
    assert lap.lap_time_seconds is None


def test_non_positive_lap_time_is_an_error() -> None:
    report = validate_lap(make_lap(1, lap_time=-1.0))
    assert report.has_errors
    assert "lap.time_non_positive" in _codes(report)


def test_invalid_lap_number_is_an_error() -> None:
    assert "lap.number_invalid" in _codes(validate_lap(make_lap(0)))


def test_sector_sum_mismatch_is_a_warning() -> None:
    report = validate_lap(make_lap(1, lap_time=90.0, sector1=10.0))
    assert not report.has_errors
    assert "lap.sector_sum_mismatch" in _codes(report)


# ----------------------------------------------------------------------- telemetry


def test_valid_telemetry_is_usable() -> None:
    frame = synthetic_telemetry(rows=12)
    result = validate_telemetry(frame)
    assert result.is_usable
    assert result.row_count == 12
    assert result.all_nan_rows == 0
    assert "Speed" in result.channels
    assert result.missing_channels == ()


def test_missing_optional_channels_warn_but_stay_usable() -> None:
    result = validate_telemetry(synthetic_telemetry(include_drs=False, include_position=False))
    assert result.is_usable
    assert {"DRS", "X", "Y", "Z"} <= set(result.missing_channels)
    assert "telemetry.channels_missing" in _codes(result.report)


def test_empty_frame_is_rejected() -> None:
    result = validate_telemetry(synthetic_telemetry(rows=0))
    assert not result.is_usable
    assert "telemetry.empty" in _codes(result.report)


def test_frame_without_time_basis_is_rejected() -> None:
    frame = pd.DataFrame({"Speed": [1.0, 2.0]})
    result = validate_telemetry(frame)
    assert not result.is_usable
    assert "telemetry.no_time_basis" in _codes(result.report)


def test_non_dataframe_is_rejected() -> None:
    result = validate_telemetry([1, 2, 3])  # type: ignore[arg-type]
    assert not result.is_usable
    assert "telemetry.not_a_frame" in _codes(result.report)


def test_nan_values_are_preserved_and_counted() -> None:
    frame = synthetic_telemetry(rows=5, nan_rows=(2,))
    before = frame.copy(deep=True)

    result = validate_telemetry(frame)

    assert result.is_usable
    pd.testing.assert_frame_equal(frame, before)
    assert pd.isna(frame["Speed"].iloc[2])


def test_all_nan_row_is_counted() -> None:
    frame = pd.DataFrame(
        {"Speed": [1.0, float("nan"), 3.0]},
        index=pd.date_range("2024-01-01", periods=3, freq="1s", tz="UTC"),
    )
    result = validate_telemetry(frame)
    assert result.all_nan_rows == 1
    assert "telemetry.empty_rows" in _codes(result.report)


def test_negative_speed_is_reported_without_clamping() -> None:
    frame = synthetic_telemetry(rows=4, negative_speed=True)
    result = validate_telemetry(frame)
    assert result.negative_speed_samples == 1
    assert frame["Speed"].iloc[1] == -5.0
    assert "telemetry.negative_speed" in _codes(result.report)


def test_unsorted_and_duplicate_timestamps_are_reported() -> None:
    frame = synthetic_telemetry(rows=4)
    frame = pd.concat([frame.iloc[[2, 0, 1]], frame.iloc[[1]]])

    result = validate_telemetry(frame)

    assert not result.report.has_errors
    assert "telemetry.index_unsorted" in _codes(result.report)
    assert "telemetry.index_duplicates" in _codes(result.report)
    assert result.duplicate_timestamps == 1


def test_infinite_values_are_reported_not_removed() -> None:
    frame = synthetic_telemetry(rows=3)
    frame.iloc[0, frame.columns.get_loc("Throttle")] = float("inf")

    result = validate_telemetry(frame)

    assert result.non_finite_values == 1
    assert "telemetry.non_finite" in _codes(result.report)
    assert frame["Throttle"].iloc[0] == float("inf")


def test_timedelta_channels_are_preserved() -> None:
    frame = synthetic_telemetry(rows=3)
    validate_telemetry(frame)
    assert pd.api.types.is_timedelta64_dtype(frame["Time"])
    assert pd.api.types.is_bool_dtype(frame["Brake"])
    assert isinstance(frame.index, pd.DatetimeIndex)
