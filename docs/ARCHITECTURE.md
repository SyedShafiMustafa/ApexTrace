# Architecture

## Data flow

```
FastF1 (network / on-disk cache)
  -> ingestion/fastf1_client.py     boundary: cache, load, normalise, translate errors
  -> ingestion/dto.py               plain dataclasses + telemetry DataFrame
  -> ingestion/validation.py        pure validation, no I/O, no mutation
  -> ingestion/service.py           orchestration, transaction boundaries
       -> repositories/             SQLAlchemy queries, no business rules
       -> storage/telemetry_store.py  Parquet layout, atomic writes, checksums
  -> SQLite metadata + Parquet telemetry
  -> (Phase 2, implemented) analytics/  preparation, distance grid, alignment,
                                        overlay, delta, gain/loss intervals
  -> (Phase 3, planned) corner model and window metrics
  -> (Phase 4, planned) FastAPI routes -> clients
  -> (Phase 7, planned) dashboard consuming the API only
```

Nothing above the client knows FastF1 exists. Nothing inside repositories knows
about FastF1, Parquet or analytics. The service is the only component aware of the
whole pipeline.

## Component responsibilities

| Package | Responsibility | Must not |
| --- | --- | --- |
| `db/database.py` | Engine factory, session scope, SQLite pragmas, FastAPI session dependency | Create engines at import time |
| `models/` | Declarative schema, constraints, relationships | Contain queries or business rules |
| `repositories/` | Persistence lookups and upserts | Decide idempotency policy or I/O |
| `ingestion/fastf1_client.py` | Cache configuration, session loading, metadata/lap extraction, error translation | Touch SQLAlchemy or Parquet |
| `ingestion/validation.py` | Deterministic validation of session, driver, lap and telemetry data | Repair, interpolate or clamp data |
| `ingestion/service.py` | Orchestration, short transactions, run accounting | Perform analytics |
| `storage/telemetry_store.py` | Deterministic layout, atomic writes, checksums, integrity verification | Know about laps' meaning |
| `analytics/preparation.py`, `distance.py` | Time basis, sorting, distance validation/derivation, duplicate collapse | Read files or databases |
| `analytics/alignment.py`, `overlay.py` | Shared distance grid, channel-class resampling, multi-lap overlay | Extrapolate or invent channel values |
| `analytics/delta.py`, `intervals.py` | Elapsed-time delta and gain/loss segmentation | Claim causation or query storage |
| `analytics/loader.py` | Repository-backed read-only loading with optional integrity verification | Write to the database or storage |
| `api/` | HTTP transport and contracts | Query the database directly |

## Database architecture

The engine is created by `Database(database_url)`; nothing happens at import
time. `Database.session()` is a transactional scope: commit on success, rollback
on any exception, always close. `get_database()` caches one instance per process
for the API, and `get_db_session()` is the FastAPI dependency.

SQLite specifics:

- `PRAGMA foreign_keys=ON` is installed as a `connect` event listener, because
  SQLite ignores foreign keys by default.
- File-backed URLs have their parent directory created when the engine is built,
  not when the module is imported.
- In-memory URLs (`sqlite://`, `sqlite:///:memory:`) use `StaticPool` so every
  session sees the same database.
- `check_same_thread=False` plus `pool_pre_ping=True`; telemetry retrieval never
  happens while a session or transaction is open.

## Metadata schema

```
seasons 1---n events 1---n sessions 1---n session_drivers 1---n laps 1---1 telemetry_datasets
                                   sessions 1---n ingestion_runs
```

| Table | Identity / key constraints | Notes |
| --- | --- | --- |
| `seasons` | `UNIQUE(year)` | One row per calendar year. |
| `events` | `UNIQUE(season_id, round_number)`, FK cascade | Descriptive fields are refreshed on re-ingestion; identity is the round. |
| `sessions` | `UNIQUE(event_id, code)`, FK cascade, `CHECK(status IN ...)` | `code` is normalised to upper case. `status`, `last_ingested_at` are owned by the service. |
| `session_drivers` | `UNIQUE(session_id, driver_number)`, FK cascade | Numbers are only unique within a session; the same number may exist in another session or season. |
| `laps` | `UNIQUE(session_driver_id, lap_number)`, FK cascade, `CHECK(lap_time_seconds IS NULL OR > 0)`, `CHECK(telemetry_status IN ...)` | Timing columns are nullable; missing timing is never stored as 0. |
| `telemetry_datasets` | `UNIQUE(lap_id)`, `UNIQUE(relative_path)`, `CHECK(length(sha256)=64)`, FK cascade | At most one active dataset per lap; paths are relative to the telemetry root. |
| `ingestion_runs` | FK to session, `CHECK(status IN ...)` | Audit trail: counters, driver filter, timings, failure summary. |

Indexes exist on `seasons.year`, `events.season_id`, `sessions.event_id`,
`session_drivers.session_id`, `laps.session_driver_id` and
`ingestion_runs.session_id`, i.e. every foreign-key column that queries follow.

All `*_seconds` columns are floating-point seconds. FastF1 `Timedelta`/`NaT` is
converted once at the boundary; `NaT`/`NaN` becomes `NULL`.

## Telemetry storage

```
data/telemetry/<year>/<round:02d>_<event_slug>/<session_slug>/<driver_slug>/lap_<n:03d>.parquet
```

Every path segment is produced by `slugify()`, which folds to ASCII, replaces
anything outside `[a-z0-9]` with `_`, strips separators and falls back to
`unnamed`. Raw event names therefore cannot introduce `..` or separators, and
`TelemetryStore._resolve()` additionally rejects absolute paths and paths that
escape the root.

Parquet files preserve the FastF1 frame as returned: its index (an integer row
index in the verified 2022 data, not a DatetimeIndex), the naive session-local
`Date`, lap-relative `Time` and `SessionTime` timedeltas, every available channel
and their numeric/bool/timedelta/datetime dtypes. They are written with
`index=True`, then read back and compared before being published; timezone
identity is enforced only when the source index actually was a DatetimeIndex.

Integrity metadata per dataset: relative path, row count, column names (JSON),
file size, SHA-256, storage schema version, FastF1 version, creation timestamp.
`TelemetryStore.verify()` reports `ok`, `missing`, `unreadable`,
`size_mismatch`, `checksum_mismatch` or `row_count_mismatch`.

## Transaction discipline

- Session loading and telemetry retrieval happen with no session or transaction
  open.
- Metadata persistence is one short transaction (season -> event -> session ->
  drivers -> laps -> run start).
- Each lap's dataset registration plus lap status update is its own short
  transaction.
- A failing lap leaves the previous state intact: no dataset row is written
  before the file is verified, and no file is written before the frame passes
  validation.
- An unexpected exception finalises the run as `failed` and re-raises as
  `IngestionAbortedError`; metadata already committed stays valid and a retry
  converges without duplicates.

## Analytics architecture (Phase 2 implemented, Phase 3 planned)

Phase 2 is implemented in `src/apextrace/analytics/` and documented in
[TELEMETRY_ANALYSIS.md](TELEMETRY_ANALYSIS.md). The modules are: `channels.py`
(contract), `results.py` (typed results), `distance.py`, `preparation.py`,
`alignment.py`, `overlay.py`, `delta.py`, `intervals.py` (pure mathematics),
`loader.py` (the only I/O), and `errors.py`.

### Comparison pipeline

```
stored Parquet frame (per lap)
  -> distance basis      cumulative distance from the Distance channel, or a
                         documented fallback; monotonicity repairs are reported
  -> common grid         one distance axis over [0, min(target, reference)]
  -> channel alignment   continuous: linear interpolation
                         discrete: hold-last-value
                         long gaps: stay missing, never bridged silently
  -> delta series        elapsed(target) - elapsed(reference) per grid point
  -> intervals           contiguous same-sign segments above a minimum
                         duration/distance and a hysteresis threshold
```

Implemented contracts for this layer:

- Results are pure functions of stored telemetry plus declared parameters. The
  grid spacing, maximum gap and interval thresholds travel with every result.
- Channel classes are explicit. Continuous channels (speed, throttle, RPM,
  relative distance, position) are linearly interpolated; boolean and discrete
  channels (brake, gear, DRS) use zero-order hold. `Distance`, `Date`,
  `SessionTime` and categorical channels are not alignable.
- No value is extrapolated beyond a lap's first or last sample, and a sampling
  gap longer than `max_gap_m` (default 50 m) stays missing.
- The delta sign convention is fixed: `target_elapsed - reference_elapsed`, so
  positive means the target is behind at that distance.
- Interval segmentation never bridges a data gap, reports start, end, net change
  and classification, and inherits the delta's interpolation error.

Measured defaults: 5 m grid, 50 m maximum interpolation gap, 0.0005 s per-step
noise, 0.02 s minimum net change, 50 m minimum interval length. See
[TELEMETRY_ANALYSIS.md](TELEMETRY_ANALYSIS.md) for the measurements behind them.

### Corner model (Phase 3, planned)

- Corner metadata is explicit, versioned data (identifier, direction, optional
  name), not an implicit property of a detection run.
- Each corner window is defined by distance boundaries for entry, apex and exit.
  Metrics are computed only inside those boundaries; the alignment layer already
  accepts an explicit `start_m`/`end_m` window for this purpose.
- Detection may propose corners, but proposals become analysis inputs only after
  being stored as metadata, so a change to the detector cannot silently rewrite
  historical comparisons.

### API and dashboard boundary

- The API is read-only in Phase 4 and never performs analytics inline that the
  analytics package cannot reproduce.
- The Phase 7 dashboard consumes the HTTP API only. It must not open SQLite or
  Parquet files directly.

## Deferred

- Alembic migrations: the initial schema is created idempotently with
  `create_all`; an existing database is never altered. This must be replaced
  before Phase 8.
- Corner intelligence (Phase 3), HTTP resources (Phase 4), caching (Phase 5),
  extended race context (Phase 6) and the dashboard (Phase 7) are later phases and
  remain unimplemented.
