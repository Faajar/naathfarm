"""SQLite storage for accounts, Luau scripts, launch profiles, and TrackStats telemetry."""

import json
import sqlite3
import time
from contextlib import contextmanager
from typing import Any

from config import DB_PATH

DEFAULT_SCRIPT_NAME = "TrackStats Starter (AFK)"
DEFAULT_SCRIPT_CODE = """-- NaathFarm TrackStats Starter Script
-- Kirim baris JSON berawalan [TRACKSTATS] ke stdout agar langsung tampil di Dashboard Web!
local Players = game:GetService("Players")
local LocalPlayer = Players.LocalPlayer

local function esc(s)
    return tostring(s or "-")
        :gsub("\\\\", "\\\\\\\\")
        :gsub('"', '\\\\"')
        :gsub("\\n", " ")
        :gsub("\\r", "")
end

local function report(primary, secondary, activity)
    print(string.format(
        '[TRACKSTATS] {"primary":"%s","secondary":"%s","activity":"%s"}',
        esc(primary), esc(secondary), esc(activity)
    ))
end

report("Joined", "0 Players", "Initializing")

local ticks = 0
while true do
    ticks += 1
    local count = #Players:GetPlayers()
    local leaderstats = LocalPlayer and LocalPlayer:FindFirstChild("leaderstats")
    local stat1 = "Tick #" .. tostring(ticks)
    local stat2 = tostring(count) .. " in server"

    if leaderstats then
        local children = leaderstats:GetChildren()
        if children[1] then
            stat1 = children[1].Name .. ": " .. tostring(children[1].Value)
        end
        if children[2] then
            stat2 = children[2].Name .. ": " .. tostring(children[2].Value)
        end
    end

    report(stat1, stat2, "AFK Monitoring")
    task.wait(10)
end
"""


DEFAULT_GAME_SETTINGS = {
    "features": {
        "autoStory": True,
        "autoHardNightmare": True,
        "autoSummon": True,
        "autoBestTeam": True,
        "autoLevelTeam": True,
        "autoGear": True,
        "autoAwaken": True,
        "autoCrest": True,
        "autoSalvage": True,
        "autoPets": True,
        "autoHatchEggs": False,
        "autoSellCommonPets": True,
        "autoClaim": True,
        "autoMissions": True,
        "autoDaily": True,
        "autoWorldBoss": True,
        "autoRaid": True,
        "autoBossRush": True,
        "autoElementalRush": True,
        "autoArena": True,
        "autoGuild": True,
        "autoTavern": True,
        "autoRamen": True,
        "autoBondFocus": True,
        "auto2xSpeed": True,
        "keepAutoUltsOn": True,
        "fightSecretBoss": False,
        "useSecretDivine": False,
    },
    "options": {
        "mode": "Farm",
        "summonSize": "x10",
        "salvageUpTo": "Epic",
        "equipPet": "Best",
        "raidBosses": "Gun Devil, Twin Devils, Siege Golem",
        "joinGuild": "",
        "tavernQuestHours": "Every quest",
        "redeemCodes": "",
    },
    "tuning": {
        "gemsToKeep": 0,
        "summonUntilPower": 87500,
        "summonBudget": 0,
        "actionDelaySec": 1.5,
    },
}


@contextmanager
def get_conn():
    conn = sqlite3.connect(DB_PATH, timeout=15.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db() -> None:
    with get_conn() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS accounts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                label TEXT NOT NULL,
                group_name TEXT NOT NULL DEFAULT 'Default',
                encrypted_cookie TEXT NOT NULL,
                cookie_fp TEXT NOT NULL,
                is_spare INTEGER NOT NULL DEFAULT 0,
                is_demo INTEGER NOT NULL DEFAULT 0,
                status TEXT NOT NULL DEFAULT 'idle',
                last_error TEXT NOT NULL DEFAULT '',
                profile_id INTEGER,
                created_at REAL NOT NULL,
                updated_at REAL NOT NULL
            );

            CREATE TABLE IF NOT EXISTS scripts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE,
                description TEXT NOT NULL DEFAULT '',
                code TEXT NOT NULL,
                created_at REAL NOT NULL,
                updated_at REAL NOT NULL
            );

            CREATE TABLE IF NOT EXISTS profiles (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE,
                place_id INTEGER NOT NULL DEFAULT 0,
                job_id TEXT NOT NULL DEFAULT '',
                script_id INTEGER,
                session_seconds INTEGER NOT NULL DEFAULT 3600,
                afk INTEGER NOT NULL DEFAULT 1,
                afk_fps INTEGER NOT NULL DEFAULT 2,
                no_physics INTEGER NOT NULL DEFAULT 1,
                lua_memory_mib INTEGER NOT NULL DEFAULT 16,
                stagger_seconds REAL NOT NULL DEFAULT 2.5,
                auto_restart INTEGER NOT NULL DEFAULT 1,
                auto_swap INTEGER NOT NULL DEFAULT 1,
                use_tmpfs INTEGER NOT NULL DEFAULT 1,
                created_at REAL NOT NULL,
                FOREIGN KEY (script_id) REFERENCES scripts(id) ON DELETE SET NULL
            );

            CREATE TABLE IF NOT EXISTS telemetry (
                account_id INTEGER PRIMARY KEY,
                primary_metric TEXT NOT NULL DEFAULT '-',
                secondary_metric TEXT NOT NULL DEFAULT '-',
                activity TEXT NOT NULL DEFAULT 'Idle',
                extra_json TEXT NOT NULL DEFAULT '{}',
                ram_mb REAL NOT NULL DEFAULT 0.0,
                cpu_pct REAL NOT NULL DEFAULT 0.0,
                uptime_sec INTEGER NOT NULL DEFAULT 0,
                restarts INTEGER NOT NULL DEFAULT 0,
                updated_at REAL NOT NULL,
                FOREIGN KEY (account_id) REFERENCES accounts(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS game_settings (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                settings_json TEXT NOT NULL,
                updated_at REAL NOT NULL
            );

            CREATE TABLE IF NOT EXISTS proxies (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                display TEXT NOT NULL,
                encrypted_url TEXT NOT NULL,
                group_name TEXT NOT NULL DEFAULT 'Default',
                enabled INTEGER NOT NULL DEFAULT 1,
                created_at REAL NOT NULL
            );

            CREATE TABLE IF NOT EXISTS games (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                slug TEXT NOT NULL UNIQUE,
                name TEXT NOT NULL,
                place_id INTEGER NOT NULL DEFAULT 0,
                accent TEXT NOT NULL DEFAULT '#10b981',
                mode TEXT NOT NULL DEFAULT 'universal',
                default_profile_id INTEGER,
                notes TEXT NOT NULL DEFAULT '',
                created_at REAL NOT NULL
            );

            CREATE TABLE IF NOT EXISTS vaults (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE,
                game_id INTEGER,
                color TEXT NOT NULL DEFAULT '#10b981',
                proxy_group TEXT NOT NULL DEFAULT 'Default',
                proxy_mode TEXT NOT NULL DEFAULT 'smart',
                proxy_countries_json TEXT NOT NULL DEFAULT '[]',
                notes TEXT NOT NULL DEFAULT '',
                created_at REAL NOT NULL,
                FOREIGN KEY (game_id) REFERENCES games(id) ON DELETE SET NULL
            );

            CREATE TABLE IF NOT EXISTS provider_configs (
                provider TEXT PRIMARY KEY,
                encrypted_secret TEXT NOT NULL DEFAULT '',
                meta_json TEXT NOT NULL DEFAULT '{}',
                updated_at REAL NOT NULL
            );
            """
        )

        # Safe migrations
        cols = {r["name"] for r in conn.execute("PRAGMA table_info(profiles)").fetchall()}
        if "no_game_scripts" not in cols:
            conn.execute("ALTER TABLE profiles ADD COLUMN no_game_scripts INTEGER NOT NULL DEFAULT 0")

        acc_cols = {r["name"] for r in conn.execute("PRAGMA table_info(accounts)").fetchall()}
        if "vault_id" not in acc_cols:
            conn.execute("ALTER TABLE accounts ADD COLUMN vault_id INTEGER")
        if "assigned_proxy_id" not in acc_cols:
            conn.execute("ALTER TABLE accounts ADD COLUMN assigned_proxy_id INTEGER")
        if "proxy_session_salt" not in acc_cols:
            conn.execute("ALTER TABLE accounts ADD COLUMN proxy_session_salt TEXT NOT NULL DEFAULT 's1'")

        game_cols = {r["name"] for r in conn.execute("PRAGMA table_info(games)").fetchall()}
        if "enabled" not in game_cols:
            conn.execute("ALTER TABLE games ADD COLUMN enabled INTEGER NOT NULL DEFAULT 1")

        vault_cols = {r["name"] for r in conn.execute("PRAGMA table_info(vaults)").fetchall()}
        if "proxy_mode" not in vault_cols:
            conn.execute("ALTER TABLE vaults ADD COLUMN proxy_mode TEXT NOT NULL DEFAULT 'smart'")
        if "proxy_countries_json" not in vault_cols:
            conn.execute("ALTER TABLE vaults ADD COLUMN proxy_countries_json TEXT NOT NULL DEFAULT '[]'")

        proxy_cols = {r["name"] for r in conn.execute("PRAGMA table_info(proxies)").fetchall()}
        for col_name, col_def in (
            ("pool_type", "TEXT NOT NULL DEFAULT 'custom'"),
            ("protocol", "TEXT NOT NULL DEFAULT 'http'"),
            ("country", "TEXT NOT NULL DEFAULT ''"),
            ("ping_ms", "REAL NOT NULL DEFAULT 0.0"),
            ("health", "TEXT NOT NULL DEFAULT 'untested'"),
            ("exit_ip", "TEXT NOT NULL DEFAULT ''"),
            ("external_id", "TEXT NOT NULL DEFAULT ''"),
            ("bytes_used", "INTEGER NOT NULL DEFAULT 0"),
            ("fail_count", "INTEGER NOT NULL DEFAULT 0"),
            ("last_checked_at", "REAL NOT NULL DEFAULT 0"),
        ):
            if col_name not in proxy_cols:
                conn.execute(f"ALTER TABLE proxies ADD COLUMN {col_name} {col_def}")

        now_boot = time.time()
        # Seed default games if empty
        if conn.execute("SELECT COUNT(*) FROM games").fetchone()[0] == 0:
            first_prof = conn.execute("SELECT id FROM profiles ORDER BY id ASC LIMIT 1").fetchone()
            first_prof_id = int(first_prof["id"]) if first_prof else None
            conn.execute(
                """
                INSERT INTO games (slug, name, place_id, accent, mode, default_profile_id, notes, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                ("animepixel", "Anime Pixel Legends", 127888232241302, "#10b981", "animepixel", first_prof_id, "Auto-farm + Live Inventory Snapshot", now_boot),
            )
            conn.execute(
                """
                INSERT INTO games (slug, name, place_id, accent, mode, default_profile_id, notes, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                ("universal", "Universal (Any Game)", 0, "#38bdf8", "universal", None, "Custom Luau script & generic TrackStats", now_boot),
            )

        # Seed default vault & link existing accounts
        if conn.execute("SELECT COUNT(*) FROM vaults").fetchone()[0] == 0:
            apl = conn.execute("SELECT id FROM games WHERE slug = 'animepixel' LIMIT 1").fetchone()
            apl_id = int(apl["id"]) if apl else None
            conn.execute(
                """
                INSERT INTO vaults (name, game_id, color, proxy_group, notes, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                ("Main Vault", apl_id, "#10b981", "Default", "Primary farming accounts", now_boot),
            )
        default_vault = conn.execute("SELECT id, name FROM vaults ORDER BY id ASC LIMIT 1").fetchone()
        if default_vault:
            conn.execute(
                "UPDATE accounts SET vault_id = ? WHERE vault_id IS NULL",
                (int(default_vault["id"]),),
            )

        cur = conn.execute("SELECT id FROM game_settings WHERE id = 1")
        if cur.fetchone() is None:
            conn.execute(
                "INSERT INTO game_settings (id, settings_json, updated_at) VALUES (1, ?, ?)",
                (json.dumps(DEFAULT_GAME_SETTINGS), time.time()),
            )

        # Reset any stale running statuses on clean boot
        conn.execute(
            "UPDATE accounts SET status = 'idle' WHERE status IN ('waiting', 'joining', 'running')"
        )

        now = time.time()
        # Seed default script and profile if empty
        cur = conn.execute("SELECT id FROM scripts LIMIT 1")
        row = cur.fetchone()
        if row is None:
            cur = conn.execute(
                """
                INSERT INTO scripts (name, description, code, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    DEFAULT_SCRIPT_NAME,
                    "Skrip starter ringan untuk kirim TrackStats (leaderstats/uptime) ke dashboard.",
                    DEFAULT_SCRIPT_CODE,
                    now,
                    now,
                ),
            )
            default_script_id = cur.lastrowid
        else:
            default_script_id = row["id"]

        cur = conn.execute("SELECT id FROM profiles LIMIT 1")
        if cur.fetchone() is None:
            conn.execute(
                """
                INSERT INTO profiles (
                    name, place_id, job_id, script_id, session_seconds,
                    afk, afk_fps, no_physics, lua_memory_mib,
                    stagger_seconds, auto_restart, auto_swap, use_tmpfs, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    "Ultra-Light AFK (Default)",
                    4483381587,
                    "",
                    default_script_id,
                    3600,
                    1,
                    2,
                    1,
                    16,
                    2.5,
                    1,
                    1,
                    1,
                    now,
                ),
            )


def list_accounts() -> list[dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT
                a.id, a.label, a.group_name, a.vault_id, a.assigned_proxy_id, a.cookie_fp, a.is_spare, a.is_demo,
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
                COALESCE(t.extra_json, '{}') AS extra_json,
                COALESCE(t.ram_mb, 0.0) AS ram_mb,
                COALESCE(t.cpu_pct, 0.0) AS cpu_pct,
                COALESCE(t.uptime_sec, 0) AS uptime_sec,
                COALESCE(t.restarts, 0) AS restarts
            FROM accounts a
            LEFT JOIN vaults v ON v.id = a.vault_id
            LEFT JOIN games g ON g.id = v.game_id
            LEFT JOIN proxies p ON p.id = a.assigned_proxy_id
            LEFT JOIN telemetry t ON t.account_id = a.id
            ORDER BY a.id ASC
            """
        ).fetchall()
        result = []
        for r in rows:
            d = dict(r)
            d["is_spare"] = bool(d["is_spare"])
            d["is_demo"] = bool(d["is_demo"])
            try:
                d["extra"] = json.loads(d.pop("extra_json", "{}"))
            except json.JSONDecodeError:
                d["extra"] = {}
            result.append(d)
        return result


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
) -> int:
    now = time.time()
    with get_conn() as conn:
        vid = vault_id
        vname = group_name
        if vid is not None:
            vrow = conn.execute("SELECT id, name FROM vaults WHERE id = ?", (vid,)).fetchone()
            if vrow:
                vname = vrow["name"]
            else:
                vid = None
        if vid is None:
            vrow = conn.execute("SELECT id, name FROM vaults ORDER BY id ASC LIMIT 1").fetchone()
            if vrow:
                vid = int(vrow["id"])
                if not vname or vname == "Default":
                    vname = vrow["name"]
        cur = conn.execute(
            """
            INSERT INTO accounts (
                label, group_name, vault_id, encrypted_cookie, cookie_fp,
                is_spare, is_demo, status, created_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, 'idle', ?, ?)
            """,
            (label, vname, vid, encrypted_cookie, cookie_fp, int(is_spare), int(is_demo), now, now),
        )
        acc_id = cur.lastrowid
        conn.execute(
            """
            INSERT INTO telemetry (account_id, updated_at)
            VALUES (?, ?)
            """,
            (acc_id, now),
        )
        return int(acc_id)


def update_account_meta(account_id: int, label: str | None = None, group_name: str | None = None, is_spare: bool | None = None) -> bool:
    fields = []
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
    """Create or update a remote (e.g. Google Colab) account row for live TrackStats."""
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
        conn.execute(
            "INSERT INTO telemetry (account_id, updated_at) VALUES (?, ?)",
            (acc_id, now),
        )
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
        cur = conn.execute("DELETE FROM scripts WHERE id = ?", (script_id,))
        return cur.rowcount > 0


def list_profiles() -> list[dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute("SELECT * FROM profiles ORDER BY id ASC").fetchall()
        res = []
        for r in rows:
            d = dict(r)
            for k in ("afk", "no_physics", "auto_restart", "auto_swap", "use_tmpfs", "no_game_scripts"):
                d[k] = bool(d.get(k, 0))
            res.append(d)
        return res


def get_profile(profile_id: int) -> dict[str, Any] | None:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM profiles WHERE id = ?", (profile_id,)).fetchone()
        if not row:
            return None
        d = dict(row)
        for k in ("afk", "no_physics", "auto_restart", "auto_swap", "use_tmpfs", "no_game_scripts"):
            d[k] = bool(d.get(k, 0))
        return d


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


def get_game_settings() -> dict[str, Any]:
    with get_conn() as conn:
        row = conn.execute("SELECT settings_json FROM game_settings WHERE id = 1").fetchone()
        if not row:
            return json.loads(json.dumps(DEFAULT_GAME_SETTINGS))
        try:
            stored = json.loads(row["settings_json"])
        except json.JSONDecodeError:
            return json.loads(json.dumps(DEFAULT_GAME_SETTINGS))
        merged = json.loads(json.dumps(DEFAULT_GAME_SETTINGS))
        for section in ("features", "options", "tuning"):
            if isinstance(stored.get(section), dict):
                merged[section].update(stored[section])
        return merged


def save_game_settings(settings: dict[str, Any]) -> dict[str, Any]:
    merged = json.loads(json.dumps(DEFAULT_GAME_SETTINGS))
    for section in ("features", "options", "tuning"):
        if isinstance(settings.get(section), dict):
            merged[section].update(settings[section])
    with get_conn() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO game_settings (id, settings_json, updated_at) VALUES (1, ?, ?)",
            (json.dumps(merged), time.time()),
        )
    return merged


def list_proxies(include_secret: bool = False, pool_type: str | None = None) -> list[dict[str, Any]]:
    with get_conn() as conn:
        if pool_type:
            rows = conn.execute(
                """
                SELECT p.*,
                       (SELECT COUNT(*) FROM accounts a WHERE a.assigned_proxy_id = p.id) AS assigned_accounts
                FROM proxies p
                WHERE p.pool_type = ?
                ORDER BY p.id ASC
                """,
                (pool_type,),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT p.*,
                       (SELECT COUNT(*) FROM accounts a WHERE a.assigned_proxy_id = p.id) AS assigned_accounts
                FROM proxies p
                ORDER BY p.id ASC
                """
            ).fetchall()
        res = []
        for r in rows:
            d = dict(r)
            d["enabled"] = bool(d["enabled"])
            if not include_secret:
                d.pop("encrypted_url", None)
            res.append(d)
        return res


def get_proxy(proxy_id: int, include_secret: bool = False) -> dict[str, Any] | None:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM proxies WHERE id = ?", (proxy_id,)).fetchone()
        if not row:
            return None
        d = dict(row)
        d["enabled"] = bool(d["enabled"])
        if not include_secret:
            d.pop("encrypted_url", None)
        return d


def add_proxy(
    display: str,
    encrypted_url: str,
    group_name: str = "Default",
    pool_type: str = "custom",
    protocol: str = "http",
    country: str = "",
    external_id: str = "",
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
            INSERT INTO proxies (display, encrypted_url, group_name, pool_type, protocol, country, external_id, enabled, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?)
            """,
            (display, encrypted_url, group_name, pool_type, protocol, country.upper(), external_id, time.time()),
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


def set_account_proxy(account_id: int, proxy_id: int | None) -> None:
    with get_conn() as conn:
        conn.execute("UPDATE accounts SET assigned_proxy_id = ? WHERE id = ?", (proxy_id, account_id))


def rotate_account_session_salt(account_id: int, new_salt: str) -> None:
    with get_conn() as conn:
        conn.execute("UPDATE accounts SET proxy_session_salt = ? WHERE id = ?", (new_salt[:12], account_id))


def add_provider_bytes(provider: str, delta_bytes: int) -> None:
    if delta_bytes <= 0:
        return
    with get_conn() as conn:
        row = conn.execute("SELECT meta_json FROM provider_configs WHERE provider = ?", (provider,)).fetchone()
        if not row:
            return
        try:
            meta = json.loads(row["meta_json"] or "{}")
        except json.JSONDecodeError:
            meta = {}
        meta["bytes_used"] = int(meta.get("bytes_used") or 0) + int(delta_bytes)
        conn.execute(
            "UPDATE provider_configs SET meta_json = ?, updated_at = ? WHERE provider = ?",
            (json.dumps(meta), time.time(), provider),
        )


def toggle_proxy(proxy_id: int, enabled: bool) -> bool:
    with get_conn() as conn:
        cur = conn.execute("UPDATE proxies SET enabled = ? WHERE id = ?", (int(enabled), proxy_id))
        return cur.rowcount > 0


def delete_proxy(proxy_id: int) -> bool:
    with get_conn() as conn:
        conn.execute("UPDATE accounts SET assigned_proxy_id = NULL WHERE assigned_proxy_id = ?", (proxy_id,))
        cur = conn.execute("DELETE FROM proxies WHERE id = ?", (proxy_id,))
        return cur.rowcount > 0


def clear_proxies(pool_type: str | None = None) -> int:
    with get_conn() as conn:
        if pool_type:
            conn.execute(
                "UPDATE accounts SET assigned_proxy_id = NULL WHERE assigned_proxy_id IN (SELECT id FROM proxies WHERE pool_type = ?)",
                (pool_type,),
            )
            cur = conn.execute("DELETE FROM proxies WHERE pool_type = ?", (pool_type,))
        else:
            conn.execute("UPDATE accounts SET assigned_proxy_id = NULL")
            cur = conn.execute("DELETE FROM proxies")
        return cur.rowcount


def get_provider_config(provider: str) -> dict[str, Any] | None:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM provider_configs WHERE provider = ?", (provider,)).fetchone()
        if not row:
            return None
        d = dict(row)
        try:
            d["meta"] = json.loads(d.pop("meta_json", "{}"))
        except json.JSONDecodeError:
            d["meta"] = {}
        return d


def save_provider_config(provider: str, encrypted_secret: str, meta: dict[str, Any] | None = None) -> None:
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO provider_configs (provider, encrypted_secret, meta_json, updated_at)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(provider) DO UPDATE SET
                encrypted_secret = excluded.encrypted_secret,
                meta_json = excluded.meta_json,
                updated_at = excluded.updated_at
            """,
            (provider, encrypted_secret, json.dumps(meta or {}), time.time()),
        )


def delete_provider_config(provider: str) -> bool:
    with get_conn() as conn:
        cur = conn.execute("DELETE FROM provider_configs WHERE provider = ?", (provider,))
        return cur.rowcount > 0


# ---------- Games & Multi-Vault CRUD ----------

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
        res = []
        for r in rows:
            d = dict(r)
            d["enabled"] = bool(d.get("enabled", 1))
            res.append(d)
        return res


def get_game(game_id: int) -> dict[str, Any] | None:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM games WHERE id = ?", (game_id,)).fetchone()
        if not row:
            return None
        d = dict(row)
        d["enabled"] = bool(d.get("enabled", 1))
        return d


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
        # Ensure unique slug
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


def list_vaults() -> list[dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT v.*,
                   COALESCE(g.name, 'Universal') AS game_name,
                   COALESCE(g.slug, 'universal') AS game_slug,
                   COALESCE(g.place_id, 0) AS place_id,
                   COALESCE(g.accent, v.color) AS game_accent,
                   (SELECT COUNT(*) FROM accounts a WHERE a.vault_id = v.id) AS total_accounts,
                   (SELECT COUNT(*) FROM accounts a WHERE a.vault_id = v.id AND a.status = 'running') AS running_accounts,
                   (SELECT COUNT(*) FROM accounts a WHERE a.vault_id = v.id AND a.status = 'issue') AS issue_accounts
            FROM vaults v
            LEFT JOIN games g ON g.id = v.game_id
            ORDER BY v.id ASC
            """
        ).fetchall()
        res = []
        for r in rows:
            d = dict(r)
            d["proxy_mode"] = d.get("proxy_mode") or "smart"
            try:
                d["proxy_countries"] = json.loads(d.pop("proxy_countries_json", "[]") or "[]")
            except json.JSONDecodeError:
                d["proxy_countries"] = []
            res.append(d)
        return res


def get_vault(vault_id: int) -> dict[str, Any] | None:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM vaults WHERE id = ?", (vault_id,)).fetchone()
        if not row:
            return None
        d = dict(row)
        d["proxy_mode"] = d.get("proxy_mode") or "smart"
        try:
            d["proxy_countries"] = json.loads(d.pop("proxy_countries_json", "[]") or "[]")
        except json.JSONDecodeError:
            d["proxy_countries"] = []
        return d


def save_vault(
    name: str,
    game_id: int | None = None,
    color: str = "#10b981",
    proxy_group: str = "Default",
    proxy_mode: str = "smart",
    proxy_countries: list[str] | None = None,
    notes: str = "",
    vault_id: int | None = None,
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
                (name.strip(), game_id, color, proxy_group.strip() or "Default", mode, countries_json, notes.strip(), vault_id),
            )
            conn.execute("UPDATE accounts SET group_name = ? WHERE vault_id = ?", (name.strip(), vault_id))
            return vault_id
        cur = conn.execute(
            """
            INSERT INTO vaults (name, game_id, color, proxy_group, proxy_mode, proxy_countries_json, notes, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (name.strip(), game_id, color, proxy_group.strip() or "Default", mode, countries_json, notes.strip(), now),
        )
        return int(cur.lastrowid)


def delete_vault(vault_id: int, delete_accounts_inside: bool = False) -> bool:
    with get_conn() as conn:
        fallback = conn.execute("SELECT id, name FROM vaults WHERE id != ? ORDER BY id ASC LIMIT 1", (vault_id,)).fetchone()
        if delete_accounts_inside or not fallback:
            conn.execute("DELETE FROM accounts WHERE vault_id = ?", (vault_id,))
        else:
            conn.execute(
                "UPDATE accounts SET vault_id = ?, group_name = ? WHERE vault_id = ?",
                (int(fallback["id"]), fallback["name"], vault_id),
            )
        cur = conn.execute("DELETE FROM vaults WHERE id = ?", (vault_id,))
        return cur.rowcount > 0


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
