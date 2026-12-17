"""Global, per-user, and per-folder Game Settings repository."""

from __future__ import annotations

import json
import time
from typing import Any

from database.connection import get_conn
from database.defaults import DEFAULT_GAME_SETTINGS, SAFE_KEEP_FEATURES
from database.serializers import merge_game_settings_json


def get_game_settings(user_id: int | None = None, vault_id: int | None = None) -> dict[str, Any]:
    with get_conn() as conn:
        row = None
        if vault_id is not None:
            row = conn.execute(
                "SELECT settings_json FROM vault_game_settings WHERE vault_id = ?",
                (int(vault_id),),
            ).fetchone()
        if not row and user_id is not None:
            row = conn.execute(
                "SELECT settings_json FROM user_game_settings WHERE user_id = ?",
                (user_id,),
            ).fetchone()
        if not row:
            row = conn.execute("SELECT settings_json FROM game_settings WHERE id = 1").fetchone()
        if not row:
            return json.loads(json.dumps(DEFAULT_GAME_SETTINGS))
        return merge_game_settings_json(row["settings_json"])


def list_vault_game_settings(user_id: int | None = None) -> dict[str, dict[str, Any]]:
    with get_conn() as conn:
        if user_id is not None:
            rows = conn.execute(
                """
                SELECT vgs.vault_id, vgs.settings_json
                FROM vault_game_settings vgs
                JOIN vaults v ON v.id = vgs.vault_id
                WHERE v.user_id = ? OR v.user_id IS NULL
                """,
                (user_id,),
            ).fetchall()
        else:
            rows = conn.execute("SELECT vault_id, settings_json FROM vault_game_settings").fetchall()
        return {str(r["vault_id"]): merge_game_settings_json(r["settings_json"]) for r in rows}


def save_game_settings(
    settings: dict[str, Any],
    user_id: int | None = None,
    vault_id: int | None = None,
) -> dict[str, Any]:
    merged = json.loads(json.dumps(DEFAULT_GAME_SETTINGS))
    is_no_script_payload = str((settings.get("options") or {}).get("mode") or "") == "No Script (AFK Only)"
    if is_no_script_payload:
        for k in list(merged["features"].keys()):
            if k not in SAFE_KEEP_FEATURES:
                merged["features"][k] = False
    for section in ("features", "options", "tuning"):
        if isinstance(settings.get(section), dict):
            merged[section].update(settings[section])
    now = time.time()
    with get_conn() as conn:
        if vault_id is not None:
            conn.execute(
                "INSERT OR REPLACE INTO vault_game_settings (vault_id, user_id, settings_json, updated_at) VALUES (?, ?, ?, ?)",
                (int(vault_id), user_id, json.dumps(merged), now),
            )
        elif user_id is not None:
            conn.execute(
                "INSERT OR REPLACE INTO user_game_settings (user_id, settings_json, updated_at) VALUES (?, ?, ?)",
                (user_id, json.dumps(merged), now),
            )
        else:
            conn.execute(
                "INSERT OR REPLACE INTO game_settings (id, settings_json, updated_at) VALUES (1, ?, ?)",
                (json.dumps(merged), now),
            )
    return merged


def delete_vault_game_settings(vault_id: int) -> bool:
    with get_conn() as conn:
        cur = conn.execute("DELETE FROM vault_game_settings WHERE vault_id = ?", (int(vault_id),))
        return cur.rowcount > 0


def is_no_script_settings(user_id: int | None = None, vault_id: int | None = None) -> bool:
    """True when Game Settings explicitly selects 'No Script (AFK Only)' with no active farm toggles."""
    gs = get_game_settings(user_id=user_id, vault_id=vault_id)
    mode = str((gs.get("options") or {}).get("mode") or "")
    if mode != "No Script (AFK Only)":
        return False
    feats = gs.get("features") or {}
    return not any(bool(v) for k, v in feats.items() if k not in SAFE_KEEP_FEATURES)
