from __future__ import annotations

import hashlib
from pathlib import Path

import pandas as pd
import pytest
from support import synthetic_telemetry

from apextrace.storage.errors import IntegrityStatus, TelemetryStorageError
from apextrace.storage.telemetry_store import STORAGE_SCHEMA_VERSION, TelemetryStore, slugify


def test_relative_path_is_deterministic(store: TelemetryStore) -> None:
    path = store.relative_path(
        year=2024,
        round_number=16,
        event_name="Italian Grand Prix",
        session_code="Q",
        driver_number="16",
        lap_number=1,
    )
    assert path == "2024/16_italian_grand_prix/q/16/lap_001.parquet"


def test_slugify_strips_path_characters() -> None:
    assert ".." not in slugify("../../etc/passwd")
    assert "/" not in slugify("a/b")
    assert slugify("!!!") == "unnamed"
    assert slugify("Café Grand Prix") == "cafe_grand_prix"


def test_path_derived_from_untrusted_event_name_cannot_escape(store: TelemetryStore) -> None:
    path = store.relative_path(
        year=2024,
        round_number=1,
        event_name="../../../evil",
        session_code="../../Q",
        driver_number="../../16",
        lap_number=1,
    )
    assert ".." not in path
    assert store.absolute_path(path).is_relative_to(store.root.resolve())


def test_write_and_read_round_trip_preserves_schema(store: TelemetryStore) -> None:
    frame = synthetic_telemetry(rows=15)
    relative = "2024/16_italian_grand_prix/q/16/lap_001.parquet"

    stored = store.write(frame, relative)
    reloaded = store.read(relative)

    assert stored.row_count == 15
    assert stored.columns == tuple(frame.columns)
    assert stored.storage_schema_version == STORAGE_SCHEMA_VERSION
    assert len(reloaded) == 15
    assert list(reloaded.columns) == list(frame.columns)
    assert isinstance(reloaded.index, pd.DatetimeIndex)
    # pyarrow may restore an equivalent UTC timezone implementation (pytz vs
    # datetime.timezone), so compare the zone name and offset rather than identity.
    assert str(reloaded.index.tz) == str(frame.index.tz)
    assert reloaded.index.tz.utcoffset(None) == frame.index.tz.utcoffset(None)
    assert reloaded.index.equals(frame.index)
    assert pd.api.types.is_bool_dtype(reloaded["Brake"])
    assert pd.api.types.is_timedelta64_dtype(reloaded["Time"])
    assert pd.api.types.is_datetime64_any_dtype(reloaded["Date"])


def test_checksum_and_size_match_the_written_file(store: TelemetryStore) -> None:
    frame = synthetic_telemetry(rows=6)
    stored = store.write(frame, "2024/01_test/q/16/lap_001.parquet")

    path = store.absolute_path(stored.relative_path)
    assert path.is_file()
    assert hashlib.sha256(path.read_bytes()).hexdigest() == stored.sha256
    assert path.stat().st_size == stored.file_size_bytes


def test_nan_values_survive_round_trip(store: TelemetryStore) -> None:
    frame = synthetic_telemetry(rows=4, nan_rows=(1,))
    stored = store.write(frame, "2024/01_test/q/16/lap_001.parquet")

    reloaded = store.read(stored.relative_path)

    assert pd.isna(reloaded["Speed"].iloc[1])


def test_verify_reports_ok(store: TelemetryStore) -> None:
    stored = store.write(synthetic_telemetry(rows=5), "2024/01_test/q/16/lap_001.parquet")

    report = store.verify(
        relative_path=stored.relative_path,
        sha256=stored.sha256,
        row_count=stored.row_count,
        file_size_bytes=stored.file_size_bytes,
    )

    assert report.is_ok


def test_verify_reports_missing_file(store: TelemetryStore) -> None:
    report = store.verify(
        relative_path="2024/01_test/q/16/lap_001.parquet",
        sha256="a" * 64,
        row_count=1,
    )
    assert report.status is IntegrityStatus.MISSING


def test_verify_detects_tampering(store: TelemetryStore) -> None:
    stored = store.write(synthetic_telemetry(rows=5), "2024/01_test/q/16/lap_001.parquet")
    path = store.absolute_path(stored.relative_path)
    path.write_bytes(path.read_bytes() + b"tampered")

    report = store.verify(
        relative_path=stored.relative_path,
        sha256=stored.sha256,
        row_count=stored.row_count,
    )
    assert report.status is IntegrityStatus.CHECKSUM_MISMATCH


def test_verify_detects_row_count_mismatch(store: TelemetryStore) -> None:
    stored = store.write(synthetic_telemetry(rows=5), "2024/01_test/q/16/lap_001.parquet")

    report = store.verify(
        relative_path=stored.relative_path,
        sha256=stored.sha256,
        row_count=stored.row_count + 1,
    )
    assert report.status is IntegrityStatus.ROW_COUNT_MISMATCH


def test_empty_frame_is_refused(store: TelemetryStore) -> None:
    with pytest.raises(TelemetryStorageError):
        store.write(synthetic_telemetry(rows=0), "2024/01_test/q/16/lap_001.parquet")


def test_failed_write_leaves_no_file_and_no_temporary(
    store: TelemetryStore, monkeypatch: pytest.MonkeyPatch
) -> None:
    frame = synthetic_telemetry(rows=5)
    relative = "2024/01_test/q/16/lap_001.parquet"

    def boom(self: pd.DataFrame, *args: object, **kwargs: object) -> None:
        target = Path(str(args[0]) if args else kwargs.get("path", ""))
        target.write_bytes(b"partial")
        raise OSError("disk full")

    monkeypatch.setattr(pd.DataFrame, "to_parquet", boom)

    with pytest.raises(TelemetryStorageError):
        store.write(frame, relative)

    destination = store.root / relative
    assert not destination.exists()
    leftovers = [path for path in store.root.rglob("*") if path.is_file()]
    assert leftovers == []


def test_write_refuses_escaping_paths(store: TelemetryStore) -> None:
    with pytest.raises(TelemetryStorageError):
        store.write(synthetic_telemetry(rows=2), "../escape.parquet")


def test_read_missing_file_raises(store: TelemetryStore) -> None:
    with pytest.raises(TelemetryStorageError):
        store.read("2024/01_test/q/16/lap_001.parquet")


def test_rewrite_replaces_file_atomically(store: TelemetryStore) -> None:
    relative = "2024/01_test/q/16/lap_001.parquet"
    first = store.write(synthetic_telemetry(rows=5), relative)
    second = store.write(synthetic_telemetry(rows=9), relative)

    reloaded = store.read(relative)

    assert len(reloaded) == 9
    assert first.sha256 != second.sha256
    assert store.verify(
        relative_path=relative, sha256=second.sha256, row_count=9
    ).is_ok


def test_write_wraps_directory_creation_errors(store: TelemetryStore) -> None:
    blocked_root = store.root.parent / "not_a_directory"
    blocked_root.write_text("file blocks directory creation")
    blocked_store = TelemetryStore(blocked_root)

    with pytest.raises(TelemetryStorageError, match="Failed to prepare telemetry directory"):
        blocked_store.write(synthetic_telemetry(rows=2), "lap.parquet")


def test_verify_reports_unreadable_file(
    store: TelemetryStore, monkeypatch: pytest.MonkeyPatch
) -> None:
    stored = store.write(synthetic_telemetry(rows=5), "2024/01_test/q/16/lap_001.parquet")

    def unreadable(_path: Path) -> str:
        raise PermissionError("permission denied")

    monkeypatch.setattr("apextrace.storage.telemetry_store._sha256_file", unreadable)
    report = store.verify(
        relative_path=stored.relative_path,
        sha256=stored.sha256,
        row_count=stored.row_count,
    )

    assert report.status is IntegrityStatus.UNREADABLE
    assert "permission denied" in report.detail


def test_verify_reports_unreadable_file_when_stat_fails(
    store: TelemetryStore, monkeypatch: pytest.MonkeyPatch
) -> None:
    class StatFailingPath:
        def is_file(self) -> bool:
            return True

        def stat(self) -> object:
            raise PermissionError("permission denied")

    # The resolved path passes the is_file() existence check but cannot be
    # stat()ed, which is how a permission or transient I/O failure appears.
    monkeypatch.setattr(
        TelemetryStore, "_resolve", lambda self, relative: StatFailingPath()
    )

    report = store.verify(
        relative_path="2024/01_test/q/16/lap_001.parquet",
        sha256="0" * 64,
        row_count=5,
    )

    assert report.status is IntegrityStatus.UNREADABLE
    assert "permission denied" in report.detail


def test_verify_still_reports_missing_files(store: TelemetryStore) -> None:
    report = store.verify(
        relative_path="2024/01_test/q/16/absent.parquet",
        sha256="0" * 64,
        row_count=5,
    )

    assert report.status is IntegrityStatus.MISSING
    assert "does not exist" in report.detail
