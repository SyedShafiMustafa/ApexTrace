# ApexTrace Roadmap

Live status: [IMPLEMENTATION_STATUS.md](IMPLEMENTATION_STATUS.md).
Decisions: [DECISIONS.md](DECISIONS.md). Ingestion reference:
[DATA_INGESTION.md](DATA_INGESTION.md).

This roadmap reflects the current repository, not the original planned phase
order. Completed work is distinguished from limited coverage and unverified
deployment claims.

## Current scope

The repository includes FastF1 ingestion, SQLite metadata, Parquet telemetry,
distance-aligned analytics, versioned circuit-marker resources, read-only APIs,
and eight API-backed frontend routes. A fresh checkout contains no real dataset.

## Phase 0 — Foundation and verification
**Status: complete.** See [IMPLEMENTATION_STATUS.md](IMPLEMENTATION_STATUS.md).
- Confirm the Python environment and dependency manifest.
- Verify application startup and OpenAPI generation.
- Establish a passing pytest baseline.
- Add linting, formatting and type-check gates.
- Exit criteria: reproducible setup and all baseline tests passing.

## Phase 1 — Real data ingestion
**Status: implemented and historically verified against real Formula 1 data.** See
[IMPLEMENTATION_STATUS.md](IMPLEMENTATION_STATUS.md) and
[DATA_INGESTION.md](DATA_INGESTION.md).
- Configure the FastF1 cache.
- Load a selected season, event, session and drivers.
- Validate session, lap and telemetry data.
- Persist metadata in SQLite and telemetry samples in Parquet.
- Record source, retrieval time, session identity and schema/version provenance.
- Exit criteria: repeatable ingestion of a real session with integrity checks.

## Phase 2 — Telemetry comparison engine
**Status: complete and verified against real data.** See
[IMPLEMENTATION_STATUS.md](IMPLEMENTATION_STATUS.md) for the test totals,
the read-only LEC/VER smoke result and measured timings, and
[TELEMETRY_ANALYSIS.md](TELEMETRY_ANALYSIS.md) for every rule and default.
Build the deterministic core that every later comparison feature depends on.
- **Comparison basis.** Express every channel against lap distance rather than
  elapsed samples, so two laps driven at different speeds are compared at the same
  point on the track.
- **Distance basis.** Validate the stored `Distance` channel; if absent, integrate
  speed and elapsed time with the trapezoidal rule. Small distance jitter is
  reported and flattened within a 1 m tolerance; larger decreases reject the lap.
- **Common distance grid.** Generate one grid shared by compared laps over their
  common observed distance range at a recorded step.
- **Continuous versus discrete channels.** Linear interpolation for continuous
  channels (speed, throttle, RPM, relative distance, position). Zero-order hold
  for boolean/discrete channels (brake state, gear, DRS code). Gaps beyond a
  documented threshold remain missing.
- **Target versus reference.** Explicit roles and a documented sign convention:
  both laps must belong to the same session and both must be `available`.
- **Time delta.** Compute elapsed-time difference at every grid distance
  (target − reference), with the interpolation policy recorded alongside the
  result.
- **Time-gain and time-loss intervals.** Segment the delta series into contiguous
  intervals of consistent sign, filtered by a minimum duration/distance and a
  hysteresis threshold, each reporting start, end, duration, magnitude and sign.
- **Determinism.** Results are pure functions of stored telemetry plus declared
  parameters; the parameters are carried with every result.
- Exit criteria: a unit-tested comparison engine with deterministic synthetic
  cases (known answers), reproducible against the verified 2022 Monza dataset.

## Phase 3 — Corner intelligence
**Status: partial.**
- A generic, schema-versioned snapshot loader is keyed by season/round/session.
- Only the 2022 Italian GP qualifying snapshot (Monza) is bundled; other sessions
  return unavailable metadata until verified source snapshots are provided.
- Current metrics are braking transition, entry speed, minimum observed speed and
  exit speed around a source marker. Markers are not physical apexes or named
  turns. Automatic detection, throttle-application and turn-in metrics are absent.
- The frontend compares per-lap API metric responses; no dedicated backend
  corner-comparison endpoint exists.
- Window/gap rules, non-extrapolation and start/finish limitations are documented
  in [TELEMETRY_ANALYSIS.md](TELEMETRY_ANALYSIS.md).

## Phase 4 — Read-only REST API
**Status: implemented.**
- Read-only season/event/session, driver and lap catalogue endpoints.
- Lap telemetry, comparison, channel registry, corner markers/metrics, health and
  readiness endpoints with typed response schemas and pagination.
- OpenAPI is available at `/openapi.json`; API and error behavior are covered by
  backend tests.
- No race classification, standings, weather or replay endpoints are exposed.

## Phase 5 — Performance and reliability
**Status: partial.**
- Database lifecycle, telemetry atomic writes/integrity checks, explicit API
  errors, environment validation and migrations are implemented.
- Ruff, mypy, pytest, pip-audit, frontend tests, typecheck, lint, build and both
  npm audits have CI workflow definitions; hosted execution remains unverified.
- Derived-result caching and production load/profile testing remain open.

## Phase 6 — Extended race-context analytics
**Status: not implemented.**
- Sector analysis and pace evolution.
- Consistency and lap-to-lap variation.
- Tyre/stint and degradation analysis where the data supports it.
- Race classification, positions, standings, weather and replay are not currently
  available through the API. Do not derive running order from track coordinates.
- Lap sector times are stored and displayed, but no sector comparison product or
  endpoint is implemented.

## Phase 7 — Integrated frontend dashboard
**Status: implemented with feature limitations.**
- Consume the public API only; the dashboard must not read SQLite or Parquet.
- Session/driver/lap selection, comparison view, delta trace, gain/loss intervals
  and corner breakdown.
- Loading, empty, partial-data and error states for every view.
- Some display summaries are simple arithmetic over returned API values; the
  dashboard does not recreate the backend telemetry alignment/delta engine.
- Race Highlights explicitly shows unavailable states instead of a mock replay.
- Eight routes exist: Overview, Compare, Corners, Explorer, Driver Profile,
  Analysis, Race Highlights and Settings.
- A 33-test Vitest/Testing Library suite covers adapters, resource hooks, chart
  options, routing and the Compare/Settings screens; coverage is reported without
  an enforced threshold.
- All eight routes were also exercised in a real browser on 2026-11-30 against a
  disposable synthetic session: React Router 7 navigation, ECharts 6 rendering,
  empty/unavailable states and API-failure recovery worked without a crash.
  Real-data and production-origin browser checks remain open.

## Phase 8 — Production readiness, Docker and public demo
**Status: partial; no external deployment performed.**
- Docker configuration, environment variables, Alembic baseline migration,
  deployment documentation and CI workflows exist. The image now copies
  `alembic.ini` and the packaged migrations, runs `alembic heads` at build time and
  runs as a non-root user; Compose defines a readiness health check. Readiness
  reports an un-stamped or behind-head schema as degraded.
- The ingestion CLI retains `create_all` bootstrap compatibility, but it is a
  no-op once any application table exists, so it cannot add tables outside
  Alembic. Existing databases require a backup and verified schema baseline before
  `alembic stamp head`; do not run the initial migration blindly against an
  existing schema.
- No image build, container run, container re-creation persistence test or
  vulnerability scan was possible: the host has no Docker engine. Hosted CI,
  production secrets/volumes, live backend hosting and a public demo still require
  environment-specific verification and approval.

## Phase 9 — Optional machine learning and additional data sources
**Status: future enhancement.**
- Begin only after deterministic analytics and their validation are stable.
- Driver-style clustering, lap-outlier detection and corner-specific performance
  modelling, each with documented features and evaluation.
- Additional data sources (weather, timing feeds, historical archives) enter
  through the ingestion boundary under the same provenance rules.
- Exit criteria: models evaluated against deterministic baselines and never used
  to replace them; new sources ingested with verified provenance.

## Phase 10 — Final integration and GitHub
**Status: future — requires explicit authorisation.**
- Repository initialisation, remote creation and release packaging.
- CI across the supported interpreter range.
- Final end-to-end verification and public documentation.
- Exit criteria: authorised, tested, documented release.

## Ordered next work

### Essential

1. Build and run the Docker image with a functioning Docker engine; verify
   container readiness and that the persistent data mount survives restart.
2. Browser validation against a **real** provisioned dataset, plus production
   CORS and hosted deep-link behavior. The frontend-to-backend workflow itself
   was verified in a browser on 2026-11-30 with a disposable synthetic fixture
   (all eight routes, live API calls, ECharts rendering, failure states); that is
   a UI/integration check, not a real-data one.
3. Run the checked-in CI workflows on GitHub Actions; local workflow files do
   not prove hosted execution.
4. Add circuit snapshots only from source-verified metadata. Keep race and
   sector features unavailable until supported by source data and validated
   response contracts.

### Optional

- API response-size, concurrency and browser-render performance profiling;
  introduce caching only with a tested invalidation contract.
- More verified circuit snapshots and comparison convenience endpoints.
- Weather, race-context and season-level analytics where reliable source data
  and provenance are available.
- Machine learning only after deterministic baseline accuracy is established.

## Cross-cutting rules

1. Real data is verified, never simulated; synthetic fixtures are labelled.
2. Missing values remain missing; gaps are not bridged without a declared rule.
3. A corrupt or unverifiable dataset is reported, never silently replaced.
4. Derived metrics state units, windows, assumptions and provenance.
5. No external deployment or repository publication without explicit approval.
