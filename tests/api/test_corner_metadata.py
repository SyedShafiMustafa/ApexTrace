"""Unit tests for the offline corner-marker snapshot loader."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest
from conftest import corner_snapshot_payload

from apextrace.services.corner_metadata import (
    CornerSnapshotStore,
    snapshot_path,
)
from apextrace.services.errors import CornerMetadataUnavailable


def _store(tmp_path: Path, payload: dict[str, object]) -> CornerSnapshotStore:
    root = tmp_path / "circuits"
    root.mkdir()
    (root / "2022-r16-Q.json").write_text(json.dumps(payload), encoding="utf-8")
    return CornerSnapshotStore(root)


def _load(store: CornerSnapshotStore):
    return store.load(year=2022, round_number=16, session_code="Q", session_id=1)


def test_snapshot_path_uses_the_championship_identity(tmp_path: Path) -> None:
    path = snapshot_path(tmp_path, year=2022, round_number=16, session_code="q")

    assert path.name == "2022-r16-Q.json"
    assert path.parent == tmp_path


def test_load_builds_the_circuit_model(tmp_path: Path) -> None:
    snapshot = _load(_store(tmp_path, corner_snapshot_payload()))

    circuit = snapshot.circuit
    assert circuit.circuit_id == 39
    assert circuit.session_id == 1
    assert circuit.circuit_name == "Monza"
    assert circuit.rotation == 95.0
    assert circuit.corner_count == 3
    assert circuit.source_name == "Synthetic markers"
    assert circuit.fastf1_version == "3.9.0"
    assert [corner.source_label for corner in circuit.corners] == ["1", "2", "3"]
    assert [corner.source_index for corner in circuit.corners] == [0, 1, 2]
    assert [corner.marker_distance_m for corner in circuit.corners] == [40.0, 120.0, 190.0]
    assert snapshot.generated_at == datetime(2026, 11, 1, 12, 0, tzinfo=UTC)
    assert snapshot.reference_lap is not None
    assert snapshot.reference_lap.driver_number == "16"
    assert snapshot.reference_lap.lap_number == 1
    assert snapshot.reference_lap.lap_time_seconds == 81.0


def test_missing_snapshot_reports_missing(tmp_path: Path) -> None:
    store = CornerSnapshotStore(tmp_path / "absent")

    with pytest.raises(CornerMetadataUnavailable) as info:
        _load(store)

    assert info.value.reason == "missing"
    assert (info.value.year, info.value.round_number, info.value.session_code) == (2022, 16, "Q")


def _payload_with(**overrides: object) -> dict[str, object]:
    payload = corner_snapshot_payload()
    payload.update(overrides)
    return payload


@pytest.mark.parametrize(
    "payload",
    [
        _payload_with(year=2021),
        _payload_with(round_number=1),
        _payload_with(session_code="R"),
        _payload_with(schema_version=2),
        _payload_with(corner_count=9),
        _payload_with(generated_at="not-a-date"),
        _payload_with(corners=[]),
        _payload_with(
            corners=[
                {
                    "number": 1,
                    "letter": "",
                    "x": 0.0,
                    "y": 0.0,
                    "angle": 0.0,
                    "marker_distance_m": 40.0,
                },
                {
                    "number": 1,
                    "letter": "",
                    "x": 0.0,
                    "y": 0.0,
                    "angle": 0.0,
                    "marker_distance_m": 80.0,
                },
            ],
            corner_count=2,
        ),
        _payload_with(
            corners=[
                {
                    "number": 1,
                    "letter": "",
                    "x": 0.0,
                    "y": 0.0,
                    "angle": 0.0,
                    "marker_distance_m": 90.0,
                },
                {
                    "number": 2,
                    "letter": "",
                    "x": 0.0,
                    "y": 0.0,
                    "angle": 0.0,
                    "marker_distance_m": 40.0,
                },
            ],
            corner_count=2,
        ),
        _payload_with(corners=[{"number": 1, "letter": "", "x": 0.0}]),
    ],
)
def test_invalid_snapshots_are_rejected(tmp_path: Path, payload: dict[str, object]) -> None:
    with pytest.raises(CornerMetadataUnavailable) as info:
        _load(_store(tmp_path, payload))

    assert info.value.reason == "invalid"


def test_missing_required_key_is_rejected(tmp_path: Path) -> None:
    payload = corner_snapshot_payload()
    payload.pop("rotation")

    with pytest.raises(CornerMetadataUnavailable) as info:
        _load(_store(tmp_path, payload))

    assert info.value.reason == "invalid"


def test_snapshot_without_a_reference_lap_is_accepted(tmp_path: Path) -> None:
    payload = corner_snapshot_payload()
    payload.pop("reference_lap")

    snapshot = _load(_store(tmp_path, payload))

    assert snapshot.reference_lap is None
