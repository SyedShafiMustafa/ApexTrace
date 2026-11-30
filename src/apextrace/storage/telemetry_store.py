"""Parquet telemetry storage.

Layout (all segments are sanitised slugs, never raw source strings)::

    <telemetry_data_dir>/
        2024/
            16_italian_grand_prix/
                q/
                    16/
                        lap_001.parquet

Rationale: year and round make the tree browsable and stable, session code and
driver number keep a lap path derivable from metadata alone, and every file sits
in its own directory so a lap can be replaced atomically without touching its
siblings.

Writes are atomic: the frame is serialised to a temporary file inside the target
directory, verified by reading it back, checksummed, and only then moved onto the
final name with :func:`os.replace`. A reader therefore never observes a partial
file, and a crash leaves at most a stray temporary file.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from uuid import uuid4

import pandas as pd

from apextrace.storage.errors import IntegrityStatus, TelemetryStorageError

#: Bumped when the on-disk representation changes in a way readers must know about.
STORAGE_SCHEMA_VERSION = 1

_SAFE_SLUG = re.compile(r"[^a-z0-9]+")


def slugify(value: str, *, max_length: int = 60) -> str:
    """Turn arbitrary text into a safe, deterministic path segment.

    Accents are folded to ASCII, everything outside ``[a-z0-9]`` becomes ``_``,
    and empty results fall back to ``unnamed``. The output can never contain a
    path separator, ``.`` or ``..``, so it cannot escape the storage root.
    """

    folded = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode("ascii")
    slug = _SAFE_SLUG.sub("_", folded.lower()).strip("_")
    slug = slug[:max_length].strip("_")
    return slug or "unnamed"


def columns_to_json(columns: tuple[str, ...]) -> str:
    """Serialise a column list for storage in the metadata database."""

    return json.dumps(list(columns), ensure_ascii=False)


def _sha256_file(path: Path, *, chunk_size: int = 1024 * 1024) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(chunk_size), b""):
            digest.update(chunk)
    return digest.hexdigest()


@dataclass(frozen=True, slots=True)
class StoredTelemetry:
    """Description of a telemetry file that is now durably in place."""

    relative_path: str
    sha256: str
    file_size_bytes: int
    row_count: int
    columns: tuple[str, ...]
    storage_schema_version: int = STORAGE_SCHEMA_VERSION


@dataclass(frozen=True, slots=True)
class IntegrityReport:
    """Whether a stored dataset still matches the metadata describing it."""

    status: IntegrityStatus
    relative_path: str
    detail: str

    @property
    def is_ok(self) -> bool:
        return self.status is IntegrityStatus.OK


class TelemetryStore:
    """Reads and writes telemetry Parquet files under one root directory."""

    def __init__(self, root: Path) -> None:
        self._root = Path(root)

    @property
    def root(self) -> Path:
        return self._root

    def relative_path(
        self,
        *,
        year: int,
        round_number: int,
        event_name: str,
        session_code: str,
        driver_number: str,
        lap_number: int,
    ) -> str:
        """Build the deterministic relative path for a lap's telemetry."""

        event_segment = f"{round_number:02d}_{slugify(event_name)}"
        path = PurePosixPath(
            str(year),
            event_segment,
            slugify(session_code),
            slugify(driver_number, max_length=16),
            f"lap_{lap_number:03d}.parquet",
        )
        return str(path)

    def _resolve(self, relative_path: str) -> Path:
        """Resolve a relative path, refusing anything that escapes the root."""

        candidate = Path(relative_path)
        if candidate.is_absolute() or ".." in candidate.parts:
            raise TelemetryStorageError(f"Unsafe telemetry path: {relative_path!r}")
        destination = (self._root / candidate).resolve()
        root = self._root.resolve()
        if destination != root and root not in destination.parents:
            raise TelemetryStorageError(f"Telemetry path escapes storage root: {relative_path!r}")
        return destination

    def absolute_path(self, relative_path: str) -> Path:
        """Return the absolute path for ``relative_path`` after safety checks."""

        return self._resolve(relative_path)

    def write(self, frame: pd.DataFrame, relative_path: str) -> StoredTelemetry:
        """Write ``frame`` atomically and return its integrity metadata."""

        if frame.empty:
            raise TelemetryStorageError(
                f"Refusing to write an empty telemetry frame to {relative_path!r}"
            )

        destination = self._resolve(relative_path)
        try:
            destination.parent.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            raise TelemetryStorageError(
                f"Failed to prepare telemetry directory for {relative_path!r}: {exc}"
            ) from exc
        temporary = destination.parent / f".{destination.name}.{uuid4().hex}.tmp"

        try:
            frame.to_parquet(temporary, engine="pyarrow", index=True)
            self._verify_round_trip(frame, temporary)
            checksum = _sha256_file(temporary)
            size = temporary.stat().st_size
            os.replace(temporary, destination)
        except TelemetryStorageError:
            temporary.unlink(missing_ok=True)
            raise
        except Exception as exc:  # pragma: no cover - defensive boundary
            temporary.unlink(missing_ok=True)
            raise TelemetryStorageError(
                f"Failed to write telemetry to {relative_path!r}: {exc}"
            ) from exc

        return StoredTelemetry(
            relative_path=str(PurePosixPath(relative_path)),
            sha256=checksum,
            file_size_bytes=size,
            row_count=int(len(frame)),
            columns=tuple(str(column) for column in frame.columns),
        )

    def read(self, relative_path: str) -> pd.DataFrame:
        """Read a stored telemetry file back into a DataFrame."""

        path = self._resolve(relative_path)
        if not path.is_file():
            raise TelemetryStorageError(f"Telemetry file is missing: {relative_path!r}")
        try:
            return pd.read_parquet(path, engine="pyarrow")
        except Exception as exc:
            raise TelemetryStorageError(
                f"Telemetry file is unreadable: {relative_path!r}: {exc}"
            ) from exc

    def verify(
        self,
        *,
        relative_path: str,
        sha256: str,
        row_count: int,
        file_size_bytes: int | None = None,
    ) -> IntegrityReport:
        """Compare a stored file against the metadata recorded for it."""

        try:
            path = self._resolve(relative_path)
        except TelemetryStorageError as exc:
            return IntegrityReport(IntegrityStatus.UNREADABLE, relative_path, str(exc))

        if not path.is_file():
            return IntegrityReport(
                IntegrityStatus.MISSING, relative_path, "Parquet file does not exist"
            )

        try:
            actual_size = path.stat().st_size
        except OSError as exc:
            return IntegrityReport(IntegrityStatus.UNREADABLE, relative_path, str(exc))

        if file_size_bytes is not None and actual_size != file_size_bytes:
            return IntegrityReport(
                IntegrityStatus.SIZE_MISMATCH,
                relative_path,
                f"Expected {file_size_bytes} bytes, found {actual_size}",
            )

        try:
            actual_sha = _sha256_file(path)
        except OSError as exc:
            return IntegrityReport(IntegrityStatus.UNREADABLE, relative_path, str(exc))
        if actual_sha != sha256:
            return IntegrityReport(
                IntegrityStatus.CHECKSUM_MISMATCH,
                relative_path,
                f"Expected sha256 {sha256}, found {actual_sha}",
            )

        try:
            stored_rows = len(pd.read_parquet(path, engine="pyarrow", columns=[]))
        except Exception as exc:
            return IntegrityReport(IntegrityStatus.UNREADABLE, relative_path, str(exc))

        if stored_rows != row_count:
            return IntegrityReport(
                IntegrityStatus.ROW_COUNT_MISMATCH,
                relative_path,
                f"Expected {row_count} rows, found {stored_rows}",
            )

        return IntegrityReport(IntegrityStatus.OK, relative_path, "Dataset verified")

    @staticmethod
    def _verify_round_trip(frame: pd.DataFrame, path: Path) -> None:
        """Read the temporary file back and confirm the schema survived."""

        reloaded = pd.read_parquet(path, engine="pyarrow")

        if len(reloaded) != len(frame):
            raise TelemetryStorageError(
                f"Round-trip row count mismatch: wrote {len(frame)}, read {len(reloaded)}"
            )
        if list(reloaded.columns) != list(frame.columns):
            raise TelemetryStorageError(
                "Round-trip column mismatch: "
                f"wrote {list(frame.columns)}, read {list(reloaded.columns)}"
            )
        if isinstance(frame.index, pd.DatetimeIndex) and not isinstance(
            reloaded.index, pd.DatetimeIndex
        ):
            raise TelemetryStorageError(
                "Round-trip lost the DatetimeIndex; a time basis must be preserved"
            )
        if isinstance(frame.index, pd.DatetimeIndex):
            source_tz = frame.index.tz
            stored_tz = reloaded.index.tz
            # Compare timezone implementations by name and offset: pyarrow may
            # return ``datetime.timezone.utc`` where pandas originally used
            # ``pytz.UTC``, which are equivalent but not ``==``.
            tz_changed = (source_tz is None) != (stored_tz is None)
            if source_tz is not None and stored_tz is not None:
                tz_changed = str(source_tz) != str(stored_tz) or (
                    source_tz.utcoffset(None) != stored_tz.utcoffset(None)
                )
            if tz_changed:
                raise TelemetryStorageError(
                    "Round-trip changed the index timezone: "
                    f"{source_tz} -> {stored_tz}"
                )

        reloaded_types = reloaded.dtypes.to_dict()
        for column, dtype in frame.dtypes.to_dict().items():
            stored_dtype = reloaded_types.get(column)
            if stored_dtype is None:
                raise TelemetryStorageError(f"Round-trip lost column {column!r}")
            if pd.api.types.is_bool_dtype(dtype) and not pd.api.types.is_bool_dtype(stored_dtype):
                raise TelemetryStorageError(
                    f"Round-trip changed boolean column {column!r} to {stored_dtype}"
                )
            if pd.api.types.is_timedelta64_dtype(dtype) and not pd.api.types.is_timedelta64_dtype(
                stored_dtype
            ):
                raise TelemetryStorageError(
                    f"Round-trip changed timedelta column {column!r} to {stored_dtype}"
                )
            if pd.api.types.is_datetime64_any_dtype(dtype) and not (
                pd.api.types.is_datetime64_any_dtype(stored_dtype)
            ):
                raise TelemetryStorageError(
                    f"Round-trip changed datetime column {column!r} to {stored_dtype}"
                )
