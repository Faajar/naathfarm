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


def _build_ws_snapshot(user_id: int) -> tuple[bool, dict | None]:
    with db.connection_scope():
        fresh_user = db.get_user_by_id(user_id)
        if not fresh_user or fresh_user.get("is_banned"):
            return False, None
        return True, build_state_snapshot(fresh_user)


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
            ok, snapshot = await asyncio.to_thread(_build_ws_snapshot, int(user["id"]))
            if not ok or snapshot is None:
                await ws.close(code=4403)
                return
            await ws.send_json(snapshot)
            await asyncio.sleep(1.0)
    except WebSocketDisconnect:
        return
    except Exception:
        logger.debug("WebSocket stream closed due to unexpected error", exc_info=True)
