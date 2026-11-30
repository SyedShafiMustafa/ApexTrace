# Container Deployment

This is the production runbook for the read-only FastAPI service. It assumes the
existing `data/` directory is present and remains the source of truth; the image
never contains telemetry or the metadata database.

## Verification level

Measured on 2026-11-30 while preparing this runbook:

| Check | Result |
| --- | --- |
| Dockerfile and Compose static audit | **Verified** |
| `docker compose config` | **Verified** — configuration parses |
| Wheel contains `alembic.ini`'s migration package | **Verified locally** — wheel built and inspected |
| Fresh `alembic upgrade head` and `alembic check` | **Verified locally** |
| Readiness before and after stamping a `create_all` database | **Verified locally** |
| Persistence across a process restart (disposable fixture) | **Verified locally** — SQLite and Parquet hashes unchanged |
| `docker build`, `docker run`, in-container healthcheck | **Blocked** — no Docker engine on the preparing host |
| Container re-creation persistence | **Blocked** — requires a Docker engine |

No image was built on the preparing host, so no container success is claimed.
The commands below are the verification procedure to run once an engine exists.

## Build and run

```bash
# Linux hosts: the bind mount must be writable by uid/gid 10001.
mkdir -p data
chown -R 10001:10001 data   # run as root

docker compose build
docker compose up -d
docker compose ps
```

The image:

- uses `python:3.11-slim` pinned by digest;
- installs runtime dependencies only, constrained by `constraints.txt`, then runs
  `pip check`;
- copies `alembic.ini`, the application source and the packaged migrations, and
  runs `alembic heads` during the build so a wheel without migration scripts
  fails the build;
- creates `/app/data/telemetry` and `/app/data/fastf1_cache`;
- runs as uid/gid `10001` (`app`) with no Linux capabilities and
  `no-new-privileges`;
- exposes port `8000` and starts
  `uvicorn apextrace.main:app --host 0.0.0.0 --port 8000`.

The Compose service binds `./data` to `/app/data`. That directory is the
persistent volume and contains:

```text
data/
  metadata.sqlite3
  metadata.sqlite3.round0.bak     frozen legacy backup (do not modify)
  telemetry/                      260 registered + 13 legacy Parquet files
  fastf1_cache/                   FastF1 raw-response cache
```

A fresh checkout contains only `data/.gitkeep`: the API then reports `degraded`
readiness and empty catalogues until a session is ingested and the schema is
migrated. The listing above describes a provisioned operator volume. Do not
replace the bind mount with a fresh named volume: that would hide the real
dataset.

## Environment variables

| Variable | Purpose | Container default |
| --- | --- | --- |
| `APP_ENV` | Deployment label | `production` |
| `DATABASE_URL` | SQLAlchemy SQLite URL | `sqlite:////app/data/metadata.sqlite3` |
| `TELEMETRY_DATA_DIR` | Root of the Parquet tree | `/app/data/telemetry` |
| `FASTF1_CACHE_DIR` | FastF1 cache used by ingestion | `/app/data/fastf1_cache` |
| `CORS_ALLOW_ORIGINS` | JSON array of exact browser origins | the three approved origins |
| `LOG_LEVEL` | Application log level setting | `INFO` |

Compose reads an optional `.env` (missing is not an error), and
`CORS_ALLOW_ORIGINS` can be overridden from the shell with the same JSON value.
The three `/app/data` paths are intentionally fixed inside the container: change
the host mount instead, not the in-container path. A relative local-development
`.env` therefore cannot silently redirect the container to an unmounted path.

`CORS_ALLOW_ORIGINS` must be a JSON array, for example:

```bash
CORS_ALLOW_ORIGINS='["https://apextrace-omega.vercel.app"]'
```

Wildcards are rejected when settings are loaded, not silently accepted. The API
allows only `GET`, `HEAD` and `OPTIONS`, allows the `Accept` and `Content-Type`
request headers, and does not enable credentials. There is no authentication
architecture that would require them.

## Database migrations

Alembic owns schema evolution (DEC-021). The image ships `alembic.ini`, the
packaged `apextrace:migrations` environment and every revision, so migrations run
inside the container against the mounted volume:

```bash
# Fresh, empty database: create the baseline schema.
docker compose run --rm api alembic upgrade head

# Prove models and revisions agree.
docker compose run --rm api alembic check

# Show the recorded revision.
docker compose run --rm api alembic current
```

An **existing** database created by the ingestion CLI's `create_all` bootstrap
has the tables but no `alembic_version` row. It must not be migrated blindly:

```bash
# 1. Back up the database while the API is stopped.
cp data/metadata.sqlite3 "data/metadata.sqlite3.$(date +%Y%m%d-%H%M%S).bak"

# 2. Confirm the live schema matches the models.
docker compose run --rm api alembic check

# 3. Record the baseline without touching data.
docker compose run --rm api alembic stamp head
```

Never run `alembic upgrade head` against an un-stamped database that already has
the application tables. `alembic downgrade` drops schema objects and is for
disposable databases only. SQLite DDL is not fully transactional, so a migration
that fails mid-revision must be restored from the backup.

Readiness distinguishes both cases: an un-stamped or behind-head database returns
`503 degraded` with a `migrations` check that names the problem (without exposing
paths or SQL). The API does not create or alter tables on startup.

## Health and readiness

- `GET /api/v1/health` is a pure liveness check and performs no I/O.
- `GET /api/v1/health/ready` checks four dependencies: the metadata database,
  its recorded Alembic revision, the telemetry directory and the packaged circuit
  snapshots.

The image `HEALTHCHECK` and the Compose health check both call readiness, not
liveness. A container with a missing database, an un-stamped or stale schema, a
missing telemetry mount or missing circuit resources reports `degraded` and fails
the probe, so it is not treated as ready. A reachable database with genuinely
missing per-lap files still reports readiness for the service; those missing
datasets are reported per request as unavailable rather than fabricated.

Probe the running container directly:

```bash
curl -fsS http://127.0.0.1:8000/api/v1/health
curl -fsS http://127.0.0.1:8000/api/v1/health/ready
```

## Persistence, restart and shutdown

```bash
docker compose restart api     # same container, volume untouched
docker compose down            # remove the container; ./data remains
docker compose up -d           # recreate; the mounted state is reused
```

The SQLite database and Parquet tree live on the host bind mount, so stopping or
re-creating the container does not copy, migrate or rewrite them. The API is
read-only: after serving requests the database and telemetry files should remain
byte-identical (verified locally at process level with a synthetic fixture).
SQLite and Parquet have different recovery requirements: SQLite is one file and
must be backed up with the API stopped (or with SQLite's online backup command);
the Parquet tree is a directory of immutable files referenced by relative path.
Back up both together so metadata and files stay consistent.

Ingestion writes through the same mount. If the container runs ingestion, the
host directory must be writable by uid/gid `10001`; the read-only API itself needs
only read access.

Uvicorn handles `SIGTERM`; Compose allows 10 seconds for in-flight requests
before stopping the container.

## Backup and recovery

1. Stop the API (`docker compose stop api`).
2. Copy `data/metadata.sqlite3` and `data/telemetry/` together.
3. Keep the frozen `metadata.sqlite3.round0.bak` untouched.
4. Restore only into an empty `data/` directory, then start the API and confirm
   `/api/v1/health/ready` is `200 ready` before serving traffic.

A failed migration is recovered from the backup, then fixed forward with a new
revision; do not edit `alembic_version` by hand.

## Dependencies and packaging

`constraints.txt` pins every runtime and transitive dependency resolved in the
verified environment. The Dockerfile installs with:

```bash
python -m pip install --constraint constraints.txt .
python -m pip check
alembic heads
```

Development dependencies (`pytest`, `httpx`, `ruff`, `mypy`, `pip-audit`) are not
installed in the runtime image. Circuit metadata is package data
(`apextrace/resources/circuits/*.json`) and is read through `importlib.resources`,
so it does not depend on the current working directory.

## Container security

- Non-root runtime identity `10001:10001`.
- `cap_drop: ALL` and `no-new-privileges:true`.
- No secrets, `.env` file or telemetry data in the image or build context.
- Only port `8000` is exposed.
- Runtime dependencies only, constrained and `pip check`-verified.
- The application has no write endpoint; ingestion is a separate explicit command.

## Resume container verification

Once a Docker engine is available, run this exact sequence and record the output:

```bash
docker compose build
docker compose run --rm api alembic upgrade head
docker compose run --rm api alembic check
docker compose up -d
docker compose ps
docker compose exec api id
curl -fsS http://127.0.0.1:8000/api/v1/health
curl -fsS http://127.0.0.1:8000/api/v1/health/ready
docker compose stop
docker compose up -d
curl -fsS http://127.0.0.1:8000/api/v1/health/ready
docker compose logs --no-color api
```

Then repeat the disposable-fixture persistence test against the container and
confirm the SQLite and Parquet hashes are unchanged after re-creation. If an
image scanner is available, scan `apextrace:local` and record the result. None of
these container checks has been executed yet.
