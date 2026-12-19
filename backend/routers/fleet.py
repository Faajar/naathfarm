"""Fleet launch, stop, and demo simulation routes."""

from __future__ import annotations

import random
from typing import Any

from fastapi import APIRouter, HTTPException, Request

from backend.dependencies import (
    check_place_access,
    check_vault_access,
    enforce_member_tab_quota,
    require_owner,
    require_user,
)
from backend.runtime import get_runtime
from backend.schemas.fleet import DemoSpawnRequest, FleetStartRequest
from config import detect_naath_engine_binary
import db

router = APIRouter(prefix="/api/fleet", tags=["fleet"])


@router.post("/start")
async def start_fleet(payload: FleetStartRequest, request: Request) -> dict[str, Any]:
    rt = get_runtime()
    user = require_user(request)
    prof = db.get_profile(payload.profile_id)
    if prof:
        check_place_access(user, prof.get("place_id"))
    uid = user["id"] if user["id"] > 0 else None
    accounts = db.list_accounts(user_id=uid)
    own_id_set = {a["id"] for a in accounts}

    skipped_flagged = 0
    if payload.account_ids:
        target_ids = [aid for aid in payload.account_ids if aid in own_id_set]
    elif payload.vault_id is not None:
        check_vault_access(user, db.get_vault(payload.vault_id))
        candidates = [
            a
            for a in accounts
            if not a["is_spare"] and a.get("vault_id") == payload.vault_id
        ]
        if payload.include_flagged:
            target_ids = [a["id"] for a in candidates]
        else:
            target_ids = [a["id"] for a in candidates if str(a.get("status") or "").lower() != "issue"]
            skipped_flagged = len(candidates) - len(target_ids)
    else:
        candidates = [
            a
            for a in accounts
            if not a["is_spare"]
            and (not payload.group_name or payload.group_name == "ALL" or a["group_name"] == payload.group_name)
        ]
        if payload.include_flagged:
            target_ids = [a["id"] for a in candidates]
        else:
            target_ids = [a["id"] for a in candidates if str(a.get("status") or "").lower() != "issue"]
            skipped_flagged = len(candidates) - len(target_ids)

    if not target_ids:
        if skipped_flagged > 0:
            raise HTTPException(
                status_code=400,
                detail=f"Semua {skipped_flagged} akun berstatus Flagged/Issue sehingga dilewati (hemat proxy). Klik Start per-akun kalau mau coba manual.",
            )
        raise HTTPException(status_code=400, detail="Tidak ada akun aktif (non-spare) untuk dijalankan.")

    is_owner = bool(user.get("is_owner"))
    if not is_owner and not payload.dry_run:
        allowed_new = enforce_member_tab_quota(user, accounts, set(target_ids))
        if len(target_ids) > allowed_new:
            target_ids = target_ids[:allowed_new]

    effective_target = payload.target if is_owner else ("remote" if rt.fleet.has_online_remote_node() else "local")
    acc_by_id = {a["id"]: a for a in accounts}

    # Resolve each account's effective profile from its Folder's Game (so switching Folder Game never requires manually switching Launch Profile).
    # Universal/Any-Game folders fall back cleanly to payload.profile_id.
    grouped_ids: dict[int, list[int]] = {}
    for aid in target_ids:
        eff_prof_id = db.resolve_account_profile_id(
            acc_by_id.get(aid), fallback_profile_id=payload.profile_id
        ) or payload.profile_id
        grouped_ids.setdefault(int(eff_prof_id), []).append(aid)

    for eff_prof_id in grouped_ids:
        eff_prof = db.get_profile(eff_prof_id)
        if eff_prof:
            check_place_access(user, eff_prof.get("place_id"))

    try:
        total_queued = 0
        total_started = 0
        last_res: dict[str, Any] = {}
        for eff_prof_id, ids_batch in grouped_ids.items():
            if not payload.dry_run and effective_target == "naath-engine":
                res = await rt.fleet.launch_naath_engine_fleet(ids_batch, eff_prof_id)
            else:
                use_remote = not payload.dry_run and (
                    effective_target == "remote"
                    or (effective_target == "auto" and rt.fleet.has_online_remote_node())
                )
                if use_remote:
                    res = rt.fleet.enqueue_remote_launch(ids_batch, eff_prof_id)
                elif not payload.dry_run and effective_target == "auto" and detect_naath_engine_binary() is not None:
                    res = await rt.fleet.launch_naath_engine_fleet(ids_batch, eff_prof_id)
                else:
                    res = await rt.fleet.launch_accounts(ids_batch, eff_prof_id, dry_run=payload.dry_run)
            last_res = res
            total_queued += int(res.get("queued", len(ids_batch)))
            total_started += int(res.get("started", res.get("queued", len(ids_batch))))
        merged_res = {
            **last_res,
            "queued": total_queued,
            "started": total_started,
            "profiles_used": list(grouped_ids.keys()),
            "skipped_flagged": skipped_flagged,
        }
        if skipped_flagged > 0:
            rt.fleet.push_event(
                "info",
                f"Start Folder/Fleet: melewati {skipped_flagged} akun Flagged/Issue agar tidak ikut rejoin.",
            )
        return merged_res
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
