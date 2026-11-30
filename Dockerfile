# Pinned to the python:3.11-slim multi-architecture index resolved on 2026-11-16
# (Python 3.11.18, Debian trixie). Update the digest deliberately, then rebuild
# and repeat the Step 4 acceptance checks.
FROM python:3.11-slim@sha256:07d4824036af339fa1b6ef769cc99d9c10a141769538b52b3b597c84f7a7b535

# Absolute defaults keep the process independent of the working directory: the
# same image serves a mounted volume and, without one, an empty data directory.
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    APP_ENV=production \
    DATABASE_URL=sqlite:////app/data/metadata.sqlite3 \
    TELEMETRY_DATA_DIR=/app/data/telemetry \
    FASTF1_CACHE_DIR=/app/data/fastf1_cache

WORKDIR /app

# Run as an unprivileged user; the image needs no root-owned runtime paths.
RUN groupadd --gid 10001 app \
    && useradd --uid 10001 --gid app --create-home --shell /usr/sbin/nologin app

COPY pyproject.toml README.md constraints.txt alembic.ini ./
COPY src ./src

# Runtime dependencies only: the dev extra (pytest, ruff, mypy, httpx) is not
# installed. constraints.txt fixes the versions that passed the Step 4 checks;
# `pip check` fails the build if the resolved set is inconsistent.
RUN python -m pip install --constraint constraints.txt . \
    && python -m pip check \
    # Proves the installed wheel can resolve alembic.ini's package-relative
    # script location; the build fails if migrations were not packaged.
    && alembic heads > /dev/null

# The data directory is normally a mounted volume. Creating it (and its
# subdirectories) in the image keeps the configured paths valid without a mount.
RUN mkdir -p /app/data/telemetry /app/data/fastf1_cache \
    && chown -R app:app /app/data

USER app

EXPOSE 8000

# Readiness, not liveness: the probe fails when the database, its migration
# revision, the telemetry volume or the packaged circuit snapshots are
# unavailable, so traffic is not routed to a container that can only return
# errors.
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import sys, urllib.request; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/api/v1/health/ready', timeout=3).status == 200 else 1)"

CMD ["uvicorn", "apextrace.main:app", "--host", "0.0.0.0", "--port", "8000"]
