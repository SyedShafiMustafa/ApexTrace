"""Circuit metadata retrieval and persistence.

Circuit metadata comes exclusively from FastF1's
``Session.get_circuit_info()``, which returns a :class:`CircuitInfo` whose corners
are track markers set by MultiViewer and not a physical-turn definition. The
source columns are preserved verbatim: ``X``, ``Y``, ``Number``, ``Letter``, ``Angle``
and ``Distance`` (metres, computed from telemetry). ApexTrace never generates
corner numbers or letters; missing labels are preserved and reported.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

import numpy as np
import pandas as pd
from fastf1 import get_session
from fastf1.exceptions import DataNotLoadedError

from apextrace.core.config import get_settings
from apextrace.corner.errors import CircuitMetadataError, CornerSelectionError
from apextrace.ingestion.fastf1_client import FastF1Client


@dataclass(frozen=True, slots=True)
class CircuitCoordinate:
    """The X/Y coordinate of one circuit marker.

    Coordinates are stored as FastF1 returns them and are not transformed;
    they are visual/map coordinates and not a measurement of position along the track.
    """

    x: float
    y: float


@dataclass(frozen=True, slots=True)
class CircuitCornerIdentity:
    """A corner identifier built from the source marker identity only.

    ``number`` is the source ``Number``; ``letter`` is the source ``Letter`` (which
    may be empty). Together they are the source identity: "2A" stays distinct from
    "2". Where the source has no letter, there is no fragment appended, so a plain
    "1" is preserved as "1", never "1-".
    """

    number: int
    letter: str

    @property
    def source_label(self) -> str:
        return f"{self.number}{self.letter}"


@dataclass(frozen=True, slots=True)
class CircuitCorner:
    """One corner marker, after preserving source identity and validated distance.

    Every field except ``marker_distance_m`` is taken verbatim from the source
    marker; ``marker_distance_m`` is the source ``Distance`` validated to be finite
    and strictly increasing across the marker sequence.
    """

    circuit_id: int
    source_index: int
    number: int
    letter: str
    marker_distance_m: float
    x: float
    y: float
    angle: float

    @property
    def identity(self) -> CircuitCornerIdentity:
        return CircuitCornerIdentity(number=self.number, letter=self.letter)

    @property
    def source_label(self) -> str:
        return self.identity.source_label


@dataclass(frozen=True, slots=True)
class CircuitInfo:
    """Processed circuit metadata for one session layout.

    Built from :class:`CircuitInfoSource` (FastF1's ``Session.get_circuit_info()``).
    The ``corner_count`` and ``rotation`` are preserved verbatim; ``corners`` is the
    sorted, validated marker list.
    """

    circuit_id: int
    session_id: int
    source_name: str
    circuit_name: str | None = None
    rotation: float = 0.0
    corner_count: int = 0
    corners: tuple[CircuitCorner, ...] = ()
    fastf1_version: str = ""
    retrieval_at: datetime = field(default_factory=lambda: datetime.now(UTC))


@dataclass(frozen=True, slots=True)
class CircuitInfoSource:
    """The raw FastF1 circuit-info object plus the session it came from."""

    fastf1_session: Any
    circuit_info: Any
    fastf1_version: str
    circuit_name: str | None = None

    def corners_frame(self) -> pd.DataFrame:
        return pd.DataFrame(self.circuit_info.corners)


@dataclass(frozen=True, slots=True)
class CircuitLayoutIdentity:
    """What identifies one circuit layout to another.

    ``session_id`` is the provenance anchor (the session whose metadata this is).
    ``circuit_name`` and ``rotation`` form the layout identity used for a simple
    change detection: a different name or rotation means a different layout than
    the stored metadata.
    """

    session_id: int
    circuit_name: str
    rotation: float


def _source_corner_identity(frame: pd.DataFrame, index: int) -> CircuitCornerIdentity:
    number = int(frame["Number"].iloc[index])
    raw_letter = frame["Letter"].iloc[index]
    letter = "" if pd.isna(raw_letter) else str(raw_letter)
    return CircuitCornerIdentity(number=number, letter=letter)


def _source_coordinate(frame: pd.DataFrame, index: int) -> CircuitCoordinate:
    return CircuitCoordinate(
        x=float(frame["X"].iloc[index]),
        y=float(frame["Y"].iloc[index]),
    )


def _validate_marker_distances(frame: pd.DataFrame) -> np.ndarray:
    """Return ``Distance`` as a finite, strictly increasing float array.

    Corrupt or non-increasing marker distances are rejected because downstream
    analysis depends on correct ordering relative to the telemetry distance axis.
    """

    distances = np.asarray(frame["Distance"].to_numpy(dtype="float64"), dtype="float64")
    if distances.size == 0:
        raise CircuitMetadataError("Circuit marker table has no rows")
    if not np.all(np.isfinite(distances)):
        raise CircuitMetadataError(
            "Circuit marker distances contain missing or non-finite values"
        )
    if not np.all(np.diff(distances) > 0):
        raise CircuitMetadataError(
            "Circuit marker distances are not strictly increasing"
        )
    return distances


def get_circuit_info(
    session_id: int,
    *,
    year: int,
    event: str,
    session_code: str,
    fastf1_version: str,
    circuit_name: str | None = None,
) -> CircuitInfoSource:
    """Retrieve the session's circuit metadata from FastF1.

    The source object is returned (not persisted) so the caller can persist it
    through :func:`load_circuit_info`. This keeps circuit metadata out of the
    ingestion system and avoids a new database table.
    """

    try:
        # Use the configured cache and load timing data: ``get_circuit_info``
        # needs the session's timing/telemetry data, so an unloaded session
        # would always raise ``DataNotLoadedError`` here.
        FastF1Client(get_settings().fastf1_cache_dir).configure_cache()
        session = get_session(year, event, session_code)
        session.load(laps=True, telemetry=True, weather=False, messages=False)
    except Exception as exc:  # noqa: BLE001 - convert any FastF1 failure into a uniform error
        raise CircuitMetadataError(
            f"Failed to load session {year} {event} / {session_code}: {exc}"
        ) from exc

    try:
        info = session.get_circuit_info()
    except DataNotLoadedError as exc:
        raise CircuitMetadataError(
            "Circuit metadata requires session timing data to be loaded ("
            "add_marker_distance needs telemetry)"
        ) from exc
    except Exception as exc:  # noqa: BLE001
        raise CircuitMetadataError(
            f"FastF1 failed to return circuit metadata: {exc}"
        ) from exc

    if info is None:
        raise CircuitMetadataError("FastF1 returned no circuit metadata for this session")

    return CircuitInfoSource(
        fastf1_session=session,
        circuit_info=info,
        fastf1_version=fastf1_version,
        circuit_name=circuit_name,
    )


def get_circuit_layout_identity(source: CircuitInfoSource) -> CircuitLayoutIdentity:
    """Derive the layout identity from the source metadata."""

    session = getattr(source, "fastf1_session", None)
    return CircuitLayoutIdentity(
        session_id=int(getattr(session, "id", 0) or 0),
        circuit_name=source.circuit_name or "",
        rotation=float(getattr(source.circuit_info, "rotation", 0.0)),
    )


def load_circuit_info(
    source: CircuitInfoSource,
    *,
    circuit_id: int,
) -> CircuitInfo:
    """Persist/process FastF1 circuit metadata into the analytics model.

    It validates marker distances, preserves source identities, and adds nothing
    that the source did not provide. ``circuit_id`` is the analytics-side identity
    for this metadata instance.
    """

    frame = source.corners_frame()
    distances = _validate_marker_distances(frame)

    corner_count = int(frame.shape[0])
    corners: list[CircuitCorner] = []

    for i in range(corner_count):
        identity = _source_corner_identity(frame, i)
        coord = _source_coordinate(frame, i)
        corners.append(
            CircuitCorner(
                circuit_id=circuit_id,
                source_index=int(i),
                number=identity.number,
                letter=identity.letter,
                marker_distance_m=float(distances[i]),
                x=float(coord.x),
                y=float(coord.y),
                angle=float(frame["Angle"].iloc[i]),
            )
        )

    return CircuitInfo(
        circuit_id=circuit_id,
        session_id=getattr(source.fastf1_session, "id", 0),
        source_name="FastF1",
        circuit_name=source.circuit_name,
        rotation=float(source.circuit_info.rotation),
        corner_count=corner_count,
        corners=tuple(corners),
        fastf1_version=source.fastf1_version,
        retrieval_at=datetime.now(UTC),
    )


def resolve_corner(
    circuit_info: CircuitInfo,
    corner_number: int,
    *,
    corner_letter: str = "",
) -> CircuitCorner:
    """Select the marker matching the source identity for ``corner_number``.

    ``corner_letter`` is optional: an empty string matches a corner without a
    source letter; a letter matches the source letter exactly (e.g. "2A" requires
    letter "A").
    """

    matches = [
        corner
        for corner in circuit_info.corners
        if corner.number == corner_number and corner.letter == corner_letter
    ]
    if not matches:
        raise CornerSelectionError(
            f"No marker found for corner {corner_number}{corner_letter!r}"
            f" in circuit {circuit_info.circuit_id}"
        )
    return matches[0]
