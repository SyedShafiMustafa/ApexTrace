# ApexTrace

An API-first Formula 1 telemetry analysis platform: retrieve, validate, store,
compare and analyse real Formula 1 session data, and expose the results through a
documented REST API.

## Current status

- **Phase 0 — foundation:** complete and verified.
- **Phase 1 — real data ingestion:** complete and verified against a real FastF1
  session (`2022 Italian Grand Prix Qualifying`, 20 drivers, 260 laps, 345,572
  newly written telemetry rows, 260/260 checksums verified).
- **Phase 2 — telemetry comparison engine:** complete and verified (lap
  preparation, shared 5 m distance grid, multi-lap overlays, time delta and
  gain/loss intervals).
- **Phase 3 — corner intelligence:** complete and verified (11 Monza markers,
  packaging of circuit snapshots).
- **Phase 4 — REST API and container runtime:** complete and verified (12 read
  endpoints, readiness probe, CORS allow-list, Docker image and Compose file).
- **Phase 5 — dashboard integration:** complete and verified (React/Vite
  dashboard reading the live API, with loading, empty, error and retry states).

Metadata lives in SQLite, telemetry in Parquet, and nothing analytical runs in
the browser.

Live status: [docs/IMPLEMENTATION_STATUS.md](docs/IMPLEMENTATION_STATUS.md).
Decisions: [docs/DECISIONS.md](docs/DECISIONS.md).
Ingestion details: [docs/DATA_INGESTION.md](docs/DATA_INGESTION.md).
Analysis rules and defaults: [docs/TELEMETRY_ANALYSIS.md](docs/TELEMETRY_ANALYSIS.md).

## Requirements

- Python 3.11 or 3.12 (`requires-python = ">=3.11,<3.13"`).
  - Python 3.11 is the container target (`Dockerfile` uses `python:3.11-slim`).
  - The local environment is Python 3.12.9, the only supported interpreter
    available on this host. See DEC-005.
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
uvicorn apextrace.main:app --reload
```

- Health: http://127.0.0.1:8000/api/v1/health
- Readiness: http://127.0.0.1:8000/api/v1/health/ready
- Swagger UI: http://127.0.0.1:8000/docs
- OpenAPI: http://127.0.0.1:8000/openapi.json

Container deployment, persistent volumes and CORS configuration:
[docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).

## Run the dashboard

```bash
cd frontend
npm install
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
mypy            # static types for src/

cd frontend
npm run typecheck
npm run lint
npm run build
```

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
