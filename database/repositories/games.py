"""Game catalog repository."""

from __future__ import annotations

import time
from typing import Any

from database.connection import get_conn
from database.serializers import serialize_game_row


def list_games(include_disabled: bool = False) -> list[dict[str, Any]]:
    with get_conn() as conn:
        where = "" if include_disabled else "WHERE COALESCE(g.enabled, 1) = 1"
        rows = conn.execute(
            f"""
            SELECT g.*,
                   (SELECT COUNT(*) FROM vaults v WHERE v.game_id = g.id) AS vault_count,
                   (SELECT COUNT(*) FROM accounts a JOIN vaults v ON v.id = a.vault_id WHERE v.game_id = g.id) AS account_count
            FROM games g
            {where}
            ORDER BY g.id ASC
            """
        ).fetchall()
        return [serialize_game_row(r) for r in rows]


def get_game(game_id: int) -> dict[str, Any] | None:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM games WHERE id = ?", (game_id,)).fetchone()
        return serialize_game_row(row) if row else None


def save_game(
    name: str,
    place_id: int,
    accent: str = "#10b981",
    mode: str = "universal",
    default_profile_id: int | None = None,
    notes: str = "",
    enabled: bool = True,
    game_id: int | None = None,
) -> int:
    now = time.time()
    slug = "".join(ch if ch.isalnum() else "-" for ch in name.lower()).strip("-") or f"game-{int(now)}"
    with get_conn() as conn:
        if game_id:
            conn.execute(
                """
                UPDATE games SET name = ?, place_id = ?, accent = ?, mode = ?, default_profile_id = ?, notes = ?, enabled = ?
                WHERE id = ?
                """,
                (name.strip(), int(place_id), accent, mode, default_profile_id, notes.strip(), int(enabled), game_id),
            )
            return game_id
        base_slug = slug
        n = 1
        while conn.execute("SELECT 1 FROM games WHERE slug = ?", (slug,)).fetchone():
            n += 1
            slug = f"{base_slug}-{n}"
        cur = conn.execute(
            """
            INSERT INTO games (slug, name, place_id, accent, mode, default_profile_id, notes, enabled, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (slug, name.strip(), int(place_id), accent, mode, default_profile_id, notes.strip(), int(enabled), now),
        )
        return int(cur.lastrowid)


def set_game_enabled(game_id: int, enabled: bool) -> bool:
    with get_conn() as conn:
        cur = conn.execute("UPDATE games SET enabled = ? WHERE id = ?", (int(enabled), game_id))
        return cur.rowcount > 0


def delete_game(game_id: int) -> bool:
    with get_conn() as conn:
        cur = conn.execute("DELETE FROM games WHERE id = ?", (game_id,))
        return cur.rowcount > 0
