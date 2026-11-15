"""Readiness endpoint tests."""

from __future__ import annotations

from fastapi.testclient import TestClient

from apextrace.storage.telemetry_store import TelemetryStore


def test_readiness_reports_ready_when_dependencies_are_available(
    api_client: TestClient, telemetry_store: TelemetryStore
) -> None:
    telemetry_store.root.mkdir(parents=True, exist_ok=True)

    response = api_client.get("/api/v1/health/ready")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ready"
    assert body["service"] == "apextrace"
    assert {check["name"] for check in body["checks"]} == {
        "database",
        "telemetry",
        "corner_snapshots",
    }
    assert all(check["ready"] for check in body["checks"])


def test_readiness_degrades_when_telemetry_is_missing(
    api_client: TestClient, telemetry_store: TelemetryStore
) -> None:
    # The store points at a directory that was never created.
    assert not telemetry_store.root.exists()

    response = api_client.get("/api/v1/health/ready")

    assert response.status_code == 503
    body = response.json()
    assert body["status"] == "degraded"
    telemetry = next(check for check in body["checks"] if check["name"] == "telemetry")
    assert telemetry["ready"] is False
