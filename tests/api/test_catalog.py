"""Catalogue endpoint behaviour against an isolated temporary database."""

from __future__ import annotations

from fastapi.testclient import TestClient


def test_list_seasons_returns_newest_first_with_meta(seeded_client) -> None:
    client, seed = seeded_client

    response = client.get("/api/v1/seasons")

    assert response.status_code == 200
    body = response.json()
    assert [item["year"] for item in body["items"]] == [2022, 2021]
    assert set(body["items"][0]) == {"id", "year"}
    assert body["items"][0]["id"] == seed.season_ids[2022]
    assert body["meta"] == {"limit": 50, "offset": 0, "total": 2, "returned": 2}


def test_list_seasons_pagination_beyond_total_is_empty(seeded_client) -> None:
    client, _seed = seeded_client

    response = client.get("/api/v1/seasons", params={"limit": 1, "offset": 5})

    assert response.status_code == 200
    assert response.json()["items"] == []
    assert response.json()["meta"] == {"limit": 1, "offset": 5, "total": 2, "returned": 0}


def test_list_seasons_with_empty_catalogue(api_client: TestClient) -> None:
    response = api_client.get("/api/v1/seasons")

    assert response.status_code == 200
    assert response.json() == {
        "items": [],
        "meta": {"limit": 50, "offset": 0, "total": 0, "returned": 0},
    }


def test_list_events_orders_newest_season_then_round(seeded_client) -> None:
    client, _seed = seeded_client

    body = client.get("/api/v1/events").json()

    assert [item["name"] for item in body["items"]] == [
        "Bahrain Grand Prix",
        "Italian Grand Prix",
        "Spanish Grand Prix",
    ]
    assert [item["round_number"] for item in body["items"]] == [1, 16, 1]
    assert body["meta"] == {"limit": 50, "offset": 0, "total": 3, "returned": 3}


def test_list_events_filters_by_year(seeded_client) -> None:
    client, _seed = seeded_client

    body = client.get("/api/v1/events", params={"year": 2021}).json()

    assert body["meta"]["total"] == 1
    assert [item["name"] for item in body["items"]] == ["Spanish Grand Prix"]
    assert body["items"][0]["country"] == "Spain"


def test_list_events_filters_by_season_id(seeded_client) -> None:
    client, seed = seeded_client

    body = client.get("/api/v1/events", params={"season_id": seed.season_ids[2022]}).json()

    assert body["meta"]["total"] == 2
    assert all(item["season_id"] == seed.season_ids[2022] for item in body["items"])


def test_list_events_reports_the_season_year(seeded_client) -> None:
    client, _seed = seeded_client

    items = client.get("/api/v1/events").json()["items"]

    assert [(item["year"], item["round_number"]) for item in items] == [
        (2022, 1),
        (2022, 16),
        (2021, 1),
    ]


def test_list_events_unknown_year_is_empty(seeded_client) -> None:
    client, _seed = seeded_client

    body = client.get("/api/v1/events", params={"year": 1999}).json()

    assert body == {"items": [], "meta": {"limit": 50, "offset": 0, "total": 0, "returned": 0}}


def test_list_sessions_orders_and_reports_aggregate_counts(seeded_client) -> None:
    client, seed = seeded_client

    body = client.get("/api/v1/sessions").json()
    items = body["items"]

    assert body["meta"] == {"limit": 50, "offset": 0, "total": 5, "returned": 5}
    assert [item["id"] for item in items] == [
        seed.session_ids["2022-r1-q"],
        seed.session_ids["2022-r16-q"],
        seed.session_ids["2022-r16-r"],
        seed.session_ids["2021-r1-q"],
        seed.session_ids["2021-r1-r"],
    ]

    italian_qualifying = items[1]
    assert italian_qualifying["driver_count"] == 4
    assert italian_qualifying["lap_count"] == 8
    assert italian_qualifying["code"] == "Q"
    assert italian_qualifying["status"] == "pending"

    empty_race = items[4]
    assert empty_race["driver_count"] == 0
    assert empty_race["lap_count"] == 0


def test_list_sessions_filters_by_year_and_code_case_insensitively(seeded_client) -> None:
    client, seed = seeded_client

    body = client.get("/api/v1/sessions", params={"year": 2022, "session_code": "q"}).json()

    assert body["meta"]["total"] == 2
    assert [item["id"] for item in body["items"]] == [
        seed.session_ids["2022-r1-q"],
        seed.session_ids["2022-r16-q"],
    ]


def test_list_sessions_filters_by_event_id(seeded_client) -> None:
    client, seed = seeded_client

    body = client.get("/api/v1/sessions", params={"event_id": seed.event_ids["2022-r16"]}).json()

    assert body["meta"]["total"] == 2
    assert {item["code"] for item in body["items"]} == {"Q", "R"}


def test_list_sessions_paginates_with_total_larger_than_page(seeded_client) -> None:
    client, seed = seeded_client

    body = client.get("/api/v1/sessions", params={"limit": 2, "offset": 2}).json()

    assert body["meta"] == {"limit": 2, "offset": 2, "total": 5, "returned": 2}
    assert [item["id"] for item in body["items"]] == [
        seed.session_ids["2022-r16-r"],
        seed.session_ids["2021-r1-q"],
    ]


def test_session_detail_includes_event_and_season(seeded_client) -> None:
    client, seed = seeded_client
    session_id = seed.session_ids["2022-r16-q"]

    response = client.get(f"/api/v1/sessions/{session_id}")

    assert response.status_code == 200
    body = response.json()
    assert body["id"] == session_id
    assert body["driver_count"] == 4
    assert body["lap_count"] == 8
    assert body["event"] == {
        "id": seed.event_ids["2022-r16"],
        "season_id": seed.season_ids[2022],
        "year": 2022,
        "round_number": 16,
        "name": "Italian Grand Prix",
        "country": "Italy",
        "location": "Monza",
        "event_date": "2022-09-11",
    }
    assert body["season"] == {"id": seed.season_ids[2022], "year": 2022}


def test_session_detail_serialises_datetimes_as_utc_with_z(seeded_client) -> None:
    client, seed = seeded_client

    body = client.get(f"/api/v1/sessions/{seed.session_ids['2022-r16-q']}").json()

    assert body["session_date"] == "2022-09-10T14:00:00Z"
    assert body["session_start"] == "2022-09-10T14:00:00Z"
    assert body["session_end"] == "2022-09-10T15:00:00Z"
    assert body["last_ingested_at"] is None


def test_utc_serialisation_treats_naive_as_utc_and_offsets_aware_values() -> None:
    from datetime import UTC, datetime, timedelta, timezone

    from apextrace.schemas.common import utc_isoformat

    assert utc_isoformat(datetime(2022, 9, 10, 14, 0)) == "2022-09-10T14:00:00Z"
    assert utc_isoformat(datetime(2022, 9, 10, 14, 0, tzinfo=UTC)) == "2022-09-10T14:00:00Z"
    assert (
        utc_isoformat(datetime(2022, 9, 10, 16, 0, tzinfo=timezone(timedelta(hours=2))))
        == "2022-09-10T14:00:00Z"
    )


def test_session_detail_keeps_absent_values_null(seeded_client) -> None:
    client, seed = seeded_client
    session_id = seed.session_ids["2022-r1-q"]

    body = client.get(f"/api/v1/sessions/{session_id}").json()

    assert body["session_start"] is None
    assert body["session_end"] is None
    assert body["fastf1_version"] is None


def test_session_detail_not_found_uses_error_envelope(seeded_client) -> None:
    client, _seed = seeded_client

    response = client.get("/api/v1/sessions/9999")

    assert response.status_code == 404
    assert response.json() == {
        "error": {
            "code": "SESSION_NOT_FOUND",
            "message": "The requested session was not found.",
            "details": {},
        }
    }


def test_drivers_are_ordered_numerically(seeded_client) -> None:
    client, seed = seeded_client

    body = client.get(f"/api/v1/sessions/{seed.session_ids['2022-r16-q']}/drivers").json()

    assert [item["driver_number"] for item in body["items"]] == ["1", "2", "10", "16"]
    assert body["meta"]["total"] == 4
    assert body["items"][-1] == {
        "id": body["items"][-1]["id"],
        "driver_number": "16",
        "abbreviation": "LEC",
        "full_name": "Charles Leclerc",
        "team_name": "Synthetic Racing",
        "team_color": "123456",
    }
    assert set(body["items"][-1]) == {
        "id",
        "driver_number",
        "abbreviation",
        "full_name",
        "team_name",
        "team_color",
    }


def test_drivers_pagination(seeded_client) -> None:
    client, seed = seeded_client

    body = client.get(
        f"/api/v1/sessions/{seed.session_ids['2022-r16-q']}/drivers",
        params={"limit": 2, "offset": 2},
    ).json()

    assert [item["driver_number"] for item in body["items"]] == ["10", "16"]
    assert body["meta"] == {"limit": 2, "offset": 2, "total": 4, "returned": 2}


def test_drivers_for_a_session_without_drivers_is_empty(seeded_client) -> None:
    client, seed = seeded_client

    response = client.get(f"/api/v1/sessions/{seed.session_ids['2021-r1-r']}/drivers")

    assert response.status_code == 200
    assert response.json() == {
        "items": [],
        "meta": {"limit": 50, "offset": 0, "total": 0, "returned": 0},
    }


def test_drivers_for_unknown_session_is_not_found(seeded_client) -> None:
    client, _seed = seeded_client

    response = client.get("/api/v1/sessions/9999/drivers")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "SESSION_NOT_FOUND"


def test_laps_are_ordered_by_numeric_driver_then_lap(seeded_client) -> None:
    client, seed = seeded_client

    body = client.get(f"/api/v1/sessions/{seed.session_ids['2022-r16-q']}/laps").json()

    assert [(item["driver_number"], item["lap_number"]) for item in body["items"]] == [
        ("1", 1),
        ("1", 2),
        ("2", 1),
        ("10", 1),
        ("10", 2),
        ("16", 1),
        ("16", 2),
        ("16", 3),
    ]
    assert body["meta"] == {"limit": 50, "offset": 0, "total": 8, "returned": 8}


def test_laps_filter_by_driver_number(seeded_client) -> None:
    client, seed = seeded_client

    body = client.get(
        f"/api/v1/sessions/{seed.session_ids['2022-r16-q']}/laps",
        params={"driver_number": "16"},
    ).json()

    assert body["meta"]["total"] == 3
    assert [item["lap_number"] for item in body["items"]] == [1, 2, 3]
    assert [item["has_telemetry"] for item in body["items"]] == [True, True, False]
    assert [item["telemetry_status"] for item in body["items"]] == [
        "available",
        "available",
        "pending",
    ]


def test_laps_filter_by_telemetry_status(seeded_client) -> None:
    client, seed = seeded_client
    session_id = seed.session_ids["2022-r16-q"]

    available = client.get(
        f"/api/v1/sessions/{session_id}/laps",
        params={"telemetry_status": "available"},
    ).json()
    pending = client.get(
        f"/api/v1/sessions/{session_id}/laps",
        params={"telemetry_status": "pending"},
    ).json()

    assert available["meta"]["total"] == 2
    assert pending["meta"]["total"] == 6
    assert available["meta"]["total"] + pending["meta"]["total"] == 8


def test_laps_pagination_with_total_larger_than_page(seeded_client) -> None:
    client, seed = seeded_client

    body = client.get(
        f"/api/v1/sessions/{seed.session_ids['2022-r16-q']}/laps",
        params={"limit": 3, "offset": 6},
    ).json()

    assert body["meta"] == {"limit": 3, "offset": 6, "total": 8, "returned": 2}
    assert [(item["driver_number"], item["lap_number"]) for item in body["items"]] == [
        ("16", 2),
        ("16", 3),
    ]


def test_missing_lap_time_is_null_not_zero(seeded_client) -> None:
    client, seed = seeded_client

    body = client.get(f"/api/v1/sessions/{seed.session_ids['2022-r16-r']}/laps").json()

    assert body["meta"]["total"] == 2
    for item in body["items"]:
        assert item["lap_time_seconds"] is None
        assert item["sector1_seconds"] is None
        assert item["telemetry_status"] == "unavailable"


def test_laps_for_unknown_session_is_not_found(seeded_client) -> None:
    client, _seed = seeded_client

    response = client.get("/api/v1/sessions/9999/laps")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "SESSION_NOT_FOUND"
