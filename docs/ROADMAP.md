# ApexTrace Master Roadmap v2

Eleven phases, numbered **Phase 0 through Phase 10**. Only the authorised phase is
worked on; every phase stops for approval before the next begins.

Live status: [IMPLEMENTATION_STATUS.md](IMPLEMENTATION_STATUS.md).
Decisions: [DECISIONS.md](DECISIONS.md). Ingestion reference:
[DATA_INGESTION.md](DATA_INGESTION.md).

## Roadmap v2 scope

The v2 roadmap extends the original plan with:

1. distance-aligned telemetry comparison,
2. a generated common distance grid,
3. explicit handling of continuous versus discrete channels,
4. target-versus-reference time delta,
5. time-gain and time-loss intervals,
6. corner metadata with explicitly defined corner windows,
7. read-only session, driver and lap APIs,
8. an integrated frontend dashboard,
9. production readiness and defined future extensions.

## Phase 0 — Foundation and verification
**Status: complete.** See [IMPLEMENTATION_STATUS.md](IMPLEMENTATION_STATUS.md).
- Confirm the Python environment and dependency manifest.
- Verify application startup and OpenAPI generation.
- Establish a passing pytest baseline.
- Add linting, formatting and type-check gates.
- Exit criteria: reproducible setup and all baseline tests passing.

## Phase 1 — Real data ingestion
**Status: complete and verified against real Formula 1 data.** See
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
- **Distance basis.** Derive cumulative lap distance from the stored `Distance`
  channel where present, with a documented fallback (integration of speed over
  time) and explicit monotonicity repair that is reported, never silent.
- **Common distance grid.** Generate one grid shared by target and reference over
  `[0, min(lap distances)]` at a recorded step, and align both laps onto it.
- **Continuous versus discrete channels.** Linear interpolation for continuous
  channels (speed, throttle, brake pressure, RPM, relative distance, position).
  Hold-last-value semantics for discrete channels (gear, DRS state, categorical
  source/status). Gaps beyond a documented threshold remain missing instead of
  being bridged.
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
**Status: pending.**
- **Corner metadata.** A versioned corner model per event: identifier, optional
  name, direction, and the distance boundaries that define its window.
- **Explicit corner windows.** Every corner has entry, apex and exit boundaries
  expressed in distance, so every metric is computed from a stated window rather
  than an implicit heuristic.
- Detection proposes candidate corners; proposals are reviewed and stored as
  explicit metadata, so analysis never silently depends on an algorithm change.
- Derive braking point, turn-in, minimum speed and its distance, throttle
  application, exit speed and time spent in the window.
- Compare corner performance between drivers on the same window definitions.
- Exit criteria: reproducible corner-level comparison with explainable
  calculations and window provenance on every metric.

## Phase 4 — Read-only REST API
**Status: pending.**
- Read-only session, event and driver resources: list and detail.
- Lap resources: lap listing per driver, lap detail with timing and status, and
  lap telemetry retrieval.
- Stable Pydantic contracts, consistent error envelopes and pagination where
  result sets are unbounded.
- OpenAPI review and endpoint-level integration tests.
- Exit criteria: a documented read-only API covering every implemented analytics
  result, with no write endpoints.

## Phase 5 — Performance and reliability
**Status: pending.**
- Cache expensive derived results with explicit invalidation keys.
- Profile telemetry loading, grid generation and delta computation.
- Add structured logging, robust error handling and benchmark coverage.
- Exit criteria: measured performance and reliable repeated requests.

## Phase 6 — Extended race-context analytics
**Status: pending.**
- Sector analysis and pace evolution.
- Consistency and lap-to-lap variation.
- Tyre/stint and degradation analysis where the data supports it.
- Race-pace comparisons and event summaries, with session context (track
  evolution, weather, fuel and tyre state) stated wherever it is claimed.
- Exit criteria: validated engineering metrics with documented assumptions.

## Phase 7 — Integrated frontend dashboard
**Status: pending.**
- Consume the public API only; the dashboard must not read SQLite or Parquet.
- Session/driver/lap selection, comparison view, delta trace, gain/loss intervals
  and corner breakdown.
- Loading, empty, partial-data and error states for every view.
- Exit criteria: a dashboard reproducing API results without recomputing
  analytics client-side.

## Phase 8 — Production readiness, Docker and public demo
**Status: pending.**
- Configuration and secrets hardening.
- Complete Docker workflow, including the ingestion image.
- Schema migrations (the current `create_all` approach must be replaced).
- CI, deployment documentation, operational logging and a security review.
- Public demo environment with documented data provenance.
- Exit criteria: reproducible deployment, operational documentation and a working
  public demo.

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

## Cross-phase rules

1. Real data is verified, never simulated; synthetic fixtures are labelled.
2. Missing values stay missing until a phase explicitly defines replacement rules.
3. A corrupt or unverifiable dataset is reported, never silently replaced.
4. Deterministic analytics precede any learned model.
5. No phase begins before the previous one is reported and approved.
