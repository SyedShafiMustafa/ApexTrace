"""CORS regression tests for the read-only API."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

PRODUCTION_ORIGIN = "https://apextrace-omega.vercel.app"
DEV_ORIGINS = ("http://localhost:5173", "http://127.0.0.1:5173")


@pytest.mark.parametrize("origin", (PRODUCTION_ORIGIN, *DEV_ORIGINS))
def test_get_responses_allow_the_configured_origins(api_client: TestClient, origin: str) -> None:
    response = api_client.get("/api/v1/health", headers={"Origin": origin})

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == origin


def test_preflight_allows_the_production_frontend(api_client: TestClient) -> None:
    response = api_client.options(
        "/api/v1/sessions",
        headers={
            "Origin": PRODUCTION_ORIGIN,
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": "content-type",
        },
    )

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == PRODUCTION_ORIGIN
    allowed = {
        method.strip() for method in response.headers["access-control-allow-methods"].split(",")
    }
    assert {"GET", "HEAD"} <= allowed
    assert "access-control-allow-credentials" not in response.headers


def test_unapproved_origin_preflight_is_rejected(api_client: TestClient) -> None:
    response = api_client.options(
        "/api/v1/sessions",
        headers={
            "Origin": "https://not-approved.example",
            "Access-Control-Request-Method": "GET",
        },
    )

    assert response.status_code == 400
    assert "access-control-allow-origin" not in response.headers


def test_unapproved_origin_gets_no_cors_headers(api_client: TestClient) -> None:
    response = api_client.get("/api/v1/health", headers={"Origin": "https://not-approved.example"})

    assert response.status_code == 200
    assert "access-control-allow-origin" not in response.headers


def test_write_methods_are_not_allowed(api_client: TestClient) -> None:
    response = api_client.options(
        "/api/v1/sessions",
        headers={"Origin": PRODUCTION_ORIGIN, "Access-Control-Request-Method": "POST"},
    )

    assert response.status_code == 400


def test_unlisted_request_headers_are_rejected(api_client: TestClient) -> None:
    response = api_client.options(
        "/api/v1/sessions",
        headers={
            "Origin": PRODUCTION_ORIGIN,
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": "x-secret-header",
        },
    )

    assert response.status_code == 400
