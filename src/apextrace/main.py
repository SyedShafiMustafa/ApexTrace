from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from apextrace.api.errors import register_error_handlers
from apextrace.api.middleware import HeadMethodMiddleware
from apextrace.api.v1.router import api_router
from apextrace.core.config import get_settings


def create_app() -> FastAPI:
    settings = get_settings()
    application = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description="API-first Formula 1 telemetry analysis platform.",
    )
    register_error_handlers(application)
    # Routes only declare GET; broaden them to HEAD before CORS is layered on
    # top so the CORS response headers still reach HEAD and preflight requests.
    application.add_middleware(HeadMethodMiddleware)
    # The API is read-only, so the browser may only use the safe methods. No
    # credentials are allowed: there is no cookie or token session to protect.
    application.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.cors_allow_origins),
        allow_methods=["GET", "HEAD", "OPTIONS"],
        allow_headers=["Accept", "Content-Type"],
        allow_credentials=False,
        max_age=600,
    )
    application.include_router(api_router, prefix=settings.api_v1_prefix)
    return application


app = create_app()
