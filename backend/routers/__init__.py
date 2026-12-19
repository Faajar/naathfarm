"""Router registry exposing all HTTP and WebSocket routers in deterministic order."""

from __future__ import annotations

from backend.routers import (
    accounts,
    admin,
    auth,
    billing,
    fleet,
    game_settings,
    games,
    pages,
    profiles,
    proxies,
    remote,
    scripts,
    system,
    trade,
    vaults,
)
from backend import websocket

ALL_ROUTERS = (
    pages.router,
    accounts.router,
    auth.router,
    admin.router,
    billing.router,
    games.router,
    vaults.router,
    scripts.router,
    profiles.router,
    proxies.router,
    game_settings.router,
    fleet.router,
    trade.router,
    remote.router,
    system.router,
    websocket.router,
)
