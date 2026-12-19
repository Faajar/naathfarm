"""Folders (Vaults) repository."""

from __future__ import annotations

import json
import time
from typing import Any

from database.connection import get_conn
from database.serializers import serialize_vault_row


def list_vaults(user_id: int | None = None) -> list[dict[str, Any]]:
    with get_conn() as conn:
        where = "WHERE v.user_id = ?" if user_id is not None else ""
        params = (user_id,) if user_id is not None else ()
        rows = conn.execute(
            f"""
            SELECT v.*,
                   COALESCE(g.name, 'Universal') AS game_name,
                   COALESCE(g.slug, 'universal') AS game_slug,
                   COALESCE(g.mode, 'universal') AS game_mode,
                   COALESCE(g.place_id, 0) AS place_id,
                   COALESCE(g.accent, v.color) AS game_accent,
                   g.default_profile_id AS game_default_profile_id,
                   (SELECT COUNT(*) FROM accounts a WHERE a.vault_id = v.id) AS total_accounts,
                   (SELECT COUNT(*) FROM accounts a WHERE a.vault_id = v.id AND a.status = 'running') AS running_accounts,
                   (SELECT COUNT(*) FROM accounts a WHERE a.vault_id = v.id AND a.status = 'issue') AS issue_accounts
            FROM vaults v
            LEFT JOIN games g ON g.id = v.game_id
            {where}
            ORDER BY v.id ASC
            """,
            params,
        ).fetchall()
        return [serialize_vault_row(r) for r in rows]


def _resolve_game_profile_id_conn(conn: Any, game_id: int | None) -> int | None:
    if not game_id:
        return None
    grow = conn.execute(
        "SELECT default_profile_id, place_id FROM games WHERE id = ?",
        (int(game_id),),
    ).fetchone()
    if not grow:
        return None
    dpid = grow["default_profile_id"]
    if dpid is not None:
        exists = conn.execute("SELECT id FROM profiles WHERE id = ?", (int(dpid),)).fetchone()
        if exists:
            return int(exists["id"])
    place_id = int(grow["place_id"] or 0)
    if place_id > 0:
        prow = conn.execute(
            "SELECT id FROM profiles WHERE place_id = ? ORDER BY id ASC LIMIT 1",
            (place_id,),
        ).fetchone()
        if prow:
            return int(prow["id"])
    return None


def resolve_vault_profile_id(vault_id: int | None) -> int | None:
    """Return the Launch Profile ID bound to a Folder's Game (None for Universal/Any Game)."""
    if not vault_id:
        return None
    with get_conn() as conn:
        vrow = conn.execute("SELECT game_id FROM vaults WHERE id = ?", (int(vault_id),)).fetchone()
        if not vrow:
            return None
        return _resolve_game_profile_id_conn(conn, vrow["game_id"])


def get_vault(vault_id: int) -> dict[str, Any] | None:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM vaults WHERE id = ?", (vault_id,)).fetchone()
        return serialize_vault_row(row) if row else None


def save_vault(
    name: str,
    game_id: int | None = None,
    color: str = "#10b981",
    proxy_group: str = "Default",
    proxy_mode: str = "smart",
    proxy_countries: list[str] | None = None,
    notes: str = "",
    vault_id: int | None = None,
    user_id: int | None = None,
) -> int:
    now = time.time()
    mode = proxy_mode if proxy_mode in ("smart", "countries", "premium", "custom", "direct") else "smart"
    countries_json = json.dumps([str(c).upper() for c in (proxy_countries or []) if str(c).strip()])
    with get_conn() as conn:
        if vault_id:
            conn.execute(
                """
                UPDATE vaults
                SET name = ?, game_id = ?, color = ?, proxy_group = ?, proxy_mode = ?, proxy_countries_json = ?, notes = ?
                WHERE id = ?
                """,
                (
                    name.strip(),
                    game_id,
                    color,
                    proxy_group.strip() or "Default",
                    mode,
                    countries_json,
                    notes.strip(),
                    vault_id,
                ),
            )
            new_prof_id = _resolve_game_profile_id_conn(conn, game_id)
            if new_prof_id is not None:
                conn.execute(
                    "UPDATE accounts SET group_name = ?, profile_id = ?, updated_at = ? WHERE vault_id = ?",
                    (name.strip(), new_prof_id, now, vault_id),
                )
            else:
                conn.execute("UPDATE accounts SET group_name = ? WHERE vault_id = ?", (name.strip(), vault_id))
            return vault_id
        cur = conn.execute(
            """
            INSERT INTO vaults (user_id, name, game_id, color, proxy_group, proxy_mode, proxy_countries_json, notes, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                user_id,
                name.strip(),
                game_id,
                color,
                proxy_group.strip() or "Default",
                mode,
                countries_json,
                notes.strip(),
                now,
            ),
        )
        return int(cur.lastrowid)


def delete_vault(vault_id: int, delete_accounts_inside: bool = False) -> bool:
    with get_conn() as conn:
        cur_v = conn.execute("SELECT user_id FROM vaults WHERE id = ?", (vault_id,)).fetchone()
        uid = cur_v["user_id"] if cur_v else None
        if uid is not None:
            fallback = conn.execute(
                "SELECT id, name FROM vaults WHERE id != ? AND user_id = ? ORDER BY id ASC LIMIT 1",
                (vault_id, uid),
            ).fetchone()
        else:
            fallback = conn.execute(
                "SELECT id, name FROM vaults WHERE id != ? ORDER BY id ASC LIMIT 1", (vault_id,)
            ).fetchone()
        if delete_accounts_inside or not fallback:
            conn.execute("DELETE FROM accounts WHERE vault_id = ?", (vault_id,))
        else:
            conn.execute(
                "UPDATE accounts SET vault_id = ?, group_name = ? WHERE vault_id = ?",
                (int(fallback["id"]), fallback["name"], vault_id),
            )
        cur = conn.execute("DELETE FROM vaults WHERE id = ?", (vault_id,))
        return cur.rowcount > 0


def set_vault_script(vault_id: int, script_id: int | None) -> bool:
    with get_conn() as conn:
        cur = conn.execute(
            "UPDATE vaults SET script_id = ? WHERE id = ?",
            (int(script_id) if script_id is not None else None, int(vault_id)),
        )
        return cur.rowcount > 0


def update_vaults_proxy_region(vault_ids: list[int], mode: str, countries: list[str]) -> int:
    """Update SmartProxy mode and allowed country codes for one or more vaults atomically."""
    if not vault_ids:
        return 0
    countries_json = json.dumps(countries)
    with get_conn() as conn:
        for vid in vault_ids:
            conn.execute(
                "UPDATE vaults SET proxy_mode = ?, proxy_countries_json = ? WHERE id = ?",
                (mode, countries_json, int(vid)),
            )
    return len(vault_ids)
