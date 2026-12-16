"""Accounts and TrackStats telemetry repository."""

from __future__ import annotations

import json
import time
from typing import Any

from database.connection import get_conn
from database.serializers import serialize_account_row


def list_accounts(user_id: int | None = None) -> list[dict[str, Any]]:
    with get_conn() as conn:
        where = "WHERE a.user_id = ?" if user_id is not None else ""
        params = (user_id,) if user_id is not None else ()
        rows = conn.execute(
            f"""
            SELECT
                a.id, a.user_id, a.label, a.group_name, a.vault_id, a.assigned_proxy_id, a.cookie_fp, a.is_spare, a.is_demo,
                CASE WHEN COALESCE(a.encrypted_password, '') != '' THEN 1 ELSE 0 END AS has_password,
                a.status, a.last_error, a.profile_id, a.created_at, a.updated_at,
                COALESCE(v.name, a.group_name) AS vault_name,
                COALESCE(v.proxy_mode, 'smart') AS vault_proxy_mode,
                COALESCE(v.proxy_group, 'Default') AS vault_proxy_group,
                COALESCE(v.game_id, 0) AS game_id,
                COALESCE(g.slug, 'universal') AS game_slug,
                COALESCE(g.name, 'Universal') AS game_name,
                COALESCE(p.display, '') AS proxy_display,
                COALESCE(p.country, '') AS proxy_country,
                COALESCE(p.protocol, '') AS proxy_protocol,
                COALESCE(p.ping_ms, 0.0) AS proxy_ping_ms,
                COALESCE(p.health, '') AS proxy_health,
                COALESCE(t.primary_metric, '-') AS primary_metric,
                COALESCE(t.secondary_metric, '-') AS secondary_metric,
                COALESCE(t.activity, 'Idle') AS activity,
                COALESCE(t.extra_json, '{{}}') AS extra_json,
                COALESCE(t.ram_mb, 0.0) AS ram_mb,
                COALESCE(t.cpu_pct, 0.0) AS cpu_pct,
                COALESCE(t.uptime_sec, 0) AS uptime_sec,
                COALESCE(t.restarts, 0) AS restarts
            FROM accounts a
            LEFT JOIN vaults v ON v.id = a.vault_id
            LEFT JOIN games g ON g.id = v.game_id
            LEFT JOIN proxies p ON p.id = a.assigned_proxy_id
            LEFT JOIN telemetry t ON t.account_id = a.id
            {where}
            ORDER BY a.id ASC
            """,
            params,
        ).fetchall()
        return [serialize_account_row(r) for r in rows]


def get_account_with_secret(account_id: int) -> dict[str, Any] | None:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM accounts WHERE id = ?", (account_id,)).fetchone()
        return dict(row) if row else None


def add_account(
    label: str,
    group_name: str,
    encrypted_cookie: str,
    cookie_fp: str,
    is_spare: bool = False,
    is_demo: bool = False,
    vault_id: int | None = None,
    user_id: int | None = None,
    encrypted_password: str = "",
) -> int:
    now = time.time()
    with get_conn() as conn:
        vid = vault_id
        vname = group_name
        uid = user_id
        if vid is not None:
            vrow = conn.execute("SELECT id, name, user_id FROM vaults WHERE id = ?", (vid,)).fetchone()
            if vrow and (uid is None or vrow["user_id"] in (None, uid)):
                vname = vrow["name"]
                if uid is None:
                    uid = vrow["user_id"]
            else:
                vid = None
        if vid is None:
            if uid is not None:
                vrow = conn.execute(
                    "SELECT id, name FROM vaults WHERE user_id = ? ORDER BY id ASC LIMIT 1", (uid,)
                ).fetchone()
            else:
                vrow = conn.execute("SELECT id, name FROM vaults ORDER BY id ASC LIMIT 1").fetchone()
            if vrow:
                vid = int(vrow["id"])
                if not vname or vname == "Default":
                    vname = vrow["name"]
        cur = conn.execute(
            """
            INSERT INTO accounts (
                user_id, label, group_name, vault_id, encrypted_cookie, encrypted_password, cookie_fp,
                is_spare, is_demo, status, created_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'idle', ?, ?)
            """,
            (
                uid,
                label,
                vname,
                vid,
                encrypted_cookie,
                encrypted_password or "",
                cookie_fp,
                int(is_spare),
                int(is_demo),
                now,
                now,
            ),
        )
        acc_id = int(cur.lastrowid)
        conn.execute("INSERT INTO telemetry (account_id, updated_at) VALUES (?, ?)", (acc_id, now))
        return acc_id


def update_account_meta(
    account_id: int,
    label: str | None = None,
    group_name: str | None = None,
    is_spare: bool | None = None,
) -> bool:
    fields: list[str] = []
    values: list[Any] = []
    if label is not None:
        fields.append("label = ?")
        values.append(label)
    if group_name is not None:
        fields.append("group_name = ?")
        values.append(group_name)
    if is_spare is not None:
        fields.append("is_spare = ?")
        values.append(int(is_spare))
    if not fields:
        return False
    fields.append("updated_at = ?")
    values.append(time.time())
    values.append(account_id)
    with get_conn() as conn:
        cur = conn.execute(f"UPDATE accounts SET {', '.join(fields)} WHERE id = ?", values)
        return cur.rowcount > 0


def delete_account(account_id: int) -> bool:
    with get_conn() as conn:
        cur = conn.execute("DELETE FROM accounts WHERE id = ?", (account_id,))
        return cur.rowcount > 0


def delete_demo_accounts() -> int:
    with get_conn() as conn:
        cur = conn.execute("DELETE FROM accounts WHERE is_demo = 1")
        return cur.rowcount


def upsert_remote_account(
    label: str,
    group_name: str,
    status: str,
    last_error: str = "",
) -> int:
    """Create or update a remote (e.g. VPS/Colab) account row for live TrackStats."""
    now = time.time()
    with get_conn() as conn:
        row = conn.execute(
            "SELECT id FROM accounts WHERE label = ? AND group_name = ? LIMIT 1",
            (label, group_name),
        ).fetchone()
        if row:
            acc_id = int(row["id"])
            conn.execute(
                "UPDATE accounts SET status = ?, last_error = ?, updated_at = ? WHERE id = ?",
                (status, last_error, now, acc_id),
            )
            return acc_id

        cur = conn.execute(
            """
            INSERT INTO accounts (
                label, group_name, encrypted_cookie, cookie_fp,
                is_spare, is_demo, status, last_error, created_at, updated_at
            )
            VALUES (?, ?, 'REMOTE_MANAGED', 'remote-colab', 0, 0, ?, ?, ?, ?)
            """,
            (label, group_name, status, last_error, now, now),
        )
        acc_id = int(cur.lastrowid)
        conn.execute("INSERT INTO telemetry (account_id, updated_at) VALUES (?, ?)", (acc_id, now))
        return acc_id


def set_account_status(
    account_id: int,
    status: str,
    last_error: str = "",
    profile_id: int | None = None,
) -> None:
    now = time.time()
    with get_conn() as conn:
        if profile_id is not None:
            conn.execute(
                "UPDATE accounts SET status = ?, last_error = ?, profile_id = ?, updated_at = ? WHERE id = ?",
                (status, last_error, profile_id, now, account_id),
            )
        else:
            conn.execute(
                "UPDATE accounts SET status = ?, last_error = ?, updated_at = ? WHERE id = ?",
                (status, last_error, now, account_id),
            )


def update_telemetry(
    account_id: int,
    primary_metric: str | None = None,
    secondary_metric: str | None = None,
    activity: str | None = None,
    extra: dict[str, Any] | None = None,
    ram_mb: float | None = None,
    cpu_pct: float | None = None,
    uptime_sec: int | None = None,
    restarts: int | None = None,
) -> None:
    now = time.time()
    with get_conn() as conn:
        if not conn.execute("SELECT 1 FROM accounts WHERE id = ?", (account_id,)).fetchone():
            return
        existing = conn.execute(
            "SELECT * FROM telemetry WHERE account_id = ?", (account_id,)
        ).fetchone()
        if not existing:
            conn.execute(
                "INSERT INTO telemetry (account_id, updated_at) VALUES (?, ?)",
                (account_id, now),
            )
            existing = conn.execute(
                "SELECT * FROM telemetry WHERE account_id = ?", (account_id,)
            ).fetchone()

        conn.execute(
            """
            UPDATE telemetry
            SET primary_metric = ?,
                secondary_metric = ?,
                activity = ?,
                extra_json = ?,
                ram_mb = ?,
                cpu_pct = ?,
                uptime_sec = ?,
                restarts = ?,
                updated_at = ?
            WHERE account_id = ?
            """,
            (
                primary_metric if primary_metric is not None else existing["primary_metric"],
                secondary_metric if secondary_metric is not None else existing["secondary_metric"],
                activity if activity is not None else existing["activity"],
                json.dumps(extra) if extra is not None else existing["extra_json"],
                ram_mb if ram_mb is not None else existing["ram_mb"],
                cpu_pct if cpu_pct is not None else existing["cpu_pct"],
                uptime_sec if uptime_sec is not None else existing["uptime_sec"],
                restarts if restarts is not None else existing["restarts"],
                now,
                account_id,
            ),
        )


def set_account_proxy(account_id: int, proxy_id: int | None) -> None:
    with get_conn() as conn:
        conn.execute("UPDATE accounts SET assigned_proxy_id = ? WHERE id = ?", (proxy_id, account_id))


def rotate_account_session_salt(account_id: int, new_salt: str) -> None:
    with get_conn() as conn:
        conn.execute("UPDATE accounts SET proxy_session_salt = ? WHERE id = ?", (new_salt[:12], account_id))


def move_account_to_vault(account_id: int, vault_id: int) -> bool:
    with get_conn() as conn:
        v = conn.execute("SELECT id, name FROM vaults WHERE id = ?", (vault_id,)).fetchone()
        if not v:
            return False
        cur = conn.execute(
            "UPDATE accounts SET vault_id = ?, group_name = ?, updated_at = ? WHERE id = ?",
            (int(v["id"]), v["name"], time.time(), account_id),
        )
        return cur.rowcount > 0
