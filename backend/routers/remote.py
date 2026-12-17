"""Remote VPS/Colab node heartbeat, TrackStats push, and local/remote hot-reload routes."""

from __future__ import annotations

import asyncio
from typing import Any

from fastapi import APIRouter, Header, Request
from fastapi.responses import PlainTextResponse

from backend.dependencies import require_owner, verify_ingest_token, verify_internal_hot_auth
from backend.runtime import get_runtime
from backend.schemas.remote import RemotePushPayload
from backend.services.hot_reload_service import build_hot_pull_payload, compute_hot_check
from backend.services.remote_service import apply_remote_tabs
from config import ROVE_LINUX_URL, ROVE_RELEASE_TAG

router = APIRouter(tags=["remote"])


@router.get("/api/remote/info")
async def get_remote_bridge_info(request: Request) -> dict[str, Any]:
    rt = get_runtime()
    require_owner(request)
    return {
        "ingest_token": rt.fleet.ingest_token,
        "push_path": "/api/remote/push",
        "poll_path": "/api/remote/poll",
        "rove_release": ROVE_RELEASE_TAG,
        "rove_linux_url": ROVE_LINUX_URL,
        "online_nodes": rt.fleet.get_online_remote_nodes(),
        "failover_timeout_sec": int(rt.fleet._remote_node_dead_timeout),
        "pending_failover_count": len(rt.fleet._remote_pending_failover),
        "failover_migrations": rt.fleet._remote_failover_count,
    }


@router.post("/api/remote/rotate-token")
async def rotate_remote_ingest_token(request: Request) -> dict[str, Any]:
    rt = get_runtime()
    require_owner(request)
    new_tok = rt.rotate_ingest_token()
    rt.fleet.push_event("warn", "[Owner] Node Ingest Token di-rotate! Update NODE_TOKEN di VPS Worker kamu.")
    return {"ok": True, "ingest_token": new_tok}


@router.post("/api/remote/push")
async def push_remote_trackstats(
    payload: RemotePushPayload,
    x_ingest_token: str | None = Header(default=None),
) -> dict[str, Any]:
    verify_ingest_token(x_ingest_token)
    updated_ids = await asyncio.to_thread(apply_remote_tabs, payload)
    return {"ok": True, "updated": len(updated_ids)}


@router.post("/api/remote/poll")
async def poll_remote_node(
    payload: RemotePushPayload,
    x_ingest_token: str | None = Header(default=None),
) -> dict[str, Any]:
    rt = get_runtime()
    verify_ingest_token(x_ingest_token)
    updated_ids = await asyncio.to_thread(apply_remote_tabs, payload)
    commands = await asyncio.to_thread(
        rt.fleet.register_remote_heartbeat,
        node_name=payload.node_name,
        cpus=payload.cpus,
        ram_used_gb=payload.ram_used_gb,
        ram_total_gb=payload.ram_total_gb,
        active_tabs=payload.active_tabs,
    )
    return {"ok": True, "updated": len(updated_ids), "commands": commands}


@router.get("/api/internal/hot/check")
async def internal_hot_check(
    request: Request,
    script_id: int,
    user_id: int | None = None,
    vault_id: int | None = None,
    x_ingest_token: str | None = Header(default=None),
) -> dict[str, Any]:
    verify_internal_hot_auth(request, x_ingest_token)
    return await asyncio.to_thread(compute_hot_check, script_id=script_id, user_id=user_id, vault_id=vault_id)


@router.get("/api/internal/hot/pull")
async def internal_hot_pull(
    request: Request,
    script_id: int,
    user_id: int | None = None,
    vault_id: int | None = None,
    want: str = "both",
    x_ingest_token: str | None = Header(default=None),
) -> PlainTextResponse:
    verify_internal_hot_auth(request, x_ingest_token)
    body = await asyncio.to_thread(
        build_hot_pull_payload, script_id=script_id, user_id=user_id, vault_id=vault_id, want=want
    )
    return PlainTextResponse(body, media_type="text/plain; charset=utf-8")


@router.get("/api/remote/hot/check")
async def remote_hot_check(
    script_id: int,
    user_id: int | None = None,
    vault_id: int | None = None,
    x_ingest_token: str | None = Header(default=None),
) -> dict[str, Any]:
    verify_ingest_token(x_ingest_token)
    return await asyncio.to_thread(compute_hot_check, script_id=script_id, user_id=user_id, vault_id=vault_id)


@router.get("/api/remote/hot/pull")
async def remote_hot_pull(
    script_id: int,
    user_id: int | None = None,
    vault_id: int | None = None,
    want: str = "both",
    x_ingest_token: str | None = Header(default=None),
) -> PlainTextResponse:
    verify_ingest_token(x_ingest_token)
    body = await asyncio.to_thread(
        build_hot_pull_payload, script_id=script_id, user_id=user_id, vault_id=vault_id, want=want
    )
    return PlainTextResponse(body, media_type="text/plain; charset=utf-8")
