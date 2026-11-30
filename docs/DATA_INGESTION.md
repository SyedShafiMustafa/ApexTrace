# Data Ingestion

Phase 1 pipeline: retrieve real Formula 1 session data with FastF1, validate it,
store metadata in SQLite and telemetry in Parquet, and do so idempotently.

## Selection inputs

| Input | Required | Example | Notes |
| --- | --- | --- | --- |
| `--year` | yes | `2022` | Season year, 1950-2100. |
| `--event` | yes | `"Italian Grand Prix"` or `16` | Passed to `fastf1.get_session`. |
| `--session` | yes | `Q` | `FP1`, `FP2`, `FP3`, `Q`, `SQ`, `S`, `R`; normalised to upper case. |
| `--driver-number` | no | `16` | Omit to ingest every driver in the session. |

The driver number is the only driver filter. Abbreviations and names are not
accepted as filters, because they are not stable identifiers across seasons.

## FastF1 cache

`FastF1Client.configure_cache()` creates `FASTF1_CACHE_DIR` (default
`./data/fastf1_cache`) and configures FastF1's on-disk cache there. FastF1 3.9
deprecates `Cache.enable_cache` in favour of `Cache.configure(cache_dir=...)`, so
the supported call is preferred and `enable_cache` is used only when `configure`
is absent (older releases inside the declared dependency range).

The cache makes repeat ingestion local. Timings depend on the session, cache
state and network: the historical single-driver 2022 check took 11.3 s cold and
2.0 s on its cached repeat, while the later isolated full-session ingest of the
same qualifying session took 295.7 s for 260 laps and 371,956 rows. Those are
historical measurements from a working copy with real data; they are not
reproducible offline and are not a benchmark of the current host.

## CLI

```bash
# One driver
apextrace-ingest --year 2022 --event "Italian Grand Prix" --session Q --driver-number 16

# Every driver in the session
apextrace-ingest --year 2022 --event "Italian Grand Prix" --session Q

# Validate and load without writing anything
apextrace-ingest --year 2022 --event "Italian Grand Prix" --session Q --dry-run

# Rewrite telemetry that already exists and verifies
apextrace-ingest --year 2022 --event "Italian Grand Prix" --session Q --force

# Module form
python -m apextrace.ingestion.cli --year 2022 --event "Italian Grand Prix" --session Q
```

Exit codes: `0` completed, `3` partial (some laps unavailable or failed), `1`
failed, `2` usage error. The summary is printed to stdout; progress and warnings
go to stderr through logging. `--debug` adds debug logs and prints a traceback;
without it, operators get a message, not a stack trace.

## Pipeline

1. **Load** — `FastF1Client.load_session` configures the cache, calls
   `get_session(...).load(laps=True, telemetry=True, weather=False, messages=False)`
   and builds a `SessionSnapshot` (metadata, drivers, laps per driver).
2. **Validate session metadata** — fatal problems (out-of-range year, empty event
   name, negative round) raise `ValidationError` before anything is written.
3. **Persist metadata** — one transaction: season, event, session, drivers, laps,
   then an `ingestion_runs` row in `running` state.
4. **Per lap** — retrieve telemetry (no transaction open), validate, write
   Parquet atomically, then register the dataset and mark the lap `available` in
   a short transaction.
5. **Finalise** — run status plus counters, session status and
   `last_ingested_at`.

A lap without telemetry or with invalid telemetry is recorded and the run
continues; only session-level failures or unexpected exceptions abort it.

## Telemetry handling

Channels are whatever FastF1 returns; the pipeline never manufactures one. On the
verified 2022 Monza session the frames contained `Date`, `SessionTime`, `Time`,
`RPM`, `Speed`, `nGear`, `Throttle`, `Brake`, `DRS`, `Distance`,
`RelativeDistance`, `X`, `Y`, `Z`, `Source`, `Status`, `DriverAhead`,
`DistanceToDriverAhead`.

Preserved deliberately:

- the frame's index and column order exactly as FastF1 returned them (an
  integer row index in the verified 2022 data, not a DatetimeIndex). Phase 2
  inspects the real representation before using it;
  [TELEMETRY_ANALYSIS.md](TELEMETRY_ANALYSIS.md) records what was observed.
- all column names and dtypes (bool `Brake`, integer `nGear`/`DRS`, timedelta
  `Time`/`SessionTime`, datetime `Date`),
- `NaN` samples, negative speed, infinite values, duplicated timestamps.

Not done in this phase: interpolation, resampling, alignment, clamping or any
analytics. Those belong to Phase 2 and must not be anticipated here by silently
altering stored samples.

Lap timing metadata converts FastF1 timedeltas to seconds and maps `NaT`/`NaN`
to `NULL`. A missing lap time is stored as `NULL`, never `0`.

## Validation rules

Session: year range, non-empty event name and session code, non-negative round
(errors); missing country/location/dates/version (warnings).

Driver: non-empty number and abbreviation (errors); missing name/team (warnings).

Lap: positive lap number, non-positive lap/sector times (errors); missing lap
time, incomplete sectors, sector sum differing from lap time by >0.05 s, missing
compound/stint (warnings). Laps with errors are not persisted.

Telemetry: empty frame, no columns, no DatetimeIndex and no `Time`/`SessionTime`/
`Date` column (errors). Missing optional channels, unsorted or duplicated index,
all-NaN rows, infinite values, negative speed (warnings). Validation never
mutates the frame.

## Provenance

- `sessions.fastf1_version` — FastF1 version used for extraction.
- `sessions.last_ingested_at` — last successful run.
- `ingestion_runs` — per-run status, driver filter, counters and summary.
- `telemetry_datasets` — storage schema version, FastF1 version, file size,
  SHA-256, row count, stored column list, creation time.

## Duplicate detection and reprocessing

Identity is enforced by database constraints, not by convention: one season per
year, one event per `(season, round)`, one session per `(event, code)`, one driver
per `(session, number)`, one lap per `(driver, lap number)` and one dataset per
lap.

Default behaviour re-verifies an existing dataset (existence, size, checksum,
row count) and skips it. `--force` is the only route that rewrites a file; it
writes atomically and updates the dataset row. If an existing dataset fails
verification, the lap is marked `failed` with the reason, the file is left
untouched and the run becomes `partial` — a corrupt dataset is never silently
trusted or replaced.

Retry semantics: metadata commits before telemetry work, so an interrupted run
leaves a valid session with some laps `pending`. Re-running fills the gaps and
skips what already verifies.

## Known FastF1 limitations (observed)

- **Session availability is not uniform.** On 2026-11-01, `2022 Italian Grand
  Prix Q` loaded fully (260 laps, 20 drivers). `2023 Italian Grand Prix Q`,
  `2024 Italian Grand Prix Q` and `2025` equivalents returned
  `SessionNotAvailableError` for timing/car/position data; FastF1 fell back to
  its public mirror, which has no archive for those sessions without Formula 1
  account credentials (`F1_USERNAME` / `F1_PASSWORD`). No credentials were
  provided, and none were guessed or requested.
- FastF1 logs its own warnings to stdout/stderr; those messages are library
  diagnostics, not ApexTrace results.
- `Session.load` may return successfully while lap data failed to load; the client
  detects that and raises `SessionLoadError` instead of leaking
  `DataNotLoadedError`.
- Tyre compounds, pit times and DRS availability depend on what the timing feed
  published; absent values stay absent.

## Running the tests

```bash
pytest          # offline only: mocked FastF1 + synthetic frames
ruff check .
mypy
```

The suite never contacts the network. Synthetic fixtures live in `tests/support.py`
and are clearly labelled synthetic; no test presents them as Formula 1 data.

## Verify and query an ingested dataset

Verify every stored dataset against its recorded file size, SHA-256 and row
count through the storage API, so the same checks the API uses are exercised:

```python
from sqlalchemy import select

from apextrace.core.config import get_settings
from apextrace.db.database import Database
from apextrace.models import TelemetryDataset
from apextrace.storage.telemetry_store import TelemetryStore

settings = get_settings()
database = Database(settings.database_url)
store = TelemetryStore(settings.telemetry_data_dir)
failures: list[str] = []
with database.session() as session:
    for dataset in session.scalars(select(TelemetryDataset)).all():
        report = store.verify(
            relative_path=dataset.relative_path,
            sha256=dataset.sha256,
            row_count=dataset.row_count,
            file_size_bytes=dataset.file_size_bytes,
        )
        print(dataset.relative_path, report.status.value, report.detail)
        if not report.is_ok:
            failures.append(dataset.relative_path)
database.dispose()
if failures:
    raise SystemExit(f"Integrity verification failed for {len(failures)} dataset(s)")
```

Then start the API and discover identifiers from the catalogue rather than
assuming them (responses are paginated; use `items` and `meta.total`):

```bash
curl "http://127.0.0.1:8000/api/v1/sessions?year=2022&limit=200"
curl "http://127.0.0.1:8000/api/v1/sessions/<session_id>/laps?driver_number=16&limit=200"
curl "http://127.0.0.1:8000/api/v1/sessions/<session_id>/laps/<lap_id>/telemetry?verify_integrity=true"
curl "http://127.0.0.1:8000/api/v1/telemetry/compare?session_id=<session_id>&reference_lap_id=<lap_id>&target_lap_id=<lap_id>"
```

The comparison requires two distinct lap IDs from the same session. Corner
metadata comes from `/api/v1/sessions/<session_id>/corners`, and only sessions
with a matching bundled resource snapshot have it; others return `503` rather
than inferred markers.

Historical layout for the verified run:

```text
data/telemetry/2022/16_italian_grand_prix/q/16/lap_001.parquet
```

That data is not shipped with the source checkout. A clean checkout contains no
database or telemetry files; ingest a session locally before querying it.
