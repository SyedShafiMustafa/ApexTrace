from __future__ import annotations

import numpy as np
import pytest
from analytics_support import lap_frame, lap_identity

from apextrace.analytics.errors import LapPreparationError
from apextrace.analytics.preparation import prepare_lap


def test_prepares_a_standard_stored_lap() -> None:
    frame = lap_frame(
        elapsed=[0.0, 1.0, 2.0],
        distance=[0.0, 10.0, 20.0],
        speed=[100.0, 110.0, 120.0],
        gear=[3, 4, 5],
        brake=[False, True, False],
    )

    prepared = prepare_lap(frame, lap_identity())

    assert prepared.sample_count == 3
    assert prepared.distance_source == "source"
    assert prepared.time_source == "lap_time_channel"
    assert prepared.elapsed_seconds == pytest.approx([0.0, 1.0, 2.0])
    assert prepared.distance_m == pytest.approx([0.0, 10.0, 20.0])
    assert prepared.channels["Speed"] == pytest.approx([100.0, 110.0, 120.0])
    assert prepared.channels["nGear"] == pytest.approx([3.0, 4.0, 5.0])
    assert prepared.channels["Brake"] == pytest.approx([0.0, 1.0, 0.0])


def test_out_of_order_samples_are_sorted_and_reported() -> None:
    frame = lap_frame(
        elapsed=[0.0, 2.0, 1.0],
        distance=[0.0, 20.0, 10.0],
        speed=[10.0, 30.0, 20.0],
    )

    prepared = prepare_lap(frame, lap_identity())

    assert prepared.elapsed_seconds == pytest.approx([0.0, 1.0, 2.0])
    assert prepared.distance_m == pytest.approx([0.0, 10.0, 20.0])
    assert prepared.channels["Speed"] == pytest.approx([10.0, 20.0, 30.0])
    assert "time_reordered" in [warning.code for warning in prepared.warnings]


def test_duplicate_timestamps_are_dropped_with_a_warning() -> None:
    frame = lap_frame(
        elapsed=[0.0, 0.0, 1.0],
        distance=[0.0, 10.0, 20.0],
    )

    prepared = prepare_lap(frame, lap_identity())

    assert prepared.sample_count == 2
    assert prepared.distance_m == pytest.approx([0.0, 20.0])
    assert "duplicate_timestamps" in [warning.code for warning in prepared.warnings]


def test_duplicate_distances_respect_channel_semantics() -> None:
    frame = lap_frame(
        elapsed=[0.0, 1.0, 2.0, 3.0],
        distance=[0.0, 10.0, 10.0, 20.0],
        speed=[10.0, 20.0, 40.0, 50.0],
        gear=[3, 4, 5, 6],
        brake=[False, False, True, True],
    )

    prepared = prepare_lap(frame, lap_identity())

    assert prepared.sample_count == 3
    assert prepared.distance_m == pytest.approx([0.0, 10.0, 20.0])
    # Continuous channels are averaged across the shared distance.
    assert prepared.channels["Speed"] == pytest.approx([10.0, 30.0, 50.0])
    # Discrete and boolean channels keep the last state at that distance.
    assert prepared.channels["nGear"] == pytest.approx([3.0, 5.0, 6.0])
    assert prepared.channels["Brake"] == pytest.approx([0.0, 1.0, 1.0])
    assert "duplicate_distances" in [warning.code for warning in prepared.warnings]


def test_distance_is_derived_when_the_channel_is_absent() -> None:
    frame = lap_frame(
        elapsed=[0.0, 1.0, 2.0, 3.0],
        speed=[36.0, 36.0, 36.0, 36.0],
        include_distance=False,
    )

    prepared = prepare_lap(frame, lap_identity())

    assert prepared.distance_source == "derived"
    assert prepared.distance_m == pytest.approx([0.0, 10.0, 20.0, 30.0])
    assert "distance_derived" in [warning.code for warning in prepared.warnings]


def test_lap_without_distance_or_speed_is_rejected() -> None:
    frame = lap_frame(
        elapsed=[0.0, 1.0],
        include_distance=False,
        include_speed=False,
    )

    with pytest.raises(LapPreparationError, match="neither Distance nor Speed"):
        prepare_lap(frame, lap_identity())


def test_lap_without_any_time_basis_is_rejected() -> None:
    frame = lap_frame(elapsed=[0.0, 1.0], include_time=False)

    with pytest.raises(LapPreparationError, match="no usable Time"):
        prepare_lap(frame, lap_identity())


def test_session_time_uses_recorded_lap_start_when_available() -> None:
    frame = lap_frame(
        elapsed=[0.0, 1.0, 2.0],
        include_time=False,
        include_session_time=True,
        session_time=[100.0, 101.0, 102.0],
    )

    prepared = prepare_lap(
        frame, lap_identity(lap_start_time_seconds=100.0)
    )

    assert prepared.time_source == "session_time_lap_start"
    assert prepared.elapsed_seconds == pytest.approx([0.0, 1.0, 2.0])
    assert "session_relative_fallback" not in [w.code for w in prepared.warnings]


def test_session_time_without_lap_start_is_flagged() -> None:
    frame = lap_frame(
        elapsed=[0.0, 1.0, 2.0],
        include_time=False,
        include_session_time=True,
        session_time=[500.0, 501.0, 502.0],
    )

    prepared = prepare_lap(frame, lap_identity())

    assert prepared.time_source == "session_time_first_sample"
    assert prepared.elapsed_seconds == pytest.approx([0.0, 1.0, 2.0])
    assert "session_relative_fallback" in [warning.code for warning in prepared.warnings]


def test_absolute_timestamps_are_a_flagged_last_resort() -> None:
    frame = lap_frame(
        elapsed=[0.0, 2.0, 4.0],
        include_time=False,
        include_date=True,
    )

    prepared = prepare_lap(frame, lap_identity())

    assert prepared.time_source == "date_first_sample"
    assert prepared.elapsed_seconds == pytest.approx([0.0, 2.0, 4.0])
    assert "absolute_time_fallback" in [warning.code for warning in prepared.warnings]


def test_non_monotonic_distance_is_rejected() -> None:
    frame = lap_frame(elapsed=[0.0, 1.0, 2.0], distance=[0.0, 10.0, 5.0])

    with pytest.raises(LapPreparationError, match="not monotonic"):
        prepare_lap(frame, lap_identity())


def test_missing_distance_values_are_rejected() -> None:
    frame = lap_frame(elapsed=[0.0, 1.0, 2.0], distance=[0.0, np.nan, 20.0])

    with pytest.raises(LapPreparationError, match="missing or infinite"):
        prepare_lap(frame, lap_identity())


def test_boolean_channels_never_become_fractional() -> None:
    frame = lap_frame(
        elapsed=[0.0, 1.0, 2.0, 3.0],
        brake=[False, True, True, False],
    )

    prepared = prepare_lap(frame, lap_identity())

    assert set(np.unique(prepared.channels["Brake"])) <= {0.0, 1.0}


def test_unknown_channels_are_reported_not_guessed() -> None:
    frame = lap_frame(
        elapsed=[0.0, 1.0, 2.0],
        extra={"DownforceLevel": [1.0, 2.0, 3.0]},
    )

    prepared = prepare_lap(frame, lap_identity())

    assert "DownforceLevel" not in prepared.channels
    assert "unknown_channels" in [warning.code for warning in prepared.warnings]


def test_missing_values_are_preserved_not_filled() -> None:
    frame = lap_frame(
        elapsed=[0.0, 1.0, 2.0],
        speed=[100.0, np.nan, 120.0],
    )

    prepared = prepare_lap(frame, lap_identity())

    assert np.isnan(prepared.channels["Speed"][1])
    assert "missing_channel_values" in [warning.code for warning in prepared.warnings]


def test_lap_with_too_few_samples_is_rejected() -> None:
    frame = lap_frame(elapsed=[0.0], distance=[0.0])

    with pytest.raises(LapPreparationError, match="fewer than two"):
        prepare_lap(frame, lap_identity())
