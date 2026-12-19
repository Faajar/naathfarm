"""SQLite Row-to-dict serializers and JSON merging helpers."""

from __future__ import annotations

import json
import sqlite3
import time
from typing import Any

from database.defaults import DEFAULT_GAME_SETTINGS, SAFE_KEEP_FEATURES

PROFILE_BOOL_KEYS = ("afk", "no_physics", "auto_restart", "auto_swap", "use_tmpfs", "no_game_scripts")


def serialize_account_row(row: sqlite3.Row) -> dict[str, Any]:
    d = dict(row)
    d["is_spare"] = bool(d["is_spare"])
    d["is_demo"] = bool(d["is_demo"])
    d["has_password"] = bool(d.get("has_password", 0))
    try:
        d["extra"] = json.loads(d.pop("extra_json", "{}"))
    except json.JSONDecodeError:
        d["extra"] = {}
    return d


def serialize_profile_row(row: sqlite3.Row) -> dict[str, Any]:
    d = dict(row)
    for k in PROFILE_BOOL_KEYS:
        d[k] = bool(d.get(k, 0))
    return d


def serialize_proxy_row(row: sqlite3.Row, *, include_secret: bool = False) -> dict[str, Any]:
    d = dict(row)
    d["enabled"] = bool(d["enabled"])
    if not include_secret:
        d.pop("encrypted_url", None)
    return d


def serialize_provider_row(row: sqlite3.Row) -> dict[str, Any]:
    d = dict(row)
    try:
        d["meta"] = json.loads(d.pop("meta_json", "{}"))
    except json.JSONDecodeError:
        d["meta"] = {}
    return d


def serialize_game_row(row: sqlite3.Row) -> dict[str, Any]:
    d = dict(row)
    d["enabled"] = bool(d.get("enabled", 1))
    return d


def serialize_vault_row(row: sqlite3.Row) -> dict[str, Any]:
    d = dict(row)
    d["proxy_mode"] = d.get("proxy_mode") or "smart"
    try:
        d["proxy_countries"] = json.loads(d.pop("proxy_countries_json", "[]") or "[]")
    except json.JSONDecodeError:
        d["proxy_countries"] = []
    return d


def serialize_user_row(row: sqlite3.Row | None, *, now: float | None = None) -> dict[str, Any] | None:
    if not row:
        return None
    d = dict(row)
    d["email"] = d.get("email") or ""
    d["balance_idr"] = int(d.get("balance_idr") or 0)
    d["is_banned"] = bool(d.get("is_banned", 0))
    d["is_owner"] = d.get("role") == "owner"
    exp = d.get("expires_at")
    cur_t = time.time() if now is None else now
    d["is_expired"] = bool(exp is not None and exp < cur_t and not d["is_owner"])
    return d


def merge_game_settings_json(raw_json: str) -> dict[str, Any]:
    merged = {section: dict(vals) for section, vals in DEFAULT_GAME_SETTINGS.items()}
    try:
        stored = json.loads(raw_json)
    except (json.JSONDecodeError, TypeError):
        return merged
    if isinstance(stored, dict):
        is_no_script_stored = str((stored.get("options") or {}).get("mode") or "") == "No Script (AFK Only)"
        if is_no_script_stored:
            for k in list(merged["features"].keys()):
                if k not in SAFE_KEEP_FEATURES:
                    merged["features"][k] = False
        for section in ("features", "options", "tuning"):
            if isinstance(stored.get(section), dict):
                merged[section].update(stored[section])
    return merged
