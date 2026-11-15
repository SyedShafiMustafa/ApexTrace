"""FastAPI dependencies for the read-only API.

Services receive the request-scoped SQLAlchemy session through the existing
``get_db_session`` dependency, so a request opens one session and closes it
without committing.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends
from sqlalchemy.orm import Session

from apextrace.core.config import get_settings
from apextrace.db.database import get_db_session
from apextrace.services.catalog_service import CatalogService
from apextrace.services.corner_metadata import CIRCUIT_RESOURCE_DIR, CornerSnapshotStore
from apextrace.services.corners_service import CornerService
from apextrace.services.session_service import SessionService
from apextrace.services.telemetry_service import TelemetryService
from apextrace.storage.telemetry_store import TelemetryStore

DbSession = Annotated[Session, Depends(get_db_session)]


def get_catalog_service(session: DbSession) -> CatalogService:
    """Provide a catalogue service bound to the request's session."""

    return CatalogService(session)


def get_session_service(session: DbSession) -> SessionService:
    """Provide a session service bound to the request's session."""

    return SessionService(session)


def get_store() -> TelemetryStore:
    """Provide read access to the configured telemetry directory."""

    return TelemetryStore(get_settings().telemetry_data_dir)


def get_telemetry_service(session: DbSession, store: StoreDep) -> TelemetryService:
    """Provide a telemetry service bound to the request's session and store."""

    return TelemetryService(session, store)


CatalogServiceDep = Annotated[CatalogService, Depends(get_catalog_service)]
SessionServiceDep = Annotated[SessionService, Depends(get_session_service)]
StoreDep = Annotated[TelemetryStore, Depends(get_store)]
TelemetryServiceDep = Annotated[TelemetryService, Depends(get_telemetry_service)]


def get_corner_metadata_store() -> CornerSnapshotStore:
    """Provide the offline corner-marker snapshots shipped with the package."""

    return CornerSnapshotStore(CIRCUIT_RESOURCE_DIR)


def get_corner_service(
    session: DbSession,
    store: StoreDep,
    snapshots: Annotated[CornerSnapshotStore, Depends(get_corner_metadata_store)],
) -> CornerService:
    """Provide a corner service bound to the request's session, store and snapshots."""

    return CornerService(session, store, snapshots)


CornerMetadataDep = Annotated[CornerSnapshotStore, Depends(get_corner_metadata_store)]
CornerServiceDep = Annotated[CornerService, Depends(get_corner_service)]
