"""Validation for session, driver, lap and telemetry data.

Principles encoded here:

- Missing is missing. Nothing is filled, interpolated, clamped or zeroed.
- Optional channels stay optional; absence produces a warning, never an error.
- Telemetry frames are validated, not rewritten: row order, values and dtypes are
  preserved so stored data still matches what FastF1 returned.
- Validation is pure: no database, filesystem or network access.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum

import pandas as pd

from apextrace.ingestion.dto import DriverInfo, LapInfo, SessionMetadata

#: Channels FastF1 may provide. None of them is guaranteed for every lap or
#: session, so these are used to report coverage, not to reject data.
KNOWN_TELEMETRY_CHANNELS: tuple[str, ...] = (
    "Speed",
    "Throttle",
    "Brake",
    "RPM",
    "nGear",
    "DRS",
    "Distance",
    "RelativeDistance",
    "X",
    "Y",
    "Z",
    "Time",
    "SessionTime",
    "Date",
    "Source",
    "Status",
)

TIME_BASIS_COLUMNS: tuple[str, ...] = ("Time", "SessionTime", "Date")


class Severity(StrEnum):
    """How serious a validation finding is."""

    INFO = "info"
    WARNING = "warning"
    ERROR = "error"


@dataclass(frozen=True, slots=True)
class ValidationIssue:
    """A single finding with a stable machine-readable code."""

    severity: Severity
    code: str
    message: str


@dataclass(frozen=True, slots=True)
class ValidationReport:
    """Collected findings for one validated object."""

    issues: tuple[ValidationIssue, ...] = field(default_factory=tuple)

    @property
    def errors(self) -> tuple[ValidationIssue, ...]:
        return tuple(issue for issue in self.issues if issue.severity is Severity.ERROR)

    @property
    def warnings(self) -> tuple[ValidationIssue, ...]:
        return tuple(issue for issue in self.issues if issue.severity is Severity.WARNING)

    @property
    def has_errors(self) -> bool:
        return any(issue.severity is Severity.ERROR for issue in self.issues)

    def extend(self, other: ValidationReport) -> ValidationReport:
        return ValidationReport(issues=self.issues + other.issues)


def _issue(severity: Severity, code: str, message: str) -> ValidationIssue:
    return ValidationIssue(severity=severity, code=code, message=message)


def validate_session_metadata(metadata: SessionMetadata) -> ValidationReport:
    """Validate session identity and scheduling metadata."""

    issues: list[ValidationIssue] = []

    if not 1950 <= metadata.year <= 2100:
        issues.append(_issue(Severity.ERROR, "session.year_out_of_range",
                             f"Season year {metadata.year} is outside 1950-2100"))
    if not metadata.event_name.strip():
        issues.append(_issue(Severity.ERROR, "session.event_name_missing",
                             "Event name is empty"))
    if metadata.round_number < 0:
        issues.append(_issue(Severity.ERROR, "session.round_number_invalid",
                             f"Round number {metadata.round_number} is negative"))
    if not metadata.session_code.strip():
        issues.append(_issue(Severity.ERROR, "session.code_missing",
                             "Session code is empty"))
    if not metadata.session_name.strip():
        issues.append(_issue(Severity.WARNING, "session.name_missing",
                             "Session name is empty; a fallback name is required"))

    if metadata.country is None:
        issues.append(_issue(Severity.WARNING, "session.country_missing",
                             "Country is unavailable from the source"))
    if metadata.location is None:
        issues.append(_issue(Severity.WARNING, "session.location_missing",
                             "Location is unavailable from the source"))
    if metadata.event_date is None:
        issues.append(_issue(Severity.WARNING, "session.event_date_missing",
                             "Event date is unavailable from the source"))
    if metadata.session_date is None:
        issues.append(_issue(Severity.WARNING, "session.date_missing",
                             "Session date is unavailable from the source"))
    if metadata.fastf1_version is None:
        issues.append(_issue(Severity.WARNING, "session.fastf1_version_missing",
                             "FastF1 version was not recorded"))

    return ValidationReport(issues=tuple(issues))


def validate_driver(driver: DriverInfo) -> ValidationReport:
    """Validate one driver entry."""

    issues: list[ValidationIssue] = []

    if not driver.number.strip():
        issues.append(_issue(Severity.ERROR, "driver.number_missing",
                             "Driver number is empty"))
    if not driver.abbreviation.strip():
        issues.append(_issue(Severity.ERROR, "driver.abbreviation_missing",
                             f"Driver {driver.number or '<unknown>'} has no abbreviation"))
    if not driver.full_name:
        issues.append(_issue(Severity.WARNING, "driver.name_missing",
                             f"Driver {driver.number} has no full name"))
    if not driver.team_name:
        issues.append(_issue(Severity.WARNING, "driver.team_missing",
                             f"Driver {driver.number} has no team name"))

    return ValidationReport(issues=tuple(issues))


def validate_lap(lap: LapInfo) -> ValidationReport:
    """Validate one lap's metadata.

    A missing lap time is a warning, not an error: out-laps, in-laps and aborted
    laps legitimately have no representative time. A *present* non-positive time
    is an error because it cannot describe a real lap.
    """

    issues: list[ValidationIssue] = []

    if lap.number < 1:
        issues.append(_issue(Severity.ERROR, "lap.number_invalid",
                             f"Lap number {lap.number} is not positive"))
    if lap.lap_time_seconds is None:
        issues.append(_issue(Severity.WARNING, "lap.time_missing",
                             f"Lap {lap.number} has no lap time"))
    elif lap.lap_time_seconds <= 0:
        issues.append(_issue(Severity.ERROR, "lap.time_non_positive",
                             f"Lap {lap.number} has non-positive lap time "
                             f"{lap.lap_time_seconds}"))

    for label, value in (
        ("sector1", lap.sector1_seconds),
        ("sector2", lap.sector2_seconds),
        ("sector3", lap.sector3_seconds),
    ):
        if value is not None and value <= 0:
            issues.append(_issue(Severity.ERROR, f"lap.{label}_non_positive",
                                 f"Lap {lap.number} has non-positive {label} time {value}"))

    if lap.lap_time_seconds is not None:
        sectors = (lap.sector1_seconds, lap.sector2_seconds, lap.sector3_seconds)
        present = [value for value in sectors if value is not None]
        if len(present) < 3:
            issues.append(_issue(Severity.WARNING, "lap.sectors_incomplete",
                                 f"Lap {lap.number} has {len(present)} of 3 sector times"))
        elif abs(sum(present) - lap.lap_time_seconds) > 0.05:
            issues.append(_issue(
                Severity.WARNING,
                "lap.sector_sum_mismatch",
                f"Lap {lap.number} sectors sum to {sum(present):.3f}s but lap time is "
                f"{lap.lap_time_seconds:.3f}s",
            ))

    if lap.compound is None:
        issues.append(_issue(Severity.WARNING, "lap.compound_missing",
                             f"Lap {lap.number} has no tyre compound"))
    if lap.stint_number is None:
        issues.append(_issue(Severity.WARNING, "lap.stint_missing",
                             f"Lap {lap.number} has no stint number"))

    return ValidationReport(issues=tuple(issues))


@dataclass(frozen=True, slots=True)
class TelemetryValidation:
    """Result of validating one telemetry frame."""

    report: ValidationReport
    row_count: int
    channels: tuple[str, ...]
    missing_channels: tuple[str, ...]
    all_nan_rows: int
    duplicate_timestamps: int
    non_finite_values: int
    negative_speed_samples: int

    @property
    def is_usable(self) -> bool:
        return not self.report.has_errors


def validate_telemetry(frame: pd.DataFrame) -> TelemetryValidation:
    """Validate a telemetry frame without changing it.

    Structural problems (empty frame, no time basis) are errors. Suspicious
    values (negative speed, non-finite numbers, unordered index) are reported as
    warnings and left untouched, because silently "fixing" source data would
    make the stored dataset disagree with FastF1.
    """

    if not isinstance(frame, pd.DataFrame):
        return TelemetryValidation(
            report=ValidationReport((
                _issue(Severity.ERROR, "telemetry.not_a_frame",
                       f"Expected a DataFrame, received {type(frame).__name__}"),
            )),
            row_count=0,
            channels=(),
            missing_channels=KNOWN_TELEMETRY_CHANNELS,
            all_nan_rows=0,
            duplicate_timestamps=0,
            non_finite_values=0,
            negative_speed_samples=0,
        )

    issues: list[ValidationIssue] = []
    channels = tuple(str(column) for column in frame.columns)
    missing = tuple(name for name in KNOWN_TELEMETRY_CHANNELS if name not in channels)
    row_count = int(len(frame))

    if row_count == 0:
        issues.append(_issue(Severity.ERROR, "telemetry.empty",
                             "Telemetry frame has no samples"))
    if not channels:
        issues.append(_issue(Severity.ERROR, "telemetry.no_channels",
                             "Telemetry frame has no columns"))

    datetime_index = isinstance(frame.index, pd.DatetimeIndex)
    has_time_column = any(name in frame.columns for name in TIME_BASIS_COLUMNS)
    if row_count and not datetime_index and not has_time_column:
        issues.append(_issue(
            Severity.ERROR,
            "telemetry.no_time_basis",
            "Telemetry has neither a DatetimeIndex nor a Time/SessionTime/Date column",
        ))

    if missing and row_count:
        issues.append(_issue(
            Severity.WARNING,
            "telemetry.channels_missing",
            f"Optional channels absent: {', '.join(missing)}",
        ))

    duplicate_timestamps = 0
    if datetime_index:
        if not frame.index.is_monotonic_increasing:
            issues.append(_issue(Severity.WARNING, "telemetry.index_unsorted",
                                 "Telemetry index is not monotonically increasing"))
        duplicate_timestamps = int(frame.index.duplicated().sum())
        if duplicate_timestamps:
            issues.append(_issue(Severity.WARNING, "telemetry.index_duplicates",
                                 f"{duplicate_timestamps} duplicated timestamps"))

    numeric = frame.select_dtypes(include="number")
    non_finite = 0
    if not numeric.empty:
        non_finite = int(
            (numeric == float("inf")).sum().sum() + (numeric == float("-inf")).sum().sum()
        )
        if non_finite:
            issues.append(_issue(Severity.WARNING, "telemetry.non_finite",
                                 f"{non_finite} telemetry values are infinite"))

    all_nan_rows = 0
    if row_count and channels:
        all_nan_rows = int(frame.isna().all(axis=1).sum())
        if all_nan_rows:
            issues.append(_issue(Severity.WARNING, "telemetry.empty_rows",
                                 f"{all_nan_rows} samples have no values in any channel"))

    negative_speed = 0
    if "Speed" in frame.columns and pd.api.types.is_numeric_dtype(frame["Speed"]):
        negative_speed = int((frame["Speed"] < 0).sum())
        if negative_speed:
            issues.append(_issue(Severity.WARNING, "telemetry.negative_speed",
                                 f"{negative_speed} samples have negative speed"))

    return TelemetryValidation(
        report=ValidationReport(issues=tuple(issues)),
        row_count=row_count,
        channels=channels,
        missing_channels=missing,
        all_nan_rows=all_nan_rows,
        duplicate_timestamps=duplicate_timestamps,
        non_finite_values=non_finite,
        negative_speed_samples=negative_speed,
    )
