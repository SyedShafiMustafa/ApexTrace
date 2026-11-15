"""Read-only smoke test against the verified 2022 Monza dataset.

The regular suite never runs this: it requires the real database and Parquet
files produced in Phase 1, and is enabled explicitly with
``APEXTRACE_RUN_REALDATA=1``. It only reads; no database row or file is modified.
"""

from __future__ import annotations

import os

import numpy as np
import pytest
from sqlalchemy import select

from apextrace.analytics.alignment import AlignmentConfig
from apextrace.analytics.channels import DEFAULT_OVERLAY_CHANNELS
from apextrace.analytics.delta import compute_delta
from apextrace.analytics.intervals import compute_gain_loss
from apextrace.analytics.loader import SessionTelemetryLoader, prepare_loaded
from apextrace.analytics.overlay import build_overlay
from apextrace.core.config import get_settings
from apextrace.db.database import Database
from apextrace.models import Lap, Session, SessionDriver
from apextrace.storage.telemetry_store import TelemetryStore

pytestmark = pytest.mark.skipif(
    os.environ.get("APEXTRACE_RUN_REALDATA") != "1",
    reason="real-data smoke test disabled; set APEXTRACE_RUN_REALDATA=1",
)


def test_real_monza_two_lap_comparison_is_finite_and_consistent() -> None:
    settings = get_settings()
    database = Database(settings.database_url)
    store = TelemetryStore(settings.telemetry_data_dir)

    try:
        with database.session() as session:
            race_session = session.scalars(select(Session).order_by(Session.id)).first()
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

            reference_id = rows[0][0]
            target_row = next(
                (row for row in rows[1:] if row[2] != rows[0][2]), None
            )
            if target_row is None:
                pytest.skip("no second driver with a timed lap is available")

            loader = SessionTelemetryLoader(session, store)
            reference = prepare_loaded(
                loader.load_lap(reference_id, verify_integrity=True)
            )
            target = prepare_loaded(loader.load_lap(target_row[0], verify_integrity=True))

            config = AlignmentConfig()
            overlay = build_overlay(reference, [target], config=config)
            delta = compute_delta(reference, target, config=config)
            gain_loss = compute_gain_loss(delta)

            assert reference.distance_source == "source"
            assert reference.time_source == "lap_time_channel"
            assert overlay.channels == DEFAULT_OVERLAY_CHANNELS
            assert overlay.metadata.lap_count == 2
            assert overlay.metadata.spacing_m == 5.0
            assert delta.distance_m.size > 1000

            valid_share = float(np.count_nonzero(delta.valid)) / delta.valid.size
            assert valid_share > 0.9, f"only {valid_share:.1%} of the delta is valid"
            assert np.all(np.isfinite(delta.delta_seconds[delta.valid]))
            assert np.all(np.isnan(delta.delta_seconds[~delta.valid]))

            for lap in overlay.laps:
                for channel in lap.channels.values():
                    assert np.all(
                        np.isfinite(channel.values[channel.valid])
                    ), f"{channel.name} has non-finite values marked valid"

            speed = overlay.laps[0].channel("Speed")
            assert np.nanmax(speed.values) > 250.0
            brake = overlay.laps[0].channel("Brake")
            assert set(np.unique(brake.values[brake.valid])) <= {0.0, 1.0}

            last_delta = float(delta.delta_seconds[delta.valid][-1])
            lap_time_gap = (
                (target.identity.lap_time_seconds or 0.0)
                - (reference.identity.lap_time_seconds or 0.0)
            )
            # The grid ends before the lap end, so allow a small offset.
            assert abs(last_delta - lap_time_gap) < 2.0
            assert gain_loss.intervals
            assert np.isfinite(gain_loss.net_change_seconds)

            print(
                "\nREAL SMOKE:",
                f"reference={reference.identity.label}",
                f"({reference.identity.lap_time_seconds:.3f}s)",
                f"target={target.identity.label}",
                f"({target.identity.lap_time_seconds:.3f}s)",
                f"grid={overlay.metadata.point_count} points @ {overlay.metadata.spacing_m}m",
                f"valid={valid_share:.1%}",
                f"final delta={last_delta:+.3f}s",
                f"lap-time gap={lap_time_gap:+.3f}s",
                f"intervals={len(gain_loss.intervals)}",
                f"net={gain_loss.net_change_seconds:+.3f}s",
                f"overlay warnings={len(overlay.warnings)}",
                f"delta warnings={len(delta.warnings)}",
            )
    finally:
        database.dispose()
