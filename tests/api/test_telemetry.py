"""Telemetry endpoint behaviour against real Parquet files in a temp store.

The frames are synthetic arithmetic written through the real Phase 1 store, so
the loader, preparation, alignment and delta engines all run for real while
``data/telemetry`` is never touched.
"""

from __future__ import annotations

import inspect

import pytest
from fastapi import FastAPI

from apextrace.api.v1.routes import telemetry as telemetry_routes


def test_channel_registry_reports_the_declared_contract(api_client) -> None:
    body = api_client.get("/api/v1/telemetry/channels").json()

    assert len(body["channels"]) == 18
    assert body["alignable_count"] == 12
    assert body["default_channels"] == ["Speed", "Throttle", "Brake", "nGear", "RPM", "DRS"]
    by_name = {channel["name"]: channel for channel in body["channels"]}
    assert by_name["Speed"]["resampling"] == "linear"
    assert by_name["Speed"]["alignable"] is True
    assert by_name["Brake"]["category"] == "boolean"
    assert by_name["Distance"]["alignable"] is False
    assert by_name["Distance"]["default_overlay"] is False
    assert by_name["Speed"]["default_overlay"] is True


def test_single_lap_telemetry_returns_aligned_series(telemetry_client, telemetry_catalog) -> None:
    response = telemetry_client.get(
        f"/api/v1/sessions/{telemetry_catalog.session_id}"
        f"/laps/{telemetry_catalog.clean_slow_lap}/telemetry"
    )

    assert response.status_code == 200
    body = response.json()
    assert body["lap"]["id"] == telemetry_catalog.clean_slow_lap
    assert body["lap"]["driver_number"] == "16"
    assert body["alignment"] == {
        "algorithm": "distance-grid-v1",
        "spacing_m": 5.0,
        "start_m": 0.0,
        "end_m": 200.0,
        "point_count": 41,
        "max_gap_m": 50.0,
        "lap_count": 1,
    }
    assert body["distance_m"][0] == 0.0
    assert body["distance_m"][-1] == 200.0
    assert body["elapsed_seconds"][-1] == 5.0
    assert [channel["name"] for channel in body["channels"]] == [
        "Speed",
        "Throttle",
        "Brake",
        "nGear",
        "RPM",
        "DRS",
    ]
    speed = body["channels"][0]
    assert speed["unit"] == "km/h"
    assert speed["point_count"] == 41
    assert speed["valid_count"] == 41
    assert speed["values"][0] == 100.0
    assert speed["values"][-1] == 200.0
    assert body["warnings"] == []


def test_telemetry_provenance_hides_the_storage_path(telemetry_client, telemetry_catalog) -> None:
    body = telemetry_client.get(
        f"/api/v1/sessions/{telemetry_catalog.session_id}"
        f"/laps/{telemetry_catalog.clean_slow_lap}/telemetry"
    ).json()

    provenance = body["provenance"]
    assert set(provenance) == {
        "dataset_id",
        "row_count",
        "columns",
        "storage_schema_version",
        "checksum",
        "fastf1_version",
    }
    assert provenance["row_count"] == 21
    assert provenance["columns"] == ["Speed", "Throttle"]
    assert len(provenance["checksum"]) == 64
    assert "parquet" not in str(body)
    assert "2022/16" not in str(body)


def test_channel_selection_preserves_order_and_dedupes(telemetry_client, telemetry_catalog) -> None:
    body = telemetry_client.get(
        f"/api/v1/sessions/{telemetry_catalog.session_id}"
        f"/laps/{telemetry_catalog.clean_slow_lap}/telemetry",
        params={"channels": ["RPM,Speed", "Speed"]},
    ).json()

    assert [channel["name"] for channel in body["channels"]] == ["RPM", "Speed"]


def test_missing_channel_is_omitted_with_a_warning(telemetry_client, telemetry_catalog) -> None:
    response = telemetry_client.get(
        f"/api/v1/sessions/{telemetry_catalog.session_id}"
        f"/laps/{telemetry_catalog.clean_slow_lap}/telemetry",
        params={"channels": ["Speed", "Z"]},
    )

    assert response.status_code == 200
    body = response.json()
    assert [channel["name"] for channel in body["channels"]] == ["Speed"]
    assert body["warnings"] == [
        {
            "code": "channel_unavailable",
            "message": "Channel 'Z' is missing from this lap and was omitted",
        }
    ]


def test_gapped_lap_reports_missing_points_as_null(telemetry_client, telemetry_catalog) -> None:
    response = telemetry_client.get(
        f"/api/v1/sessions/{telemetry_catalog.session_id}"
        f"/laps/{telemetry_catalog.gapped_lap}/telemetry",
        params={"channels": ["Speed"]},
    )

    assert response.status_code == 200
    body = response.json()
    values = body["channels"][0]["values"]
    assert None in values
    assert body["channels"][0]["valid_count"] < body["channels"][0]["point_count"]
    assert "NaN" not in response.text
    assert "Infinity" not in response.text


def test_oversized_single_lap_request_is_rejected_then_round_trips(
    telemetry_client, telemetry_catalog
) -> None:
    url = (
        f"/api/v1/sessions/{telemetry_catalog.session_id}"
        f"/laps/{telemetry_catalog.clean_slow_lap}/telemetry"
    )

    rejected = telemetry_client.get(url, params={"spacing_m": 1.0, "max_points": 100})

    assert rejected.status_code == 422
    error = rejected.json()["error"]
    assert error["code"] == "TELEMETRY_TOO_LARGE"
    details = error["details"]
    assert details["point_count"] == 201
    assert details["max_points"] == 100
    assert details["span_m"] == 200.0
    assert details["minimum_spacing_m"] == 2.021

    retried = telemetry_client.get(
        url,
        params={
            "spacing_m": details["minimum_spacing_m"],
            "max_points": details["max_points"],
        },
    )

    assert retried.status_code == 200
    assert retried.json()["alignment"]["point_count"] <= details["max_points"]


def test_oversized_grid_with_no_permitted_spacing_reports_a_point_limit() -> None:
    """A spacing beyond the endpoint's own bound is not actionable advice."""

    from apextrace.analytics.results import AlignmentMetadata
    from apextrace.services.errors import OversizedRequest
    from apextrace.services.telemetry_service import enforce_max_points

    metadata = AlignmentMetadata(
        spacing_m=1.0,
        start_m=0.0,
        end_m=5462.0,
        point_count=5463,
        max_gap_m=50.0,
        lap_count=1,
    )

    with pytest.raises(OversizedRequest) as info:
        enforce_max_points(metadata, 100)

    assert info.value.minimum_spacing_m == 50.0
    assert info.value.required_max_points == 110
    assert "raise max_points" in info.value.message


def test_compare_returns_delta_and_intervals(telemetry_client, telemetry_catalog) -> None:
    response = telemetry_client.get(
        "/api/v1/telemetry/compare",
        params={
            "session_id": telemetry_catalog.session_id,
            "reference_lap_id": telemetry_catalog.clean_slow_lap,
            "target_lap_id": telemetry_catalog.clean_fast_lap,
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert body["reference"]["id"] == telemetry_catalog.clean_slow_lap
    assert body["target"]["id"] == telemetry_catalog.clean_fast_lap
    assert body["alignment"]["lap_count"] == 2
    assert [lap["role"] for lap in body["laps"]] == ["reference", "target"]
    assert body["delta"]["point_count"] == 41
    assert body["delta"]["valid_count"] == 41
    assert body["delta"]["sign_convention"].startswith(
        "delta_seconds = target_elapsed_seconds - reference_elapsed_seconds"
    )
    # The target lap covers 200 m in 4 s versus 5 s for the reference.
    assert body["delta"]["values"][-1] == -1.0
    assert body["intervals"]["net_change_seconds"] < 0
    assert body["intervals"]["config"]["min_interval_distance_m"] == 50.0
    assert body["intervals"]["intervals"]


def test_swapping_reference_and_target_negates_the_delta(
    telemetry_client, telemetry_catalog
) -> None:
    params = {
        "session_id": telemetry_catalog.session_id,
        "spacing_m": 5.0,
    }

    forward = telemetry_client.get(
        "/api/v1/telemetry/compare",
        params={
            **params,
            "reference_lap_id": telemetry_catalog.clean_slow_lap,
            "target_lap_id": telemetry_catalog.clean_fast_lap,
        },
    ).json()
    reverse = telemetry_client.get(
        "/api/v1/telemetry/compare",
        params={
            **params,
            "reference_lap_id": telemetry_catalog.clean_fast_lap,
            "target_lap_id": telemetry_catalog.clean_slow_lap,
        },
    ).json()

    assert forward["delta"]["values"] == [
        None if value is None else -value for value in reverse["delta"]["values"]
    ]
    assert forward["intervals"]["net_change_seconds"] == pytest.approx(
        -reverse["intervals"]["net_change_seconds"]
    )


def test_comparing_a_lap_with_itself_has_no_delta(telemetry_client, telemetry_catalog) -> None:
    body = telemetry_client.get(
        "/api/v1/telemetry/compare",
        params={
            "session_id": telemetry_catalog.session_id,
            "reference_lap_id": telemetry_catalog.clean_fast_lap,
            "target_lap_id": telemetry_catalog.clean_fast_lap,
        },
    ).json()

    assert body["delta"]["values"] == [0.0] * body["delta"]["point_count"]
    assert body["intervals"]["net_change_seconds"] == 0.0


def test_compare_can_omit_delta_and_intervals(telemetry_client, telemetry_catalog) -> None:
    body = telemetry_client.get(
        "/api/v1/telemetry/compare",
        params={
            "session_id": telemetry_catalog.session_id,
            "reference_lap_id": telemetry_catalog.clean_slow_lap,
            "target_lap_id": telemetry_catalog.clean_fast_lap,
            "include_delta": False,
            "include_intervals": False,
        },
    ).json()

    assert body["delta"] is None
    assert body["intervals"] is None
    assert len(body["laps"]) == 2


def test_oversized_compare_measures_the_shared_grid_then_round_trips(
    telemetry_client, telemetry_catalog
) -> None:
    params = {
        "session_id": telemetry_catalog.session_id,
        "reference_lap_id": telemetry_catalog.clean_slow_lap,
        "target_lap_id": telemetry_catalog.clean_fast_lap,
        "spacing_m": 1.0,
        "max_points": 100,
    }

    rejected = telemetry_client.get("/api/v1/telemetry/compare", params=params)

    assert rejected.status_code == 422
    error = rejected.json()["error"]
    assert error["code"] == "TELEMETRY_TOO_LARGE"
    assert error["details"]["point_count"] == 201

    retried = telemetry_client.get(
        "/api/v1/telemetry/compare",
        params={
            **params,
            "spacing_m": error["details"]["minimum_spacing_m"],
        },
    )

    assert retried.status_code == 200
    assert retried.json()["delta"]["point_count"] <= 100


def test_telemetry_routes_are_synchronous(api_app: FastAPI) -> None:
    """The engine is CPU-bound, so handlers must run in FastAPI's thread pool."""

    paths = api_app.openapi()["paths"]
    assert {
        "/api/v1/telemetry/channels",
        "/api/v1/telemetry/compare",
        "/api/v1/sessions/{session_id}/laps/{lap_id}/telemetry",
    } <= set(paths)

    for endpoint in (
        telemetry_routes.list_channels,
        telemetry_routes.get_lap_telemetry,
        telemetry_routes.compare_laps,
    ):
        assert not inspect.iscoroutinefunction(endpoint)
