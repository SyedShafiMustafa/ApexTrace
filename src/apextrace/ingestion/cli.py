"""Command-line ingestion interface.

Usage::

    apextrace-ingest --year 2024 --event "Italian Grand Prix" --session Q
    apextrace-ingest --year 2024 --event "Italian Grand Prix" --session Q --driver-number 16

Exit codes: 0 complete, 1 failed, 2 usage error (argparse), 3 partial.
"""

from __future__ import annotations

import argparse
import logging
import sys
import traceback
from collections.abc import Sequence

from apextrace.core.config import get_settings
from apextrace.db.database import Database
from apextrace.ingestion.errors import IngestionError
from apextrace.ingestion.fastf1_client import FastF1Client
from apextrace.ingestion.service import IngestionReport, IngestionRequest, IngestionService
from apextrace.storage.telemetry_store import TelemetryStore

EXIT_COMPLETED = 0
EXIT_FAILED = 1
EXIT_USAGE = 2
EXIT_PARTIAL = 3

logger = logging.getLogger("apextrace.ingestion.cli")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="apextrace-ingest",
        description="Ingest a Formula 1 session from FastF1 into ApexTrace.",
    )
    parser.add_argument("--year", type=int, required=True, help="Season year, for example 2024")
    parser.add_argument(
        "--event",
        required=True,
        help="Event name or round number, for example 'Italian Grand Prix' or 16",
    )
    parser.add_argument(
        "--session",
        required=True,
        help="Session code: FP1, FP2, FP3, Q, SQ, S or R",
    )
    parser.add_argument(
        "--driver-number",
        default=None,
        help="Ingest only this driver number; omit to ingest every session driver",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Rewrite telemetry that already exists and is verified",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Load and validate the session without writing metadata or telemetry",
    )
    parser.add_argument(
        "--debug",
        action="store_true",
        help="Show debug logs and full tracebacks",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Entry point for ``apextrace-ingest`` and ``python -m apextrace.ingestion.cli``."""

    args = build_parser().parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.debug else logging.INFO,
        format="%(levelname)s %(name)s: %(message)s",
        stream=sys.stderr,
    )

    settings = get_settings()
    database = Database(settings.database_url)
    service = IngestionService(
        database=database,
        store=TelemetryStore(settings.telemetry_data_dir),
        source=FastF1Client(settings.fastf1_cache_dir),
    )
    request = IngestionRequest(
        year=args.year,
        event=str(args.event),
        session_code=str(args.session),
        driver_number=args.driver_number,
        force=bool(args.force),
        dry_run=bool(args.dry_run),
    )

    try:
        report = service.ingest(request)
    except IngestionError as exc:
        print(f"Ingestion failed: {exc}", file=sys.stderr)
        if args.debug:
            traceback.print_exc()
        return EXIT_FAILED
    except Exception as exc:  # noqa: BLE001 - operators get a message, not a traceback
        # Defensive guard: an unexpected failure must still exit non-zero with a
        # readable message. The traceback is available with --debug.
        print(f"Ingestion failed unexpectedly: {exc}", file=sys.stderr)
        logger.debug("Unhandled ingestion error", exc_info=True)
        if args.debug:
            traceback.print_exc()
        return EXIT_FAILED
    finally:
        database.dispose()

    print(format_report(report))
    return report.exit_code


def format_report(report: IngestionReport) -> str:
    """Render the human-readable run summary."""

    metadata = report.metadata
    lines = ["", "Ingestion summary"]
    if metadata is not None:
        lines.append(f"  season:        {metadata.year}")
        lines.append(f"  event:         {metadata.event_name} (round {metadata.round_number})")
        lines.append(f"  session:       {metadata.session_code} - {metadata.session_name}")
    lines.extend(
        [
            f"  status:        {report.status}{' (dry run)' if report.dry_run else ''}",
            f"  drivers:       {report.drivers_processed}",
            f"  laps:          {report.laps_processed}",
            f"  files written: {report.telemetry_files_written}",
            f"  rows stored:   {report.telemetry_rows_stored}",
            f"  skipped:       {report.skipped_datasets} (existing datasets verified)",
            f"  unavailable:   {report.unavailable_laps}",
            f"  failed:        {report.failed_laps}",
            f"  duration:      {report.duration_seconds:.1f}s",
        ]
    )
    if report.warnings:
        lines.append(f"  warnings:      {len(report.warnings)}")
        lines.extend(f"    - {warning}" for warning in report.warnings)
    if report.dry_run:
        lines.append("No data was written (dry run).")
    return "\n".join(lines)


if __name__ == "__main__":  # pragma: no cover - exercised through subprocess/tests
    raise SystemExit(main())
