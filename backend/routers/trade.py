"""Auto-Trade Hub status, quiet server finder, banker resolver, and sweep control routes."""

from __future__ import annotations

import asyncio
from typing import Any

from fastapi import APIRouter, HTTPException, Request

from backend.dependencies import (
    check_account_access,
    check_place_access,
    check_vault_access,
    enforce_member_tab_quota,
    is_owner_only_place,
    require_user,
)
from backend.runtime import get_runtime
from backend.schemas.trade import TradeSweepStartPayload
import db
from trade_hub import find_quiet_public_servers, resolve_roblox_bankers

router = APIRouter(prefix="/api/trade", tags=["trade"])


@router.get("/status")
async def get_trade_status(request: Request) -> dict[str, Any]:
    rt = get_runtime()
    user = require_user(request)
    st = rt.trade_hub.get_status(user["id"])
    if not user.get("is_owner"):
        st = {
            **st,
            "installed_places": [
                pid for pid in (st.get("installed_places") or []) if not is_owner_only_place(pid)
            ],
        }
    return st


@router.get("/quiet-server")
async def get_trade_quiet_server(
    request: Request,
    place_id: int = 127888232241302,
    count: int = 1,
) -> dict[str, Any]:
    user = require_user(request)
    check_place_access(user, place_id)
    want = max(1, min(50, int(count or 1)))
    srvs = await asyncio.to_thread(find_quiet_public_servers, int(place_id), want)
    if not srvs:
        raise HTTPException(
            status_code=404,
            detail="No quiet public server found right now. Try again or paste a Job ID.",
        )
    first = dict(srvs[0])
    first["servers"] = srvs
    return first


@router.get("/resolve-banker")
async def resolve_trade_banker_api(request: Request, q: str = "") -> dict[str, Any]:
    require_user(request)
    if not (q or "").strip():
        raise HTTPException(status_code=400, detail="Masukkan minimal 1 username atau User ID Roblox.")
    try:
        resolved = await asyncio.to_thread(resolve_roblox_bankers, [q])
        return {"bankers": resolved}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/start")
async def start_trade_sweep(payload: TradeSweepStartPayload, request: Request) -> dict[str, Any]:
    rt = get_runtime()
    user = require_user(request)
    check_place_access(user, payload.place_id)
    if user.get("is_expired") and not user.get("is_owner"):
        raise HTTPException(status_code=403, detail="Subscription expired. Please renew to run Auto-Trade.")

    raw_recs: list[int] = []
    if payload.receiver_account_ids:
        raw_recs.extend(int(x) for x in payload.receiver_account_ids)
    elif payload.receiver_account_id is not None:
        raw_recs.append(int(payload.receiver_account_id))

    rec_ids: list[int] = []
    seen_rec: set[int] = set()
    for rid in raw_recs:
        if rid > 0 and rid not in seen_rec:
            acc = check_account_access(user, db.get_account_with_secret(rid))
            seen_rec.add(acc["id"])
            rec_ids.append(acc["id"])

    ext_bankers = [str(x).strip() for x in (payload.external_bankers or []) if str(x).strip()]
    if not rec_ids and not ext_bankers:
        raise HTTPException(
            status_code=400,
            detail="Pilih minimal 1 akun Banker (Panel Account atau External Banker Username).",
        )

    rec_id_set = set(rec_ids)
    uid_scope = user["id"] if int(user.get("id") or 0) > 0 else None

    is_owner = bool(user.get("is_owner"))
    own_accounts = db.list_accounts(user_id=uid_scope)

    sender_ids: list[int] = []
    if payload.sender_account_ids:
        for sid in payload.sender_account_ids:
            acc = check_account_access(user, db.get_account_with_secret(int(sid)))
            if acc["id"] not in rec_id_set:
                sender_ids.append(acc["id"])
    else:
        if payload.vault_id is not None:
            check_vault_access(user, db.get_vault(payload.vault_id))
        game_vault_ids: set[int] | None = None
        if payload.vault_id is None:
            matched_game = next(
                (g for g in db.list_games(include_disabled=True) if int(g.get("place_id") or 0) == int(payload.place_id)),
                None,
            )
            if matched_game:
                game_vault_ids = {
                    int(v["id"])
                    for v in db.list_vaults(user_id=uid_scope)
                    if int(v.get("game_id") or 0) == int(matched_game["id"])
                }
        for a in own_accounts:
            if a["id"] in rec_id_set:
                continue
            if payload.vault_id is not None and a.get("vault_id") != payload.vault_id:
                continue
            if game_vault_ids is not None and int(a.get("vault_id") or 0) not in game_vault_ids:
                continue
            sender_ids.append(a["id"])

    if not sender_ids:
        raise HTTPException(
            status_code=400,
            detail="Minimal 1 akun Sender (selain Banker yang dipilih) diperlukan.",
        )

    effective_batch_size = max(1, min(10, int(payload.batch_size)))
    max_total_active_senders: int | None = None
    if not is_owner:
        allowed_new = enforce_member_tab_quota(user, own_accounts, rec_id_set | set(sender_ids))
        remaining_sender_slots = allowed_new - len(rec_ids)
        if remaining_sender_slots <= 0:
            raise HTTPException(
                status_code=403,
                detail=f"Sisa kuota tab ({allowed_new}) tidak cukup untuk {len(rec_ids)} Banker + minimal 1 Sender.",
            )
        max_total_active_senders = remaining_sender_slots
        effective_batch_size = min(effective_batch_size, remaining_sender_slots)
        if payload.resume_farming and len(sender_ids) > remaining_sender_slots:
            sender_ids = sender_ids[:remaining_sender_slots]

    farm_prof_id = payload.farm_profile_id
    if farm_prof_id is not None:
        chosen_prof = db.get_profile(farm_prof_id)
        if chosen_prof:
            check_place_access(user, chosen_prof.get("place_id"))
    elif payload.resume_farming:
        profs = [
            p
            for p in db.list_profiles()
            if is_owner or not is_owner_only_place(p.get("place_id"))
        ]
        matched = next((p for p in profs if int(p.get("place_id") or 0) == int(payload.place_id)), None)
        if matched:
            farm_prof_id = matched["id"]
        elif profs:
            farm_prof_id = profs[0]["id"]

    try:
        return await rt.trade_hub.start_sweep(
            user_id=user["id"],
            receiver_account_ids=rec_ids,
            external_bankers=ext_bankers,
            sender_account_ids=sender_ids,
            place_id=payload.place_id,
            farm_profile_id=farm_prof_id,
            filters=payload.filters,
            batch_size=effective_batch_size,
            max_total_active_senders=max_total_active_senders,
            manual_job_id=payload.manual_job_id,
            resume_farming=payload.resume_farming,
            receiver_script_id=payload.receiver_script_id if is_owner else None,
            sender_script_id=payload.sender_script_id if is_owner else None,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/stop")
async def stop_trade_sweep(request: Request) -> dict[str, Any]:
    rt = get_runtime()
    user = require_user(request)
    return await rt.trade_hub.stop_sweep(user["id"])
