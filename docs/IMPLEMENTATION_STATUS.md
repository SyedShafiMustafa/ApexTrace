# Implementation Status

Living record of what is actually implemented and verified in ApexTrace.
Updated at the end of every phase; nothing is marked complete before verification.

Last updated: 2026-11-30 (Prompt 4/4: repository reconciliation, browser
verification and release-readiness audit)
Roadmap: current prioritized work is in [ROADMAP.md](ROADMAP.md).

## Phase status (Phase 0 - Phase 10)

| Phase | Scope | Status |
| --- | --- | --- |
| 0 | Python environment and backend quality gates | **Complete — Python 3.11/3.12 declared; 3.12 used locally** |
| 1 | FastF1 ingestion and storage | **Implemented — historical real-data run documented; data is not bundled** |
| 2 | Telemetry analytics | **Implemented — offline tests and historical smoke result documented** |
| 3 | Corner metadata and metrics | **Partial — generic snapshot schema; only Monza 2022 Q is bundled** |
| 4 | Read-only REST API | **Implemented — catalog, telemetry, comparison, corner, health/readiness** |
| 5 | Backend reliability, migrations and CI | **Partial — migrations, workflows, dependency audits, frontend tests and migration-aware readiness exist; hosted CI and production operations remain unverified** |
| 6 | Extended race-context analytics | **Not implemented — no classification, weather or running-order API** |
| 7 | Frontend dashboard | **Implemented — eight API-backed routes covered by a 33-test Vitest suite** |
| 8 | Production deployment | **Partial — image packaging, migrations, Compose and persistence verified locally; no Docker engine for image build/container verification** |
| 9 | Optional ML and additional sources | Future enhancement |
| 10 | Release integration | Requires explicit authorisation |

The current checkout contains source and configuration, not the historical
SQLite/Parquet dataset. The dashboard reads API data and renders unavailable
states for unsupported capabilities; it does not ship mock race replay data.

## Current verification (2026-11-30)

Measured on this repository at the end of the Prompt 2 pass.

| Check | Result |
| --- | --- |
| Backend `pytest -q` | **394 passed, 3 skipped**; one Starlette/httpx deprecation warning |
| `ruff check .` | **Clean — 0 violations** (was 53 × E501 before this pass) |
| `mypy` | Clean — 74 source files |
| Frontend `npm run typecheck` | Clean |
| Frontend `npm run lint` | Clean |
| Frontend `npm run build` | Passes — 0.74 kB HTML, 31 kB CSS, 315 kB app JS, 635 kB charts JS |
| Frontend unit tests (`npm test`) | **33 passed** in 6 files (Vitest 4.1.12, Testing Library, jsdom) |
| `npm audit --omit=dev` | **0 vulnerabilities** |
| `npm audit` (including dev) | **0 vulnerabilities** |
| `pip-audit` (installed environment) | **No known vulnerabilities**; pytest upgraded 8.4.2 → 9.2.0 for PYSEC-2026-1845 |
| `alembic upgrade head` on an empty database | Passes; 7 tables + `alembic_version` at `e38c381df567` |
| `alembic check` after upgrade | "No new upgrade operations detected" |
| Readiness after migration | `200 ready` (database, migration revision, telemetry directory and packaged snapshots) |
| FastAPI OpenAPI paths | **13** |
| Real-data tests | **Not run in this pass** — no dataset in `data/` and FastF1 access needs network |
| Wheel contents | Built locally; includes `migrations/env.py`, the revision, the template and circuit resources |
| `docker compose config` | Parses; readiness health check and explicit CORS preserved |
| Docker build / container run | **Blocked** — Docker CLI 29.9.3 present, no engine, no Docker Desktop service or executable |

A fresh checkout returns `503 degraded` from `/health/ready` and a 500
`INTERNAL_ERROR` envelope from catalogue routes until `data/telemetry` exists and
the schema has been migrated. An un-stamped `create_all` database is also
`degraded` (the `migrations` check fails) until `alembic stamp head` records the
baseline. That is expected, not a defect: the repository intentionally ships no
dataset and no database file.

## Dependency security (2026-11-30, Prompt 2)

| Package | Before | After | Reason |
| --- | --- | --- | --- |
| `echarts` | 5.6.0 | 6.1.0 | GHSA-fgmj-fm8m-jvvx (XSS, moderate); 6.1.0 is the first patched release |
| `echarts-for-react` | 3.0.6 | 3.1.0 | peer range includes ECharts 6 |
| `react-router-dom` / `react-router` | 6.30.6 | 7.18.7 | GHSA-wrjc-x8rr-h8h6 (open redirect) and GHSA-337j-9hxr-rhxg (SSR deserialization); declarative-mode APIs unchanged |
| `typescript-eslint` | 8.72.1 | 8.74.0 | transitive `minimatch` DoS advisory in the development chain |
| `vitest` / `@vitest/coverage-v8` | absent | 4.1.12 | new frontend suite; 4.x avoids the vulnerable `tinypool` line pulled in by 3.x |
| `pytest` | 8.4.2 | 9.2.0 | PYSEC-2026-1845 |
| `pip-audit` | absent | 2.10.1 | Python vulnerability gate, development extra only |

`npm audit --omit=dev` and `npm audit` both report **0 vulnerabilities**.
`pip-audit` reports **no known vulnerabilities** in the installed environment; it
skips the local `apextrace` package because it is not published to PyPI. The
container pin set in `constraints.txt` was audited separately and is also clean;
`uvloop` cannot be resolved on Windows, so its pinned version was checked against
the OSV advisory API instead (no advisories for 0.23.0).

Frontend suite baseline: 33 tests in 6 files, with V8 coverage at 24.58% of lines
(23.48% statements, 21.8% branches, 22.25% functions). Coverage is informational;
no threshold is enforced.

## Historical verification (2026-11-25, upstream working copy)

These results were recorded in the upstream working copy that carried additional
frontend tests (8 Vitest tests) and a populated `data/_workflow_validation/`
dataset. They are preserved as history; they do not describe this checkout.

| Check | Result |
| --- | --- |
| Backend `pytest -q` | 397 passed, 3 skipped |
| Real-data tests | 3 passed against the isolated 2022 Italian GP qualifying dataset |
| Dataset integrity | 260/260 Parquet datasets verified by size, SHA-256 and row count |
| Ingestion | 20 drivers, 260 laps, 260 files, 371,956 rows; 295.7 s |
| Frontend tests | 8 passed across adapters, hooks, chart series and page workflows |
| `npm audit` | 13 advisories (11 moderate, 2 critical) — the critical ones are in the Vitest/Tinypool chain, which this repository does not include |

The corner smoke test in that run reported braking as `not_observed` at the
window boundary; it did not infer a braking point outside the observed window.

## Final release verification (2026-11-30)

| Area | Classification | Verified evidence / remaining gap |
| --- | --- | --- |
| Backend API and analytics | **COMPLETE** | 394 offline tests pass (re-run 2026-11-30); the OpenAPI surface is 13 read-only paths. |
| FastF1 provisioning | **COMPLETE (historically verified)** | A real 2022 qualifying session was ingested and all 260 datasets verified; a clean checkout must ingest again. Source access for other sessions is not guaranteed. |
| Corner analysis | **PARTIAL** | Monza 2022 Q snapshot and API metrics verified; no other bundled circuits, no physical apex model, no start/finish seam wrapping, no backend corner-comparison endpoint. |
| Frontend dashboard | **PARTIAL** | Eight API-backed routes; typecheck, lint, production build and a 33-test Vitest suite pass; all eight routes were exercised in a real browser on 2026-11-30 (synthetic fixture), with no automated browser-wide suite in the repository. |
| Backend/frontend integration | **VERIFIED (synthetic fixture)** | Browser run on 2026-11-30 against a disposable 2099 synthetic session: session/driver/lap/telemetry/comparison requests returned 200 through the Vite proxy, charts rendered and failure states degraded honestly. Not yet exercised against real Formula 1 data. |
| Database migrations | **COMPLETE** | Disposable SQLite `alembic upgrade head` reached `e38c381df567`; `alembic check` reports no pending operations; migration tests pass. Readiness reports an un-stamped database as degraded and a stamped disposable copy as ready. Existing un-stamped databases still require backup, schema comparison and stamping. See DEC-021. |
| Docker image and persistence | **BLOCKED** | Docker CLI 29.9.3 and Compose 5.7.0 are installed, but there is no Docker Desktop executable or service and the Linux engine pipe is absent. The Dockerfile now ships `alembic.ini`, the wheel was verified to contain the migrations, and `docker compose config` parses. No image build, container run, healthcheck-in-container, non-root-in-container or container re-creation test was possible. |
| Deployment | **PARTIAL** | Persistent-volume guidance, container migration runbook, four-check readiness, CORS configuration and frontend SPA fallback are documented. Local process-restart persistence and stamping were exercised; no provider, image or deployment was exercised. |
| Security | **PARTIAL** | Explicit CORS, read-only routes and bounded query parameters are present. `npm audit --omit=dev` and `npm audit` report 0 vulnerabilities after ECharts 6.1.0 and React Router 7.18.7; `pip-audit` is clean. Hosted CI execution and production CORS remain unverified. |
| Performance | **PARTIAL** | Historical real-data analytics timings are recorded below. API response sizes, production concurrency and browser rendering under load are not measured. |
| Race classification/replay | **NOT IMPLEMENTED** | Backend endpoints and source-backed data contract are absent; the UI reports unavailable. |

### Clean-start API check (2026-11-30)

Against a disposable SQLite database migrated to head with an existing (empty)
telemetry directory: liveness returned `ok`, readiness returned `200 ready` with
four checks (database, migrations at `e38c381df567`, telemetry and packaged
snapshots), the season catalogue returned an empty page (`meta.total = 0`),
OpenAPI returned 13 paths, and the schema contained the seven baseline tables
plus `alembic_version` at `e38c381df567`. Before the migration the same readiness
probe returned `503 degraded` with `database: false`, which is the intended
signal. Temporary database and directory were removed afterwards.

### Deployment readiness verification (2026-11-30, Prompt 3)

All fixtures below are synthetic and disposable; no real telemetry was created
or modified.

| Check | Result |
| --- | --- |
| Image packaging | **PASSED (static)** — the Dockerfile copies `alembic.ini`, installs runtime dependencies only, creates `/app/data`, runs as uid/gid 10001 and runs `alembic heads` at build time |
| Wheel contents | **PASSED (local build)** — `apextrace/migrations/env.py`, the `e38c381df567` revision, `script.py.mako` and the Monza snapshot are present |
| Fresh database | **PASSED** — `upgrade head` reached `e38c381df567`; `alembic check` reported no new operations; `current` reported head |
| `create_all` policy | **PASSED** — the ingestion bootstrap is a no-op once any application table exists, so it cannot silently add a table outside Alembic |
| Migration-aware readiness | **PASSED** — migrated database `200 ready`; a `create_all` database without `alembic_version` returned `503 degraded` with `migrations: false`; after `stamp head` it returned `200 ready` |
| Persistence across restart | **PASSED (local process)** — a synthetic 2099 session and 3-row Parquet fixture written through `TelemetryStore` remained queryable after the API process was stopped and restarted; SQLite and Parquet SHA-256 hashes were identical |
| `docker compose config` | **PASSED** — parses; readiness health check, non-root constraints, CORS default and bind mount resolved |
| Container build/run/healthcheck | **BLOCKED** — no Docker engine, no Docker Desktop executable or service |
| Container re-creation persistence | **BLOCKED** — requires a Docker engine |
| Image vulnerability scan | **NOT TESTED** — no image was built |

### Browser integration verification (2026-11-30, Prompt 4)

A disposable 2099 synthetic session (labelled `Synthetic Browser Fixture`, two
drivers, six laps, invented 1:30.000 lap times) was ingested through the normal
pipeline into a throwaway `data/` tree. It was removed after the check; no real
Formula 1 data was created, modified or presented. The API ran on
`127.0.0.1:8000` and Vite on `127.0.0.1:5173` with its `/api/v1` proxy.

| Check | Result |
| --- | --- |
| Readiness with the fixture | **PASSED** — `200 ready`, four checks, revision `e38c381df567` |
| Session / driver / lap / telemetry / comparison requests | **PASSED** — HTTP 200 for `/sessions`, `/sessions/1`, `/drivers`, `/laps`, lap telemetry and `/telemetry/compare` |
| All eight routes (Overview, Compare, Corners, Explorer, Drivers, Analysis, Highlights, Settings) | **PASSED** — every route resolved through React Router 7 client navigation |
| ECharts 6 rendering | **PASSED (visual)** — two canvases on Overview and Compare; stacked speed/throttle/brake/gear/RPM/DRS panels drew with real API samples |
| Horizontal overflow | **PASSED** — none at 824 px or at a 390 px viewport on any route |
| Missing corner metadata | **PASSED** — the 2099 session returns `503` and the page states "Corner metadata is not available for this session" instead of inventing markers |
| Race replay / classification | **PASSED** — the page states the API does not expose positions or classification and shows no replay |
| API failure handling | **PASSED** — with the API stopped the page showed `Request failed (HTTP 500)`, a `Backend offline` badge and `Retry`; it did not crash, and `Retry` restored the page after the API restarted |
| Console errors | **PASSED** — only the expected network failures for the deliberately unavailable metadata; no uncaught React errors |
| Real Formula 1 data in the browser | **NOT TESTED** — no dataset ships with the repository |

### Docker and frontend deployment checks

- `docker compose config` parses, including the explicit readiness health check,
  `CORS_ALLOW_ORIGINS` default, `cap_drop: ALL` and the bind-mounted `./data`.
- Docker build and runtime were not attempted; the engine is unavailable. No
  Docker success is claimed.
- The production Vite build succeeds and deep links resolve under the Vite dev
  server. This checkout contains no SPA-fallback/deployment config file
  (`frontend/vercel.json` exists only in the separate recovered working copy).

### Performance evidence and limits

Historical warm-cache measurements on real 2022 data: load and verify four
laps 111.6 ms; prepare four laps 4.5 ms; four-lap/six-channel overlay 3.3 ms;
two-lap delta 0.3 ms; gain/loss segmentation 0.8 ms. The API limits catalogue
pages to 200 and comparison grids to 10,000 points. No API payload-size,
concurrency, frontend-render or production-host benchmark has been run, and no
caching was added.

## Capability status

| Capability | State |
| --- | --- |
| FastF1 retrieval, cache and provenance | Implemented (Phase 1) |
| Metadata validation and SQLite persistence | Implemented (Phase 1) |
| Parquet telemetry with atomic write and checksums | Implemented (Phase 1) |
| Idempotent ingestion and run audit trail | Implemented (Phase 1) |
| Lap preparation (time basis, sorting, duplicate handling) | Implemented (Phase 2) |
| Distance validation and trapezoidal derivation | Implemented (Phase 2) |
| Common distance grid and channel-aware resampling | Implemented (Phase 2) |
| Continuous/discrete/boolean channel contract | Implemented (Phase 2) |
| Multi-lap overlay with per-channel validity | Implemented (Phase 2) |
| Target-versus-reference time delta | Implemented (Phase 2) |
| Time-gain and time-loss intervals | Implemented (Phase 2) |
| Corner metadata and marker windows | Implemented (Phase 3, partial coverage) |
| Session/driver/lap, telemetry, comparison and corner read API | Implemented (13 paths) |
| Alembic initial schema and SQLite migration tests | Implemented |
| Backend and frontend CI workflow definitions | Implemented; hosted execution unverified |
| Frontend dashboard | Eight API-backed routes; not every advertised feature is available |
| Frontend quality gates | typecheck, lint, unit tests and production build pass; dependency audits clean |

## Phase 2 verification record

### Offline suite (no network)

| Item | Result |
| --- | --- |
| `pytest` | **172 passed, 0 failed, 1 skipped** |
| Skipped | The real-data smoke test, gated behind `APEXTRACE_RUN_REALDATA=1` |
| Analytics tests added | 85 (channels, distance, preparation, alignment, overlay, delta, intervals, integration) |
| `ruff check .` | Clean |
| `mypy` | Clean — no issues in 44 source files |

Tests assert mathematics with known answers: trapezoidal integration at constant
and changing speed, exact linear interpolation, zero-order hold for gear/brake/
DRS, no extrapolation, gap masking, delta sign and magnitude, and interval
classification with each threshold. None of the synthetic values is Formula 1
data.

### Read-only real-data smoke test

Command: `APEXTRACE_RUN_REALDATA=1 pytest tests/realdata/test_real_smoke.py -q -s`

| Item | Result |
| --- | --- |
| Session | 2022 Italian Grand Prix Qualifying (Monza) |
| Reference | LEC lap 12 — 80.161 s |
| Target | VER lap 14 — 80.306 s |
| Grid | 1149 points at 5.0 m |
| Delta validity | 100.0 % of grid points |
| Final delta | **+0.340 s** (target behind) |
| Lap-time gap | +0.145 s (grid ends before the lap end) |
| Overlay channels | Speed, Throttle, Brake, nGear, RPM, DRS — all 100 % valid |
| Intervals | 20 (15 significant), net **+0.341 s** |
| Warnings | 0 overlay, 0 delta |
| Integrity | Both datasets re-verified by SHA-256 before use |

Four-lap overlay on the same session (LEC, VER, SAI, PER), 6 channels:

| Compared to LEC | Final delta |
| --- | --- |
| VER | +0.340 s |
| SAI | +0.300 s |
| PER | +1.190 s |

1149 grid points, 100 % channel validity. No database row or Parquet file was
modified by the smoke test.

### Measured performance (warm disk cache)

| Operation | Time |
| --- | --- |
| Load and verify 4 laps | 111.6 ms |
| Prepare 4 laps | 4.5 ms |
| 4-lap overlay, 6 channels | 3.3 ms |
| Delta (2 laps) | 0.3 ms |
| Gain/loss segmentation | 0.8 ms |

No caching is applied; these are the baseline for Phase 5.

## Phase 1 verification record

### Offline suite (no network)

| Item | Result |
| --- | --- |
| `pytest` | **87 passed, 0 failed, 0 skipped** at the end of Phase 1 |
| `ruff check .` | Clean |
| `mypy` | Clean |
| Interpreter | CPython 3.12.9 (`.venv`); declared range `>=3.11,<3.13` |

### Real Formula 1 data

Session: **2022 Italian Grand Prix, Qualifying** (Monza, 2022-09-11), **FastF1
3.9.0**.

| Run | Scope | Drivers | Laps | Files written | Rows | Duration | Status |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `--driver-number 16` | 1 | 13 | 13 | 26,384 | 11.3 s | completed |
| 2 | identical repeat (idempotency) | 1 | 13 | 0 (13 skipped) | 0 | 2.0 s | completed |
| 3 | whole session | 20 | 260 | 247 (13 skipped) | 345,572 new | 80.1 s | completed |

Database after all three runs:

- 1 season, 1 event (round 16, Italy, 2022-09-11), 1 session (`Q`, `completed`),
  **20 drivers**, **260 lap records**, 3 ingestion runs.
- **260 registered telemetry datasets**, 371,956 stored rows in total, with
  **260/260 checksums verified** against the files on disk.
- 260 laps `available`, 0 `unavailable`, 0 `failed`; 170 laps carry a lap time.
- Fastest stored lap: 80.161 s (car 16, Charles Leclerc, Ferrari).
- Dataset paths unique and under `2022/16_italian_grand_prix/q/`.
- The identical repeat run wrote no files, skipped all 13 existing datasets and
  produced no duplicate metadata rows.

### Blocked sessions (external)

| Attempt | Outcome |
| --- | --- |
| 2023 Italian GP Qualifying | Unavailable through the tested access path |
| 2024 Italian GP Qualifying | Unavailable through the tested access path |

FastF1 logs that it is continuing without Formula 1 account authentication, and
the public mirror has no archive for those sessions. `F1_USERNAME` /
`F1_PASSWORD` were not provided; no credentials were requested, guessed or
stored. This is an external limitation, not an ApexTrace defect.

## Implemented in Phase 2

- `analytics/channels.py`: channel contract (unit, category, resampling). Unknown
  or non-alignable channels are rejected, never guessed.
- `analytics/results.py`: typed results, warnings and configuration, independent
  of FastAPI.
- `analytics/distance.py`: trapezoidal distance derivation from speed and time,
  and monotonic distance validation with jitter reporting.
- `analytics/preparation.py`: lap-relative time basis with explicit fallbacks,
  chronological sorting, duplicate timestamp/distance handling, channel
  extraction, boolean preservation.
- `analytics/alignment.py`: common distance interval, snapped uniform grid,
  linear and zero-order-hold resampling with a maximum-gap rule and no
  extrapolation, per-channel validity masks.
- `analytics/overlay.py`: two-or-more-lap overlays on identical distance
  coordinates, missing-channel handling and gap reporting.
- `analytics/delta.py`: `target_elapsed - reference_elapsed` on the shared grid.
- `analytics/intervals.py`: gain/loss/neutral segmentation with noise, minimum
  change and minimum length thresholds; never merges across a data gap.
- `analytics/loader.py`: read-only repository-backed loading with optional
  integrity verification; the only I/O in the layer.
- `docs/TELEMETRY_ANALYSIS.md`: the reference for every rule above.

## Known limitations

1. **Circuit coverage is partial.** Snapshots use a generic, schema-versioned
   layout keyed by year/round/session, but only `2022-r16-Q.json` (Monza) ships.
   Other sessions correctly report unavailable metadata until a source-verified
   snapshot is added.
2. **Corner markers are not physical turn definitions.** They are source
   coordinates and distances. No automatic turn/apex detection or naming is done.
   The metric functions report out-of-range entry/exit boundaries as unavailable;
   they do not roll samples across the start/finish seam.
3. **No backend corner-comparison endpoint.** The dashboard compares per-lap
   metric responses itself; there is no single API product for a two-driver
   corner comparison.
4. **No validated turn-in or throttle-application metrics.** The four
   implemented metrics are braking transition, entry speed, minimum observed
   speed and exit speed.
5. **Race-context endpoints are absent.** Race classification, positions,
   standings, weather observations and lap-by-lap replay are not exposed. The
   Race Highlights page states this rather than inferring order from coordinates.
6. **Sector splits are stored, not analysed as a separate comparison product.**
   There is no sector comparison endpoint or sector-level analytics contract.
7. **The checkout has no persisted real dataset.** Historical ingestion and
   telemetry smoke results remain recorded above, but a fresh checkout needs a
   local FastF1 ingestion before API queries can return sessions.
8. **Real-data access is source-dependent.** Historical checks for later Italian
   GP sessions were unavailable through the tested public access path without
   Formula 1 account credentials. No credentials were provided.
9. **No production cache or benchmark gate.** Historical timing measurements are
   a baseline only; derived-result caching, load testing and operational
   profiling remain future work.
10. **Interpolation limitations remain.** FastF1 combines car and position
    feeds; the 5 m comparison grid interpolates again and cannot restore lost
    resolution. Delta is limited to the shared observed distance and is not
    necessarily the full lap-time difference.
11. **Feed semantics are preserved.** Brake is a boolean state, DRS is a source
    code, and no fuel, tyre-degradation, ERS or vehicle model is claimed.
12. **Deployment is not verified.** The Dockerfile, Compose file, wheel contents,
    migrations, migration-aware readiness and local process-restart persistence
    were verified. That does not prove a container build or run, hosted Actions
    execution, production secrets/volumes, external hosting, or public service
    availability. The host has no Docker engine, so no image build, container
    healthcheck, non-root-in-container check or container re-creation test is
    claimed.
13. **Dependency warnings.** Backend tests emit Starlette's `httpx`/`TestClient`
    deprecation warning. The frontend advisories reported earlier are resolved:
    ECharts 6.1.0 and React Router 7.18.7 are installed, and both `npm audit`
    modes plus `pip-audit` report zero known vulnerabilities. ECharts 6.1.0 chart
    rendering was visually checked in a browser on 2026-11-30 against a
    disposable synthetic session; that is a UI check, not a real-data one.
14. **Third-party typing boundary.** pandas and FastF1 are untyped/`Any` at the
    dependency boundary; ApexTrace source typing is checked separately.
