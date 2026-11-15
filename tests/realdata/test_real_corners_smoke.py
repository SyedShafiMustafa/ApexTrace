"""Read-only corner smoke test against the verified 2022 Monza dataset.

The regular suite never runs this: it needs the real database, the real Parquet
files and the packaged marker snapshot, and is enabled explicitly with
``APEXTRACE_RUN_REALDATA=1``.

The API is wired to a temporary copy of the metadata database, so the original
is checked afterwards for an unchanged SHA-256 and for the absence of SQLite
sidecars. No network call is made: markers come from the checked-in snapshot.
"""

from __future__ import annotations

import hashlib
import os
import shutil
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from apextrace.api.dependencies import get_store
from apextrace.core.config import get_settings
from apextrace.db.database import Database, get_db_session
from apextrace.main import create_app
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


def test_real_corners_come_from_the_offline_snapshot(tmp_path: Path) -> None:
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
        listing = client.get("/api/v1/sessions/1/corners")
        assert listing.status_code == 200, listing.text
        body = listing.json()

        circuit = body["circuit"]
        assert circuit["circuit_name"] == "Monza"
        assert circuit["corner_count"] == 11
        assert circuit["rotation"] == pytest.approx(95.0)
        assert circuit["source"] == "FastF1 MultiViewer circuit markers"
        assert circuit["generated_at"].endswith("Z")
        assert circuit["reference_lap"]["driver_number"] == "16"
        assert circuit["reference_lap"]["lap_number"] == 12

        assert body["meta"]["total"] == 11
        assert body["meta"]["returned"] == 11
        distances = [item["marker_distance_m"] for item in body["items"]]
        assert distances == sorted(distances)
        assert distances[0] > 0
        assert len(set(distances)) == len(distances)

        first = body["items"][0]
        assert first["label"] == "1"
        window = first["window"]
        marker = window["marker_distance_m"]
        assert 800.0 < marker < 1000.0
        assert window["entry_distance_m"] == pytest.approx(marker - 20.0, abs=1e-9)
        assert window["exit_distance_m"] == pytest.approx(marker + 20.0, abs=1e-9)
        min_speed_span = window["min_speed_window"]
        assert min_speed_span["start_m"] == pytest.approx(marker - 30.0, abs=1e-9)
        assert min_speed_span["end_m"] == pytest.approx(marker + 30.0, abs=1e-9)
        assert window["lap_length_m"] is None

        detail = client.get(
            "/api/v1/sessions/1/corners/1",
            params={"driver_number": "16", "lap_number": 12},
        )
        assert detail.status_code == 200, detail.text
        corner_body = detail.json()
        assert corner_body["lap"]["driver_number"] == "16"
        assert corner_body["lap"]["lap_number"] == 12
        assert corner_body["corner"]["window"]["lap_length_m"] == pytest.approx(5755.0, abs=1.0)

        metrics = corner_body["metrics"]
        for name in ("entry_speed", "min_speed", "exit_speed"):
            metric = metrics[name]
            assert metric["status"] == "available", (name, metric)
            assert metric["speed_kmh"] is not None
            assert 0.0 < metric["speed_kmh"] < 400.0
        assert metrics["min_speed"]["speed_kmh"] <= metrics["entry_speed"]["speed_kmh"] + 1e-6

        braking = metrics["braking"]
        assert braking["status"] in {"available", "not_observed", "unavailable"}
        if braking["status"] == "available":
            assert marker - 60.0 <= braking["distance_m"] <= marker

        print(
            "\nREAL CORNER SMOKE:",
            f"circuit={circuit['circuit_name']}",
            f"corners={circuit['corner_count']}",
            f"T1 marker={window['marker_distance_m']:.1f}m",
            f"entry={metrics['entry_speed']['speed_kmh']:.1f}km/h",
            f"min={metrics['min_speed']['speed_kmh']:.1f}km/h",
            f"exit={metrics['exit_speed']['speed_kmh']:.1f}km/h",
            f"braking={braking['status']} ({braking['reason']})"
            + (f"@{braking['distance_m']:.1f}m" if braking["distance_m"] else ""),
            f"lap={corner_body['lap']['lap_number']}",
        )

        assert _sha256(source) == hash_before
        assert _sidecars(source) == sidecars_before
        assert not (source.parent / f"{source.name}-wal").exists()
        assert not (source.parent / f"{source.name}-shm").exists()
    finally:
        database.dispose()
