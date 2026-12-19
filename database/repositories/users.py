"""Multi-user authentication and license keys repository."""

from __future__ import annotations

import secrets
import time
from typing import Any

from database.connection import get_conn
from database.serializers import serialize_user_row


def count_users() -> int:
    with get_conn() as conn:
        return int(conn.execute("SELECT COUNT(*) FROM users").fetchone()[0])


def get_user_by_id(user_id: int) -> dict[str, Any] | None:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        return serialize_user_row(row)


def get_user_by_username(username: str) -> dict[str, Any] | None:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM users WHERE username = ? COLLATE NOCASE", (username.strip(),)).fetchone()
        return serialize_user_row(row)


def get_user_by_email(email: str) -> dict[str, Any] | None:
    norm = email.strip().lower()
    if not norm:
        return None
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM users WHERE email != '' AND LOWER(email) = ?", (norm,)).fetchone()
        return serialize_user_row(row)


def get_user_by_login(identifier: str) -> dict[str, Any] | None:
    ident = identifier.strip()
    if not ident:
        return None
    with get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM users WHERE username = ? COLLATE NOCASE OR (email != '' AND LOWER(email) = LOWER(?))",
            (ident, ident),
        ).fetchone()
        return serialize_user_row(row)


def create_user(
    username: str,
    password_hash: str,
    role: str = "member",
    max_tabs: int = 0,
    expires_at: float | None = None,
    email: str = "",
) -> int:
    now = time.time()
    norm_email = email.strip().lower()
    with get_conn() as conn:
        cur = conn.execute(
            """
            INSERT INTO users (username, email, password_hash, role, max_tabs, expires_at, is_banned, created_at)
            VALUES (?, ?, ?, ?, ?, ?, 0, ?)
            """,
            (username.strip(), norm_email, password_hash, role, int(max_tabs), expires_at, now),
        )
        uid = int(cur.lastrowid)
        if role == "member":
            apl = conn.execute("SELECT id FROM games WHERE enabled = 1 ORDER BY id ASC LIMIT 1").fetchone()
            gid = int(apl["id"]) if apl else None
            conn.execute(
                """
                INSERT INTO vaults (user_id, name, game_id, color, proxy_group, proxy_mode, proxy_countries_json, notes, created_at)
                VALUES (?, 'Main', ?, '#10b981', 'Default', 'smart', '[]', '', ?)
                """,
                (uid, gid, now),
            )
        return uid


def claim_legacy_data_for_owner(owner_id: int) -> None:
    """Attach pre-existing single-tenant vaults, accounts, and custom proxies to the newly created Owner."""
    with get_conn() as conn:
        conn.execute("UPDATE vaults SET user_id = ? WHERE user_id IS NULL", (owner_id,))
        conn.execute("UPDATE accounts SET user_id = ? WHERE user_id IS NULL", (owner_id,))
        conn.execute("UPDATE proxies SET user_id = ? WHERE pool_type != 'smart' AND user_id IS NULL", (owner_id,))
        if conn.execute("SELECT COUNT(*) FROM vaults WHERE user_id = ?", (owner_id,)).fetchone()[0] == 0:
            apl = conn.execute("SELECT id FROM games WHERE enabled = 1 ORDER BY id ASC LIMIT 1").fetchone()
            gid = int(apl["id"]) if apl else None
            conn.execute(
                """
                INSERT INTO vaults (user_id, name, game_id, color, proxy_group, proxy_mode, proxy_countries_json, notes, created_at)
                VALUES (?, 'Main', ?, '#10b981', 'Default', 'smart', '[]', '', ?)
                """,
                (owner_id, gid, time.time()),
            )


def list_users_admin() -> list[dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT u.id, u.username, u.email, u.role, u.max_tabs, u.expires_at, u.balance_idr, u.is_banned, u.created_at,
                   (SELECT COUNT(*) FROM vaults v WHERE v.user_id = u.id) AS vault_count,
                   (SELECT COUNT(*) FROM accounts a WHERE a.user_id = u.id) AS total_accounts,
                   (SELECT COUNT(*) FROM accounts a WHERE a.user_id = u.id AND a.status IN ('running', 'joining', 'waiting')) AS active_tabs
            FROM users u
            ORDER BY u.id ASC
            """
        ).fetchall()
        now = time.time()
        return [d for r in rows if (d := serialize_user_row(r, now=now)) is not None]


def update_user_admin(
    user_id: int,
    max_tabs: int | None = None,
    extend_days: int | None = None,
    clear_expiry: bool = False,
    is_banned: bool | None = None,
) -> bool:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        if not row:
            return False
        new_tabs = int(max_tabs) if max_tabs is not None else int(row["max_tabs"])
        new_exp = row["expires_at"]
        if clear_expiry:
            new_exp = None
        elif extend_days is not None and extend_days > 0:
            base = max(time.time(), float(new_exp or 0.0))
            new_exp = base + int(extend_days) * 86400.0
        new_ban = int(bool(is_banned)) if is_banned is not None else int(row["is_banned"])
        conn.execute(
            "UPDATE users SET max_tabs = ?, expires_at = ?, is_banned = ? WHERE id = ?",
            (new_tabs, new_exp, new_ban, user_id),
        )
        return True


def create_license_keys(tabs: int, duration_days: int = 7, count: int = 1, note: str = "") -> list[dict[str, Any]]:
    now = time.time()
    created: list[dict[str, Any]] = []
    with get_conn() as conn:
        for _ in range(max(1, min(50, count))):
            rand = secrets.token_hex(3).upper()
            code = f"NF-{int(duration_days)}D-{int(tabs)}T-{rand}"
            cur = conn.execute(
                """
                INSERT INTO license_keys (code, tabs, duration_days, note, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (code, int(tabs), int(duration_days), note.strip(), now),
            )
            created.append(
                {
                    "id": int(cur.lastrowid),
                    "code": code,
                    "tabs": int(tabs),
                    "duration_days": int(duration_days),
                    "note": note.strip(),
                }
            )
    return created


def list_license_keys() -> list[dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT k.*, u.username AS redeemed_by_username
            FROM license_keys k
            LEFT JOIN users u ON u.id = k.redeemed_by
            ORDER BY k.id DESC
            LIMIT 100
            """
        ).fetchall()
        return [dict(r) for r in rows]


def delete_license_key(key_id: int) -> bool:
    with get_conn() as conn:
        cur = conn.execute("DELETE FROM license_keys WHERE id = ? AND redeemed_by IS NULL", (key_id,))
        return cur.rowcount > 0


def redeem_license_key(user_id: int, raw_code: str) -> dict[str, Any]:
    code = raw_code.strip().upper()
    now = time.time()
    with get_conn() as conn:
        krow = conn.execute("SELECT * FROM license_keys WHERE code = ?", (code,)).fetchone()
        if not krow:
            raise ValueError("License Key tidak ditemukan.")
        if krow["redeemed_by"] is not None:
            raise ValueError("License Key sudah pernah digunakan.")
        urow = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        if not urow:
            raise ValueError("User tidak ditemukan.")

        cur_exp = float(urow["expires_at"] or 0.0)
        cur_tabs = int(urow["max_tabs"] or 0)
        if cur_exp > now:
            new_tabs = cur_tabs + int(krow["tabs"])
            new_exp = cur_exp + int(krow["duration_days"]) * 86400.0
        else:
            new_tabs = int(krow["tabs"])
            new_exp = now + int(krow["duration_days"]) * 86400.0

        conn.execute(
            "UPDATE license_keys SET redeemed_by = ?, redeemed_at = ? WHERE id = ?",
            (user_id, now, int(krow["id"])),
        )
        conn.execute(
            "UPDATE users SET max_tabs = ?, expires_at = ? WHERE id = ?",
            (new_tabs, new_exp, user_id),
        )
        return {
            "code": code,
            "added_tabs": int(krow["tabs"]),
            "duration_days": int(krow["duration_days"]),
            "max_tabs": new_tabs,
            "expires_at": new_exp,
        }
