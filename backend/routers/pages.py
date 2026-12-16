"""Index HTML and live dashboard state snapshot routes."""

from __future__ import annotations

from fastapi import APIRouter, Request
from fastapi.responses import FileResponse

from backend.dependencies import require_user
from backend.services.state_service import build_state_snapshot
import config
import db

router = APIRouter()


@router.get("/")
async def index() -> FileResponse:
    return FileResponse(config.STATIC_DIR / "index.html")


@router.get("/api/state")
async def get_state(request: Request) -> dict:
    with db.connection_scope():
        user = require_user(request)
        return build_state_snapshot(user)
