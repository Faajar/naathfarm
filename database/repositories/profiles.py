"""Launch profiles repository."""

from __future__ import annotations

import time
from typing import Any

from database.connection import get_conn
from database.serializers import serialize_profile_row


def list_profiles() -> list[dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute("SELECT * FROM profiles ORDER BY id ASC").fetchall()
        return [serialize_profile_row(r) for r in rows]


def get_profile(profile_id: int) -> dict[str, Any] | None:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM profiles WHERE id = ?", (profile_id,)).fetchone()
        return serialize_profile_row(row) if row else None


def save_profile(data: dict[str, Any], profile_id: int | None = None) -> int:
    now = time.time()
    with get_conn() as conn:
        if profile_id:
            conn.execute(
                """
                UPDATE profiles SET
                    name = ?, place_id = ?, job_id = ?, script_id = ?,
                    session_seconds = ?, afk = ?, afk_fps = ?, no_physics = ?,
                    lua_memory_mib = ?, stagger_seconds = ?, auto_restart = ?,
                    auto_swap = ?, use_tmpfs = ?, no_game_scripts = ?
                WHERE id = ?
                """,
                (
                    data["name"],
                    int(data["place_id"]),
                    data.get("job_id", ""),
                    data.get("script_id"),
                    int(data.get("session_seconds", 3600)),
                    int(bool(data.get("afk", True))),
                    int(data.get("afk_fps", 2)),
                    int(bool(data.get("no_physics", True))),
                    int(data.get("lua_memory_mib", 16)),
                    float(data.get("stagger_seconds", 2.5)),
                    int(bool(data.get("auto_restart", True))),
                    int(bool(data.get("auto_swap", True))),
                    int(bool(data.get("use_tmpfs", True))),
                    int(bool(data.get("no_game_scripts", False))),
                    profile_id,
                ),
            )
            return profile_id
        cur = conn.execute(
            """
            INSERT INTO profiles (
                name, place_id, job_id, script_id, session_seconds,
                afk, afk_fps, no_physics, lua_memory_mib, stagger_seconds,
                auto_restart, auto_swap, use_tmpfs, no_game_scripts, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                data["name"],
                int(data["place_id"]),
                data.get("job_id", ""),
                data.get("script_id"),
                int(data.get("session_seconds", 3600)),
                int(bool(data.get("afk", True))),
                int(data.get("afk_fps", 2)),
                int(bool(data.get("no_physics", True))),
                int(data.get("lua_memory_mib", 16)),
                float(data.get("stagger_seconds", 2.5)),
                int(bool(data.get("auto_restart", True))),
                int(bool(data.get("auto_swap", True))),
                int(bool(data.get("use_tmpfs", True))),
                int(bool(data.get("no_game_scripts", False))),
                now,
            ),
        )
        return int(cur.lastrowid)


def delete_profile(profile_id: int) -> bool:
    with get_conn() as conn:
        cur = conn.execute("DELETE FROM profiles WHERE id = ?", (profile_id,))
        return cur.rowcount > 0


def set_profile_script(profile_id: int, script_id: int | None) -> bool:
    """Assign default script_id on a launch profile (KI-06: drops non-existent updated_at column)."""
    with get_conn() as conn:
        cur = conn.execute(
            "UPDATE profiles SET script_id = ? WHERE id = ?",
            (int(script_id) if script_id is not None else None, int(profile_id)),
        )
        return cur.rowcount > 0
