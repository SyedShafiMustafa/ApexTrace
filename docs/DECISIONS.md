# Technical Decisions

Significant architectural and technical choices for ApexTrace, with the reasoning
behind them. Entries are append-only: a superseded decision is marked as such
rather than deleted, so the project history stays explainable.

Format: ID, date, status, decision, rationale, consequences.

---

## DEC-001 — API-first backend with a versioned prefix

- **Date:** 2026-11-01
- **Status:** Accepted
- **Decision:** All application endpoints are exposed under `/api/v1`; the
  version prefix lives in configuration (`API_V1_PREFIX`) and is applied once
  when the root router is included in `create_app()`.
- **Rationale:** Analytics contracts will change as the engine matures. A single
  configured prefix keeps future contract changes from forcing a rewrite of route
  modules, and keeps the version visible in generated OpenAPI documentation.
- **Consequences:** Route modules must not hardcode `/api/v1`. Breaking changes
  require a new router version rather than silent shape changes.

## DEC-002 — SQLite for metadata, Parquet for telemetry time series

- **Date:** 2026-11-01
- **Status:** Accepted
- **Decision:** Relational metadata (seasons, events, sessions, drivers, laps,
  dataset references) belongs in SQLite through SQLAlchemy. Dense telemetry
  samples belong in Parquet files referenced from the database.
- **Rationale:** A single timed lap at typical FastF1 sampling rates produces
  thousands of rows across many channels per driver. Storing those as individual
  SQLite rows makes ingest slow and queries inefficient. Parquet is columnar,
  compresses well, and is directly consumable by pandas and PyArrow.
- **Consequences:** Metadata and files must stay consistent; Phase 1 must write
  files atomically and record provenance so a partial ingest can never be
  mistaken for a complete dataset.

## DEC-003 — Health endpoint is a liveness check with a typed contract

- **Date:** 2026-11-01
- **Status:** Accepted
- **Decision:** `GET /api/v1/health` performs no I/O and returns a Pydantic
  response model (`status`, `service`, `version`). The application version is a
  setting rather than a literal in the route module.
- **Rationale:** A liveness probe that touches the database or the filesystem can
  fail for transient reasons and report the process as dead. Keeping it pure
  makes it safe for orchestrators. A typed response model means the contract is
  published in the OpenAPI schema instead of being implied by an untyped dict.
- **Consequences:** Dependency and storage readiness needs its own endpoint once
  those dependencies exist (later phase). Adding a health field is a contract
  change and must be reflected in the API tests.

## DEC-004 — Docker image entry point targets the real package

- **Date:** 2026-11-01
- **Status:** Accepted
- **Decision:** The container starts `uvicorn apextrace.main:app` on
  `python:3.11-slim`.
- **Rationale:** The starter `Dockerfile` referenced `trackside_telemetry.main:app`,
  a module that does not exist in this project, so the image could build but
  never start. The base image matches the interpreter version pinned in
  `pyproject.toml`, so container and local behaviour agree.
- **Consequences:** Phase 8 verifies the actual build, Compose workflow and public
  demo; until then this remains a configuration fix, not a verified deployment.

## DEC-005 — Target interpreter is Python 3.11

- **Date:** 2026-11-01
- **Status:** Accepted — deviation approved by the project owner on 2026-11-01
- **Decision:** The declared support window is `requires-python = ">=3.11,<3.13"`.
  Python 3.11 remains the container and production target; the local development
  environment runs Python 3.12.9 because the host has 3.10, 3.12 and 3.14
  installed and no 3.11 interpreter.
- **Rationale:** FastF1, pandas, NumPy and PyArrow are all supported on 3.11, and
  pinning a single minor version keeps local, CI and container behaviour
  identical. Silently substituting 3.10 or 3.14 is explicitly out of scope;
  both are outside the declared support window.
- **Consequences:** Source must stay 3.11-compatible — Ruff and mypy both target
  py311, so no 3.12-only syntax may be introduced. The container still runs 3.11,
  so container and local behaviour are validated against different patch
  releases of the same supported range. CI will test 3.11 explicitly when it is
  added in Phase 10.

## DEC-006 — Lint and type gates for the foundation

- **Date:** 2026-11-01
- **Status:** Accepted
- **Decision:** Ruff enforces `E`, `F`, `I`, `UP` and `B` at line length 100 with
  `target-version = "py311"`; mypy runs over `src/` with `python_version = "3.11"`,
  `disallow_untyped_defs`, `no_implicit_optional`, `warn_unused_ignores` and
  `warn_redundant_casts`.
- **Rationale:** The rule set catches real defects (unused imports, import order,
  pyflakes errors, bugbear patterns, dead 3.11-incompatible syntax) without
  imposing stylistic churn on a codebase that will grow quickly. Setting the
  target to py311 is what keeps the 3.12 local interpreter honest about the
  wider support range. Requiring typed public functions now is cheap; retrofitting
  annotations across a telemetry engine later is not.
- **Consequences:** New modules under `src/` must be fully annotated to pass the
  gate. Third-party stubs stay out of scope until a package actually supplies
  them.

## DEC-007 — Database construction is injectable, not an import side effect

- **Date:** 2026-11-01
- **Status:** Accepted
- **Decision:** `Database(database_url)` owns one engine and one session factory.
  `Database.session()` is a transactional scope (commit on success, rollback on
  error, always close). `get_database()` caches a process-wide instance for the
  API, and `get_db_session()` is the FastAPI dependency. SQLite foreign keys are
  enabled through a `connect` listener; in-memory URLs use `StaticPool`.
- **Rationale:** The Phase 0 module built an engine at import time, which made
  per-test isolation impossible and created directories merely by importing the
  package. Repositories and tests need to choose a database without patching
  module globals, and an API dependency must not share a session across requests.
- **Consequences:** Importing `apextrace.db.database` performs no I/O. Every
  consumer receives a session instead of reaching for a global. The process-wide
  instance is still cached, so the API uses one engine; tests bypass it entirely.

## DEC-008 — Initial schema via `create_all`; migrations deferred explicitly

- **Date:** 2026-11-01
- **Status:** Accepted (revisit before Phase 8)
- **Decision:** The seven metadata tables are created idempotently with
  `Base.metadata.create_all`. No migration tool is introduced in Phase 1, and
  `create_all` is never used to alter an existing table. Each telemetry dataset
  records `storage_schema_version` so readers can detect format changes.
- **Rationale:** There is no production data and no second schema revision yet.
  Adding Alembic now would add a dependency and a workflow without a migration to
  perform. The risk — an existing database silently missing a new column — is
  real and must be addressed before deployment.
- **Consequences:** Schema changes require an explicit migration strategy, which
  is a documented Phase 8 deliverable. Until then, schema changes mean recreating
  a development database.

## DEC-009 — Deterministic Parquet layout with atomic publication

- **Date:** 2026-11-01
- **Status:** Accepted
- **Decision:** Telemetry lives at
  `<root>/<year>/<round:02d>_<event_slug>/<session_slug>/<driver_slug>/lap_<n:03d>.parquet`.
  Every segment is produced by `slugify`, which folds to ASCII, replaces
  non-alphanumerics and cannot emit `..` or a separator. Writes go to a temporary
  file in the destination directory, are read back and schema-checked, checksummed
  with SHA-256, then published with `os.replace`.
- **Rationale:** A path must be derivable from metadata alone, be stable across
  runs, and be safe even when an event name contains punctuation or traversal
  attempts. Publishing by rename means a crash can leave a stray temporary file
  but never a half-written dataset that a reader might trust.
- **Consequences:** Orphan temporary files are possible after a hard crash and are
  ignored by readers (they are dot-prefixed and not `.parquet`). Duplicate paths
  are rejected by a unique constraint as well as by the layout.

## DEC-010 — Idempotency is verify-then-skip; `force` is the only rewrite path

- **Date:** 2026-11-01
- **Status:** Accepted
- **Decision:** Re-running an ingestion verifies the existing dataset (existence,
  size, checksum, row count) and skips it. `force=True` is the only way a file is
  rewritten. A dataset that fails verification is reported, the lap is marked
  `failed` with the reason, and the file is left untouched.
- **Rationale:** Silently replacing data would erase evidence of corruption and
  could destroy a valid historical dataset that is merely on a slow disk. Deleting
  or overwriting on a failed check is exactly the behaviour an analysis platform
  must not have.
- **Consequences:** A genuinely corrupt file needs `--force` (or manual
  intervention) to be repaired, and the operator sees `partial` plus the reason
  instead of a silent fix.

## DEC-011 — Lap-level failure isolation with truthful statuses

- **Date:** 2026-11-01
- **Status:** Accepted
- **Decision:** A lap with no telemetry is `unavailable`; a lap whose frame fails
  validation or cannot be stored is `failed`; a lap with a verified dataset is
  `available`. The run is `completed` only when no lap is unavailable or failed,
  `partial` when some succeeded, and `failed` when none did. Session status is only
  advanced for completed/partial runs; a failed run leaves the previous successful
  state intact.
- **Rationale:** Out-laps and in-laps legitimately lack telemetry, so aborting a
  session on the first missing lap would make the pipeline unusable. Reporting
  `completed` while laps failed would be dishonest; reporting `failed` when most
  laps succeeded would be equally misleading.
- **Consequences:** A normal qualifying session may legitimately end `partial`
  because a handful of laps have no telemetry. The CLI exits 3 for that case, so
  automation does not mistake it for full success.

## DEC-012 — Typed boundaries rather than typed third-party libraries

- **Date:** 2026-11-01
- **Status:** Accepted
- **Decision:** mypy keeps `python_version = "3.11"` and analyses `src/` with
  `disallow_untyped_defs`. pandas and FastF1 are treated as intentionally untyped
  (`ignore_missing_imports`), and NumPy's stubs are skipped because NumPy 2.x uses
  PEP 695 syntax that a 3.11 target cannot parse.
- **Rationale:** pandas ships no `py.typed` marker, so its types are `Any`
  regardless; FastF1 is untyped. Pinning newer stubs would also drift from the
  installed pandas version. Keeping the 3.11 target is more valuable than typing
  third-party internals, because Ruff's `UP` rules and the mypy target are what
  guard the declared support range.
- **Consequences:** ApexTrace's own functions remain fully annotated and checked;
  DataFrame internals are not statically verified. Source must avoid 3.12-only
  syntax, which Ruff enforces at `target-version = "py311"`. Phase 2 confirmed
  that `follow_imports = "skip"` alone does not skip a stub package; the NumPy
  override also sets `follow_imports_for_stubs = true`, otherwise mypy parses
  NumPy 2.x stubs and fails on their 3.12-only syntax.

## DEC-013 — FastF1 cache: prefer `configure`, fall back to `enable_cache`

- **Date:** 2026-11-01
- **Status:** Accepted
- **Decision:** `FastF1Client.configure_cache()` calls
  `Cache.configure(cache_dir=...)` when available and only falls back to
  `Cache.enable_cache(...)` when it is not.
- **Rationale:** FastF1 3.9 deprecates `enable_cache` with a `FutureWarning`. The
  declared dependency range (`fastf1>=3.4,<4.0`) still permits releases that only
  offer the older call, so a hard switch would break them; a hard fallback would
  keep emitting deprecation warnings on the verified version.
- **Consequences:** Both paths are covered by unit tests. The compatibility branch
  can be deleted once the dependency floor reaches 3.9.

## DEC-014 — Real-data verification is reported, never simulated

- **Date:** 2026-11-01
- **Status:** Accepted
- **Decision:** Real ingestion is verified against `2022 Italian Grand Prix
  Qualifying`, which FastF1 can serve without credentials. Sessions whose timing
  feed is unavailable (observed for 2023 and 2024 Italian GP qualifying on this
  host) are reported as an external blocker. No credentials are requested, guessed
  or stored, and no synthetic frame is ever presented as session data.
- **Rationale:** FastF1's public mirror returned `SessionNotAvailableError` for
  those sessions, and FastF1 logs that it is continuing without Formula 1 account
  authentication. Fabricating data or silently substituting another session would
  invalidate every downstream analytics claim.
- **Consequences:** The verified dataset is 2022 Monza qualifying for car 16. The
  README, implementation status and completion report state exactly which season
  was verified and which were blocked.

## DEC-015 — Master Roadmap v2 keeps eleven phases and adds comparison scope

- **Date:** 2026-11-02
- **Status:** Accepted
- **Decision:** The roadmap retains Phase 0 through Phase 10 and expands the
  agreed scope: distance-aligned comparison, a generated common distance grid,
  explicit continuous/discrete channel handling, target-versus-reference delta,
  time-gain/time-loss intervals (Phase 2); corner metadata with explicit windows
  (Phase 3); read-only session/driver/lap APIs (Phase 4); and an integrated
  dashboard promoted from deferred to Phase 7, ahead of production readiness in
  Phase 8.
- **Rationale:** The comparison engine is the product's core value, and every
  later feature — corners, API responses, dashboard views, analytics — depends on
  one agreed comparison contract. Leaving the dashboard deferred while the API is
  designed made it likely that views would be retrofitted around transport
  shapes instead of the documented contract.
- **Consequences:** Phase 2 must publish its parameters and sign conventions as
  part of its contract, not as implementation detail. The phase count is
  unchanged, and no phase may begin before the preceding one is reported and
  approved.

## DEC-016 — Comparison is distance-based on a shared grid (proposed for Phase 2)

- **Date:** 2026-11-02
- **Status:** Accepted — implemented and verified in Phase 2
- **Decision:** Laps are compared at equal track distance, not equal sample index
  or equal elapsed time. Cumulative distance is taken from the stored `Distance`
  channel where present, with a documented fallback, and both laps are resampled
  onto one grid over `[0, min(lap distances)]` at a recorded step.
- **Rationale:** Two drivers cover the same corner at different speeds, so
  sample-index alignment compares different parts of the track, and time
  alignment hides exactly the differences the platform exists to show. A shared
  distance axis is the only basis on which a time delta at a given point is
  meaningful.
- **Consequences:** Distance must be monotonic; non-monotonic segments are
  repaired by a documented rule and reported, never silently. The chosen grid
  step becomes part of the result identity, and changing it invalidates cached
  comparisons.

## DEC-017 — Continuous and discrete channels are aligned differently (proposed)

- **Date:** 2026-11-02
- **Status:** Accepted — implemented and verified in Phase 2
- **Decision:** Continuous channels (speed, throttle, brake, RPM, relative
  distance, position) are linearly interpolated onto the grid. Discrete channels
  (gear, DRS state, categorical source/status) use hold-last-value semantics.
  Gaps longer than a declared threshold remain missing on the grid instead of
  being bridged.
- **Rationale:** Interpolating a gear number produces a value that never existed
  and can be arithmetically invalid; step-holding a speed trace fabricates a
  plateau. Treating them alike would corrupt the two most-used traces in the
  product.
- **Consequences:** Every aligned channel carries its class, so the API and
  dashboard can render them correctly. Missing regions remain visible rather than
  being smoothed away, and the threshold is recorded with each result.

## DEC-018 — Time delta and gain/loss intervals share one sign convention

- **Date:** 2026-11-02
- **Status:** Accepted — implemented and verified in Phase 2
- **Decision:** The delta at a grid distance is `elapsed(target) -
  elapsed(reference)`; positive means the target lap is slower at that point.
  Gain/loss intervals are contiguous same-sign segments filtered by a minimum
  duration/distance and a hysteresis threshold, reported with start, end,
  duration, magnitude and sign.
- **Rationale:** A single documented convention prevents the classic inversion
  between "delta" charts and "time gained" summaries. Thresholds are required
  because sign changes at sample resolution are dominated by interpolation noise,
  not by driving.
- **Consequences:** Interval counts depend on the declared thresholds, which are
  returned with the result. Intervals inherit the delta series' interpolation
  error and must be presented as derived estimates, not measurements. A run that
  touches a data gap is never merged across it, because that would imply
  continuity the source does not have.

## DEC-019 — Alignment and interval defaults are measured, not guessed

- **Date:** 2026-11-02
- **Status:** Accepted
- **Decision:** Defaults are a 5 m grid, 50 m maximum interpolation gap, 0.0005 s
  per-step noise, 0.02 s minimum net change and 50 m minimum interval length.
  All are configurable and every result carries the values that produced it.
- **Rationale:** Real 2022 Monza telemetry has a median sample spacing of 6-8 m
  and a 99th percentile of 23-26 m, so a 5 m grid is a modest oversampling rather
  than a claim of new resolution. A 50 m gap cap masks roughly 0.5 s at 340 km/h.
  On the verified LEC/VER comparison, 10 m intervals with a 0.01 s threshold
  produced 113 fragments; 50 m with 0.02 s produced 20 intervals (15 significant,
  median 175 m) with an identical net delta. Corner-scale intervals are roughly
  50-150 m, so the defaults match how the output is actually used.
- **Consequences:** Changing the spacing or thresholds changes result identity and
  invalidates any cached comparison. The document and code must be updated
  together; tests pin the interpolation mathematics, not the default values.

## DEC-020 — Analytics is pure; one loader owns all I/O

- **Date:** 2026-11-02
- **Status:** Accepted
- **Decision:** `analytics/preparation.py`, `distance.py`, `alignment.py`,
  `overlay.py`, `delta.py` and `intervals.py` perform no I/O and receive prepared
  objects. `analytics/loader.py` is the only component that reads SQLite or
  Parquet, and it is read-only with optional SHA-256/size/row-count verification.
  Results are typed dataclasses, independent of FastAPI.
- **Rationale:** A comparison must be reproducible from stored data and declared
  parameters alone; hiding queries inside calculations makes that impossible and
  invites N+1 reads. Phase 4 needs to convert results into response schemas, not
  re-run mathematics, so the contract must not be an HTTP model.
- **Consequences:** New analytics features must accept prepared inputs rather than
  query the database. The loader is the place to add batching or caching in
  Phase 5, and the API cannot compute anything the analytics package cannot
  reproduce offline.
