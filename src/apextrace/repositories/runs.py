"""Repository for ingestion run audit records."""

from __future__ import annotations

from sqlalchemy import select

from apextrace.models import IngestionRun
from apextrace.models.enums import IngestionStatus
from apextrace.models.metadata import utcnow
from apextrace.repositories.base import Repository


class IngestionRunRepository(Repository):
    """Persistence operations for :class:`IngestionRun`."""

    def get(self, run_id: int) -> IngestionRun | None:
        return self.session.get(IngestionRun, run_id)

    def list_for_session(self, session_id: int) -> list[IngestionRun]:
        return list(
            self.session.scalars(
                select(IngestionRun)
                .where(IngestionRun.session_id == session_id)
                .order_by(IngestionRun.started_at)
            )
        )

    def start(self, session_id: int, *, driver_filter: str | None) -> IngestionRun:
        """Open a run in ``running`` state before telemetry work begins."""

        run = IngestionRun(
            session_id=session_id,
            driver_filter=driver_filter,
            status=IngestionStatus.RUNNING.value,
        )
        self.session.add(run)
        self.session.flush()
        return run

    def finalize(
        self,
        run_id: int,
        *,
        status: IngestionStatus,
        drivers_processed: int,
        laps_processed: int,
        telemetry_files_written: int,
        telemetry_rows_stored: int,
        message: str | None,
    ) -> IngestionRun:
        """Close a run with its final counters and summary."""

        run = self.session.get(IngestionRun, run_id)
        if run is None:
            raise LookupError(f"Ingestion run {run_id} does not exist")
        run.status = status.value
        run.drivers_processed = drivers_processed
        run.laps_processed = laps_processed
        run.telemetry_files_written = telemetry_files_written
        run.telemetry_rows_stored = telemetry_rows_stored
        run.message = message
        run.completed_at = utcnow()
        self.session.flush()
        return run
