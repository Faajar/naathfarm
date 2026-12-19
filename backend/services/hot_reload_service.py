"""Unified live hot-reload version check and Luau payload builder (local + remote VPS)."""

from __future__ import annotations

from typing import Any

from fastapi import HTTPException

from backend.runtime import get_runtime
import db
from worker import load_choptree_tutorial_helper

NO_SCRIPT_AFK_STUB = (
    "-- [NaathFarm] No Preset / Script (AFK Only) — all auto-farm loops paused cleanly\n"
    "local _naath_afk_alive = true\n"
    "_G.__NAATH_TEARDOWN = function() _naath_afk_alive = false end\n"
    "task.spawn(function()\n"
    "    while _naath_afk_alive do\n"
    "        print('[TRACKSTATS] {\"primary\":\"AFK Only\",\"secondary\":\"No Script\",\"activity\":\"No Preset / Script\"}')\n"
    "        for _ = 1, 30 do\n"
    "            if not _naath_afk_alive then break end\n"
    "            task.wait(1)\n"
    "        end\n"
    "    end\n"
    "end)\n"
)


def compute_hot_check(
    script_id: int,
    user_id: int | None = None,
    vault_id: int | None = None,
) -> dict[str, Any]:
    """Return lightweight script (`sv`) and Game Settings (`gv`) version hashes."""
    rt = get_runtime()
    with db.connection_scope():
        eff_sid = db.resolve_effective_script_id(vault_id, script_id)
        gv = rt.fleet.compute_settings_hash(user_id=user_id, vault_id=vault_id)
        if eff_sid == 0 or db.is_no_script_settings(user_id=user_id, vault_id=vault_id):
            return {"ok": True, "sv": "noscript_0", "gv": gv}
        script = db.get_script(eff_sid) if eff_sid is not None else None
        if not script:
            raise HTTPException(status_code=404, detail="Script not found")
        sv = rt.fleet.compute_script_hash(f"{eff_sid}:{script['code']}")
        return {"ok": True, "sv": sv, "gv": gv}


def build_hot_pull_payload(
    script_id: int,
    user_id: int | None = None,
    vault_id: int | None = None,
    want: str = "both",
) -> str:
    """Build live `NAATH_SETTINGS` and/or updated Luau script code for active tabs."""
    rt = get_runtime()
    with db.connection_scope():
        settings_lua = rt.fleet._settings_luau_header(user_id=user_id, vault_id=vault_id)
        if want == "settings":
            return settings_lua
        eff_sid = db.resolve_effective_script_id(vault_id, script_id)
        if eff_sid == 0 or db.is_no_script_settings(user_id=user_id, vault_id=vault_id):
            return settings_lua + "\n" + NO_SCRIPT_AFK_STUB
        script = db.get_script(eff_sid) if eff_sid is not None else None
        if not script:
            raise HTTPException(status_code=404, detail="Script not found")
        code = script["code"]
        if "NAATH_CHOPTREE_AUTO_TUTORIAL" in code and "NAATH_CHOPTREE_AUTO_TUTORIAL =" not in code:
            helper = load_choptree_tutorial_helper()
            if helper:
                code = helper + "\n" + code
        return settings_lua + "\n" + code
