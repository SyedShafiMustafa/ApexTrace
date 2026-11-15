"""Regression tests for shipping the circuit snapshots inside the package.

These tests protect the release packaging contract: the Monza snapshot must be
part of the installed distribution and must load without depending on the
process working directory.
"""

from __future__ import annotations

from importlib import resources
from pathlib import Path

import pytest

import apextrace
from apextrace.services.corner_metadata import (
    CIRCUIT_RESOURCE_DIR,
    CornerSnapshotStore,
    circuit_resource_dir,
)
from apextrace.services.errors import CornerMetadataUnavailable

SNAPSHOT_NAME = "2022-r16-Q.json"
MONZA_SESSION: dict[str, int | str] = {"year": 2022, "round_number": 16, "session_code": "Q"}
MONZA_MARKERS = [
    885.483,
    942.46,
    1464.612,
    2102.968,
    2155.898,
    2520.057,
    2843.68,
    3907.188,
    4004.491,
    4096.915,
    5191.168,
]


def test_snapshot_is_declared_as_package_data() -> None:
    packaged = resources.files("apextrace") / "resources" / "circuits" / SNAPSHOT_NAME

    assert packaged.is_file()
    assert packaged.read_text(encoding="utf-8").lstrip().startswith("{")


def test_resource_dir_is_resolved_from_the_package_not_the_working_directory() -> None:
    package_root = Path(apextrace.__file__).resolve().parent

    assert CIRCUIT_RESOURCE_DIR == circuit_resource_dir()
    assert CIRCUIT_RESOURCE_DIR.is_absolute()
    assert package_root in CIRCUIT_RESOURCE_DIR.parents


def test_default_store_loads_every_monza_corner_in_source_order() -> None:
    snapshot = CornerSnapshotStore().load(session_id=1, **MONZA_SESSION)
    circuit = snapshot.circuit

    assert circuit.circuit_name == "Monza"
    assert circuit.corner_count == 11
    assert [corner.number for corner in circuit.corners] == list(range(1, 12))
    assert [corner.letter for corner in circuit.corners] == [""] * 11
    assert [corner.source_index for corner in circuit.corners] == list(range(11))
    assert [corner.marker_distance_m for corner in circuit.corners] == pytest.approx(MONZA_MARKERS)
    assert snapshot.reference_lap is not None
    assert (snapshot.reference_lap.driver_number, snapshot.reference_lap.lap_number) == ("16", 12)
    assert snapshot.reference_lap.lap_time_seconds == pytest.approx(80.161)


def test_default_store_works_outside_the_project_directory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)

    store = CornerSnapshotStore()
    snapshot = store.load(session_id=1, **MONZA_SESSION)

    assert store.root.is_absolute()
    assert snapshot.circuit.corner_count == 11


def test_missing_resource_directory_reports_a_controlled_error(tmp_path: Path) -> None:
    store = CornerSnapshotStore(tmp_path / "absent")

    with pytest.raises(CornerMetadataUnavailable) as info:
        store.load(session_id=1, **MONZA_SESSION)

    assert info.value.reason == "missing"
    assert (info.value.year, info.value.round_number, info.value.session_code) == (2022, 16, "Q")
    assert "2022" in str(info.value)
