# Container Deployment

This is the production runbook for the read-only FastAPI service. It assumes the
existing `data/` directory is present and remains the source of truth; the image
never contains telemetry or the metadata database.

## Build and run

```bash
docker compose build
docker compose up -d
docker compose ps
```

The Compose service binds `./data` to `/app/data`. That directory is the
persistent volume and contains:

```
data/
  metadata.sqlite3
  metadata.sqlite3.round0.bak     frozen legacy backup (do not modify)
  telemetry/                      260 registered + 13 legacy Parquet files
  fastf1_cache/                   FastF1 raw-response cache
```

The container runs as uid/gid `10001` (`app`) and drops all Linux capabilities.
It does not need write access to serve the read-only API. Do not replace the bind
mount with a fresh named volume: that would hide the real dataset.

## Environment variables

| Variable | Purpose | Container default |
| --- | --- | --- |
| `APP_ENV` | Deployment label | `production` |
| `DATABASE_URL` | SQLAlchemy SQLite URL | `sqlite:////app/data/metadata.sqlite3` |
| `TELEMETRY_DATA_DIR` | Root of the Parquet tree | `/app/data/telemetry` |
| `FASTF1_CACHE_DIR` | FastF1 cache used by ingestion | `/app/data/fastf1_cache` |
| `CORS_ALLOW_ORIGINS` | JSON array of exact browser origins | the three approved origins |
| `LOG_LEVEL` | Application log level setting | `INFO` |

`CORS_ALLOW_ORIGINS` must be a JSON array, for example:

```bash
CORS_ALLOW_ORIGINS='["https://apextrace-omega.vercel.app"]'
```

Wildcards are rejected when settings are loaded, not silently accepted. The API
allows only `GET`, `HEAD` and `OPTIONS`, allows the `Accept` and `Content-Type`
request headers, and does not enable credentials. There is no authentication
architecture that would require them.

## Health and readiness

- `GET /api/v1/health` is a pure liveness check and performs no I/O.
- `GET /api/v1/health/ready` opens the metadata database, checks the telemetry
  directory and checks the packaged circuit snapshots.

The image `HEALTHCHECK` calls the readiness endpoint. A container with a missing
database, telemetry mount or circuit resource reports `degraded` and exits the
probe non-zero, so it is not treated as ready.

## Dependencies and packaging

`constraints.txt` pins every runtime and transitive dependency resolved in the
verified image. The Dockerfile installs with:

```bash
python -m pip install --constraint constraints.txt .
python -m pip check
```

The base image is pinned by digest in the Dockerfile. Development dependencies
(`pytest`, `httpx`, `ruff`, `mypy`) are not installed in the runtime image.
Circuit metadata is package data (`apextrace/resources/circuits/*.json`) and is
read through `importlib.resources`, so it does not depend on the current working
directory.

## Restart and persistence

```bash
docker compose restart api
```

The SQLite file and Parquet tree live on the host bind mount. A restart does not
copy, migrate or rewrite them. The API performs no writes, so the database hash
and every telemetry file should remain byte-identical after serving requests.
