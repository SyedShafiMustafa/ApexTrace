"""Failure matrix for the corner endpoints."""

from __future__ import annotations

import json

from conftest import CatalogSeed, TelemetrySeed, corner_snapshot_payload
from fastapi.testclient import TestClient

from apextrace.services.corner_metadata import CornerSnapshotStore


def _url(session_id: int, corner: int | None = None) -> str:
    base = f"/api/v1/sessions/{session_id}/corners"
    return base if corner is None else f"{base}/{corner}"


def _error(response) -> dict[str, object]:
    assert response.headers["content-type"].startswith("application/json")
    return response.json()["error"]


def test_unknown_session_is_not_found(telemetry_client: TestClient) -> None:
    response = telemetry_client.get(_url(999_999))

    assert response.status_code == 404, response.text
    error = _error(response)
    assert error["code"] == "SESSION_NOT_FOUND"
    assert error["details"] == {}


def test_session_without_a_snapshot_is_unavailable(
    telemetry_client: TestClient,
    catalog: CatalogSeed,
) -> None:
    response = telemetry_client.get(_url(catalog.session_ids["2022-r16-r"]))

    assert response.status_code == 503, response.text
    error = _error(response)
    assert error["code"] == "CORNER_METADATA_UNAVAILABLE"
    assert error["details"] == {
        "year": 2022,
        "round_number": 16,
        "session_code": "R",
        "reason": "missing",
    }
    assert "2022-r16-R.json" not in response.text


def test_unknown_corner_number_is_not_found(
    telemetry_client: TestClient,
    telemetry_catalog: TelemetrySeed,
) -> None:
    response = telemetry_client.get(_url(telemetry_catalog.session_id, 99))

    assert response.status_code == 404, response.text
    error = _error(response)
    assert error["code"] == "CORNER_NOT_FOUND"
    assert error["details"] == {"corner_number": 99}


def test_driver_without_lap_is_rejected(
    telemetry_client: TestClient,
    telemetry_catalog: TelemetrySeed,
) -> None:
    response = telemetry_client.get(
        _url(telemetry_catalog.session_id, 1), params={"driver_number": "16"}
    )

    assert response.status_code == 422, response.text
    error = _error(response)
    assert error["code"] == "INVALID_PARAMETER"
    assert error["details"]["errors"][0]["location"] == "query"


def test_lap_without_driver_is_rejected(
    telemetry_client: TestClient,
    telemetry_catalog: TelemetrySeed,
) -> None:
    response = telemetry_client.get(_url(telemetry_catalog.session_id, 1), params={"lap_number": 1})

    assert response.status_code == 422, response.text
    assert _error(response)["code"] == "INVALID_PARAMETER"


def test_lap_not_in_session_is_not_found(
    telemetry_client: TestClient,
    telemetry_catalog: TelemetrySeed,
) -> None:
    response = telemetry_client.get(
        _url(telemetry_catalog.session_id, 1),
        params={"driver_number": "16", "lap_number": 77},
    )

    assert response.status_code == 404, response.text
    error = _error(response)
    assert error["code"] == "LAP_NOT_FOUND"
    assert error["details"] == {"driver_number": "16", "lap_number": 77}


def test_lap_without_a_dataset_is_not_found(
    telemetry_client: TestClient,
    telemetry_catalog: TelemetrySeed,
) -> None:
    response = telemetry_client.get(
        _url(telemetry_catalog.session_id, 1),
        params={"driver_number": "2", "lap_number": 1},
    )

    assert response.status_code == 404, response.text
    error = _error(response)
    assert error["code"] == "TELEMETRY_NOT_FOUND"
    assert error["details"] == {"lap_id": telemetry_catalog.no_dataset_lap}


def test_lap_without_a_time_channel_is_insufficient(
    telemetry_client: TestClient,
    telemetry_catalog: TelemetrySeed,
) -> None:
    response = telemetry_client.get(
        _url(telemetry_catalog.session_id, 1),
        params={"driver_number": "16", "lap_number": 2},
    )

    assert response.status_code == 422, response.text
    error = _error(response)
    assert error["code"] == "TELEMETRY_INSUFFICIENT"
    assert error["details"]["lap_id"] == telemetry_catalog.unusable_lap


def test_snapshot_with_unordered_markers_is_unavailable(
    telemetry_client: TestClient,
    telemetry_catalog: TelemetrySeed,
    corner_snapshot_store: CornerSnapshotStore,
) -> None:
    payload = corner_snapshot_payload()
    payload["corners"] = [
        {"number": 1, "letter": "", "x": 0.0, "y": 0.0, "angle": 0.0, "marker_distance_m": 190.0},
        {"number": 2, "letter": "", "x": 0.0, "y": 0.0, "angle": 0.0, "marker_distance_m": 40.0},
    ]
    payload["corner_count"] = 2
    (corner_snapshot_store.root / "2022-r16-Q.json").write_text(
        json.dumps(payload), encoding="utf-8"
    )

    response = telemetry_client.get(_url(telemetry_catalog.session_id))

    assert response.status_code == 503, response.text
    error = _error(response)
    assert error["code"] == "CORNER_METADATA_UNAVAILABLE"
    assert error["details"]["reason"] == "invalid"


def test_corrupt_snapshot_is_unavailable(
    telemetry_client: TestClient,
    telemetry_catalog: TelemetrySeed,
    corner_snapshot_store: CornerSnapshotStore,
) -> None:
    (corner_snapshot_store.root / "2022-r16-Q.json").write_text("{not json", encoding="utf-8")

    response = telemetry_client.get(_url(telemetry_catalog.session_id))

    assert response.status_code == 503, response.text
    assert _error(response)["details"]["reason"] == "invalid"


def test_paging_bounds_are_validated(
    telemetry_client: TestClient,
    telemetry_catalog: TelemetrySeed,
) -> None:
    for params in ({"limit": 0}, {"limit": 201}, {"offset": -1}):
        response = telemetry_client.get(_url(telemetry_catalog.session_id), params=params)
        assert response.status_code == 422, (params, response.text)
        assert _error(response)["code"] == "INVALID_PARAMETER"


def test_corner_number_must_be_positive(
    telemetry_client: TestClient,
    telemetry_catalog: TelemetrySeed,
) -> None:
    response = telemetry_client.get(_url(telemetry_catalog.session_id, 0))

    assert response.status_code == 422, response.text
    assert _error(response)["code"] == "INVALID_PARAMETER"
