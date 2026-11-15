"""Prove that list endpoints do not issue per-row queries.

Statements are counted through a SQLAlchemy ``before_cursor_execute`` listener on
the temporary database's engine, so the assertion is about real SQL emitted for a
real request, not about an internal helper.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from sqlalchemy import event
from sqlalchemy.engine import Engine

from apextrace.repositories.participants import LapRepository, SessionDriverRepository


@contextmanager
def count_statements(engine: Engine) -> Iterator[list[str]]:
    statements: list[str] = []

    def _record(
        connection: Any,
        cursor: Any,
        statement: str,
        parameters: Any,
        context: Any,
        executemany: bool,
    ) -> None:
        statements.append(statement)

    event.listen(engine, "before_cursor_execute", _record)
    try:
        yield statements
    finally:
        event.remove(engine, "before_cursor_execute", _record)


def test_session_list_query_count_does_not_grow_with_page_size(seeded_client, api_database) -> None:
    client, _seed = seeded_client

    with count_statements(api_database.engine) as single_page:
        response = client.get("/api/v1/sessions", params={"limit": 1})
    assert response.status_code == 200
    assert response.json()["meta"]["total"] == 5

    with count_statements(api_database.engine) as full_page:
        response = client.get("/api/v1/sessions", params={"limit": 5})
    assert response.status_code == 200
    assert len(response.json()["items"]) == 5

    assert len(full_page) == len(single_page) <= 5


def test_lap_list_query_count_does_not_grow_with_page_size(seeded_client, api_database) -> None:
    client, seed = seeded_client
    session_id = seed.session_ids["2022-r16-q"]

    with count_statements(api_database.engine) as single_page:
        response = client.get(f"/api/v1/sessions/{session_id}/laps", params={"limit": 1})
    assert response.status_code == 200
    assert response.json()["meta"]["total"] == 8

    with count_statements(api_database.engine) as full_page:
        response = client.get(f"/api/v1/sessions/{session_id}/laps", params={"limit": 8})
    assert response.status_code == 200
    assert len(response.json()["items"]) == 8

    assert len(full_page) == len(single_page) <= 6


def test_event_list_query_count_does_not_grow_with_page_size(seeded_client, api_database) -> None:
    """Event payloads carry the season year, so the season must be joined once."""

    client, _seed = seeded_client

    with count_statements(api_database.engine) as single_page:
        response = client.get("/api/v1/events", params={"limit": 1})
    assert response.status_code == 200
    assert response.json()["items"][0]["year"] == 2022

    with count_statements(api_database.engine) as full_page:
        response = client.get("/api/v1/events", params={"limit": 3})
    assert response.status_code == 200
    assert len(response.json()["items"]) == 3
    assert all("year" in item for item in response.json()["items"])

    assert len(full_page) == len(single_page) <= 3


def test_lap_telemetry_query_count_does_not_grow_with_catalogue(
    telemetry_client, telemetry_catalog, api_database
) -> None:
    url = (
        f"/api/v1/sessions/{telemetry_catalog.session_id}"
        f"/laps/{telemetry_catalog.clean_slow_lap}/telemetry"
    )

    with count_statements(api_database.engine) as before:
        response = telemetry_client.get(url)
    assert response.status_code == 200

    # Add unrelated participants and laps; a single-lap read must not notice them.
    with api_database.session() as session:
        driver = SessionDriverRepository(session).upsert(
            telemetry_catalog.session_id,
            driver_number="99",
            abbreviation="TST",
            full_name="Test Driver",
            team_name="Synthetic Racing",
            team_color="123456",
        )
        for lap_number in range(1, 6):
            LapRepository(session).upsert(
                driver.id,
                lap_number=lap_number,
                lap_start_time_seconds=None,
                lap_time_seconds=90.0,
                sector1_seconds=None,
                sector2_seconds=None,
                sector3_seconds=None,
                stint_number=1,
                compound="SOFT",
                tyre_life_laps=1.0,
                is_fresh_tyre=True,
                pit_in_time_seconds=None,
                pit_out_time_seconds=None,
                is_personal_best=False,
                is_deleted=False,
            )

    with count_statements(api_database.engine) as after:
        response = telemetry_client.get(url)
    assert response.status_code == 200

    assert len(after) == len(before) <= 8


def test_empty_session_lap_list_does_not_query_per_driver(seeded_client, api_database) -> None:
    client, seed = seeded_client

    with count_statements(api_database.engine) as statements:
        response = client.get(f"/api/v1/sessions/{seed.session_ids['2021-r1-r']}/laps")

    assert response.status_code == 200
    assert response.json()["meta"]["total"] == 0
    assert len(statements) <= 5
