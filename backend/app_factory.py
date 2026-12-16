"""FastAPI application factory assembling lifespan, middleware, routers, and static files."""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from backend.exceptions import register_exception_handlers
from backend.logging_config import configure_logging
from backend.routers import ALL_ROUTERS
from backend.runtime import AppRuntime, init_runtime
import config


def create_app(*, force_reinit: bool = False) -> tuple[FastAPI, AppRuntime]:
    """Build and configure the NaathFarm FastAPI application instance."""
    configure_logging()
    rt = init_runtime(force_reinit=force_reinit)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        await rt.fleet.start_background_tasks()
        try:
            yield
        finally:
            await rt.trade_hub.shutdown()
            await rt.fleet.shutdown()

    application = FastAPI(title="NaathFarm", version="1.0.0", lifespan=lifespan)

    @application.middleware("http")
    async def _no_cache_static(request, call_next):
        resp = await call_next(request)
        if request.url.path == "/" or request.url.path.startswith("/static/"):
            resp.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
        return resp

    register_exception_handlers(application)
    application.mount("/static", StaticFiles(directory=config.STATIC_DIR), name="static")

    for router in ALL_ROUTERS:
        application.include_router(router)

    return application, rt
