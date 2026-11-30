# ApexTrace

An API-first Formula 1 telemetry analysis platform: retrieve, validate, store,
compare and analyse real Formula 1 session data, and expose the results through a
documented REST API.

## Current status

- **Backend:** FastAPI, SQLAlchemy/SQLite, Alembic migrations, FastF1 ingestion,
  Parquet telemetry storage, read-only catalog/telemetry/corner APIs, and CI
  configuration are implemented.
- **Analytics:** distance-aligned telemetry, channel-aware resampling, lap delta,
  gain/loss intervals, and marker-window corner metrics are implemented.
- **Frontend:** all eight dashboard routes consume the API and were exercised in
  a browser on 2026-11-30 against a disposable synthetic session. Comparison
  charts preserve missing samples; race replay and standings remain explicitly
  unavailable because the API does not expose them.
- **Data coverage:** one bundled corner snapshot (2022 Italian GP qualifying,
  Monza) is provided. User-ingested datasets are local and are not included in
  the repository.
- **Deployment:** the image, Compose file and runbook are present and statically
  verified; no image was built and no external hosting or production operation is
  claimed on this host.

Live status: [docs/IMPLEMENTATION_STATUS.md](docs/IMPLEMENTATION_STATUS.md).
Decisions: [docs/DECISIONS.md](docs/DECISIONS.md).
Ingestion details: [docs/DATA_INGESTION.md](docs/DATA_INGESTION.md).
Analysis rules and defaults: [docs/TELEMETRY_ANALYSIS.md](docs/TELEMETRY_ANALYSIS.md).

## Requirements

- Python 3.11 or 3.12 (`requires-python = ">=3.11,<3.13"`).
  - Python 3.11 is the container target (`Dockerfile` uses `python:3.11-slim`).
  - Local development and CI use Python 3.12.
- pip

Python 3.10 and 3.14 are outside the supported window.

## Setup

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -e ".[dev]"
Copy-Item .env.example .env
```

```bash
# bash / Git Bash equivalent
python3.12 -m venv .venv
source .venv/Scripts/activate
python -m pip install --upgrade pip
pip install -e ".[dev]"
cp .env.example .env
```

Every setting has a working default in `src/apextrace/core/config.py`; `.env` is
optional and git-ignored.

## Database schema migrations

Alembic uses the SQLAlchemy metadata in `src/apextrace/models/`:

```powershell
# On a new, empty database:
alembic upgrade head

# Only for a disposable database; this drops the current schema:
alembic downgrade -1
```

Back up the SQLite database before migration or downgrade. A new database can
be upgraded directly. Existing databases initialized by the ingestion CLI's
`create_all` path already have the baseline tables but no Alembic revision:
verify their schema against the current models and back up the database, then
run `alembic stamp head` to record the baseline without changing data. Do not
run `alembic upgrade head` against an un-stamped database that already contains
the application tables. Downgrades drop schema objects and are for disposable
databases only.

`/api/v1/health/ready` checks the recorded revision, so an un-stamped or
behind-head database returns `503 degraded` with a `migrations` check until the
stamp or upgrade is performed. `alembic check` proves models and revisions
agree. See [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) for the full procedure.

## Ingest real session data

```bash
# All drivers in the session
apextrace-ingest --year 2022 --event "Italian Grand Prix" --session Q

# A single driver
apextrace-ingest --year 2022 --event "Italian Grand Prix" --session Q --driver-number 16

# Validate only
apextrace-ingest --year 2022 --event "Italian Grand Prix" --session Q --dry-run
```

Exit codes: `0` completed, `3` partial, `1` failed, `2` usage error. Re-running the
same command verifies existing datasets and skips them; `--force` is the only way
to rewrite telemetry. Full reference: [docs/DATA_INGESTION.md](docs/DATA_INGESTION.md).

Data layout:

```
data/
  metadata.sqlite3            SQLite metadata
  fastf1_cache/               FastF1 raw-response cache
  telemetry/2022/16_italian_grand_prix/q/16/lap_001.parquet
```

## Run the API

```bash
# Apply the initial schema first for a fresh database.
alembic upgrade head
uvicorn apextrace.main:app --reload
```

- Health: http://127.0.0.1:8000/api/v1/health
- Readiness: http://127.0.0.1:8000/api/v1/health/ready
- Swagger UI: http://127.0.0.1:8000/docs
- OpenAPI: http://127.0.0.1:8000/openapi.json

The application serves **13 read-only paths**: six catalogue routes (seasons,
events, sessions, one session, its drivers, its laps), three telemetry routes
(channel registry, per-lap telemetry, comparison), two corner routes (markers,
one corner), and the two health routes. `GET /openapi.json` is authoritative if
the surface changes.

## Container deployment

The image installs runtime dependencies only (no `[dev]` extra), copies
`alembic.ini` and the packaged migrations, runs as uid/gid `10001`, and probes
readiness. The build runs `alembic heads` so a wheel without migration scripts
fails immediately.

```bash
docker compose build
# Fresh database only: create the baseline schema before starting the API.
docker compose run --rm api alembic upgrade head
docker compose up -d
docker compose ps
curl http://127.0.0.1:8000/api/v1/health
curl http://127.0.0.1:8000/api/v1/health/ready
```

`./data` is bind-mounted at `/app/data`; the SQLite database and Parquet
telemetry therefore survive `docker compose down` and `up`. An existing
`create_all` database must be backed up and verified, then `alembic stamp head`
(run inside the container with `docker compose run --rm api ...`), not upgraded
blindly. On Linux, the host `data/` directory must be writable by uid/gid `10001`
for ingestion. Stopping the API is `docker compose stop api`; removing the
container with `docker compose down` keeps the bind-mounted data.

Container build, run and re-creation checks are **not verified on this host**:
the Docker CLI and Compose parse `docker-compose.yml`, but no Docker engine is
available. See [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) for the runbook, backup
and the exact resume procedure.

## Run the dashboard

```bash
cd frontend
npm ci
npm run dev
```

The dashboard reads `VITE_API_BASE_URL` (see `frontend/.env.example`). When it is
unset, requests go to the same origin at `/api/v1`, which the Vite dev server
proxies to `http://127.0.0.1:8000`.

No production backend URL is hardcoded. Set `VITE_API_BASE_URL` to the deployed
API origin when publishing the frontend.

## Tests and quality gates

```bash
pytest          # offline: mocked FastF1 and synthetic frames, no network
ruff check .    # lint
alembic check   # models and migration revisions agree
mypy            # static types for src/
pip-audit       # known vulnerabilities in the installed environment

cd frontend
npm ci
npm test        # Vitest + Testing Library
npm run typecheck
npm run lint
npm run build
npm audit --omit=dev
npm audit
```

## Dependency and supply-chain policy

- Frontend versions come only from the committed `frontend/package-lock.json`.
  `npm ci` is the reproducible install; regenerate the lockfile with `npm install`
  only for an intentional dependency change, and never delete it or switch package
  managers.
- `npm audit --omit=dev` gates production dependencies and `npm audit` gates the
  development toolchain; both must report zero vulnerabilities.
- Python runtime versions are pinned in `constraints.txt` for the container image
  build; development tools come from the `dev` extra in `pyproject.toml`.
  `pip-audit` scans the installed environment and must report no known
  vulnerabilities.
- An advisory without a compatible fix is documented with the affected
  functionality, exposure and mitigation; it is not silenced with a global ignore.
- CI runs both audits alongside the quality gates. Hosted GitHub Actions
  execution has not yet been verified.

## Project layout

```
src/apextrace/
  api/v1/             HTTP routing for sessions, laps, telemetry and corners
  analytics/          deterministic telemetry mathematics
  core/               settings
  db/                 injectable engine, session scope, FastAPI dependency
  ingestion/          FastF1 client, validation, orchestration, CLI
  models/             SQLAlchemy metadata schema and status enums
  repositories/       persistence queries
  schemas/            Pydantic contracts
  services/           application services
  storage/            Parquet layout, atomic writes, integrity checks
frontend/
  src/api/            typed API client, endpoints, hooks and adapters
  src/pages/          eight API-backed screens
  src/charts/         ECharts wrappers and channel presentation metadata
tests/
  unit/               calculations, schema, repositories, storage, client boundary
  integration/        full offline ingestion pipeline and CLI behaviour
  api/                endpoint, CORS and readiness contracts
```

## Principles

1. One roadmap phase at a time, verified and reported before the next begins.
2. Real data is verified, never simulated; synthetic fixtures are labelled.
3. Missing values stay missing: no fabricated lap times, no clamping, no silent
   interpolation before Phase 2 defines it.
4. Metadata in SQLite, dense telemetry in Parquet, provenance on every dataset.
5. A corrupt or unverifiable dataset is reported, never silently replaced.
6. No machine learning before the deterministic analytics foundation is sound.
7. The repository publishes source and tests only; local data, backups and
   credentials are never committed.

## Roadmap

See [docs/ROADMAP.md](docs/ROADMAP.md) and [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).
