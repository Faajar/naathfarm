"""Password hashing, HMAC session tokens, and user projection helpers."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import time
from typing import Any

from fastapi import Response

from backend.runtime import SESSION_COOKIE_NAME, get_runtime
import db

USERNAME_RE = re.compile(r"^[A-Za-z0-9_.-]{3,32}$")
GMAIL_RE = re.compile(r"^[A-Za-z0-9._%+-]{1,64}@(?:gmail|googlemail)\.com$", re.IGNORECASE)
SESSION_MAX_AGE_SECONDS = 86400 * 30
_SESSION_FUTURE_SKEW_SECONDS = 300


def is_cookie_secure() -> bool:
    """Return True when HTTPS-only `Secure` cookies are enabled via `NAATH_COOKIE_SECURE`."""
    return os.environ.get("NAATH_COOKIE_SECURE", "").strip().lower() in ("1", "true", "yes")


def hash_password(password: str) -> str:
    """Hash a plaintext password using PBKDF2-HMAC-SHA256 (200,000 iterations)."""
    salt = secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 200_000)
    return f"pbkdf2_sha256$200000${salt.hex()}${dk.hex()}"


def verify_password(password: str, stored: str) -> bool:
    """Verify a plaintext password against a stored PBKDF2 hash in constant time."""
    try:
        alg, iters_s, salt_hex, dk_hex = stored.split("$", 3)
        if alg != "pbkdf2_sha256":
            return False
        dk = hashlib.pbkdf2_hmac(
            "sha256",
            password.encode("utf-8"),
            bytes.fromhex(salt_hex),
            int(iters_s),
        )
        return hmac.compare_digest(dk.hex(), dk_hex)
    except Exception:
        return False


def create_session_token(user_id: int, role: str) -> str:
    """Mint an HMAC-SHA256 signed session cookie token."""
    rt = get_runtime()
    payload = json.dumps(
        {"uid": int(user_id), "role": role, "iat": int(time.time())},
        separators=(",", ":"),
    ).encode("utf-8")
    b64 = base64.urlsafe_b64encode(payload).decode("ascii").rstrip("=")
    sig = hmac.new(rt.session_secret.encode("utf-8"), b64.encode("ascii"), hashlib.sha256).hexdigest()
    return f"{b64}.{sig}"


def parse_session_token(token: str) -> dict[str, Any] | None:
    """Validate an HMAC session token and return the current DB user row if valid."""
    if not token or "." not in token:
        return None
    rt = get_runtime()
    try:
        b64, sig = token.split(".", 1)
        expected = hmac.new(
            rt.session_secret.encode("utf-8"), b64.encode("ascii"), hashlib.sha256
        ).hexdigest()
        if not hmac.compare_digest(sig, expected):
            return None
        pad = "=" * (-len(b64) % 4)
        data = json.loads(base64.urlsafe_b64decode(b64 + pad).decode("utf-8"))
        uid = int(data.get("uid") or 0)
        if uid <= 0:
            return None
        iat = data.get("iat")
        if iat is not None:
            now = int(time.time())
            iat_int = int(iat)
            if (now - iat_int) > SESSION_MAX_AGE_SECONDS or (iat_int - now) > _SESSION_FUTURE_SKEW_SECONDS:
                return None
        return db.get_user_by_id(uid)
    except Exception:
        return None


def public_user(user: dict[str, Any] | None) -> dict[str, Any] | None:
    """Strip password hashes and internal columns before returning user metadata."""
    if not user:
        return None
    return {
        "id": user["id"],
        "username": user["username"],
        "email": user.get("email") or "",
        "role": user["role"],
        "is_owner": user["is_owner"],
        "max_tabs": user["max_tabs"],
        "expires_at": user["expires_at"],
        "balance_idr": int(user.get("balance_idr") or 0),
        "is_expired": user["is_expired"],
        "is_banned": user["is_banned"],
    }


def set_session_cookie(response: Response, user: dict[str, Any]) -> None:
    """Attach an HTTP-only session cookie for the authenticated user."""
    tok = create_session_token(user["id"], user["role"])
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=tok,
        httponly=True,
        samesite="lax",
        secure=is_cookie_secure(),
        max_age=SESSION_MAX_AGE_SECONDS,
        path="/",
    )
