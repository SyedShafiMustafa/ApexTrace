"""Repository for Parquet telemetry dataset references."""

from __future__ import annotations

from collections.abc import Sequence

from sqlalchemy import select

from apextrace.models import Lap, SessionDriver, TelemetryDataset
from apextrace.repositories.base import Repository


class TelemetryDatasetRepository(Repository):
    """Persistence operations for :class:`TelemetryDataset`."""

    def get_for_lap(self, lap_id: int) -> TelemetryDataset | None:
        return self.session.scalar(
            select(TelemetryDataset).where(TelemetryDataset.lap_id == lap_id)
        )

    def lap_ids_with_dataset(self, lap_ids: Sequence[int]) -> set[int]:
        """Return which of ``lap_ids`` have a registered dataset, in one query.

        Lap listings report ``has_telemetry`` without loading dataset rows or
        issuing a query per lap.
        """

        if not lap_ids:
            return set()
        rows = self.session.scalars(
            select(TelemetryDataset.lap_id).where(TelemetryDataset.lap_id.in_(lap_ids))
        )
        return set(rows)

    def list_for_session_driver(self, session_driver_id: int) -> list[TelemetryDataset]:
        return list(
            self.session.scalars(
                select(TelemetryDataset)
                .join(Lap, TelemetryDataset.lap_id == Lap.id)
                .where(Lap.session_driver_id == session_driver_id)
                .order_by(Lap.lap_number)
            )
        )

    def list_for_session(self, session_id: int) -> list[TelemetryDataset]:
        return list(
            self.session.scalars(
                select(TelemetryDataset)
                .join(Lap, TelemetryDataset.lap_id == Lap.id)
                .join(SessionDriver, Lap.session_driver_id == SessionDriver.id)
                .where(SessionDriver.session_id == session_id)
                .order_by(SessionDriver.driver_number, Lap.lap_number)
            )
        )

    def register(
        self,
        lap_id: int,
        *,
        relative_path: str,
        row_count: int,
        columns_json: str,
        file_size_bytes: int,
        sha256: str,
        storage_schema_version: int,
        fastf1_version: str,
    ) -> TelemetryDataset:
        """Create or refresh the dataset record for ``lap_id``.

        A lap has at most one active dataset (enforced by a unique constraint).
        Refreshing is only reachable from an explicit reprocessing request in the
        ingestion service; the service checks integrity before calling this.
        """

        dataset = self.get_for_lap(lap_id)
        if dataset is None:
            dataset = TelemetryDataset(lap_id=lap_id)
            self.session.add(dataset)

        dataset.relative_path = relative_path
        dataset.row_count = row_count
        dataset.columns_json = columns_json
        dataset.file_size_bytes = file_size_bytes
        dataset.sha256 = sha256
        dataset.storage_schema_version = storage_schema_version
        dataset.fastf1_version = fastf1_version
        self.session.flush()
        return dataset
