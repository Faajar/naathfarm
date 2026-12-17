"""WebSocket `/ws` live state broadcaster."""

from __future__ import annotations

import asyncio

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from backend.logging_config import get_logger
from backend.runtime import SESSION_COOKIE_NAME
from backend.services.auth_service import parse_session_token
from backend.services.state_service import build_state_snapshot
import db

logger = get_logger("websocket")
router = APIRouter()


@router.websocket("/ws")
async def websocket_endpoint(ws: WebSocket) -> None:
    """Stream role-scoped live dashboard snapshots every second to authenticated clients."""
    tok = ws.cookies.get(SESSION_COOKIE_NAME, "")
    user = parse_session_token(tok)
    if not user or user.get("is_banned"):
        await ws.close(code=4401)
        return
    await ws.accept()
    try:
        while True:
            with db.connection_scope():
                fresh_user = db.get_user_by_id(user["id"])
                if not fresh_user or fresh_user.get("is_banned"):
                    await ws.close(code=4403)
                    return
                snapshot = build_state_snapshot(fresh_user)
            await ws.send_json(snapshot)
            await asyncio.sleep(1.0)
    except WebSocketDisconnect:
        return
    except Exception:
        logger.debug("WebSocket stream closed due to unexpected error", exc_info=True)
