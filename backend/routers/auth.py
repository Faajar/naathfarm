"""Authentication, registration, license key redemption, and owner key login routes."""

from __future__ import annotations

import hmac
from typing import Any

from fastapi import APIRouter, HTTPException, Request, Response

from backend.dependencies import get_current_user_optional, is_owner_request, require_user
from backend.runtime import OWNER_COOKIE_NAME, SESSION_COOKIE_NAME, get_runtime
from backend.schemas.auth import (
    AuthLoginPayload,
    AuthRegisterPayload,
    OwnerLoginPayload,
    RedeemKeyPayload,
)
from backend.services.auth_service import (
    GMAIL_RE,
    SESSION_MAX_AGE_SECONDS,
    USERNAME_RE,
    hash_password,
    is_cookie_secure,
    public_user,
    set_session_cookie,
    verify_password,
)
import db

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.get("/me")
async def get_auth_me(request: Request) -> dict[str, Any]:
    needs_setup = db.count_users() == 0
    user = get_current_user_optional(request)
    is_owner = bool(user and user.get("is_owner")) or is_owner_request(request)
    return {
        "needs_setup": needs_setup,
        "authenticated": user is not None,
        "user": public_user(user),
        "is_owner": is_owner,
        "role": "owner" if is_owner else ("member" if user else "guest"),
    }


@router.post("/setup-owner")
async def setup_owner_account(payload: AuthLoginPayload, response: Response) -> dict[str, Any]:
    rt = get_runtime()
    if db.count_users() > 0:
        raise HTTPException(status_code=400, detail="Akun Owner sudah pernah dibuat. Silakan login biasa.")
    uname = payload.username.strip()
    if not USERNAME_RE.match(uname):
        raise HTTPException(status_code=400, detail="Username 3–32 karakter (huruf, angka, _, ., -).")
    pw_hash = hash_password(payload.password)
    uid = db.create_user(uname, pw_hash, role="owner", max_tabs=99999, expires_at=None)
    db.claim_legacy_data_for_owner(uid)
    user = db.get_user_by_id(uid)
    assert user is not None
    set_session_cookie(response, user)
    rt.fleet.push_event("success", f"Akun Owner '{uname}' berhasil dibuat!")
    return {"ok": True, "user": public_user(user), "is_owner": True}


@router.post("/register")
async def register_member(payload: AuthRegisterPayload, response: Response) -> dict[str, Any]:
    rt = get_runtime()
    if db.count_users() == 0:
        raise HTTPException(status_code=400, detail="Owner belum dibuat — buat akun Owner terlebih dahulu.")
    uname = payload.username.strip()
    email = payload.email.strip().lower()
    if not USERNAME_RE.match(uname):
        raise HTTPException(status_code=400, detail="Username 3–32 karakter (huruf, angka, _, ., -).")
    if not GMAIL_RE.match(email):
        raise HTTPException(status_code=400, detail="Gunakan alamat Gmail (@gmail.com) yang valid.")
    if db.get_user_by_username(uname):
        raise HTTPException(status_code=400, detail="Username sudah dipakai.")
    if db.get_user_by_email(email):
        raise HTTPException(status_code=400, detail="Gmail sudah terdaftar.")
    pw_hash = hash_password(payload.password)
    uid = db.create_user(uname, pw_hash, role="member", max_tabs=0, expires_at=None, email=email)
    redeemed = None
    if payload.license_key.strip():
        try:
            redeemed = db.redeem_license_key(uid, payload.license_key.strip())
        except ValueError as exc:
            user = db.get_user_by_id(uid)
            assert user is not None
            set_session_cookie(response, user)
            return {"ok": True, "user": public_user(user), "is_owner": False, "key_warning": str(exc)}
    user = db.get_user_by_id(uid)
    assert user is not None
    set_session_cookie(response, user)
    rt.fleet.push_event("info", f"Customer baru '{uname}' ({email}) mendaftar.")
    return {"ok": True, "user": public_user(user), "is_owner": False, "redeemed": redeemed}


@router.post("/login")
async def login_user(payload: AuthLoginPayload, response: Response) -> dict[str, Any]:
    user = db.get_user_by_login(payload.username.strip())
    if not user or not verify_password(payload.password, user["password_hash"]):
        raise HTTPException(status_code=401, detail="Username/Gmail atau password salah.")
    if user.get("is_banned"):
        raise HTTPException(status_code=403, detail="Akun ini sedang dinonaktifkan oleh Owner.")
    set_session_cookie(response, user)
    return {"ok": True, "user": public_user(user), "is_owner": user["is_owner"]}


@router.post("/logout")
async def logout_user(response: Response) -> dict[str, Any]:
    response.delete_cookie(key=SESSION_COOKIE_NAME, path="/")
    response.delete_cookie(key=OWNER_COOKIE_NAME, path="/")
    return {"ok": True}


@router.post("/redeem")
async def redeem_key_api(payload: RedeemKeyPayload, request: Request) -> dict[str, Any]:
    rt = get_runtime()
    user = require_user(request)
    if user["id"] <= 0:
        raise HTTPException(status_code=400, detail="Akun Owner sudah unlimited.")
    try:
        res = db.redeem_license_key(user["id"], payload.code)
        rt.fleet.push_event(
            "success",
            f"User '{user['username']}' redeem key +{res['added_tabs']} tabs ({res['duration_days']} hari).",
        )
        return {"ok": True, **res, "user": public_user(db.get_user_by_id(user["id"]))}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/owner-login")
async def owner_login(payload: OwnerLoginPayload, response: Response) -> dict[str, Any]:
    rt = get_runtime()
    if not hmac.compare_digest(payload.owner_key.strip(), rt.owner_key):
        raise HTTPException(status_code=403, detail="Owner Key salah.")
    response.set_cookie(
        key=OWNER_COOKIE_NAME,
        value=rt.owner_session_token,
        httponly=True,
        samesite="lax",
        secure=is_cookie_secure(),
        max_age=SESSION_MAX_AGE_SECONDS,
        path="/",
    )
    return {"ok": True, "is_owner": True, "role": "owner"}


@router.post("/owner-logout")
async def owner_logout(response: Response) -> dict[str, Any]:
    response.delete_cookie(key=OWNER_COOKIE_NAME, path="/")
    response.delete_cookie(key=SESSION_COOKIE_NAME, path="/")
    return {"ok": True, "is_owner": False, "role": "guest"}
