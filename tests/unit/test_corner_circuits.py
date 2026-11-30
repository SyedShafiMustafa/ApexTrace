"""Unit tests for corner circuit metadata."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
import pytest

from apextrace.corner.circuits import (
    CircuitInfoSource,
    CircuitLayoutIdentity,
    _source_corner_identity,
    _validate_marker_distances,
    get_circuit_info,
    load_circuit_info,
    resolve_corner,
)
from apextrace.corner.errors import CircuitMetadataError, CornerSelectionError


class FakeCircuitInfo:
    def __init__(self, corners_df: pd.DataFrame, rotation: float = 0.0) -> None:
        self.corners = corners_df
        self.rotation = rotation


class _FakeFastF1Session:
    def __init__(self, id_: int, year: int, event: str, session_code: str) -> None:
        self.id = id_
        self._year = year
        self._event = event
        self._session_code = session_code

    @property
    def session_info(self) -> dict:
        raise NotImplementedError("not used in unit tests")

    @property
    def event(self) -> Any:
        return type("E", (), {"year": self._year})()

    @property
    def session_code(self) -> str:
        return self._session_code


def _corners_df(
    numbers: tuple[int, ...] = (),
    letters: tuple[str, ...] = (),
    distances: tuple[float, ...] = (),
    *,
    x: tuple[float, ...] = (0.0,),
    y: tuple[float, ...] = (0.0,),
    angles: tuple[float, ...] = (0.0,),
) -> pd.DataFrame:
    n = max(len(numbers), len(letters), len(distances))
    if n == 0:
        return pd.DataFrame(
            {
                "X": [],
                "Y": [],
                "Number": [],
                "Letter": [],
                "Angle": [],
                "Distance": [],
            }
        )

    def _pad(values: tuple, default: float | int | str) -> list:
        padded = list(values)
        return padded + [default] * (n - len(padded))

    return pd.DataFrame(
        {
            "X": _pad(x, 0.0),
            "Y": _pad(y, 0.0),
            "Number": _pad(numbers, 0),
            "Letter": _pad(letters, ""),
            "Angle": _pad(angles, 0.0),
            "Distance": _pad(distances, 0.0),
        }
    )


def _make_source(
    *,
    session_id: int,
    year: int,
    event: str,
    session_code: str,
    fastf1_version: str,
    circuit_name: str | None,
    corners_df: pd.DataFrame,
    rotation: float = 0.0,
) -> CircuitInfoSource:
    return CircuitInfoSource(
        fastf1_session=_FakeFastF1Session(session_id, year, event, session_code),
        circuit_info=FakeCircuitInfo(corners_df, rotation=rotation),
        fastf1_version=fastf1_version,
        circuit_name=circuit_name,
    )


def test_validate_marker_distances_passes_monotonic_finite() -> None:
    df = _corners_df(numbers=(1, 2, 3), letters=("", "", ""), distances=(100.0, 200.0, 300.0))
    distances = _validate_marker_distances(df)
    assert distances.tolist() == [100.0, 200.0, 300.0]


def test_validate_marker_distances_fails_nan() -> None:
    df = _corners_df(numbers=(1,), letters=("",), distances=(100.0, np.nan, 300.0))
    with pytest.raises(CircuitMetadataError, match="missing"):
        _validate_marker_distances(df)


def test_validate_marker_distances_fails_non_increasing() -> None:
    df = _corners_df(numbers=(1, 2), letters=("", ""), distances=(100.0, 200.0, 150.0))
    with pytest.raises(CircuitMetadataError, match="strictly increasing"):
        _validate_marker_distances(df)


def test_validate_marker_distances_empty() -> None:
    df = _corners_df(numbers=(), letters=(), distances=())
    with pytest.raises(CircuitMetadataError, match="no rows"):
        _validate_marker_distances(df)


def test_source_corner_identity_preserves_number_and_letter() -> None:
    df = _corners_df(numbers=(2, 3), letters=("A", ""))
    assert _source_corner_identity(df, 0).source_label == "2A"
    assert _source_corner_identity(df, 1).source_label == "3"


def test_source_corner_identity_empty_letter_is_preserved_as_empty() -> None:
    df = _corners_df(numbers=(1,), letters=("",))
    identity = _source_corner_identity(df, 0)
    assert identity.letter == ""
    assert identity.source_label == "1"


def test_circuit_info_persists_correct_fields() -> None:
    df = _corners_df(
        numbers=(1,),
        letters=("A",),
        distances=(100.0,),
        x=(-569.5805053710938,),
        y=(8153.724609375,),
        angles=(153.787332,),
    )
    source = _make_source(
        session_id=1,
        year=2022,
        event="Italian Grand Prix",
        session_code="Q",
        fastf1_version="3.9.0",
        circuit_name="Monza",
        corners_df=df,
        rotation=95.0,
    )
    info = load_circuit_info(source, circuit_id=1)
    assert info.circuit_id == 1
    assert info.session_id == 1
    assert info.source_name == "FastF1"
    assert info.circuit_name == "Monza"
    assert info.rotation == pytest.approx(95.0)
    assert info.corner_count == 1
    assert info.fastf1_version == "3.9.0"
    assert info.corners[0].number == 1
    assert info.corners[0].letter == "A"
    assert info.corners[0].marker_distance_m == pytest.approx(100.0)
    assert info.corners[0].x == pytest.approx(-569.5805053710938)
    assert info.corners[0].y == pytest.approx(8153.724609375)
    assert info.corners[0].angle == pytest.approx(153.787332)
    assert info.corners[0].source_index == 0


def test_resolve_corner_by_number_and_letter() -> None:
    df = _corners_df(numbers=(2,), letters=("A",), distances=(200.0,))
    source = _make_source(
        session_id=1,
        year=2022,
        event="Italian Grand Prix",
        session_code="Q",
        fastf1_version="3.9.0",
        circuit_name="Monza",
        corners_df=df,
        rotation=0.0,
    )
    info = load_circuit_info(source, circuit_id=1)
    corner = resolve_corner(info, 2, corner_letter="A")
    assert corner.number == 2
    assert corner.letter == "A"
    assert corner.identity.source_label == "2A"


def test_resolve_corner_missing_raises() -> None:
    df = _corners_df(numbers=(1,), letters=("A",), distances=(100.0,))
    source = _make_source(
        session_id=1,
        year=2022,
        event="Italian Grand Prix",
        session_code="Q",
        fastf1_version="3.9.0",
        circuit_name="Monza",
        corners_df=df,
        rotation=0.0,
    )
    info = load_circuit_info(source, circuit_id=1)
    with pytest.raises(CornerSelectionError, match="No marker found for corner"):
        resolve_corner(info, 2, corner_letter="A")


def test_circuit_layout_identity_preserves_session_and_rotation() -> None:
    df = _corners_df(numbers=(1,), letters=("",), distances=(100.0,))
    source = _make_source(
        session_id=1,
        year=2022,
        event="Italian Grand Prix",
        session_code="Q",
        fastf1_version="3.9.0",
        circuit_name="Monza",
        corners_df=df,
        rotation=95.0,
    )
    info = load_circuit_info(source, circuit_id=1)
    identity = CircuitLayoutIdentity(
        session_id=info.session_id,
        circuit_name=info.circuit_name or "",
        rotation=info.rotation,
    )
    assert identity.session_id == info.session_id
    assert identity.circuit_name == "Monza"
    assert identity.rotation == pytest.approx(95.0)


def test_circuit_corner_fields_taken_verbatim_except_distance() -> None:
    df = _corners_df(
        numbers=(1,),
        letters=("A",),
        distances=(885.4830653100571,),
        x=(-569.5805053710938,),
        y=(8153.724609375,),
        angles=(153.787332,),
    )
    source = _make_source(
        session_id=1,
        year=2022,
        event="Italian Grand Prix",
        session_code="Q",
        fastf1_version="3.9.0",
        circuit_name="Monza",
        corners_df=df,
        rotation=95.0,
    )
    info = load_circuit_info(source, circuit_id=1)
    corner = info.corners[0]
    assert corner.x == pytest.approx(-569.5805053710938)
    assert corner.y == pytest.approx(8153.724609375)
    assert corner.angle == pytest.approx(153.787332)
    assert corner.number == 1
    assert corner.letter == "A"
    assert corner.marker_distance_m == pytest.approx(885.4830653100571)
    assert corner.identity.source_label == "1A"


def test_get_circuit_info_configures_cache_and_loads_session(monkeypatch) -> None:
    events: list[str] = []
    circuit_info = FakeCircuitInfo(
        _corners_df(numbers=(1,), letters=("",), distances=(100.0,))
    )

    class LoadedSession:
        def load(self, **kwargs: bool) -> None:
            assert kwargs == {
                "laps": True,
                "telemetry": True,
                "weather": False,
                "messages": False,
            }
            events.append("load")

        def get_circuit_info(self) -> FakeCircuitInfo:
            assert events[-1] == "load"
            return circuit_info

    session = LoadedSession()
    monkeypatch.setattr(
        "apextrace.corner.circuits.FastF1Client.configure_cache",
        lambda client: events.append("cache"),
    )
    monkeypatch.setattr("apextrace.corner.circuits.get_session", lambda *args: session)

    source = get_circuit_info(
        1,
        year=2022,
        event="Italian Grand Prix",
        session_code="Q",
        fastf1_version="3.9.0",
    )

    assert events == ["cache", "load"]
    assert source.circuit_info is circuit_info
