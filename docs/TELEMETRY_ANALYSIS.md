# Telemetry Analysis (Phase 2)

Reference for the deterministic comparison engine in `src/apextrace/analytics/`.
Everything below describes implemented behaviour verified by tests and by a
read-only smoke test on the 2022 Italian Grand Prix Qualifying dataset.

## Scope

Implemented: lap preparation, distance validation and derivation, a shared
distance grid, channel-aware resampling, multi-lap overlays, target-versus-
reference time delta and gain/loss intervals.

Not implemented, by design, in this layer: corner detection, HTTP resources,
chart rendering, caching and any machine learning. Corner windows and
marker-based metrics live in `src/apextrace/corner/` (Phase 3, partial) and are
described in [ARCHITECTURE.md](ARCHITECTURE.md). Nothing in this layer imports
FastAPI or a plotting library.

## Stored representation (observed, not assumed)

The Phase 2 implementation was written after inspecting the real Parquet files.
For the verified 2022 Monza session:

| Property | Observed |
| --- | --- |
| Index | Plain integer row index (`int64`), unique and increasing — **not** a DatetimeIndex |
| `Date` | `datetime64[ns]`, **naive, session-local** (2 h behind the UTC session start) |
| `Time` | `timedelta64[ns]`, lap-relative, starts at 0 |
| `SessionTime` | `timedelta64[ns]`, session-relative |
| `Distance` | `float64`, metres, cumulative, monotonic, no NaNs or duplicates in sampled laps |
| `Speed` | `float64`, km/h |
| `Throttle` | `float64`, 0-100 % |
| `Brake` | `bool` |
| `nGear` | `int64` |
| `DRS` | `int64` code (observed 8 and 14) |
| `Source` / `Status` | `object` labels (`car`, `pos`, `interpolation`; `OnTrack`) |
| Rows per lap | 620-749 in sampled laps |
| Distance step | median 6.1-8.2 m, 99th percentile 23-26 m, maximum 87 m |
| Maximum time step | 0.42-1.05 s |
| Lap distance | ~5.44 km (out-lap) to ~5.76 km (flying lap) |

The storage layer preserves whatever index FastF1 returned. For this dataset that
is an integer index, so claims that a DatetimeIndex is stored were corrected in
`ARCHITECTURE.md` and `DATA_INGESTION.md` during Phase 2.

## Channel contract

`analytics/channels.py` is the single source of truth. Unknown channels are
rejected by alignment rather than given an invented rule.

| Channel | Unit | Category | Resampling |
| --- | --- | --- | --- |
| `Distance` | m | continuous (axis) | not alignable — it is the grid |
| `RelativeDistance` | fraction | continuous | linear |
| `Time` | s | continuous | linear (used for the delta) |
| `SessionTime` | s | temporal | not alignable |
| `Date` | session-local datetime | temporal | not alignable |
| `Speed` | km/h | continuous | linear |
| `Throttle` | % | continuous | linear |
| `Brake` | state 0/1 | boolean | zero-order hold |
| `RPM` | rev/min | continuous | linear |
| `nGear` | gear | discrete | zero-order hold |
| `DRS` | code | discrete | zero-order hold |
| `X`, `Y`, `Z` | m | continuous | linear |
| `DistanceToDriverAhead` | m | continuous | linear |
| `DriverAhead`, `Source`, `Status` | label | categorical | not alignable |

Boolean and discrete channels are stored as float arrays containing only source
values (0.0/1.0 and exact gear/DRS codes). They are never linearly interpolated
and never become fractional.

## Time basis

Precedence, each step recorded on the result as `time_source`:

1. `Time` (`lap_time_channel`) — the FastF1 lap-relative channel; preferred.
2. `SessionTime - lap_start_time_seconds` (`session_time_lap_start`) — only when
   the lap's recorded start reference exists.
3. `SessionTime - first sample` (`session_time_first_sample`) with a
   `session_relative_fallback` warning: this is relative to the first sample, not
   a measured lap start.
4. `Date - first sample` (`date_first_sample`) with an
   `absolute_time_fallback` warning. Absolute timestamps are never subtracted from
   session metadata, which is UTC while `Date` is naive and session-local.

Samples without a usable timestamp are dropped with a `missing_timestamps`
warning. Out-of-order samples are sorted and reported (`time_reordered`), never
silently reordered. Duplicate timestamps keep the first sample and are reported.

## Distance

Source distance is validated: finite, not negative beyond tolerance, monotonic,
and spanning a positive interval. A decrease within 1 m is treated as numerical
jitter, flattened by a cumulative maximum and reported (`distance_jitter`). A
larger decrease, a negative value or a missing value rejects the lap.

When `Distance` is absent, it is derived for that lap alone:

```
D[i] = D[i-1] + ((v[i-1] + v[i]) / 2) * (t[i] - t[i-1])
```

with `v` converted from km/h to m/s (`/ 3.6`). Missing or negative speed, missing
time or decreasing time rejects the lap; distance is never integrated across
laps or across a gap in speed data.

Duplicate distances are collapsed deterministically: continuous channels are
averaged across the shared distance, discrete and boolean channels keep their last
state, and the number of removed samples is reported (`duplicate_distances`). The
lap's sample count after collapse appears as `sample_count`.

## Shared distance grid

For laps `L`:

```
common_start = max(min distance per lap)
common_end   = min(max distance per lap)
```

The grid is snapped inwards to multiples of the spacing, lies entirely inside
that interval, and the same array is used for every lap. Defaults:

- `spacing_m = 5.0`. Measured source spacing has a median of 6-8 m, so this is a
  modest, documented oversampling; it does **not** create new physical resolution.
- `max_gap_m = 50.0`. Interpolation is refused across a longer sampling gap, so a
  masked region is visible instead of invented. At 340 km/h this caps bridging at
  roughly 0.5 s.

A window can be supplied explicitly (`start_m`, `end_m`), which the Phase 3
corner engine uses for corner windows. It must lie inside the shared interval and is snapped to grid
multiples; otherwise alignment fails. Fewer than two grid points, or no overlap,
raises `AlignmentError`.

Endpoints are deterministic: a grid point exactly on a sample takes that sample's
value; a point outside every lap's valid range is invalid.

## Resampling and no-extrapolation

- **Linear** (continuous): a value is produced only when both bracketing samples
  exist, are finite, and their distance gap is at most `max_gap_m`. The exact
  bracketing weight is computed, not approximated.
- **Zero-order hold** (discrete, boolean): the previous sample's state is held
  under the same gap limit, so gear and brake traces only ever contain states that
  existed in the source.
- **Unsupported**: `Distance`, `Date`, `SessionTime` and categorical channels are
  rejected by `alignable_channels`, not silently dropped.

`AlignedChannel.valid` marks usable grid points; invalid points are `NaN`. No
channel is ever extrapolated beyond a lap's first or last sample, and a missing
bracketing value invalidates the point rather than filling it.

## Multi-lap overlay

`build_overlay(reference, compared, channels=..., config=...)` resolves channel
specs first, then drops any channel missing from at least one lap with a
`channel_unavailable` warning. It aligns two or more laps, returns the reference
identity, every aligned lap, the shared grid, per-channel units/categories/
validity, alignment metadata and warnings (including an `alignment_gaps` summary
with the unavailable share).

The result is data, not a chart: no colours, axes or rendering hints are produced.

## Time delta

```
delta_seconds = target_elapsed - reference_elapsed
```

| Delta | Meaning |
| --- | --- |
| Positive | Target is behind the reference |
| Negative | Target is ahead |
| Zero | Same elapsed time at that distance |

Elapsed time on the grid uses the same linear interpolation and gap policy as any
continuous channel. Delta exists only where both laps are valid; missing regions
produce `NaN` and a `delta_gaps` warning. The result carries both elapsed arrays,
the delta, the validity mask and alignment metadata.

The grid ends at the shorter lap's last sample, so the final delta is **not** the
lap-time difference. On the smoke pair (LEC 80.161 s vs VER 80.306 s) the final
grid delta was +0.340 s against a lap-time gap of +0.145 s.

## Gain/loss intervals

`compute_gain_loss` segments the delta. Documented algorithm:

1. Split the grid at every invalid point; intervals never span a gap.
2. Classify each adjacent step by sign, with `noise_seconds` as a deadband.
3. Group equal-sign steps into candidate intervals.
4. Reclassify by net change: below `min_delta_seconds` is neutral regardless of
   intermediate movement.
5. Merge same-class neighbours, then merge candidates shorter than
   `min_interval_distance_m` into an adjacent candidate, repeating until stable.
   A short candidate that touches a data gap is left as-is rather than bridged.

Defaults, measured on the real LEC/VER comparison:

| Threshold | Default | Effect |
| --- | --- | --- |
| `noise_seconds` | 0.0005 s per 5 m step | ignores sub-millisecond jitter |
| `min_delta_seconds` | 0.02 s | net change below this is neutral |
| `min_interval_distance_m` | 50 m | merges corner-scale fragments |

At 10 m / 0.01 s the same delta produced 113 fragments; at the defaults it
produced 20 intervals (15 significant, median 175 m) with an identical net change
(+0.341 s). Thresholds are returned with the result so a comparison can be
reproduced.

Intervals are derived estimates: they inherit interpolation error and say nothing
about causation. A delta increase in a region does not attribute the loss to a
corner. The Phase 3 marker windows (see [ARCHITECTURE.md](ARCHITECTURE.md)) report
per-corner metrics for one lap at a time and do not establish that link either.

## Typed results

Defined in `analytics/results.py`, independent of FastAPI: `LapIdentity`,
`PreparedLap`, `AlignedChannel`, `AlignedLap`, `AlignmentMetadata`,
`OverlayResult`, `DeltaResult`, `GainLossInterval`, `GainLossConfig`,
`GainLossResult`, `AnalysisWarning`. Phase 4 maps these to response schemas
without recomputing anything.

## Loading boundary

`SessionTelemetryLoader` is the only I/O in the layer. It joins `Lap`,
`SessionDriver` and `TelemetryDataset`, reads through `TelemetryStore`, and
optionally re-verifies size, SHA-256 and row count. Calculations receive prepared
objects; they never query a database. Missing datasets, missing files and
integrity failures raise `TelemetryLoadError`.

## Accuracy limitations

1. **Double interpolation.** FastF1 already merges ~4 Hz car data with position
   data and marks interpolated samples (`Source == "interpolation"`). Resampling to
   5 m adds a second interpolation; it cannot recover lost detail.
2. **Gap-bounded error.** Interpolation across a gap of up to 50 m is allowed; at
   high speed that is up to ~0.5 s of invented continuity between real samples.
3. **Feed-derived distance.** Distance comes from the timing/position feed, not a
   survey. Laps in the same session differ slightly in reported total distance
   (5.44-5.76 km in the sampled set).
4. **Lap-start precision.** `Time` is lap-relative per the feed; the first sample
   is not guaranteed to be exactly at the timing line. Fallback bases are flagged.
5. **Boolean brake.** The feed exposes brake state, not pressure.
6. **DRS codes.** `DRS` is a code (8, 14, ...), treated as a discrete state; the
   layer does not assert what each code means beyond the source value.
7. **No vehicle modelling.** No fuel correction, tyre degradation, ERS or
   aerodynamic modelling; comparisons are raw measurements.
8. **Grid end vs lap end.** Deltas stop at the shorter lap's last valid sample;
   the remainder of the lap is not extrapolated.
9. **Laps without timing.** 90 of 260 verified laps have no lap time; they can be
   aligned, but they are not flying laps and should not be presented as such.

## Known data-quality issues

- 2023 and 2024 Italian GP qualifying were unavailable through the tested access
  path; only 2022 is verified.
- 13 unreferenced Parquet files and a backup database remain from the corrected
  round-0 run; see `IMPLEMENTATION_STATUS.md`.
- Some laps have no lap time (`NULL`), and some channels carry missing samples;
  both remain missing.
- The round number was previously recorded as 0 for real sessions; fixed and
  re-verified (DEC-014 and the Phase 1 record).

## Verification

```bash
pytest                                              # offline, synthetic
ruff check . && mypy
APEXTRACE_RUN_REALDATA=1 pytest tests/realdata/test_real_smoke.py -q -s
```

Real smoke result (read-only, no database or file modification):

```
reference=LEC lap 12 (80.161s) target=VER lap 14 (80.306s)
grid=1149 points @ 5.0m  valid=100.0%
final delta=+0.340s  lap-time gap=+0.145s
intervals=20  net=+0.341s  warnings=0
```

Four-lap overlay on the same session (LEC, VER, SAI, PER) at 5 m / 6 channels:
1149 grid points, 100 % channel validity, final deltas +0.340 s, +0.300 s,
+1.190 s relative to LEC.

## Performance (measured, warm disk cache)

| Operation | Time |
| --- | --- |
| Load and verify 4 laps | 111.6 ms |
| Prepare 4 laps | 4.5 ms |
| 4-lap overlay, 6 channels | 3.3 ms |
| Delta (2 laps) | 0.3 ms |
| Gain/loss segmentation | 0.8 ms |

No caching is applied; these figures are the baseline for Phase 5.

## Example

```python
from apextrace.analytics import (
    AlignmentConfig, SessionTelemetryLoader, build_overlay,
    compute_delta, compute_gain_loss, prepare_loaded,
)

loader = SessionTelemetryLoader(db_session, store)
reference = prepare_loaded(loader.load_lap(reference_lap_id, verify_integrity=True))
target = prepare_loaded(loader.load_lap(target_lap_id, verify_integrity=True))

overlay = build_overlay(reference, [target], config=AlignmentConfig(spacing_m=5.0))
delta = compute_delta(reference, target)
gaps = compute_gain_loss(delta)
```
