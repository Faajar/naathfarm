"""Fleet launch, stop, and demo simulation routes."""

from __future__ import annotations

import random
from typing import Any

from fastapi import APIRouter, HTTPException, Request

from backend.dependencies import check_vault_access, require_owner, require_user
from backend.runtime import get_runtime
from backend.schemas.fleet import DemoSpawnRequest, FleetStartRequest
from config import detect_naath_engine_binary
import db

router = APIRouter(prefix="/api/fleet", tags=["fleet"])


@router.post("/start")
async def start_fleet(payload: FleetStartRequest, request: Request) -> dict[str, Any]:
    rt = get_runtime()
    user = require_user(request)
    uid = user["id"] if user["id"] > 0 else None
    accounts = db.list_accounts(user_id=uid)
    own_id_set = {a["id"] for a in accounts}

    if payload.account_ids:
        target_ids = [aid for aid in payload.account_ids if aid in own_id_set]
    elif payload.vault_id is not None:
        check_vault_access(user, db.get_vault(payload.vault_id))
        target_ids = [
            a["id"]
            for a in accounts
            if not a["is_spare"] and a.get("vault_id") == payload.vault_id
        ]
    else:
        target_ids = [
            a["id"]
            for a in accounts
            if not a["is_spare"]
            and (not payload.group_name or payload.group_name == "ALL" or a["group_name"] == payload.group_name)
        ]
    if not target_ids:
        raise HTTPException(status_code=400, detail="Tidak ada akun aktif (non-spare) untuk dijalankan.")

    is_owner = bool(user.get("is_owner"))
    if not is_owner and not payload.dry_run:
        if user.get("is_expired"):
            raise HTTPException(
                status_code=403,
                detail="Masa sewa tab kamu sudah berakhir. Hubungi Owner untuk perpanjang.",
            )
        max_tabs = int(user.get("max_tabs") or 0)
        if max_tabs <= 0:
            raise HTTPException(
                status_code=403,
                detail="Kuota tab kamu masih 0. Hubungi Owner untuk mengaktifkan paket tab.",
            )
        currently_active = sum(
            1 for a in accounts if a["status"] in ("running", "joining", "waiting") and a["id"] not in target_ids
        )
        allowed_new = max(0, max_tabs - currently_active)
        if allowed_new <= 0:
            raise HTTPException(
                status_code=403,
                detail=f"Kuota tab maksimal ({max_tabs} tabs) sudah terpakai semua.",
            )
        if len(target_ids) > allowed_new:
            target_ids = target_ids[:allowed_new]

    effective_target = payload.target if is_owner else ("remote" if rt.fleet.has_online_remote_node() else "local")

    try:
        if not payload.dry_run and effective_target == "naath-engine":
            return await rt.fleet.launch_naath_engine_fleet(target_ids, payload.profile_id)
        use_remote = not payload.dry_run and (
            effective_target == "remote"
            or (effective_target == "auto" and rt.fleet.has_online_remote_node())
        )
        if use_remote:
            return rt.fleet.enqueue_remote_launch(target_ids, payload.profile_id)
        if not payload.dry_run and effective_target == "auto" and detect_naath_engine_binary() is not None:
            return await rt.fleet.launch_naath_engine_fleet(target_ids, payload.profile_id)
        return await rt.fleet.launch_accounts(target_ids, payload.profile_id, dry_run=payload.dry_run)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/stop")
async def stop_fleet(request: Request) -> dict[str, Any]:
    rt = get_runtime()
    user = require_user(request)
    if user.get("is_owner"):
        if rt.fleet.has_online_remote_node() or rt.fleet._remote_account_ids:
            rt.fleet.enqueue_remote_stop(None)
        stopped = await rt.fleet.stop_all()
        return {"stopped": stopped}
    own_accounts = db.list_accounts(user_id=user["id"])
    stopped = 0
    for a in own_accounts:
        aid = a["id"]
        if aid in rt.fleet._remote_account_ids:
            rt.fleet.enqueue_remote_stop(aid)
        await rt.fleet.stop_account(aid, silent=True)
        stopped += 1
    return {"stopped": stopped}


@router.post("/demo")
async def spawn_demo_fleet(payload: DemoSpawnRequest, request: Request) -> dict[str, Any]:
    rt = get_runtime()
    require_owner(request)
    profiles = db.list_profiles()
    if not profiles:
        raise HTTPException(status_code=400, detail="Tidak ada profile.")
    profile_id = profiles[0]["id"]

    for acc in db.list_accounts():
        if acc["is_demo"]:
            await rt.fleet.stop_account(acc["id"], silent=True)
    db.delete_demo_accounts()

    new_ids: list[int] = []
    spare_count = max(2, payload.count // 12)
    prefix = random.choice(["naath_tab", "farm_bot", "afk_node"])

    for i in range(1, payload.count + 1):
        is_spare = i > (payload.count - spare_count)
        fake_cookie = f"DEMO-COOKIE-{i:04d}-{random.randint(10000, 99999)}"
        aid = db.add_account(
            label=f"{prefix}_{i:03d}" + ("_spare" if is_spare else ""),
            group_name=payload.group_name,
            encrypted_cookie=rt.vault.encrypt(fake_cookie),
            cookie_fp=rt.vault.fingerprint(fake_cookie),
            is_spare=is_spare,
            is_demo=True,
        )
        if not is_spare:
            new_ids.append(aid)

    rt.fleet.push_event(
        "info",
        f"Demo Fleet dibuat: {len(new_ids)} tab aktif + {spare_count} akun cadangan (simulasi aman tanpa cookie asli).",
    )
    if payload.auto_start:
        await rt.fleet.launch_accounts(new_ids, profile_id, dry_run=True)
    return {"created": payload.count, "started": len(new_ids), "spares": spare_count}


@router.delete("/demo")
async def clear_demo_fleet(request: Request) -> dict[str, Any]:
    rt = get_runtime()
    require_owner(request)
    for acc in db.list_accounts():
        if acc["is_demo"]:
            await rt.fleet.stop_account(acc["id"], silent=True)
    removed = db.delete_demo_accounts()
    rt.fleet.push_event("info", f"Menghapus {removed} akun demo.")
    return {"removed": removed}
