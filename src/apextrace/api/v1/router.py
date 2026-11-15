from fastapi import APIRouter

from apextrace.api.v1.routes import catalog, corners, health, telemetry

api_router = APIRouter()
api_router.include_router(health.router, tags=["health"])
api_router.include_router(catalog.router, tags=["catalog"])
api_router.include_router(telemetry.router, tags=["telemetry"])
api_router.include_router(corners.router, tags=["corners"])
