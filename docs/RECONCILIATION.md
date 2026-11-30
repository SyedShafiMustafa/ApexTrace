# Repository Reconciliation

Controlled integration of uncommitted work found only in `ApexTrace-Recovered`
into the primary repository. Nothing was committed, staged, pushed or deleted,
and the recovered repository was never written to.

- **Date:** 2026-11-30
- **Primary:** `C:\Users\Syed Shafi Mustafa\Downloads\ApexTrace\ApexTrace-ObjectStore-Recovery`
- **Recovered:** `C:\Users\Syed Shafi Mustafa\Downloads\ApexTrace-Recovered`

## 1. Repository identities

| | Primary | Recovered |
| --- | --- | --- |
| Branch | `port/alembic-and-ci` | `main` |
| HEAD | `63bcd0643541b684a729cc80a1e74d6f8fe2e070` | `63bcd0643541b684a729cc80a1e74d6f8fe2e070` |
| HEAD tree | `6c198843009cf25a15d2d4380116d17d7a571424` | `6c198843009cf25a15d2d4380116d17d7a571424` |
| Staged | 0 | 0 |
| Unstaged | 27 (before this pass) | 34 |
| Untracked | 18 | 18 |
| Remote | none | `origin` → GitHub |
| Snapshot ref | — | `refs/snapshots/pre-alembic-port-20261130` = `2afee737` |

Both trees share the same base commit, so every difference is uncommitted work.
The brief's expected primary HEAD `…a1a74d6f` is a transcription typo; the real
hash ends `…a1e74d6f`. No material state differed from expectations, so the
operation proceeded.

After this pass the same working tree held **35 modified + 19 untracked = 54
entries** (eight further modified files, plus this document). The 27 / 18 figures
above are the state observed when the pass began and are kept as the historical
baseline. The later correction pass adds one untracked file
(`frontend/src/pages/CornersPage.test.tsx`), so the current tree is **35
modified + 20 untracked = 55 entries**.

Read-only SHA-256 prefixes (recovered, before integration) for the reviewed
files:

| File | SHA-256 (16) |
| --- | --- |
| `src/apextrace/corner/metrics.py` | `4ad45ff79e827eda` |
| `src/apextrace/storage/telemetry_store.py` | `5c15622f0fb3debb` |
| `src/apextrace/corner/circuits.py` | `261ab11e…` |
| `src/apextrace/corner/service.py` | `a0f5447…` |
| `frontend/src/api/hooks.ts` | `8d5f3b7a4c475961` |
| `frontend/src/api/adapters.ts` | `a3432de669e89b10` |
| `frontend/src/pages/CornersPage.tsx` | `2491f7f7e23c285f` |
| `frontend/src/pages/SettingsPage.tsx` | `5d3d93f7e6922b8d` |
| `docs/DATA_INGESTION.md` | `a22f6df39222a189` |
| `frontend/vercel.json` | `6fc534e9d52104b1` |
| `tests/unit/test_corner_circuits.py` | `75a881ffa8d89150` |
| `tests/unit/test_storage.py` | `291f4083f1772824` |
| `tests/unit/test_corner_metrics.py` | `8d73888dbc19ceaf` |
| `frontend/src/api/adapters.test.ts` | `6675af7bfeca0bd3` |
| `frontend/src/api/hooks.test.tsx` | `754585be474febc7` |

There is no `ServicesPage` in either repository; the frontend pages that differ
are `SettingsPage` and `CornersPage`, and both were reviewed.

## 2. Change decisions

| # | Area | Change | Classification | Evidence |
| --- | --- | --- | --- | --- |
| 1 | Corner metrics | Refuse to place a braking transition across a distance gap wider than the window's gap limit (`gap_exceeded` → `unavailable`) | **INTEGRATED** | The brake-on sample is real, but the transition lies somewhere across a gap the analysis refuses to bridge. Consistent with the no-bridging rule and `max_gap_for_window`. |
| 2 | Corner metrics | Entry/exit speed interpolation uses `max_gap_for_window(config, window)` instead of `config.max_gap_m` | **INTEGRATED** | Previously a 50 m alignment limit could override a 40 m window limit. The "tighter of the two" rule is stated in the `max_gap_for_window` docstring; the project docs (`TELEMETRY_ANALYSIS.md`, `ARCHITECTURE.md`) describe only the 50 m alignment limit, so a user-facing sentence is still owed. |
| 3 | Corner metrics | `i == 0` → `already_applied` inside the loop | **ALREADY PRESENT** | The function already returns `already_applied` before the loop when the first sample is braking; the added branch is unreachable. |
| 4 | Corner metrics | Reflowed long lines / inlined fingerprint tuples | **REJECTED** | Reverts Prompt 1's lint fixes; the primary keeps the `_fingerprint` helper and wrapped calls. |
| 5 | Storage | Wrap `mkdir` `OSError` in `TelemetryStorageError` | **INTEGRATED** | Permission/ENOTDIR failures previously escaped the storage boundary as raw `OSError`. |
| 6 | Storage | `stat()`/`_sha256_file()` `OSError` → `UNREADABLE` integrity report | **INTEGRATED** | `verify()` already reported `UNREADABLE` for path-resolution and Parquet-read failures; a permission error on stat/hash broke the "verify always returns a report" contract. Missing files still report `MISSING`. |
| 7 | Circuit metadata | Configure the FastF1 cache and `load(laps, telemetry)` before `get_circuit_info()` | **INTEGRATED** | FastF1 requires loaded timing data; the primary path could only raise `DataNotLoadedError`, so snapshot generation could not succeed. |
| 8 | Frontend adapters | Return `null` when a Speed channel exists but every value is missing | **INTEGRATED** | The primary already rejects a *missing* Speed channel; an all-null channel produced an empty trace presented as plottable. |
| 9 | Frontend adapters | Drop intervals whose `net_change_seconds` is null instead of reporting `0` | **INTEGRATED** | `0` is a fabricated magnitude. The interval list now omits unknown intervals; the known interval is unchanged. |
| 10 | Frontend adapters | Keep null-speed rows in the trace instead of skipping them | **DEFERRED** | Changes chart sampling semantics (adds gaps rather than omitting points). Needs a visual/chart-contract check; the primary's documented "one sample per aligned distance that has a speed value" test was left intact. |
| 11 | Frontend hooks | Loader-keyed `ResourceState` stale-response guard | **DEFERRED** | No reproducible stale write exists in the primary: every dependency/retry change aborts the previous request and aborted responses are ignored. The recovered version also *clears* data during refetch, contradicting the primary's documented and tested "keep previous data visible" behaviour, and deletes four tests. |
| 12 | Frontend hooks | Recovered `hooks.test.tsx` (fewer, different assertions) | **REJECTED** | Would reduce coverage and change a documented contract. |
| 13 | Frontend adapters | Recovered `adapters.test.ts` (removes channel-mapping coverage, changes sampling test) | **REJECTED** | Coverage would drop; only the two new behaviours were added to the primary suite. |
| 14 | Frontend pages | Corners table selector row is a real `<button>` with `aria-pressed` and focus ring | **INTEGRATED** | Clickable `<tr>` was not keyboard reachable; behaviour and API use are unchanged. |
| 15 | Frontend pages | Settings "Corner metrics" row reports the session's actual marker count/status from `/corners` instead of hardcoded "11 markers per circuit / available" | **INTEGRATED** | The hardcoded value was misleading for sessions without snapshots (API returns 503). |
| 16 | Corner service | `prepare_lap` uses the default 1 m distance tolerance instead of `config.max_gap_m` (40 m) | **DEFERRED** | Clearly inconsistent with the documented 1 m jitter rule, but it changes corner mathematics on real data and cannot be regression-tested without a dataset. Needs a real-data comparison before landing. |
| 17 | Docs | `DATA_INGESTION.md`: verify through `TelemetryStore.verify`, catalogue/query examples, corrected cache timings, clean-checkout note | **INTEGRATED** | The old snippet reimplemented hashing and skipped size/row-count checks; the timing sentence conflated a single-driver run with a full-session ingest. Historical numbers are labelled historical, matching `IMPLEMENTATION_STATUS.md`. |
| 18 | Deployment | `frontend/vercel.json` SPA rewrite | **DEFERRED** | Provider-specific, unverified, and the primary has no Vercel deployment. Deep links already resolve under the Vite dev server; adding a hosted rewrite should follow a real deployment decision. |
| 19 | Tooling | `.python-version`, `.vscode/settings.json` | **DEFERRED** | Editor/version pins are local developer preferences, not project behaviour; the primary documents the supported range in `README.md`. |

## 3. Integrated changes in detail

### 3.1 Corner metrics (`src/apextrace/corner/metrics.py`)

- `_first_in_approach()` takes the effective gap limit and returns
  `(None, None, "gap_exceeded")` when the brake-on sample is separated from its
  predecessor by more than that limit.
- `braking_point()` maps `gap_exceeded` to `UNAVAILABLE` with the reason
  "braking transition cannot be resolved across a distance gap"; no distance is
  fabricated.
- `entry_speed()` and `exit_speed()` interpolate with
  `max_gap_for_window(config, window)`.
- Units (`m`, `km/h`), thresholds (`CornerWindow.max_gap_m`) and the Prompt 1
  formatting are unchanged.

### 3.2 Telemetry storage (`src/apextrace/storage/telemetry_store.py`)

- Directory-creation failures raise `TelemetryStorageError` chained from the
  original `OSError`.
- `verify()` returns `IntegrityReport(UNREADABLE, …)` when `stat()` or the
  checksum read fails, instead of raising. `MISSING`, `SIZE_MISMATCH`,
  `CHECKSUM_MISMATCH`, `ROW_COUNT_MISMATCH` and `OK` are unchanged, as is the
  path-traversal protection in `_resolve()`.
- `IntegrityReport.detail` is internal: the loader turns any non-OK report into
  `TelemetryLoadError`, and the API replaces that with a generic
  `TelemetryUnavailable`, so the OS message is not exposed to clients.

### 3.3 Circuit metadata (`src/apextrace/corner/circuits.py`)

- `get_circuit_info()` configures the cache from settings, opens the session and
  loads timing/telemetry data before asking FastF1 for circuit markers.
- Session errors are still converted to `CircuitMetadataError`.

### 3.4 Frontend adapters (`frontend/src/api/adapters.ts`)

- All-missing Speed values → `null` trace ("cannot be plotted honestly").
- Null interval magnitudes are omitted rather than coerced to `0`.

### 3.5 Frontend pages

- `CornersPage`: marker rows use a focusable button with `aria-pressed`, and the
  row keeps a row-wide pointer hit area. The row handler ignores clicks that
  originate on the button, so one activation selects once; the row itself gains
  no tab stop or interactive role, so there are no nested interactive controls.
- `SettingsPage`: the "Corner metrics" row now shows `N markers`, `Loading`,
  `Unavailable` or the API error message, and the circuit name when available.

### 3.6 Documentation (`docs/DATA_INGESTION.md`)

- Verification now uses `TelemetryStore.verify` (size, SHA-256, row count) and
  exits non-zero on failure.
- Added catalogue-driven `curl` examples and a note that only sessions with a
  bundled snapshot return corner metadata.
- Corrected the cache timing claim and labelled it historical.

## 4. Tests added or modified

| File | Change |
| --- | --- |
| `tests/unit/test_corner_metrics.py` | +3: gap-crossing braking, entry/exit use the tighter window limit |
| `tests/unit/test_storage.py` | +2: directory-creation error wrapping, unreadable → `UNREADABLE` report |
| `tests/unit/test_corner_circuits.py` | +1: `get_circuit_info` caches then loads the session (stubbed FastF1) |
| `frontend/src/api/adapters.test.ts` | +2 behaviours (all-null Speed, dropped unknown interval) and the interval-classification expectation updated to `['losing']` |
| `frontend/src/pages/SettingsPage.test.tsx` | +1: marker count/name from the corners endpoint; `corners` added to the module mock |

No primary test was deleted or weakened. The one changed assertion reflects the
deliberate contract correction (unknown magnitude is no longer reported as
`0 s`).

Correction pass after the independent pre-commit review:

- `tests/unit/test_corner_metrics.py` +3: a braking transition and entry/exit
  brackets whose gap is **exactly** the configured limit, pinning the strict
  `>` comparison (a `>=` mutation fails the braking case).
- `tests/unit/test_storage.py` +2: `stat()` raising `OSError` → `UNREADABLE`,
  and a genuinely absent file still → `MISSING`.
- `frontend/src/pages/CornersPage.test.tsx` (new, 3 tests): row-wide selection,
  keyboard activation that must not double-fire the row handler, and
  `aria-pressed` following the selection.
- `frontend/src/pages/SettingsPage.test.tsx`: marker count changed from the old
  hardcoded 11 to 13, plus loading and API-error coverage for the corner row.

## 5. Regression results

Backend:

| Gate | Result |
| --- | --- |
| `ruff check .` | Clean |
| `mypy` | Clean — 74 source files |
| `pytest -q` | **405 passed, 3 skipped**, 1 Starlette deprecation warning (baseline 394 + 11; 6 from the reconciliation pass, 5 from the correction pass) |
| `alembic upgrade head` + `check` on a disposable SQLite database | `e38c381df567 (head)`; "No new upgrade operations detected" |

`alembic check` against the repository's default URL fails until a database
exists (`Target database is not up to date`); that is the expected fresh-checkout
behaviour already documented, not a regression.

Frontend:

| Gate | Result |
| --- | --- |
| `npm test` | **41 passed** in 7 files (baseline 33 + 8; 3 from the reconciliation pass, 5 from the correction pass) |
| `npm run typecheck` | Clean |
| `npm run lint` | Clean |
| `npm run build` | Passes — 0.74 kB HTML, 31.72 kB CSS, 315.79 kB app, 635.26 kB charts |

CSS/JS grew slightly because of the new page classes and adapter branches.

## 6. Remaining repository differences

Still intentionally different from the recovered copy:

- `frontend/src/api/hooks.ts` — primary keeps previous data visible and relies
  on abort; recovered clears data while refetching (deferred).
- `frontend/src/api/adapters.ts` — primary still omits null-speed rows; recovered
  keeps them as gaps (deferred).
- `src/apextrace/corner/service.py` — primary passes the alignment gap as the
  distance tolerance; recovered uses the 1 m default (deferred, needs real data).
- `frontend/vercel.json`, `.python-version`, `.vscode/settings.json` — not ported.
- `docs/DATA_INGESTION.md` — primary now includes the useful recovered material
  with historical framing; the recovered text's "latest validation" wording
  still describes a working copy that no longer exists.
- Recovered copies of `metrics.py`, `circuits.py`, the page files and tests still
  contain older formatting and reduced coverage; the primary remains
  authoritative.
- All Prompt 1–4 work (Alembic, DEC-021, readiness, database guard, CI,
  Dependabot, Docker/Compose, docs) is untouched by this reconciliation.

## 7. Open architectural questions

1. Should the corner pipeline use the documented 1 m distance-jitter tolerance
   rather than `max_gap_m` (40 m)? A real-data before/after comparison is needed.
2. Should refetches keep the previous payload visible (primary) or blank the
   screen (recovered)? This is a UX contract, not a defect; pick one and test it.
3. Should chart traces preserve null-speed grid points as gaps? Requires a chart
   rendering check with partial telemetry.
4. Is Vercel (or any SPA host) part of the deployment target? If yes, add and
   verify the rewrite as part of a deployment task.
