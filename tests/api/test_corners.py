"""Corner endpoints against synthetic telemetry and a synthetic marker snapshot."""

from __future__ import annotations

import inspect

import numpy as np
import pytest
from analytics_support import lap_frame
from conftest import TelemetrySeed
from fastapi.testclient import TestClient

from apextrace.api.v1.routes import corners as corner_routes
from apextrace.db.database import Database
from apextrace.repositories.datasets import TelemetryDatasetRepository
from apextrace.repositories.participants import LapRepository, SessionDriverRepository
from apextrace.storage.telemetry_store import TelemetryStore


def _url(session_id: int, corner: int | None = None) -> str:
    base = f"/api/v1/sessions/{session_id}/corners"
    return base if corner is None else f"{base}/{corner}"


def test_list_corners_returns_circuit_metadata_and_windows(
    telemetry_client: TestClient,
    telemetry_catalog: TelemetrySeed,
) -> None:
    response = telemetry_client.get(_url(telemetry_catalog.session_id))

    assert response.status_code == 200, response.text
    body = response.json()

    assert body["meta"] == {"limit": 50, "offset": 0, "total": 3, "returned": 3}
    circuit = body["circuit"]
    assert circuit["circuit_id"] == 39
    assert circuit["circuit_name"] == "Monza"
    assert circuit["rotation"] == 95.0
    assert circuit["corner_count"] == 3
    assert circuit["source"] == "Synthetic markers"
    assert circuit["fastf1_version"] == "3.9.0"
    assert circuit["generated_at"] == "2026-11-01T12:00:00Z"
    assert circuit["reference_lap"] == {
        "driver_number": "16",
        "lap_number": 1,
        "lap_time_seconds": 81.0,
    }

    config = body["window_config"]
    assert config["algorithm"] == "corner-analysis-v1"
    assert config["version"] == "corner-window-v1"
    assert config["approach_m"] == 60.0
    assert config["entry_before_marker_m"] == 20.0
    assert config["min_speed_pre_marker_m"] == 30.0
    assert config["min_speed_post_marker_m"] == 30.0
    assert config["exit_after_marker_m"] == 20.0
    assert config["max_gap_m"] == 40.0
    assert config["min_valid_speed_samples"] == 4

    labels = [item["label"] for item in body["items"]]
    assert labels == ["1", "2", "3"]

    first = body["items"][0]
    assert first["number"] == 1
    assert first["letter"] == ""
    assert first["source_index"] == 0
    assert first["marker_distance_m"] == 40.0
    assert first["coordinate"] == {"x": 1.0, "y": 2.0}
    window = first["window"]
    assert window["marker_distance_m"] == 40.0
    assert window["entry_distance_m"] == 20.0
    assert window["exit_distance_m"] == 60.0
    assert window["min_speed_window"] == {"start_m": 10.0, "end_m": 70.0}
    assert window["braking_search_window"] == {"start_m": -20.0, "end_m": 40.0}
    assert window["lap_length_m"] is None
    assert window["wrapped_entry_distance_m"] is None
    assert window["wrapped_exit_distance_m"] is None
    assert window["wraps_start_finish"] is False


def test_list_corners_paginates(
    telemetry_client: TestClient,
    telemetry_catalog: TelemetrySeed,
) -> None:
    response = telemetry_client.get(
        _url(telemetry_catalog.session_id), params={"limit": 2, "offset": 1}
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert [item["label"] for item in body["items"]] == ["2", "3"]
    assert body["meta"] == {"limit": 2, "offset": 1, "total": 3, "returned": 2}


def test_corner_detail_without_a_lap_has_no_metrics(
    telemetry_client: TestClient,
    telemetry_catalog: TelemetrySeed,
) -> None:
    response = telemetry_client.get(_url(telemetry_catalog.session_id, 2))

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["corner"]["label"] == "2"
    assert body["corner"]["window"]["entry_distance_m"] == 100.0
    assert body["corner"]["window"]["exit_distance_m"] == 140.0
    assert body["lap"] is None
    assert body["metrics"] is None
    assert body["warnings"] == []


def test_corner_detail_with_a_lap_returns_engine_metrics(
    telemetry_client: TestClient,
    telemetry_catalog: TelemetrySeed,
) -> None:
    response = telemetry_client.get(
        _url(telemetry_catalog.session_id, 1),
        params={"driver_number": "16", "lap_number": 1},
    )

    assert response.status_code == 200, response.text
    body = response.json()

    lap = body["lap"]
    assert lap["driver_number"] == "16"
    assert lap["lap_number"] == 1
    assert lap["has_telemetry"] is True

    # The synthetic slow lap is 40 m/s with speed = 100 + distance / 2 km/h.
    metrics = body["metrics"]
    assert metrics["entry_speed"]["speed_kmh"] == pytest.approx(110.0)
    assert metrics["entry_speed"]["distance_m"] == pytest.approx(20.0)
    assert metrics["min_speed"]["speed_kmh"] == pytest.approx(105.0)
    assert metrics["min_speed"]["distance_m"] == pytest.approx(10.0)
    assert metrics["exit_speed"]["speed_kmh"] == pytest.approx(130.0)
    assert metrics["entry_speed"]["status"] == "available"
    assert metrics["min_speed"]["status"] == "available"
    assert metrics["exit_speed"]["status"] == "available"

    # No brake samples are on, so no transition is observed.
    assert metrics["braking"]["status"] == "not_observed"
    assert metrics["braking"]["distance_m"] is None
    assert any(warning["code"] == "corner_braking_unavailable" for warning in body["warnings"])

    window = body["corner"]["window"]
    assert window["lap_length_m"] == pytest.approx(200.0)
    assert window["wrapped_entry_distance_m"] == pytest.approx(20.0)
    assert window["wrapped_exit_distance_m"] == pytest.approx(60.0)
    assert window["wraps_start_finish"] is False


def test_corner_window_wraps_past_the_start_finish(
    telemetry_client: TestClient,
    telemetry_catalog: TelemetrySeed,
) -> None:
    response = telemetry_client.get(
        _url(telemetry_catalog.session_id, 3),
        params={"driver_number": "16", "lap_number": 1},
    )

    assert response.status_code == 200, response.text
    body = response.json()
    window = body["corner"]["window"]
    assert window["exit_distance_m"] == pytest.approx(210.0)
    assert window["wrapped_exit_distance_m"] == pytest.approx(10.0)
    assert window["wraps_start_finish"] is True

    metrics = body["metrics"]
    assert metrics["entry_speed"]["speed_kmh"] == pytest.approx(185.0)
    assert metrics["exit_speed"]["status"] == "unavailable"
    assert metrics["exit_speed"]["speed_kmh"] is None


def test_corner_speed_respects_the_gap_policy(
    telemetry_client: TestClient,
    telemetry_catalog: TelemetrySeed,
) -> None:
    response = telemetry_client.get(
        _url(telemetry_catalog.session_id, 2),
        params={"driver_number": "1", "lap_number": 2},
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["corner"]["window"]["lap_length_m"] == pytest.approx(400.0)
    assert body["metrics"]["entry_speed"]["status"] == "available"
    assert body["metrics"]["entry_speed"]["speed_kmh"] == pytest.approx(100.0)
    # 140 m falls inside the 200 m gap between stored samples (100 m and 300 m).
    assert body["metrics"]["exit_speed"]["status"] == "unavailable"
    assert body["metrics"]["exit_speed"]["speed_kmh"] is None


def _write_braking_lap(
    database: Database,
    store: TelemetryStore,
    *,
    session_id: int,
    driver_number: str,
    lap_number: int,
) -> int:
    distance = np.arange(0.0, 201.0, 5.0)
    frame = lap_frame(
        elapsed=distance / 40.0,
        distance=distance,
        speed=100.0 + distance / 2.0,
        brake=(distance >= 70.0) & (distance < 90.0),
    )
    with database.session() as session:
        driver = SessionDriverRepository(session).get(session_id, driver_number)
        assert driver is not None
        lap = LapRepository(session).upsert(
            driver.id,
            lap_number=lap_number,
            lap_start_time_seconds=lap_number * 100.0,
            lap_time_seconds=80.0,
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
        session.flush()
        relative_path = f"2022/16_italian_grand_prix/q/{driver_number}/lap_{lap_number:03d}.parquet"
        stored = store.write(frame, relative_path)
        TelemetryDatasetRepository(session).register(
            lap.id,
            relative_path=stored.relative_path,
            row_count=stored.row_count,
            columns_json='["Speed", "Brake"]',
            file_size_bytes=stored.file_size_bytes,
            sha256=stored.sha256,
            storage_schema_version=stored.storage_schema_version,
            fastf1_version="3.9.0",
        )
        return lap.id


def test_corner_reports_a_detected_braking_transition(
    telemetry_client: TestClient,
    api_database: Database,
    telemetry_store: TelemetryStore,
    telemetry_catalog: TelemetrySeed,
) -> None:
    _write_braking_lap(
        api_database,
        telemetry_store,
        session_id=telemetry_catalog.session_id,
        driver_number="16",
        lap_number=9,
    )

    response = telemetry_client.get(
        _url(telemetry_catalog.session_id, 2),
        params={"driver_number": "16", "lap_number": 9},
    )

    assert response.status_code == 200, response.text
    body = response.json()
    braking = body["metrics"]["braking"]
    assert braking["status"] == "available"
    assert braking["distance_m"] == pytest.approx(70.0)
    assert all(warning["code"] != "corner_braking_unavailable" for warning in body["warnings"])


def test_corner_letter_matches_exactly(
    telemetry_client: TestClient,
    telemetry_catalog: TelemetrySeed,
) -> None:
    response = telemetry_client.get(
        _url(telemetry_catalog.session_id, 1), params={"corner_letter": "A"}
    )

    assert response.status_code == 404, response.text
    assert response.json()["error"]["code"] == "CORNER_NOT_FOUND"


def test_corner_routes_are_synchronous() -> None:
    """The corner engine is CPU-bound, so handlers must not be coroutines."""

    assert not inspect.iscoroutinefunction(corner_routes.list_corners)
    assert not inspect.iscoroutinefunction(corner_routes.get_corner)
