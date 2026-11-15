"""Error envelope, validation and test-isolation guarantees."""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient

from apextrace.api.errors import ApiError, ErrorCode, register_error_handlers
from apextrace.core.config import get_settings


def test_invalid_limit_is_rejected_with_envelope(api_client: TestClient) -> None:
    response = api_client.get("/api/v1/seasons", params={"limit": 0})

    assert response.status_code == 422
    body = response.json()
    assert body["error"]["code"] == "INVALID_PARAMETER"
    assert body["error"]["message"] == "One or more request parameters are invalid."
    assert body["error"]["details"]["errors"]
    assert "query" in body["error"]["details"]["errors"][0]["location"]


def test_limit_above_maximum_is_rejected(api_client: TestClient) -> None:
    response = api_client.get("/api/v1/seasons", params={"limit": 201})

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "INVALID_PARAMETER"


def test_negative_offset_is_rejected(api_client: TestClient) -> None:
    response = api_client.get("/api/v1/events", params={"offset": -1})

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "INVALID_PARAMETER"


def test_year_outside_supported_range_is_rejected(api_client: TestClient) -> None:
    response = api_client.get("/api/v1/events", params={"year": 1900})

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "INVALID_PARAMETER"


def test_unknown_telemetry_status_is_rejected(api_client: TestClient) -> None:
    response = api_client.get("/api/v1/sessions/1/laps", params={"telemetry_status": "sometimes"})

    assert response.status_code == 422
    body = response.json()
    assert body["error"]["code"] == "INVALID_PARAMETER"
    assert "telemetry_status" in body["error"]["details"]["errors"][0]["location"]


def test_session_code_longer_than_schema_is_rejected(api_client: TestClient) -> None:
    response = api_client.get("/api/v1/sessions", params={"session_code": "QUALIFYING"})

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "INVALID_PARAMETER"


def test_session_id_below_one_is_rejected(api_client: TestClient) -> None:
    response = api_client.get("/api/v1/sessions/0")

    assert response.status_code == 422
    body = response.json()
    assert body["error"]["code"] == "INVALID_PARAMETER"
    assert "path" in body["error"]["details"]["errors"][0]["location"]


def test_unknown_route_returns_not_found_envelope(api_client: TestClient) -> None:
    response = api_client.get("/api/v1/does-not-exist")

    assert response.status_code == 404
    assert response.json() == {
        "error": {
            "code": "NOT_FOUND",
            "message": "The requested resource was not found.",
            "details": {},
        }
    }


def test_method_not_allowed_uses_envelope(api_client: TestClient) -> None:
    response = api_client.post("/api/v1/seasons")

    assert response.status_code == 405
    assert response.json()["error"]["code"] == "METHOD_NOT_ALLOWED"


def test_explicit_api_error_is_rendered_as_envelope() -> None:
    application = FastAPI()
    register_error_handlers(application)

    @application.get("/conflict")
    def conflict() -> None:
        raise ApiError(
            ErrorCode.INVALID_PARAMETER,
            "The requested range is not available.",
            status_code=409,
            details={"field": "range"},
        )

    response = TestClient(application, raise_server_exceptions=False).get("/conflict")

    assert response.status_code == 409
    assert response.json() == {
        "error": {
            "code": "INVALID_PARAMETER",
            "message": "The requested range is not available.",
            "details": {"field": "range"},
        }
    }


def test_unhandled_error_is_generic_and_leaks_nothing() -> None:
    application = FastAPI()
    register_error_handlers(application)

    @application.get("/explode")
    def explode() -> None:
        raise RuntimeError(r"sensitive internals C:\secret\module.py SELECT * FROM laps")

    response = TestClient(application, raise_server_exceptions=False).get("/explode")

    assert response.status_code == 500
    assert response.json() == {
        "error": {
            "code": "INTERNAL_ERROR",
            "message": "An unexpected error occurred.",
            "details": {},
        }
    }
    for leaked in ("secret", "SELECT", "Traceback", ".py"):
        assert leaked not in response.text


def test_error_responses_contain_no_filesystem_paths(seeded_client) -> None:
    client, _seed = seeded_client

    body = client.get("/api/v1/sessions/9999").text
    for leaked in ("C:\\", "apextrace", "sqlite", "SELECT"):
        assert leaked not in body


def test_api_tests_use_the_temporary_database(seeded_client, api_database) -> None:
    client, _seed = seeded_client

    years = [item["year"] for item in client.get("/api/v1/seasons").json()["items"]]
    assert years == [2022, 2021]

    temp_path = Path(str(api_database.engine.url.database)).resolve()
    real_path = Path(get_settings().database_url.removeprefix("sqlite:///")).resolve()
    assert temp_path.name == "api-metadata.sqlite3"
    assert temp_path != real_path
    assert "data" not in temp_path.parts


def test_without_the_override_the_real_database_is_never_reached(api_app, api_client) -> None:
    """The autouse guard fails loudly instead of opening the project database."""

    api_app.dependency_overrides.clear()
    response = TestClient(api_app, raise_server_exceptions=False).get("/api/v1/seasons")

    assert response.status_code == 500
    assert response.json()["error"]["code"] == "INTERNAL_ERROR"
