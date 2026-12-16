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
        "autoFreeSummon": True,
        "smartBannerSniper": False,
        "autoBestTeam": True,
        "autoLevelTeam": True,
        "autoGear": True,
        "autoUpgradeGear": True,
        "autoLimitBreakGear": True,
        "autoReforgeGear": False,
        "autoUnequipAboveCap": True,
        "autoAwaken": True,
        "autoCrest": True,
        "autoSalvage": True,
        "smartSalvageLegend": True,
        "autoPets": True,
        "autoHatchEggs": False,
        "autoFusePets": True,
        "autoSellCommonPets": True,
        "smartSellLegendPets": True,
        "keepShinyPets": True,
        "autoClaim": True,
        "autoMissions": True,
        "autoDaily": True,
        "autoOfflineClaim": True,
        "autoWorldBoss": True,
        "autoOpenWbBags": True,
        "autoRaid": True,
        "raidAutoRepeat": True,
        "autoBossRush": True,
        "autoElementalRush": True,
        "autoArena": True,
        "autoGuild": True,
        "autoGuildBoss": True,
        "autoGuildDonate": False,
        "autoTavern": True,
        "tavernFreeReroll": False,
        "autoRamen": True,
        "autoBondFocus": True,
        "auto2xSpeed": True,
        "keepAutoUltsOn": True,
        "autoWaveStallReset": True,
        "autoRedeemBuiltinCodes": True,
        "fightSecretBoss": False,
        "useSecretDivine": False,
        "keepSummonedSecretInBag": True,
        "autoAuctionList": False,
        "autoAuctionClaimMail": True,
        "auctionSpamWhenFull": True,
        "auctionSkipUpgradedGear": True,
        "auctionSkipShinyPets": True,
    },
    "options": {
        "mode": "Auto Balanced",
        "storyDifficulty": "Auto Highest",
        "storyTargetMode": "Push Next Stage",
        "raidBosses": "Arsenal Horror, Siege Golem, Twin Devils",
        "raidDifficulty": "Auto Highest",
        "raidPartyMode": "Solo",
        "elemRushBosses": "Puck, Guanyin, Ifrit, Adam, Statue of God",
        "arenaTarget": "Lowest Power",
        "summonBanner": "standard",
        "summonTier": "normal",
        "summonSize": "x50",
        "targetMythicCombo": "brothers_nazarick",
        "heroMaxEquipRarity": "Any (All Rarities)",
        "gearMaxEquipRarity": "Any (All Rarities)",
        "gearUpgradeMinRarity": "Legendary+",
        "salvageUpTo": "Epic",
        "reforgeTargetGrade": "A",
        "crestMinTier": "Mythic+",
        "equipPet": "Best",
        "hatchEggType": "Both",
        "sellPetsUpTo": "Common",
        "joinGuild": "",
        "tavernQuestHours": "Every quest",
        "ramenPreferredMeal": "Auto Best",
        "redeemCodes": "",
        "auctionCategory": "All Matching",
        "auctionGearMinRarity": "Mythic Only (Keep Secret/Divine Safe)",
        "auctionPetMinRarity": "Mythic Only (Keep Secret/Divine Safe)",
        "auctionStackKinds": "mtoken, ekey, beast",
        "auctionItemFilter": "",
        "auctionDuration": "1h",
        "auctionPriceMode": "Custom Fixed Price",
    },
    "tuning": {
        "waveResetAt": 0,
        "storyTargetStage": 65,
        "raidIntervalSec": 60,
        "bossRushStopAt": 0,
        "elemKeysToKeep": 0,
        "gemsToKeep": 0,
        "summonUntilPower": 87500,
        "summonBudget": 0,
        "maxGearLevel": 10,
        "maxGearStars": 5,
        "oreToKeep": 10000,
        "crestTokensToKeep": 0,
        "actionDelaySec": 1.5,
        "auctionStartPrice": 0,
        "auctionBuyoutPrice": 0,
        "auctionStackQty": 1,
        "auctionMinGemsForFee": 0,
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
                encrypted_password TEXT NOT NULL DEFAULT '',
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

            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL UNIQUE COLLATE NOCASE,
                email TEXT NOT NULL DEFAULT '',
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL DEFAULT 'member',
                max_tabs INTEGER NOT NULL DEFAULT 0,
                expires_at REAL,
                is_banned INTEGER NOT NULL DEFAULT 0,
                created_at REAL NOT NULL
            );

            CREATE TABLE IF NOT EXISTS license_keys (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                code TEXT NOT NULL UNIQUE,
                tabs INTEGER NOT NULL DEFAULT 50,
                duration_days INTEGER NOT NULL DEFAULT 7,
                note TEXT NOT NULL DEFAULT '',
                redeemed_by INTEGER,
                redeemed_at REAL,
                created_at REAL NOT NULL,
                FOREIGN KEY (redeemed_by) REFERENCES users(id) ON DELETE SET NULL
            );

            CREATE TABLE IF NOT EXISTS user_game_settings (
                user_id INTEGER PRIMARY KEY,
                settings_json TEXT NOT NULL,
                updated_at REAL NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS vault_game_settings (
                vault_id INTEGER PRIMARY KEY,
                user_id INTEGER,
                settings_json TEXT NOT NULL,
                updated_at REAL NOT NULL,
                FOREIGN KEY (vault_id) REFERENCES vaults(id) ON DELETE CASCADE,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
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
        if "user_id" not in acc_cols:
            conn.execute("ALTER TABLE accounts ADD COLUMN user_id INTEGER")
        if "encrypted_password" not in acc_cols:
            conn.execute("ALTER TABLE accounts ADD COLUMN encrypted_password TEXT NOT NULL DEFAULT ''")

        game_cols = {r["name"] for r in conn.execute("PRAGMA table_info(games)").fetchall()}
        if "enabled" not in game_cols:
            conn.execute("ALTER TABLE games ADD COLUMN enabled INTEGER NOT NULL DEFAULT 1")

        user_cols = {r["name"] for r in conn.execute("PRAGMA table_info(users)").fetchall()}
        if "email" not in user_cols:
            conn.execute("ALTER TABLE users ADD COLUMN email TEXT NOT NULL DEFAULT ''")
        conn.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS idx_users_email_unique ON users(LOWER(email)) WHERE email != ''"
        )

        vault_cols = {r["name"] for r in conn.execute("PRAGMA table_info(vaults)").fetchall()}
        if "proxy_mode" not in vault_cols:
            conn.execute("ALTER TABLE vaults ADD COLUMN proxy_mode TEXT NOT NULL DEFAULT 'smart'")
        if "proxy_countries_json" not in vault_cols:
            conn.execute("ALTER TABLE vaults ADD COLUMN proxy_countries_json TEXT NOT NULL DEFAULT '[]'")
        if "script_id" not in vault_cols:
            conn.execute("ALTER TABLE vaults ADD COLUMN script_id INTEGER")
        if "user_id" not in vault_cols:
            # Rebuild vaults so UNIQUE is (user_id, name) instead of global name UNIQUE
            conn.execute("PRAGMA foreign_keys = OFF")
            conn.execute(
                """
                CREATE TABLE vaults_new (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER,
                    name TEXT NOT NULL,
                    game_id INTEGER,
                    color TEXT NOT NULL DEFAULT '#10b981',
                    proxy_group TEXT NOT NULL DEFAULT 'Default',
                    proxy_mode TEXT NOT NULL DEFAULT 'smart',
                    proxy_countries_json TEXT NOT NULL DEFAULT '[]',
                    notes TEXT NOT NULL DEFAULT '',
                    created_at REAL NOT NULL,
                    UNIQUE(user_id, name),
                    FOREIGN KEY (game_id) REFERENCES games(id) ON DELETE SET NULL
                )
                """
            )
            conn.execute(
                """
                INSERT INTO vaults_new (id, user_id, name, game_id, color, proxy_group, proxy_mode, proxy_countries_json, notes, created_at)
                SELECT id, NULL, name, game_id, color, proxy_group,
                       COALESCE(proxy_mode, 'smart'), COALESCE(proxy_countries_json, '[]'), notes, created_at
                FROM vaults
                """
            )
            conn.execute("DROP TABLE vaults")
            conn.execute("ALTER TABLE vaults_new RENAME TO vaults")
            conn.execute("PRAGMA foreign_keys = ON")

        proxy_cols = {r["name"] for r in conn.execute("PRAGMA table_info(proxies)").fetchall()}
        for col_name, col_def in (
            ("user_id", "INTEGER"),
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
                ("Main", apl_id, "#10b981", "Default", "", now_boot),
            )
        conn.execute("UPDATE vaults SET name = 'Main' WHERE name = 'Main Vault'")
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
        result = []
        for r in rows:
            d = dict(r)
            d["is_spare"] = bool(d["is_spare"])
            d["is_demo"] = bool(d["is_demo"])
            d["has_password"] = bool(d.get("has_password", 0))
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
                vrow = conn.execute("SELECT id, name FROM vaults WHERE user_id = ? ORDER BY id ASC LIMIT 1", (uid,)).fetchone()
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
            (uid, label, vname, vid, encrypted_cookie, encrypted_password or "", cookie_fp, int(is_spare), int(is_demo), now, now),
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
        conn.execute("UPDATE vaults SET script_id = NULL WHERE script_id = ?", (script_id,))
        conn.execute("UPDATE profiles SET script_id = NULL WHERE script_id = ?", (script_id,))
        cur = conn.execute("DELETE FROM scripts WHERE id = ?", (script_id,))
        return cur.rowcount > 0


def set_profile_script(profile_id: int, script_id: int | None) -> bool:
    with get_conn() as conn:
        cur = conn.execute(
            "UPDATE profiles SET script_id = ?, updated_at = ? WHERE id = ?",
            (int(script_id) if script_id is not None else None, time.time(), int(profile_id)),
        )
        return cur.rowcount > 0


def set_vault_script(vault_id: int, script_id: int | None) -> bool:
    with get_conn() as conn:
        cur = conn.execute(
            "UPDATE vaults SET script_id = ? WHERE id = ?",
            (int(script_id) if script_id is not None else None, int(vault_id)),
        )
        return cur.rowcount > 0


_SAFE_KEEP_FEATURES = frozenset(
    {
        "keepShinyPets",
        "keepSummonedSecretInBag",
        "auctionSkipUpgradedGear",
        "auctionSkipShinyPets",
    }
)


def is_no_script_settings(user_id: int | None = None, vault_id: int | None = None) -> bool:
    """True when Game Settings explicitly selects 'No Script (AFK Only)' with no active farm toggles."""
    gs = get_game_settings(user_id=user_id, vault_id=vault_id)
    mode = str((gs.get("options") or {}).get("mode") or "")
    if mode != "No Script (AFK Only)":
        return False
    feats = gs.get("features") or {}
    return not any(bool(v) for k, v in feats.items() if k not in _SAFE_KEEP_FEATURES)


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


def _merge_game_settings_json(raw_json: str) -> dict[str, Any]:
    merged = json.loads(json.dumps(DEFAULT_GAME_SETTINGS))
    try:
        stored = json.loads(raw_json)
    except (json.JSONDecodeError, TypeError):
        return merged
    if isinstance(stored, dict):
        for section in ("features", "options", "tuning"):
            if isinstance(stored.get(section), dict):
                merged[section].update(stored[section])
    return merged


def get_game_settings(user_id: int | None = None, vault_id: int | None = None) -> dict[str, Any]:
    with get_conn() as conn:
        row = None
        if vault_id is not None:
            row = conn.execute(
                "SELECT settings_json FROM vault_game_settings WHERE vault_id = ?",
                (int(vault_id),),
            ).fetchone()
        if not row and user_id is not None:
            row = conn.execute("SELECT settings_json FROM user_game_settings WHERE user_id = ?", (user_id,)).fetchone()
        if not row:
            row = conn.execute("SELECT settings_json FROM game_settings WHERE id = 1").fetchone()
        if not row:
            return json.loads(json.dumps(DEFAULT_GAME_SETTINGS))
        return _merge_game_settings_json(row["settings_json"])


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
        return {str(r["vault_id"]): _merge_game_settings_json(r["settings_json"]) for r in rows}


def save_game_settings(
    settings: dict[str, Any],
    user_id: int | None = None,
    vault_id: int | None = None,
) -> dict[str, Any]:
    merged = json.loads(json.dumps(DEFAULT_GAME_SETTINGS))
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
            # Show shared smart pool + this user's custom proxies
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
            (user_id if pool_type != "smart" else None, display, encrypted_url, group_name, pool_type, protocol, country.upper(), external_id, time.time()),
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
                (name.strip(), game_id, color, proxy_group.strip() or "Default", mode, countries_json, notes.strip(), vault_id),
            )
            conn.execute("UPDATE accounts SET group_name = ? WHERE vault_id = ?", (name.strip(), vault_id))
            return vault_id
        cur = conn.execute(
            """
            INSERT INTO vaults (user_id, name, game_id, color, proxy_group, proxy_mode, proxy_countries_json, notes, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (user_id, name.strip(), game_id, color, proxy_group.strip() or "Default", mode, countries_json, notes.strip(), now),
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


# ---------- Multi-User Auth & License Keys CRUD ----------

def count_users() -> int:
    with get_conn() as conn:
        return int(conn.execute("SELECT COUNT(*) FROM users").fetchone()[0])


def _serialize_user(row: sqlite3.Row | None) -> dict[str, Any] | None:
    if not row:
        return None
    d = dict(row)
    d["email"] = d.get("email") or ""
    d["is_banned"] = bool(d.get("is_banned", 0))
    d["is_owner"] = d.get("role") == "owner"
    exp = d.get("expires_at")
    d["is_expired"] = bool(exp is not None and exp < time.time() and not d["is_owner"])
    return d


def get_user_by_id(user_id: int) -> dict[str, Any] | None:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        return _serialize_user(row)


def get_user_by_username(username: str) -> dict[str, Any] | None:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM users WHERE username = ? COLLATE NOCASE", (username.strip(),)).fetchone()
        return _serialize_user(row)


def get_user_by_email(email: str) -> dict[str, Any] | None:
    norm = email.strip().lower()
    if not norm:
        return None
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM users WHERE email != '' AND LOWER(email) = ?", (norm,)).fetchone()
        return _serialize_user(row)


def get_user_by_login(identifier: str) -> dict[str, Any] | None:
    ident = identifier.strip()
    if not ident:
        return None
    with get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM users WHERE username = ? COLLATE NOCASE OR (email != '' AND LOWER(email) = LOWER(?))",
            (ident, ident),
        ).fetchone()
        return _serialize_user(row)


def create_user(
    username: str,
    password_hash: str,
    role: str = "member",
    max_tabs: int = 0,
    expires_at: float | None = None,
    email: str = "",
) -> int:
    now = time.time()
    norm_email = email.strip().lower()
    with get_conn() as conn:
        cur = conn.execute(
            """
            INSERT INTO users (username, email, password_hash, role, max_tabs, expires_at, is_banned, created_at)
            VALUES (?, ?, ?, ?, ?, ?, 0, ?)
            """,
            (username.strip(), norm_email, password_hash, role, int(max_tabs), expires_at, now),
        )
        uid = int(cur.lastrowid)
        if role == "member":
            # Provision a clean default vault for the new customer
            apl = conn.execute("SELECT id FROM games WHERE enabled = 1 ORDER BY id ASC LIMIT 1").fetchone()
            gid = int(apl["id"]) if apl else None
            conn.execute(
                """
                INSERT INTO vaults (user_id, name, game_id, color, proxy_group, proxy_mode, proxy_countries_json, notes, created_at)
                VALUES (?, 'Main', ?, '#10b981', 'Default', 'smart', '[]', '', ?)
                """,
                (uid, gid, now),
            )
        return uid


def claim_legacy_data_for_owner(owner_id: int) -> None:
    """Attach pre-existing single-tenant vaults, accounts, and custom proxies to the newly created Owner."""
    with get_conn() as conn:
        conn.execute("UPDATE vaults SET user_id = ? WHERE user_id IS NULL", (owner_id,))
        conn.execute("UPDATE accounts SET user_id = ? WHERE user_id IS NULL", (owner_id,))
        conn.execute("UPDATE proxies SET user_id = ? WHERE pool_type != 'smart' AND user_id IS NULL", (owner_id,))
        # Ensure owner has at least 1 vault
        if conn.execute("SELECT COUNT(*) FROM vaults WHERE user_id = ?", (owner_id,)).fetchone()[0] == 0:
            apl = conn.execute("SELECT id FROM games WHERE enabled = 1 ORDER BY id ASC LIMIT 1").fetchone()
            gid = int(apl["id"]) if apl else None
            conn.execute(
                """
                INSERT INTO vaults (user_id, name, game_id, color, proxy_group, proxy_mode, proxy_countries_json, notes, created_at)
                VALUES (?, 'Main', ?, '#10b981', 'Default', 'smart', '[]', '', ?)
                """,
                (owner_id, gid, time.time()),
            )


def list_users_admin() -> list[dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT u.id, u.username, u.email, u.role, u.max_tabs, u.expires_at, u.is_banned, u.created_at,
                   (SELECT COUNT(*) FROM vaults v WHERE v.user_id = u.id) AS vault_count,
                   (SELECT COUNT(*) FROM accounts a WHERE a.user_id = u.id) AS total_accounts,
                   (SELECT COUNT(*) FROM accounts a WHERE a.user_id = u.id AND a.status IN ('running', 'joining', 'waiting')) AS active_tabs
            FROM users u
            ORDER BY u.id ASC
            """
        ).fetchall()
        res = []
        now = time.time()
        for r in rows:
            d = dict(r)
            d["is_banned"] = bool(d.get("is_banned", 0))
            d["is_owner"] = d.get("role") == "owner"
            exp = d.get("expires_at")
            d["is_expired"] = bool(exp is not None and exp < now and not d["is_owner"])
            res.append(d)
        return res


def update_user_admin(
    user_id: int,
    max_tabs: int | None = None,
    extend_days: int | None = None,
    clear_expiry: bool = False,
    is_banned: bool | None = None,
) -> bool:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        if not row:
            return False
        new_tabs = int(max_tabs) if max_tabs is not None else int(row["max_tabs"])
        new_exp = row["expires_at"]
        if clear_expiry:
            new_exp = None
        elif extend_days is not None and extend_days > 0:
            base = max(time.time(), float(new_exp or 0.0))
            new_exp = base + int(extend_days) * 86400.0
        new_ban = int(bool(is_banned)) if is_banned is not None else int(row["is_banned"])
        conn.execute(
            "UPDATE users SET max_tabs = ?, expires_at = ?, is_banned = ? WHERE id = ?",
            (new_tabs, new_exp, new_ban, user_id),
        )
        return True


def create_license_keys(tabs: int, duration_days: int = 7, count: int = 1, note: str = "") -> list[dict[str, Any]]:
    import secrets as _sec
    now = time.time()
    created: list[dict[str, Any]] = []
    with get_conn() as conn:
        for _ in range(max(1, min(50, count))):
            rand = _sec.token_hex(3).upper()
            code = f"NF-{int(duration_days)}D-{int(tabs)}T-{rand}"
            cur = conn.execute(
                """
                INSERT INTO license_keys (code, tabs, duration_days, note, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (code, int(tabs), int(duration_days), note.strip(), now),
            )
            created.append(
                {
                    "id": int(cur.lastrowid),
                    "code": code,
                    "tabs": int(tabs),
                    "duration_days": int(duration_days),
                    "note": note.strip(),
                }
            )
    return created


def list_license_keys() -> list[dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT k.*, u.username AS redeemed_by_username
            FROM license_keys k
            LEFT JOIN users u ON u.id = k.redeemed_by
            ORDER BY k.id DESC
            LIMIT 100
            """
        ).fetchall()
        return [dict(r) for r in rows]


def delete_license_key(key_id: int) -> bool:
    with get_conn() as conn:
        cur = conn.execute("DELETE FROM license_keys WHERE id = ? AND redeemed_by IS NULL", (key_id,))
        return cur.rowcount > 0


def redeem_license_key(user_id: int, raw_code: str) -> dict[str, Any]:
    code = raw_code.strip().upper()
    now = time.time()
    with get_conn() as conn:
        krow = conn.execute("SELECT * FROM license_keys WHERE code = ?", (code,)).fetchone()
        if not krow:
            raise ValueError("License Key tidak ditemukan.")
        if krow["redeemed_by"] is not None:
            raise ValueError("License Key sudah pernah digunakan.")
        urow = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        if not urow:
            raise ValueError("User tidak ditemukan.")

        cur_exp = float(urow["expires_at"] or 0.0)
        cur_tabs = int(urow["max_tabs"] or 0)
        # If previous subscription expired, reset tabs to the new key's tabs; otherwise add tabs & extend expiry!
        if cur_exp > now:
            new_tabs = cur_tabs + int(krow["tabs"])
            new_exp = cur_exp + int(krow["duration_days"]) * 86400.0
        else:
            new_tabs = int(krow["tabs"])
            new_exp = now + int(krow["duration_days"]) * 86400.0

        conn.execute(
            "UPDATE license_keys SET redeemed_by = ?, redeemed_at = ? WHERE id = ?",
            (user_id, now, int(krow["id"])),
        )
        conn.execute(
            "UPDATE users SET max_tabs = ?, expires_at = ? WHERE id = ?",
            (new_tabs, new_exp, user_id),
        )
        return {
            "code": code,
            "added_tabs": int(krow["tabs"]),
            "duration_days": int(krow["duration_days"]),
            "max_tabs": new_tabs,
            "expires_at": new_exp,
        }
