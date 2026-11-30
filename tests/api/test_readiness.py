"""Readiness endpoint tests."""

from __future__ import annotations

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import text

from apextrace.db.database import Database
from apextrace.storage.telemetry_store import TelemetryStore


def _stamp_head(database: Database) -> None:
    """Bring an existing ``create_all`` database under Alembic without data loss."""

    config = Config()
    config.set_main_option("script_location", "apextrace:migrations")
    config.attributes["database_url"] = str(database.engine.url)
    command.stamp(config, "head")


def test_readiness_reports_ready_when_dependencies_are_available(
    api_client: TestClient,
    api_database: Database,
    telemetry_store: TelemetryStore,
) -> None:
    telemetry_store.root.mkdir(parents=True, exist_ok=True)
    _stamp_head(api_database)

    response = api_client.get("/api/v1/health/ready")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ready"
    assert body["service"] == "apextrace"
    assert {check["name"] for check in body["checks"]} == {
        "database",
        "migrations",
        "telemetry",
        "corner_snapshots",
    }
    assert all(check["ready"] for check in body["checks"])
    migrations = next(check for check in body["checks"] if check["name"] == "migrations")
    assert "e38c381df567" in migrations["detail"]


def test_readiness_degrades_when_the_schema_is_not_stamped(
    api_client: TestClient,
    telemetry_store: TelemetryStore,
) -> None:
    # A create_all database has the tables but no alembic_version row.
    telemetry_store.root.mkdir(parents=True, exist_ok=True)

    response = api_client.get("/api/v1/health/ready")

    assert response.status_code == 503
    body = response.json()
    assert body["status"] == "degraded"
    migrations = next(check for check in body["checks"] if check["name"] == "migrations")
    assert migrations["ready"] is False
    assert "stamp" in migrations["detail"]
    assert "sqlite" not in migrations["detail"].lower()


def test_readiness_detects_a_schema_behind_head(
    api_client: TestClient,
    api_database: Database,
    telemetry_store: TelemetryStore,
) -> None:
    telemetry_store.root.mkdir(parents=True, exist_ok=True)
    _stamp_head(api_database)
    with api_database.session() as session:
        session.execute(text("UPDATE alembic_version SET version_num = 'stale000000'"))

    response = api_client.get("/api/v1/health/ready")

    assert response.status_code == 503
    migrations = next(
        check for check in response.json()["checks"] if check["name"] == "migrations"
    )
    assert migrations["ready"] is False
    assert "stale000000" in migrations["detail"]
    assert "e38c381df567" in migrations["detail"]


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
