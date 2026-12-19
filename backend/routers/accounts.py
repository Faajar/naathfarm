"""Account CRUD, bulk import, cookie export, cookie health check, and single-tab control routes."""

from __future__ import annotations

import asyncio
import re
from typing import Any

from fastapi import APIRouter, HTTPException, Request

from backend.dependencies import (
    check_account_access,
    check_place_access,
    check_vault_access,
    enforce_member_tab_quota,
    require_user,
)
from backend.runtime import get_runtime
from backend.schemas.accounts import (
    AccountBulkImport,
    AccountCookieExport,
    AccountCreate,
    AccountPatch,
    CookieCheckRequest,
)
from backend.services.account_service import export_cookies_for_user, parse_account_line
from config import detect_naath_engine_binary, detect_rove_binary
import db
from worker import resolve_roblox_username_from_cookie

router = APIRouter(prefix="/api/accounts", tags=["accounts"])


@router.post("")
async def create_account(payload: AccountCreate, request: Request) -> dict[str, Any]:
    rt = get_runtime()
    user = require_user(request)
    uid = user["id"] if user["id"] > 0 else None
    if payload.vault_id is not None:
        check_vault_access(user, db.get_vault(payload.vault_id))
    fp = rt.vault.fingerprint(payload.cookie)
    dup = next(
        (
            a
            for a in db.list_accounts(user_id=uid)
            if a.get("cookie_fp") == fp and a.get("vault_id") == payload.vault_id
        ),
        None,
    )
    if dup is not None:
        raise HTTPException(
            status_code=409,
            detail=f"Akun ini ({dup['label']}) sudah ada di folder ini (cookie duplikat).",
        )
    label = payload.label.strip()
    resolved_uid = None
    if not label or re.match(r"^acc_\d+$", label, re.IGNORECASE):
        uname, r_uid = await asyncio.to_thread(resolve_roblox_username_from_cookie, payload.cookie)
        if uname:
            label = uname
            resolved_uid = r_uid
    enc = rt.vault.encrypt(payload.cookie)
    enc_pw = rt.vault.encrypt(payload.password.strip()) if payload.password.strip() else ""
    aid = db.add_account(
        label=label or f"user_{fp[:6]}",
        group_name=payload.group_name.strip() or "Default",
        encrypted_cookie=enc,
        encrypted_password=enc_pw,
        cookie_fp=fp,
        is_spare=payload.is_spare,
        vault_id=payload.vault_id,
        user_id=uid,
    )
    if resolved_uid:
        db.update_telemetry(aid, primary_metric=f"@{label} (UID {resolved_uid})", activity="Cookie Valid")
    rt.fleet.push_event("info", f"Account '{label}' added.", aid)
    return {"id": aid, "label": label, "cookie_fp": fp}


@router.post("/bulk")
async def bulk_import_accounts(payload: AccountBulkImport, request: Request) -> dict[str, Any]:
    rt = get_runtime()
    user = require_user(request)
    uid = user["id"] if user["id"] > 0 else None
    if payload.vault_id is not None:
        check_vault_access(user, db.get_vault(payload.vault_id))

    existing_fps = {
        a.get("cookie_fp")
        for a in db.list_accounts(user_id=uid)
        if a.get("vault_id") == payload.vault_id and a.get("cookie_fp")
    }
    seen_batch_fps: set[str] = set()
    parsed_rows: list[tuple[str | None, str | None, str, str]] = []
    skipped_duplicates = 0
    for raw in payload.raw_lines.splitlines():
        parsed = parse_account_line(raw)
        if not parsed:
            continue
        label, password, cookie = parsed
        if len(cookie) < 5:
            continue
        fp = rt.vault.fingerprint(cookie)
        if fp in existing_fps or fp in seen_batch_fps:
            skipped_duplicates += 1
            continue
        seen_batch_fps.add(fp)
        parsed_rows.append((label, password, cookie, fp))

    if not parsed_rows:
        if skipped_duplicates > 0:
            return {
                "added": 0,
                "skipped_duplicates": skipped_duplicates,
                "resolved_usernames": 0,
                "saved_passwords": 0,
            }
        raise HTTPException(status_code=400, detail="No valid cookie lines found.")

    sem = asyncio.Semaphore(16)

    async def _resolve_row(
        label: str | None,
        password: str | None,
        cookie: str,
        fp: str,
    ) -> tuple[str, str | None, str, str, int | None, bool]:
        if label:
            return label, password, cookie, fp, None, False
        async with sem:
            uname, r_uid = await asyncio.to_thread(resolve_roblox_username_from_cookie, cookie)
        if uname:
            return uname, password, cookie, fp, r_uid, True
        return f"user_{fp[:6]}", password, cookie, fp, None, False

    resolved = await asyncio.gather(*(_resolve_row(lbl, pw, ck, fp) for lbl, pw, ck, fp in parsed_rows))

    added = 0
    resolved_names = 0
    saved_passwords = 0
    for label, password, cookie, fp, r_uid, was_valid in resolved:
        enc = rt.vault.encrypt(cookie)
        enc_pw = rt.vault.encrypt(password) if password else ""
        if enc_pw:
            saved_passwords += 1
        aid = db.add_account(
            label=label,
            group_name=payload.group_name.strip() or "Default",
            encrypted_cookie=enc,
            encrypted_password=enc_pw,
            cookie_fp=fp,
            is_spare=payload.is_spare,
            vault_id=payload.vault_id,
            user_id=uid,
        )
        if was_valid and r_uid:
            resolved_names += 1
            db.update_telemetry(aid, primary_metric=f"@{label} (UID {r_uid})", activity="Cookie Valid")
        added += 1

    dup_msg = f" · {skipped_duplicates} duplikat dilewati" if skipped_duplicates else ""
    rt.fleet.push_event("success", f"Imported {added} accounts ({resolved_names} Roblox usernames resolved){dup_msg}.")
    return {
        "added": added,
        "skipped_duplicates": skipped_duplicates,
        "resolved_usernames": resolved_names,
        "saved_passwords": saved_passwords,
    }


@router.post("/export-cookies")
async def export_account_cookies(payload: AccountCookieExport, request: Request) -> dict[str, Any]:
    user = require_user(request)
    return export_cookies_for_user(user, payload.account_ids, payload.format)


@router.post("/check")
async def check_vault_cookies(
    request: Request,
    payload: CookieCheckRequest | None = None,
) -> dict[str, Any]:
    rt = get_runtime()
    user = require_user(request)
    uid = user["id"] if user["id"] > 0 else None
    vid = payload.vault_id if payload else None
    if vid is not None:
        check_vault_access(user, db.get_vault(vid))
    return await rt.fleet.check_all_cookies(vault_id=vid, user_id=uid)


@router.delete("/issues")
async def remove_issue_accounts(request: Request, vault_id: int | None = None) -> dict[str, Any]:
    rt = get_runtime()
    user = require_user(request)
    uid = user["id"] if user["id"] > 0 else None
    removed = 0
    for acc in db.list_accounts(user_id=uid):
        if acc["status"] == "issue" and (vault_id is None or acc.get("vault_id") == vault_id):
            await rt.fleet.stop_account(acc["id"], silent=True)
            if db.delete_account(acc["id"]):
                removed += 1
    rt.fleet.push_event("info", f"Menghapus {removed} akun bermasalah dari Folder.")
    return {"removed": removed}


@router.patch("/{account_id}")
async def patch_account(account_id: int, payload: AccountPatch, request: Request) -> dict[str, Any]:
    user = require_user(request)
    check_account_access(user, db.get_account_with_secret(account_id))
    ok = False
    if payload.vault_id is not None:
        check_vault_access(user, db.get_vault(payload.vault_id))
        ok = db.move_account_to_vault(account_id, payload.vault_id) or ok
    if payload.label is not None or payload.group_name is not None or payload.is_spare is not None:
        ok = (
            db.update_account_meta(
                account_id,
                label=payload.label.strip() if payload.label else None,
                group_name=payload.group_name.strip() if payload.group_name else None,
                is_spare=payload.is_spare,
            )
            or ok
        )
    if not ok:
        raise HTTPException(status_code=404, detail="Akun tidak ditemukan")
    return {"ok": True}


@router.delete("/{account_id}")
async def remove_account(account_id: int, request: Request) -> dict[str, Any]:
    rt = get_runtime()
    user = require_user(request)
    check_account_access(user, db.get_account_with_secret(account_id))
    await rt.fleet.stop_account(account_id, silent=True)
    ok = db.delete_account(account_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Akun tidak ditemukan")
    return {"ok": True}


@router.post("/{account_id}/stop")
async def stop_single_account(account_id: int, request: Request) -> dict[str, Any]:
    rt = get_runtime()
    user = require_user(request)
    check_account_access(user, db.get_account_with_secret(account_id))
    if account_id in rt.fleet._remote_account_ids or rt.fleet.has_online_remote_node():
        rt.fleet.enqueue_remote_stop(account_id)
    await rt.fleet.stop_account(account_id)
    return {"ok": True}


@router.post("/{account_id}/restart")
async def restart_single_account(account_id: int, request: Request) -> dict[str, Any]:
    rt = get_runtime()
    user = require_user(request)
    acc = check_account_access(user, db.get_account_with_secret(account_id))
    is_owner = bool(user.get("is_owner"))
    if not is_owner:
        enforce_member_tab_quota(user, db.list_accounts(user_id=user["id"]), {account_id})
    profile_id = db.resolve_account_profile_id(acc)
    if not profile_id:
        raise HTTPException(status_code=400, detail="Belum ada Launch Profile.")
    prof = db.get_profile(profile_id)
    if prof:
        check_place_access(user, prof.get("place_id"))
    dry_run = bool(acc.get("is_demo"))
    if not dry_run and rt.fleet.has_online_remote_node() and (
        not is_owner or account_id in rt.fleet._remote_account_ids or detect_rove_binary() is None
    ):
        rt.fleet.enqueue_remote_stop(account_id)
        rt.fleet.enqueue_remote_launch([account_id], profile_id)
        return {"ok": True, "target": "remote"}
    if (
        not dry_run
        and (account_id in rt.fleet._naath_account_ids or detect_rove_binary() is None)
        and detect_naath_engine_binary() is not None
    ):
        await rt.fleet.launch_naath_engine_fleet([account_id], profile_id)
        return {"ok": True, "target": "naath-engine"}
    if not dry_run and detect_rove_binary() is None:
        raise HTTPException(
            status_code=400,
            detail="Binary worker lokal belum tersedia & belum ada VPS Worker online.",
        )
    await rt.fleet.start_single(account_id, profile_id, dry_run=dry_run)
    rt.fleet.push_event("info", f"Restart tab {acc['label']}.", account_id)
    return {"ok": True, "target": "local"}


@router.get("/{account_id}/logs")
async def get_account_logs(account_id: int, request: Request) -> dict[str, Any]:
    rt = get_runtime()
    user = require_user(request)
    acc = check_account_access(user, db.get_account_with_secret(account_id))
    return {
        "account_id": account_id,
        "label": acc["label"],
        "status": acc["status"],
        "last_error": acc["last_error"],
        "logs": rt.fleet.get_logs(account_id),
    }
