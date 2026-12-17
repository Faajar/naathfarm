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
    async def _security_and_cache_headers(request, call_next):
        resp = await call_next(request)
        resp.headers.setdefault("X-Content-Type-Options", "nosniff")
        resp.headers.setdefault("X-Frame-Options", "DENY")
        resp.headers.setdefault("Referrer-Policy", "no-referrer")
        path = request.url.path
        if path == "/" or path.startswith("/static/"):
            resp.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
        elif path.startswith("/api/"):
            resp.headers.setdefault("Cache-Control", "no-store")
        return resp

    register_exception_handlers(application)
    application.mount("/static", StaticFiles(directory=config.STATIC_DIR), name="static")

    for router in ALL_ROUTERS:
        application.include_router(router)

    return application, rt
