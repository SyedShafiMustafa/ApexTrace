from fastapi import APIRouter
from fastapi.responses import JSONResponse
from sqlalchemy import text

from apextrace.api.dependencies import CornerMetadataDep, DbSession, StoreDep
from apextrace.core.config import get_settings
from apextrace.db import migrations
from apextrace.schemas.health import HealthResponse, ReadinessCheck, ReadinessResponse

router = APIRouter()


@router.get(
    "/health",
    summary="Application health check",
    response_model=HealthResponse,
    responses={200: {"description": "Application is running and able to serve requests."}},
)
def health_check() -> HealthResponse:
    """Report application liveness.

    This endpoint intentionally performs no I/O so it can be used as a cheap
    liveness probe. Use ``/health/ready`` when the probe must also prove that the
    metadata database, its schema revision, the telemetry volume and the packaged
    circuit snapshots are usable.
    """

    settings = get_settings()
    return HealthResponse(status="ok", service="apextrace", version=settings.app_version)


@router.get(
    "/health/ready",
    summary="Application readiness check",
    response_model=ReadinessResponse,
    responses={
        200: {"description": "Every dependency needed to serve data is available."},
        503: {
            "model": ReadinessResponse,
            "description": "At least one dependency is missing or unreadable.",
        },
    },
)
def readiness_check(
    session: DbSession,
    store: StoreDep,
    snapshots: CornerMetadataDep,
) -> JSONResponse:
    """Report whether the API can serve stored data right now.

    Liveness only proves the process is running. This endpoint opens the metadata
    database, checks its recorded Alembic revision, locates the mounted telemetry
    directory and checks that the packaged circuit snapshots are present, so a
    container probe fails when a volume is missing or migrations were never
    applied instead of reporting a healthy process that can only return errors.
    Details never include filesystem paths or SQL.
    """

    checks: list[ReadinessCheck] = []

    try:
        session.execute(text("select 1 from telemetry_datasets limit 1")).first()
    except Exception as exc:  # any database failure means "not ready"
        checks.append(
            ReadinessCheck(
                name="database",
                ready=False,
                detail=f"metadata database unavailable ({type(exc).__name__})",
            )
        )
    else:
        checks.append(
            ReadinessCheck(name="database", ready=True, detail="metadata database reachable")
        )

    try:
        head = migrations.head_revision()
    except Exception as exc:  # a broken or missing migrations package
        checks.append(
            ReadinessCheck(
                name="migrations",
                ready=False,
                detail=f"migration scripts unavailable ({type(exc).__name__})",
            )
        )
    else:
        recorded = migrations.current_revision(session)
        if head is not None and recorded == head:
            checks.append(
                ReadinessCheck(
                    name="migrations",
                    ready=True,
                    detail=f"metadata schema at revision {head}",
                )
            )
        elif recorded is None:
            checks.append(
                ReadinessCheck(
                    name="migrations",
                    ready=False,
                    detail=(
                        "no Alembic revision recorded; apply migrations or stamp the "
                        "existing baseline"
                    ),
                )
            )
        else:
            checks.append(
                ReadinessCheck(
                    name="migrations",
                    ready=False,
                    detail=f"metadata schema revision {recorded} does not match head {head}",
                )
            )

    telemetry_ready = store.root.is_dir()
    checks.append(
        ReadinessCheck(
            name="telemetry",
            ready=telemetry_ready,
            detail="telemetry directory available"
            if telemetry_ready
            else "telemetry directory missing",
        )
    )

    snapshots_ready = snapshots.root.is_dir() and any(snapshots.root.glob("*.json"))
    checks.append(
        ReadinessCheck(
            name="corner_snapshots",
            ready=snapshots_ready,
            detail=(
                "circuit snapshots available" if snapshots_ready else "circuit snapshots missing"
            ),
        )
    )

    settings = get_settings()
    ready = all(check.ready for check in checks)
    body = ReadinessResponse(
        status="ready" if ready else "degraded",
        service="apextrace",
        version=settings.app_version,
        checks=checks,
    )
    return JSONResponse(status_code=200 if ready else 503, content=body.model_dump())
