"""HEAD support mirrors GET for probes without sending a response body."""

from __future__ import annotations

from fastapi.testclient import TestClient

PRODUCTION_ORIGIN = "https://apextrace-omega.vercel.app"


def test_head_health_matches_get_without_a_body(api_client: TestClient) -> None:
    get_response = api_client.get("/api/v1/health")
    head_response = api_client.head("/api/v1/health")

    assert head_response.status_code == get_response.status_code == 200
    assert head_response.content == b""
    assert head_response.headers["content-type"] == get_response.headers["content-type"]
    assert head_response.headers["content-length"] == get_response.headers["content-length"]


def test_head_unknown_route_returns_the_error_status_without_a_body(
    api_client: TestClient,
) -> None:
    response = api_client.head("/api/v1/does-not-exist")

    assert response.status_code == 404
    assert response.content == b""


def test_head_keeps_cors_headers_for_an_approved_origin(api_client: TestClient) -> None:
    response = api_client.head("/api/v1/health", headers={"Origin": PRODUCTION_ORIGIN})

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == PRODUCTION_ORIGIN
    assert response.content == b""


def test_other_methods_are_still_rejected(api_client: TestClient) -> None:
    response = api_client.post("/api/v1/health")

    assert response.status_code == 405
