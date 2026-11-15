"""Failure matrix for the telemetry endpoints.

Every case asserts the shared error envelope; no test reaches the real database
or the real telemetry directory.
"""

from __future__ import annotations

import pytest


def _lap_url(session_id: int, lap_id: int) -> str:
    return f"/api/v1/sessions/{session_id}/laps/{lap_id}/telemetry"


def test_unknown_session_is_reported_before_the_lap(telemetry_client, telemetry_catalog) -> None:
    response = telemetry_client.get(_lap_url(9999, telemetry_catalog.clean_slow_lap))

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "SESSION_NOT_FOUND"


def test_unknown_lap_is_reported(telemetry_client, telemetry_catalog) -> None:
    response = telemetry_client.get(_lap_url(telemetry_catalog.session_id, 9999))

    assert response.status_code == 404
    error = response.json()["error"]
    assert error["code"] == "LAP_NOT_FOUND"
    assert error["details"] == {"lap_id": 9999}


def test_lap_from_another_session_is_indistinguishable_from_missing(
    telemetry_client, telemetry_catalog
) -> None:
    response = telemetry_client.get(
        _lap_url(telemetry_catalog.session_id, telemetry_catalog.other_session_lap)
    )

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "LAP_NOT_FOUND"


def test_lap_without_a_dataset_reports_telemetry_not_found(
    telemetry_client, telemetry_catalog
) -> None:
    response = telemetry_client.get(
        _lap_url(telemetry_catalog.session_id, telemetry_catalog.no_dataset_lap)
    )

    assert response.status_code == 404
    error = response.json()["error"]
    assert error["code"] == "TELEMETRY_NOT_FOUND"
    assert error["details"] == {"lap_id": telemetry_catalog.no_dataset_lap}


def test_missing_parquet_file_is_a_service_unavailable(
    telemetry_client, telemetry_catalog, telemetry_store
) -> None:
    relative = "2022/16_italian_grand_prix/q/16/lap_001.parquet"
    telemetry_store.absolute_path(relative).unlink()

    response = telemetry_client.get(
        _lap_url(telemetry_catalog.session_id, telemetry_catalog.clean_slow_lap),
        params={"verify_integrity": True},
    )

    assert response.status_code == 503
    error = response.json()["error"]
    assert error["code"] == "TELEMETRY_UNAVAILABLE"
    assert error["details"] == {"lap_id": telemetry_catalog.clean_slow_lap}
    assert relative not in response.text
    assert "parquet" not in response.text


def test_unusable_frame_reports_insufficient_telemetry(telemetry_client, telemetry_catalog) -> None:
    response = telemetry_client.get(
        _lap_url(telemetry_catalog.session_id, telemetry_catalog.unusable_lap)
    )

    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "TELEMETRY_INSUFFICIENT"
    assert error["details"]["lap_id"] == telemetry_catalog.unusable_lap
    assert "no usable" in error["details"]["reason"]


def test_unsupported_channels_are_listed(telemetry_client, telemetry_catalog) -> None:
    response = telemetry_client.get(
        _lap_url(telemetry_catalog.session_id, telemetry_catalog.clean_slow_lap),
        params={"channels": ["Distance", "Bogus", "speed"]},
    )

    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "UNSUPPORTED_CHANNEL"
    # Case-sensitive: "speed" is not the declared "Speed".
    assert error["details"]["unsupported"] == ["Distance", "Bogus", "speed"]
    assert "Speed" in error["details"]["alignable"]
    assert "Distance" not in error["details"]["alignable"]


def test_non_alignable_channel_is_rejected_even_when_known(
    telemetry_client, telemetry_catalog
) -> None:
    response = telemetry_client.get(
        _lap_url(telemetry_catalog.session_id, telemetry_catalog.clean_slow_lap),
        params={"channels": ["SessionTime"]},
    )

    assert response.status_code == 422
    assert response.json()["error"]["details"]["unsupported"] == ["SessionTime"]


@pytest.mark.parametrize("spacing", ["0", "0.5", "51", "-5"])
def test_spacing_outside_the_supported_range_is_rejected(
    telemetry_client, telemetry_catalog, spacing: str
) -> None:
    response = telemetry_client.get(
        _lap_url(telemetry_catalog.session_id, telemetry_catalog.clean_slow_lap),
        params={"spacing_m": spacing},
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "INVALID_PARAMETER"


def test_max_gap_must_be_positive(telemetry_client, telemetry_catalog) -> None:
    response = telemetry_client.get(
        _lap_url(telemetry_catalog.session_id, telemetry_catalog.clean_slow_lap),
        params={"max_gap_m": 0},
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "INVALID_PARAMETER"


def test_empty_channel_entry_is_rejected(telemetry_client, telemetry_catalog) -> None:
    response = telemetry_client.get(
        _lap_url(telemetry_catalog.session_id, telemetry_catalog.clean_slow_lap),
        params={"channels": ""},
    )

    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "INVALID_PARAMETER"
    assert error["details"]["errors"][0]["location"] == "query.channels"


def test_more_channels_than_the_registry_is_rejected(telemetry_client, telemetry_catalog) -> None:
    names = [f"Channel{index}" for index in range(19)]

    response = telemetry_client.get(
        _lap_url(telemetry_catalog.session_id, telemetry_catalog.clean_slow_lap),
        params=[("channels", name) for name in names],
    )

    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "INVALID_PARAMETER"
    assert "18" in error["details"]["errors"][0]["message"]


def test_compare_reports_which_lap_was_missing(telemetry_client, telemetry_catalog) -> None:
    response = telemetry_client.get(
        "/api/v1/telemetry/compare",
        params={
            "session_id": telemetry_catalog.session_id,
            "reference_lap_id": telemetry_catalog.clean_slow_lap,
            "target_lap_id": telemetry_catalog.other_session_lap,
        },
    )

    assert response.status_code == 404
    error = response.json()["error"]
    assert error["code"] == "LAP_NOT_FOUND"
    assert error["details"] == {
        "lap_id": telemetry_catalog.other_session_lap,
        "role": "target",
    }


def test_compare_reports_a_missing_dataset_with_its_role(
    telemetry_client, telemetry_catalog
) -> None:
    response = telemetry_client.get(
        "/api/v1/telemetry/compare",
        params={
            "session_id": telemetry_catalog.session_id,
            "reference_lap_id": telemetry_catalog.no_dataset_lap,
            "target_lap_id": telemetry_catalog.clean_fast_lap,
        },
    )

    assert response.status_code == 404
    error = response.json()["error"]
    assert error["code"] == "TELEMETRY_NOT_FOUND"
    assert error["details"]["role"] == "reference"


def test_compare_intervals_require_delta(telemetry_client, telemetry_catalog) -> None:
    response = telemetry_client.get(
        "/api/v1/telemetry/compare",
        params={
            "session_id": telemetry_catalog.session_id,
            "reference_lap_id": telemetry_catalog.clean_slow_lap,
            "target_lap_id": telemetry_catalog.clean_fast_lap,
            "include_delta": False,
            "include_intervals": True,
        },
    )

    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "INVALID_PARAMETER"
    assert error["details"]["errors"][0]["location"] == "query.include_intervals"


def test_compare_rejects_an_unknown_session(telemetry_client, telemetry_catalog) -> None:
    response = telemetry_client.get(
        "/api/v1/telemetry/compare",
        params={
            "session_id": 9999,
            "reference_lap_id": telemetry_catalog.clean_slow_lap,
            "target_lap_id": telemetry_catalog.clean_fast_lap,
        },
    )

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "SESSION_NOT_FOUND"


def test_telemetry_endpoints_reject_writes(telemetry_client, telemetry_catalog) -> None:
    response = telemetry_client.post(
        _lap_url(telemetry_catalog.session_id, telemetry_catalog.clean_slow_lap)
    )

    assert response.status_code == 405
    assert response.json()["error"]["code"] == "METHOD_NOT_ALLOWED"


def test_telemetry_error_envelopes_never_leak_internals(
    telemetry_client, telemetry_catalog
) -> None:
    response = telemetry_client.get(
        _lap_url(telemetry_catalog.session_id, telemetry_catalog.unusable_lap)
    )

    assert response.status_code == 422
    assert "Traceback" not in response.text
    assert "SELECT" not in response.text
    assert ".py" not in response.text
