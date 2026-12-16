"""Account import line parsing and decrypted cookie export service."""

from __future__ import annotations

from typing import Any

from fastapi import HTTPException

from backend.dependencies import check_account_access
from backend.runtime import get_runtime
import db


def parse_account_line(raw_line: str) -> tuple[str | None, str | None, str] | None:
    """Parse flexible formats: `cookie`, `usn:cookie`, `usn:pw:cookie`, or `usn|pw|cookie`.

    Returns `(explicit_label_or_None, password_or_None, cookie)` so cookie-only lines
    can resolve the real Roblox username.
    """
    line = raw_line.strip()
    if not line or line.startswith("#"):
        return None

    marker = "_|WARNING:"
    if marker in line:
        idx = line.index(marker)
        cookie = line[idx:].strip()
        prefix = line[:idx].rstrip(":|;,\t ")
        if not prefix:
            return None, None, cookie
        sep = ":" if ":" in prefix else ("|" if "|" in prefix else (";" if ";" in prefix else None))
        if sep:
            parts = prefix.split(sep, 1)
            label = parts[0].strip()
            pw = parts[1].strip() if len(parts) > 1 else ""
            return (label[:64] if label else None), (pw[:256] if pw else None), cookie
        label = prefix.strip()
        return (label[:64] if label else None), None, cookie

    sep = ":" if ":" in line else ("|" if "|" in line else (";" if ";" in line else None))
    if sep:
        parts = [p.strip() for p in line.split(sep) if p.strip()]
        if len(parts) == 1:
            return None, None, parts[0]
        if len(parts) == 2:
            return parts[0][:64], None, parts[1]
        pw = sep.join(parts[1:-1]).strip()
        return parts[0][:64], (pw[:256] if pw else None), parts[-1]

    if len(line) < 8:
        return None
    return None, None, line


def export_cookies_for_user(
    user: dict[str, Any],
    account_ids: list[int],
    export_format: str,
) -> dict[str, Any]:
    """Decrypt and format cookies strictly for accounts owned by the authenticated caller."""
    rt = get_runtime()
    fmt = "usn_pw_cookie" if export_format in ("usn_pw_cookie", "usn:pw:cookie") else "cookie"

    seen: set[int] = set()
    lines: list[str] = []
    missing_password = 0
    skipped = 0

    for raw_id in account_ids:
        aid = int(raw_id)
        if aid in seen:
            continue
        seen.add(aid)
        acc = db.get_account_with_secret(aid)
        if not acc:
            skipped += 1
            continue
        check_account_access(user, acc)
        enc_ck = str(acc.get("encrypted_cookie") or "")
        if not enc_ck or enc_ck == "REMOTE_MANAGED":
            skipped += 1
            continue
        try:
            cookie = rt.vault.decrypt(enc_ck).strip()
        except Exception:
            skipped += 1
            continue
        if not cookie:
            skipped += 1
            continue

        if fmt == "usn_pw_cookie":
            enc_pw = str(acc.get("encrypted_password") or "")
            pw = ""
            if enc_pw:
                try:
                    pw = rt.vault.decrypt(enc_pw).strip()
                except Exception:
                    pw = ""
            if not pw:
                missing_password += 1
            label = str(acc.get("label") or "").strip()
            lines.append(f"{label}:{pw}:{cookie}")
        else:
            lines.append(cookie)

    if not lines:
        raise HTTPException(
            status_code=400,
            detail="Tidak ada cookie valid yang bisa di-copy dari akun terpilih.",
        )

    return {
        "ok": True,
        "format": fmt,
        "count": len(lines),
        "missing_password": missing_password,
        "skipped": skipped,
        "text": "\n".join(lines),
    }
