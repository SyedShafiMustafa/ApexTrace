# Implementation Status

Living record of what is actually implemented and verified in ApexTrace.
Updated at the end of every phase; nothing is marked complete before verification.

Last updated: 2026-11-16
Roadmap version: Master Roadmap v2 (see [ROADMAP.md](ROADMAP.md)).

## Phase status (Phase 0 - Phase 10)

| Phase | Scope | Status |
| --- | --- | --- |
| 0 | Foundation and environment stabilisation | **Complete — reported** |
| 1 | Real Formula 1 data ingestion | **Complete — verified against real data** |
| 2 | Telemetry comparison engine (distance alignment, deltas, intervals) | **Complete — verified against real data** |
| 3 | Corner intelligence (metadata and explicit windows) | **Complete — verified against real data** |
| 4 | Read-only REST API (session, driver, lap) | **Complete — 12 endpoints verified** |
| 5 | Performance and reliability | Pending |
| 6 | Extended race-context analytics | Pending |
| 7 | Integrated frontend dashboard | **Complete — API-backed** |
| 8 | Production readiness, Docker and public demo | **Runtime complete — hosting pending** |
| 9 | Optional machine learning and additional data sources | Future enhancement |
| 10 | Final integration and GitHub | Repository preparation in progress |

Phases 3, 4 and 7 are implemented. The dashboard consumes the read-only API and
contains no local telemetry generation. Race positions, standings, weather and
circuit geometry remain outside the API contract and are shown as limitations.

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
| Corner metadata and corner windows | Implemented (Phase 3) |
| Session/driver/lap read API (beyond health) | Implemented (Phase 4) |
| Telemetry and comparison read API | Implemented (Phase 4) |
| Frontend dashboard | Implemented and API-backed (Phase 7) |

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

1. **Corner intelligence is not implemented.** There is no corner metadata,
   window or corner metric; gain/loss intervals imply nothing about which corner
   caused a change (Phase 3).
2. **The API remains health-only.** `GET /api/v1/health` is the only endpoint;
   session, driver, lap and comparison resources are Phase 4.
3. **No caching or profiling in production.** The measured timings above are a
   baseline; caching and benchmarks are Phase 5.
4. **2023 and 2024 retrievals were unavailable.** Both attempts failed through the
   tested access path (no Formula 1 credentials). Only the 2022 session is
   verified.
5. **90 lap records have no lap time.** They were preserved as `NULL`; they can be
   aligned, but they are not flying laps. Nothing is interpolated or fabricated.
6. **Grid-end delta is not the lap-time gap.** The grid stops at the shorter lap's
   last sample; on the smoke pair the final delta was +0.340 s against a +0.145 s
   lap-time gap. The remainder is not extrapolated.
7. **Feed semantics are preserved, not interpreted.** Brake is a boolean, DRS is a
   source code (observed 8/14), and no fuel, tyre or ERS modelling is applied.
8. **Interpolation is double.** FastF1 already interpolates between its ~4 Hz car
   data and position data; the 5 m grid adds a second, documented interpolation
   and cannot recover lost detail.
9. **13 unreferenced Parquet files and a backup database need review.** They are
   preserved from the corrected round-0 run: `data/metadata.sqlite3.round0.bak`
   and files under `data/telemetry/2022/00_italian_grand_prix/`. Nothing was
   deleted; cleanup requires separate approval.
10. **No migrations.** The schema is created with `create_all`; existing tables are
    never altered. Migration tooling is a Phase 8 deliverable.
11. **Test warning.** Starlette reports that `httpx` is deprecated for
    `starlette.testclient`; tests pass and resolving it needs a dependency change.
12. **Untyped third-party boundaries.** pandas and FastF1 are `Any` to mypy and
    NumPy stubs are skipped via `follow_imports_for_stubs`; ApexTrace's own source
    remains fully annotated (DEC-012).
