"""NaathFarm — Single-Node Headless Roblox Fleet Dashboard (FastAPI + WebSocket).

Lightweight application entrypoint wiring the modular `backend` package while
preserving backward-compatible module attributes (`app`, `vault`, `fleet`,
`trade_hub`, `build_state_snapshot`, `INGEST_TOKEN`, etc.).
"""

from __future__ import annotations

import os

from backend.app_factory import create_app
from backend.runtime import OWNER_COOKIE_NAME, SESSION_COOKIE_NAME
from backend.services.account_service import parse_account_line
from backend.services.auth_service import (
    GMAIL_RE,
    USERNAME_RE,
    create_session_token,
    hash_password,
    parse_session_token,
    verify_password,
)
from backend.services.proxy_service import normalize_proxy_line
from backend.services.state_service import build_state_snapshot

app, _runtime = create_app()

# Backward-compatible module-level bindings for CLI tools, tests, and ASGI runners
vault = _runtime.vault
fleet = _runtime.fleet
trade_hub = _runtime.trade_hub
INGEST_TOKEN = _runtime.ingest_token
OWNER_KEY = _runtime.owner_key
SESSION_SECRET = _runtime.session_secret
OWNER_SESSION_TOKEN = _runtime.owner_session_token
LOCAL_PORT = _runtime.local_port

__all__ = [
    "app",
    "create_app",
    "vault",
    "fleet",
    "trade_hub",
    "INGEST_TOKEN",
    "OWNER_KEY",
    "SESSION_SECRET",
    "SESSION_COOKIE_NAME",
    "OWNER_COOKIE_NAME",
    "OWNER_SESSION_TOKEN",
    "LOCAL_PORT",
    "USERNAME_RE",
    "GMAIL_RE",
    "hash_password",
    "verify_password",
    "create_session_token",
    "parse_session_token",
    "build_state_snapshot",
    "parse_account_line",
    "normalize_proxy_line",
]

if __name__ == "__main__":
    import uvicorn

    host = os.environ.get("ROVE_PANEL_HOST", "127.0.0.1")
    port = int(os.environ.get("ROVE_PANEL_PORT", "8080"))
    uvicorn.run("app:app", host=host, port=port, reload=False)
