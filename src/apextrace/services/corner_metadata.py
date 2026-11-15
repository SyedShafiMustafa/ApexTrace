"""Offline corner-marker snapshots.

The corner engine reads circuit metadata from FastF1, which resolves corner
markers through the MultiViewer API. An HTTP service must not depend on that
network call, and must not write into the FastF1 cache while serving a read, so
the markers are captured once into a checked-in snapshot keyed by
``year-round-session``. This module only parses and validates that snapshot; it
performs no geometry work, so every marker distance is exactly the value the
corner engine's own source produced.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from datetime import UTC, datetime
from importlib import resources
from pathlib import Path
from typing import Any

from apextrace.corner.circuits import CircuitCorner, CircuitInfo
from apextrace.services.errors import CornerMetadataUnavailable


def circuit_resource_dir() -> Path:
    """Return the directory that ships the circuit snapshots.

    Resolved through the installed package rather than from a path relative to
    this file or to the working directory, so a wheel installed outside the
    source tree resolves the same snapshots as a checkout. A regular wheel is
    installed unpacked, so the traversable resolves to a real directory.
    """

    return Path(str(resources.files("apextrace").joinpath("resources", "circuits")))


#: Snapshots ship with the package so a deployment needs no writable data dir.
CIRCUIT_RESOURCE_DIR = circuit_resource_dir()

#: The only snapshot layout this loader understands.
SNAPSHOT_SCHEMA_VERSION = 1

_REQUIRED_KEYS = (
    "schema_version",
    "year",
    "round_number",
    "session_code",
    "circuit_key",
    "circuit_name",
    "rotation",
    "corner_count",
    "source",
    "fastf1_version",
    "generated_at",
    "corners",
)

_CORNER_KEYS = ("number", "letter", "x", "y", "angle", "marker_distance_m")


@dataclass(frozen=True, slots=True)
class SnapshotReferenceLap:
    """The lap whose telemetry the marker distances were measured against."""

    driver_number: str
    lap_number: int
    lap_time_seconds: float | None


@dataclass(frozen=True, slots=True)
class CornerSnapshot:
    """A validated circuit-marker snapshot for one session."""

    circuit: CircuitInfo
    reference_lap: SnapshotReferenceLap | None
    generated_at: datetime


def snapshot_path(
    root: Path,
    *,
    year: int,
    round_number: int,
    session_code: str,
) -> Path:
    """Return the snapshot filename for one session identity.

    The key is the championship identity (year, round, session code), never a
    database surrogate, so a snapshot stays valid when rows are re-imported.
    """

    return Path(root) / f"{year}-r{round_number:02d}-{session_code.upper()}.json"


class _InvalidSnapshot(Exception):
    """Internal marker: the snapshot exists but cannot be used."""


def _reject(reason: str) -> _InvalidSnapshot:
    return _InvalidSnapshot(reason)


def _require_mapping(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise _reject("invalid")
    return value


def _require_number(value: Any) -> float:
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise _reject("invalid")
    number = float(value)
    if not math.isfinite(number):
        raise _reject("invalid")
    return number


def _require_int(value: Any) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise _reject("invalid")
    return value


def _require_text(value: Any) -> str:
    if not isinstance(value, str) or not value.strip():
        raise _reject("invalid")
    return value


def _parse_generated_at(value: Any) -> datetime:
    if not isinstance(value, str) or not value:
        raise _reject("invalid")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise _reject("invalid") from exc
    return parsed.replace(tzinfo=UTC) if parsed.tzinfo is None else parsed.astimezone(UTC)


def _parse_corners(raw: Any, *, circuit_id: int, expected_count: int) -> tuple[CircuitCorner, ...]:
    if not isinstance(raw, list) or not raw:
        raise _reject("invalid")
    if len(raw) != expected_count:
        raise _reject("invalid")

    corners: list[CircuitCorner] = []
    seen: set[tuple[int, str]] = set()
    previous_distance = -math.inf

    for index, entry in enumerate(raw):
        item = _require_mapping(entry)
        if any(key not in item for key in _CORNER_KEYS):
            raise _reject("invalid")
        number = _require_int(item["number"])
        letter = item["letter"]
        if not isinstance(letter, str):
            raise _reject("invalid")
        if number < 1 or len(letter) > 1:
            raise _reject("invalid")

        identity = (number, letter)
        if identity in seen:
            raise _reject("invalid")
        seen.add(identity)

        marker_distance_m = _require_number(item["marker_distance_m"])
        if marker_distance_m <= previous_distance:
            # The engine requires a strictly increasing marker sequence.
            raise _reject("invalid")
        previous_distance = marker_distance_m

        corners.append(
            CircuitCorner(
                circuit_id=circuit_id,
                source_index=index,
                number=number,
                letter=letter,
                marker_distance_m=marker_distance_m,
                x=_require_number(item["x"]),
                y=_require_number(item["y"]),
                angle=_require_number(item["angle"]),
            )
        )

    return tuple(corners)


class CornerSnapshotStore:
    """Reads session corner snapshots from a directory, without any network access."""

    def __init__(self, root: Path = CIRCUIT_RESOURCE_DIR) -> None:
        self._root = Path(root)

    @property
    def root(self) -> Path:
        return self._root

    def load(
        self,
        *,
        year: int,
        round_number: int,
        session_code: str,
        session_id: int,
    ) -> CornerSnapshot:
        """Load and validate the snapshot for one session identity.

        ``session_id`` is recorded on the returned :class:`CircuitInfo` as the
        provenance anchor for this request; the snapshot itself is keyed by the
        championship identity, so re-imported rows resolve to the same file.
        """

        path = snapshot_path(
            self._root, year=year, round_number=round_number, session_code=session_code
        )
        if not path.is_file():
            raise CornerMetadataUnavailable(
                year=year,
                round_number=round_number,
                session_code=session_code,
                reason="missing",
            )

        try:
            return self._read(
                path,
                year=year,
                round_number=round_number,
                session_code=session_code,
                session_id=session_id,
            )
        except _InvalidSnapshot as exc:
            raise CornerMetadataUnavailable(
                year=year,
                round_number=round_number,
                session_code=session_code,
                reason="invalid",
            ) from exc

    def _read(
        self,
        path: Path,
        *,
        year: int,
        round_number: int,
        session_code: str,
        session_id: int,
    ) -> CornerSnapshot:
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise _reject("invalid") from exc

        document = _require_mapping(payload)
        if any(key not in document for key in _REQUIRED_KEYS):
            raise _reject("invalid")
        if document["schema_version"] != SNAPSHOT_SCHEMA_VERSION:
            raise _reject("invalid")
        if _require_int(document["year"]) != year:
            raise _reject("invalid")
        if _require_int(document["round_number"]) != round_number:
            raise _reject("invalid")
        if _require_text(document["session_code"]).upper() != session_code.upper():
            raise _reject("invalid")

        circuit_id = _require_int(document["circuit_key"])
        corners = _parse_corners(
            document["corners"],
            circuit_id=circuit_id,
            expected_count=_require_int(document["corner_count"]),
        )

        circuit = CircuitInfo(
            circuit_id=circuit_id,
            session_id=session_id,
            source_name=_require_text(document["source"]),
            circuit_name=_require_text(document["circuit_name"]),
            rotation=_require_number(document["rotation"]),
            corner_count=len(corners),
            corners=corners,
            fastf1_version=_require_text(document["fastf1_version"]),
            retrieval_at=_parse_generated_at(document["generated_at"]),
        )

        return CornerSnapshot(
            circuit=circuit,
            reference_lap=_reference_lap(document.get("reference_lap")),
            generated_at=circuit.retrieval_at,
        )


def _reference_lap(raw: Any) -> SnapshotReferenceLap | None:
    if raw is None:
        return None
    item = _require_mapping(raw)
    lap_time = item.get("lap_time_seconds")
    return SnapshotReferenceLap(
        driver_number=_require_text(item.get("driver_number")),
        lap_number=_require_int(item.get("lap_number")),
        lap_time_seconds=None if lap_time is None else _require_number(lap_time),
    )
