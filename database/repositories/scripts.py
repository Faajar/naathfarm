"""Luau scripts repository and per-folder effective script resolution."""

from __future__ import annotations

import time
from typing import Any

from database.connection import get_conn


def list_scripts() -> list[dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute("SELECT * FROM scripts ORDER BY id ASC").fetchall()
        return [dict(r) for r in rows]


def get_script(script_id: int) -> dict[str, Any] | None:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM scripts WHERE id = ?", (script_id,)).fetchone()
        return dict(row) if row else None


def save_script(name: str, description: str, code: str, script_id: int | None = None) -> int:
    now = time.time()
    with get_conn() as conn:
        if script_id:
            conn.execute(
                "UPDATE scripts SET name = ?, description = ?, code = ?, updated_at = ? WHERE id = ?",
                (name, description, code, now, script_id),
            )
            return script_id
        cur = conn.execute(
            "INSERT INTO scripts (name, description, code, created_at, updated_at) VALUES (?, ?, ?, ?, ?)",
            (name, description, code, now, now),
        )
        return int(cur.lastrowid)


def delete_script(script_id: int) -> bool:
    with get_conn() as conn:
        conn.execute("UPDATE vaults SET script_id = NULL WHERE script_id = ?", (script_id,))
        conn.execute("UPDATE profiles SET script_id = NULL WHERE script_id = ?", (script_id,))
        cur = conn.execute("DELETE FROM scripts WHERE id = ?", (script_id,))
        return cur.rowcount > 0


def resolve_effective_script_id(vault_id: int | None, fallback_script_id: int | None) -> int | None:
    """Resolve folder-level Owner script override first (0 = explicit No Script), falling back to profile script_id."""
    if vault_id is not None:
        with get_conn() as conn:
            row = conn.execute("SELECT script_id FROM vaults WHERE id = ?", (int(vault_id),)).fetchone()
            if row and row["script_id"] is not None:
                sid = int(row["script_id"])
                if sid == 0:
                    return 0
                if conn.execute("SELECT 1 FROM scripts WHERE id = ?", (sid,)).fetchone():
                    return sid
    return int(fallback_script_id) if fallback_script_id is not None else None
