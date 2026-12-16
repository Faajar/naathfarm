"""Centralized FastAPI exception handlers preserving NaathFarm JSON error contracts."""

from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from backend.logging_config import get_logger

logger = get_logger("exceptions")


def register_exception_handlers(app: FastAPI) -> None:
    """Attach safe fallback exception handler without altering FastAPI HTTPException responses."""

    @app.exception_handler(Exception)
    async def _unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled error on %s %s", request.method, request.url.path)
        return JSONResponse(
            status_code=500,
            content={"detail": f"Internal server error: {exc}"},
        )
