"""Proxy pool repository."""

from __future__ import annotations

import time
from typing import Any

from database.connection import get_conn
from database.serializers import serialize_proxy_row


def list_proxies(
    include_secret: bool = False,
    pool_type: str | None = None,
    user_id: int | None = None,
) -> list[dict[str, Any]]:
    with get_conn() as conn:
        conds: list[str] = []
        params: list[Any] = []
        if pool_type:
            conds.append("p.pool_type = ?")
            params.append(pool_type)
        if user_id is not None:
            conds.append("(p.pool_type = 'smart' OR p.user_id = ?)")
            params.append(user_id)
        where = ("WHERE " + " AND ".join(conds)) if conds else ""
        rows = conn.execute(
            f"""
            SELECT p.*,
                   (SELECT COUNT(*) FROM accounts a WHERE a.assigned_proxy_id = p.id) AS assigned_accounts
            FROM proxies p
            {where}
            ORDER BY p.id ASC
            """,
            params,
        ).fetchall()
        return [serialize_proxy_row(r, include_secret=include_secret) for r in rows]


def get_proxy(proxy_id: int, include_secret: bool = False) -> dict[str, Any] | None:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM proxies WHERE id = ?", (proxy_id,)).fetchone()
        return serialize_proxy_row(row, include_secret=include_secret) if row else None


def add_proxy(
    display: str,
    encrypted_url: str,
    group_name: str = "Default",
    pool_type: str = "custom",
    protocol: str = "http",
    country: str = "",
    external_id: str = "",
    user_id: int | None = None,
) -> int:
    with get_conn() as conn:
        if external_id:
            existing = conn.execute("SELECT id FROM proxies WHERE external_id = ?", (external_id,)).fetchone()
            if existing:
                conn.execute(
                    """
                    UPDATE proxies SET display = ?, encrypted_url = ?, group_name = ?, pool_type = ?, protocol = ?, country = ?
                    WHERE id = ?
                    """,
                    (display, encrypted_url, group_name, pool_type, protocol, country.upper(), int(existing["id"])),
                )
                return int(existing["id"])
        cur = conn.execute(
            """
            INSERT INTO proxies (user_id, display, encrypted_url, group_name, pool_type, protocol, country, external_id, enabled, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1, ?)
            """,
            (
                user_id if pool_type != "smart" else None,
                display,
                encrypted_url,
                group_name,
                pool_type,
                protocol,
                country.upper(),
                external_id,
                time.time(),
            ),
        )
        return int(cur.lastrowid)


def update_proxy_health(
    proxy_id: int,
    health: str,
    ping_ms: float | None = None,
    country: str | None = None,
    exit_ip: str | None = None,
    fail_delta: int = 0,
    reset_fails: bool = False,
) -> None:
    with get_conn() as conn:
        row = conn.execute("SELECT country, fail_count FROM proxies WHERE id = ?", (proxy_id,)).fetchone()
        if not row:
            return
        new_fails = 0 if reset_fails else max(0, int(row["fail_count"]) + fail_delta)
        new_country = country.upper() if country else row["country"]
        conn.execute(
            """
            UPDATE proxies
            SET health = ?,
                ping_ms = COALESCE(?, ping_ms),
                country = ?,
                exit_ip = COALESCE(?, exit_ip),
                fail_count = ?,
                last_checked_at = ?
            WHERE id = ?
            """,
            (health, ping_ms, new_country, exit_ip, new_fails, time.time(), proxy_id),
        )


def add_proxy_bytes(proxy_id: int, delta_bytes: int) -> None:
    if delta_bytes <= 0:
        return
    with get_conn() as conn:
        conn.execute("UPDATE proxies SET bytes_used = bytes_used + ? WHERE id = ?", (int(delta_bytes), proxy_id))


def toggle_proxy(proxy_id: int, enabled: bool) -> bool:
    with get_conn() as conn:
        cur = conn.execute("UPDATE proxies SET enabled = ? WHERE id = ?", (int(enabled), proxy_id))
        return cur.rowcount > 0


def delete_proxy(proxy_id: int) -> bool:
    with get_conn() as conn:
        conn.execute("UPDATE accounts SET assigned_proxy_id = NULL WHERE assigned_proxy_id = ?", (proxy_id,))
        cur = conn.execute("DELETE FROM proxies WHERE id = ?", (proxy_id,))
        return cur.rowcount > 0


def clear_proxies(pool_type: str | None = None, user_id: int | None = None) -> int:
    with get_conn() as conn:
        if pool_type == "custom" and user_id is not None:
            conn.execute(
                "UPDATE accounts SET assigned_proxy_id = NULL WHERE assigned_proxy_id IN (SELECT id FROM proxies WHERE pool_type = 'custom' AND user_id = ?)",
                (user_id,),
            )
            cur = conn.execute("DELETE FROM proxies WHERE pool_type = 'custom' AND user_id = ?", (user_id,))
        elif pool_type:
            conn.execute(
                "UPDATE accounts SET assigned_proxy_id = NULL WHERE assigned_proxy_id IN (SELECT id FROM proxies WHERE pool_type = ?)",
                (pool_type,),
            )
            cur = conn.execute("DELETE FROM proxies WHERE pool_type = ?", (pool_type,))
        else:
            conn.execute("UPDATE accounts SET assigned_proxy_id = NULL")
            cur = conn.execute("DELETE FROM proxies")
        return cur.rowcount
