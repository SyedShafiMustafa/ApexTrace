"""Read-only API smoke test against the verified 2022 Monza dataset.

The regular suite never runs this: it requires the real database and Parquet
files produced in Phase 1, and is enabled explicitly with
``APEXTRACE_RUN_REALDATA=1``.

The API never touches the live metadata database. It is copied into the test's
temporary directory, the application is wired to that copy, and both the copy and
the original are checked afterwards: the original's SHA-256 must not change and
no ``-wal``/``-shm`` sidecar may appear beside it.
"""

from __future__ import annotations

import hashlib
import os
import shutil
from collections.abc import Iterator
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from apextrace.api.dependencies import get_store
from apextrace.core.config import get_settings
from apextrace.db.database import Database, get_db_session
from apextrace.main import create_app
from apextrace.models import Lap, SessionDriver
from apextrace.models import Session as SessionModel
from apextrace.storage.telemetry_store import TelemetryStore

pytestmark = pytest.mark.skipif(
    os.environ.get("APEXTRACE_RUN_REALDATA") != "1",
    reason="real-data smoke test disabled; set APEXTRACE_RUN_REALDATA=1",
)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _sidecars(path: Path) -> set[Path]:
    return {entry for entry in path.parent.glob(f"{path.name}-*")}


def test_real_api_serves_monza_telemetry_from_a_database_copy(tmp_path: Path) -> None:
    settings = get_settings()
    source = Path(settings.database_url.removeprefix("sqlite:///"))
    assert source.is_file(), f"real database not found at {source}"

    sidecars_before = _sidecars(source)
    hash_before = _sha256(source)

    copy = tmp_path / "metadata-copy.sqlite3"
    shutil.copy2(source, copy)
    database = Database(f"sqlite:///{copy.as_posix()}")
    store = TelemetryStore(settings.telemetry_data_dir)

    application = create_app()

    def override_session() -> Iterator[Session]:
        session = database.session_factory()
        try:
            yield session
        finally:
            session.close()

    application.dependency_overrides[get_db_session] = override_session
    application.dependency_overrides[get_store] = lambda: store
    client = TestClient(application)

    try:
        with database.session() as session:
            race_session = session.scalars(select(SessionModel).order_by(SessionModel.id)).first()
            if race_session is None:
                pytest.skip("no ingested session is available")

            rows = session.execute(
                select(Lap.id, Lap.lap_time_seconds, SessionDriver.driver_number)
                .join(SessionDriver, Lap.session_driver_id == SessionDriver.id)
                .where(
                    SessionDriver.session_id == race_session.id,
                    Lap.lap_time_seconds.is_not(None),
                )
                .order_by(Lap.lap_time_seconds)
            ).all()
            if len(rows) < 2:
                pytest.skip("fewer than two timed laps are available")
            target_row = next((row for row in rows[1:] if row[2] != rows[0][2]), None)
            if target_row is None:
                pytest.skip("no second driver with a timed lap is available")

            session_id = race_session.id
            reference_id = rows[0][0]
            target_id = target_row[0]
            lap_time_gap = float((target_row[1] or 0.0) - (rows[0][1] or 0.0))

        lap_url = f"/api/v1/sessions/{session_id}/laps/{reference_id}/telemetry"
        lap_response = client.get(lap_url, params={"verify_integrity": True})
        assert lap_response.status_code == 200, lap_response.text
        lap_body = lap_response.json()

        assert "relative_path" not in lap_body["provenance"]
        assert lap_body["alignment"]["algorithm"] == "distance-grid-v1"
        assert lap_body["alignment"]["lap_count"] == 1
        assert len(lap_body["distance_m"]) > 1000
        assert len(lap_body["distance_m"]) == lap_body["alignment"]["point_count"]

        speed = next(channel for channel in lap_body["channels"] if channel["name"] == "Speed")
        assert speed["valid_count"] / speed["point_count"] > 0.9
        assert max(value for value in speed["values"] if value is not None) > 250.0
        assert "NaN" not in lap_response.text
        assert "Infinity" not in lap_response.text

        too_dense = client.get(lap_url, params={"spacing_m": 1.0, "max_points": 100})
        assert too_dense.status_code == 422, too_dense.text
        advice = too_dense.json()["error"]["details"]
        assert advice["required_max_points"] is not None
        assert advice["minimum_spacing_m"] <= 50.0

        coarser = client.get(
            lap_url,
            params={
                "spacing_m": advice["minimum_spacing_m"],
                "max_points": advice["required_max_points"],
            },
        )
        assert coarser.status_code == 200, coarser.text
        assert coarser.json()["alignment"]["point_count"] <= advice["required_max_points"]

        compare_response = client.get(
            "/api/v1/telemetry/compare",
            params={
                "session_id": session_id,
                "reference_lap_id": reference_id,
                "target_lap_id": target_id,
                "verify_integrity": True,
            },
        )
        assert compare_response.status_code == 200, compare_response.text
        compare = compare_response.json()

        assert compare["alignment"]["lap_count"] == 2
        delta_values = compare["delta"]["values"]
        finite = np.asarray([value for value in delta_values if value is not None], dtype="float64")
        assert finite.size > 1000
        assert np.all(np.isfinite(finite))
        assert compare["delta"]["valid_count"] / compare["delta"]["point_count"] > 0.9

        # The grid ends before the lap end, so allow a small offset.
        assert abs(float(finite[-1]) - lap_time_gap) < 2.0
        assert compare["intervals"]["intervals"]

        swapped = client.get(
            "/api/v1/telemetry/compare",
            params={
                "session_id": session_id,
                "reference_lap_id": target_id,
                "target_lap_id": reference_id,
                "verify_integrity": True,
            },
        )
        assert swapped.status_code == 200, swapped.text
        swapped_finite = np.asarray(
            [value for value in swapped.json()["delta"]["values"] if value is not None],
            dtype="float64",
        )
        assert np.allclose(swapped_finite, -finite, atol=0.0)

        print(
            "\nREAL API SMOKE:",
            f"session={session_id}",
            f"reference lap={reference_id}",
            f"target lap={target_id}",
            f"lap_grid={lap_body['alignment']['point_count']} points",
            f"compare_grid={compare['alignment']['point_count']} points",
            f"speed valid={speed['valid_count']}/{speed['point_count']}",
            f"delta final={float(finite[-1]):+.3f}s",
            f"lap-time gap={lap_time_gap:+.3f}s",
            f"intervals={len(compare['intervals']['intervals'])}",
        )
    finally:
        database.dispose()

    assert _sha256(source) == hash_before
    assert _sidecars(source) == sidecars_before
    assert not (source.parent / f"{source.name}-wal").exists()
    assert not (source.parent / f"{source.name}-shm").exists()
