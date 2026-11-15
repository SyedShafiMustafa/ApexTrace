"""Catalogue response contracts: seasons, events, sessions, drivers and laps."""

from __future__ import annotations

from datetime import date

from pydantic import BaseModel, ConfigDict, Field

from apextrace.schemas.common import UtcDatetime


class SeasonSchema(BaseModel):
    """One calendar year present in the catalogue."""

    model_config = ConfigDict(from_attributes=True)

    id: int = Field(description="Season identifier.", examples=[1])
    year: int = Field(description="Calendar year.", examples=[2022])


class EventSchema(BaseModel):
    """One Grand Prix within a season."""

    model_config = ConfigDict(from_attributes=True)

    id: int = Field(description="Event identifier.", examples=[1])
    season_id: int = Field(description="Season the event belongs to.", examples=[1])
    year: int = Field(
        description="Calendar year of the event's season, resolved without extra queries.",
        examples=[2022],
    )
    round_number: int = Field(description="Round within the season.", examples=[16])
    name: str = Field(
        description="Event name as stored from the source.", examples=["Italian Grand Prix"]
    )
    country: str | None = Field(
        description="Country, when the source provided one.", examples=["Italy"]
    )
    location: str | None = Field(
        description="Location, when the source provided one.", examples=["Monza"]
    )
    event_date: date | None = Field(description="Event date, when known.", examples=["2022-09-11"])


class SessionSchema(BaseModel):
    """A timed session with its participant and lap totals."""

    id: int = Field(description="Session identifier.", examples=[1])
    event_id: int = Field(description="Event the session belongs to.", examples=[1])
    code: str = Field(description="Session code as stored.", examples=["Q"])
    name: str = Field(description="Session name.", examples=["Qualifying"])
    session_date: UtcDatetime | None = Field(description="Session date in UTC (``Z``), when known.")
    session_start: UtcDatetime | None = Field(
        description="Session start in UTC (``Z``), when known."
    )
    session_end: UtcDatetime | None = Field(description="Session end in UTC (``Z``), when known.")
    status: str = Field(description="Ingestion status of the session.", examples=["completed"])
    fastf1_version: str | None = Field(description="FastF1 version recorded at ingestion.")
    last_ingested_at: UtcDatetime | None = Field(
        description="Last successful ingestion time in UTC (``Z``)."
    )
    driver_count: int = Field(description="Drivers stored for this session.", examples=[20])
    lap_count: int = Field(description="Laps stored for this session.", examples=[260])


class SessionDetailSchema(SessionSchema):
    """A session with its event and season context."""

    event: EventSchema
    season: SeasonSchema


class DriverSchema(BaseModel):
    """A driver's participation in one session."""

    model_config = ConfigDict(from_attributes=True)

    id: int = Field(description="Session-driver identifier.", examples=[5])
    driver_number: str = Field(description="Driver number as stored.", examples=["16"])
    abbreviation: str = Field(description="Three-letter abbreviation.", examples=["LEC"])
    full_name: str | None = Field(
        description="Full name, when known.", examples=["Charles Leclerc"]
    )
    team_name: str | None = Field(description="Team name, when known.", examples=["Ferrari"])
    team_color: str | None = Field(
        description="Team colour as stored (no leading '#').", examples=["DC0000"]
    )


class LapSchema(BaseModel):
    """Lap metadata, including whether a telemetry dataset exists.

    Timing columns stay ``null`` when the source had no value. A missing lap time
    is never reported as zero.
    """

    id: int = Field(description="Lap identifier, unique across sessions.", examples=[15])
    session_id: int = Field(description="Session the lap belongs to.", examples=[1])
    driver_number: str = Field(description="Driver number within the session.", examples=["1"])
    driver_abbreviation: str = Field(description="Driver abbreviation.", examples=["VER"])
    lap_number: int = Field(description="Lap number within the driver's session.", examples=[2])
    lap_time_seconds: float | None = Field(
        description="Recorded lap time in seconds.", examples=[82.023]
    )
    sector1_seconds: float | None = Field(description="Sector 1 time in seconds.")
    sector2_seconds: float | None = Field(description="Sector 2 time in seconds.")
    sector3_seconds: float | None = Field(description="Sector 3 time in seconds.")
    stint_number: int | None = Field(description="Stint number, when known.")
    compound: str | None = Field(description="Tyre compound as stored.", examples=["SOFT"])
    tyre_life_laps: float | None = Field(description="Tyre life in laps, when known.")
    is_fresh_tyre: bool | None = Field(description="Whether the tyre set was new.")
    is_personal_best: bool | None = Field(description="Whether the lap was a personal best.")
    is_deleted: bool | None = Field(description="Whether the source marked the lap deleted.")
    telemetry_status: str = Field(
        description="Telemetry availability for this lap.",
        examples=["available"],
    )
    telemetry_failure_reason: str | None = Field(
        description="Why telemetry is unavailable, when the source recorded a reason."
    )
    has_telemetry: bool = Field(
        description="True when a Parquet dataset is registered for this lap.",
        examples=[True],
    )
