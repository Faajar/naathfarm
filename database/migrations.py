"""Idempotent, non-destructive SQLite migrations and initial seed routines."""

from __future__ import annotations

import json
import sqlite3
import time

from database.connection import get_conn
from database.defaults import DEFAULT_GAME_SETTINGS, DEFAULT_SCRIPT_CODE, DEFAULT_SCRIPT_NAME
from database.schema import create_indexes, create_tables


def _table_columns(conn: sqlite3.Connection, table: str) -> set[str]:
    return {r["name"] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()}


def _run_column_migrations(conn: sqlite3.Connection) -> None:
    """Apply backward-compatible non-destructive column migrations for legacy SQLite files."""
    if "no_game_scripts" not in _table_columns(conn, "profiles"):
        conn.execute("ALTER TABLE profiles ADD COLUMN no_game_scripts INTEGER NOT NULL DEFAULT 0")

    acc_cols = _table_columns(conn, "accounts")
    for col_name, col_def in (
        ("vault_id", "INTEGER"),
        ("assigned_proxy_id", "INTEGER"),
        ("proxy_session_salt", "TEXT NOT NULL DEFAULT 's1'"),
        ("user_id", "INTEGER"),
        ("encrypted_password", "TEXT NOT NULL DEFAULT ''"),
    ):
        if col_name not in acc_cols:
            conn.execute(f"ALTER TABLE accounts ADD COLUMN {col_name} {col_def}")

    if "enabled" not in _table_columns(conn, "games"):
        conn.execute("ALTER TABLE games ADD COLUMN enabled INTEGER NOT NULL DEFAULT 1")

    user_cols = _table_columns(conn, "users")
    if "email" not in user_cols:
        conn.execute("ALTER TABLE users ADD COLUMN email TEXT NOT NULL DEFAULT ''")
    if "balance_idr" not in user_cols:
        conn.execute("ALTER TABLE users ADD COLUMN balance_idr INTEGER NOT NULL DEFAULT 0")
    conn.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_users_email_unique ON users(LOWER(email)) WHERE email != ''"
    )
    if "order_kind" not in _table_columns(conn, "billing_orders"):
        conn.execute("ALTER TABLE billing_orders ADD COLUMN order_kind TEXT NOT NULL DEFAULT 'plan'")

    vault_cols = _table_columns(conn, "vaults")
    if "proxy_mode" not in vault_cols:
        conn.execute("ALTER TABLE vaults ADD COLUMN proxy_mode TEXT NOT NULL DEFAULT 'smart'")
    if "proxy_countries_json" not in vault_cols:
        conn.execute("ALTER TABLE vaults ADD COLUMN proxy_countries_json TEXT NOT NULL DEFAULT '[]'")
    if "script_id" not in vault_cols:
        conn.execute("ALTER TABLE vaults ADD COLUMN script_id INTEGER")

    # Legacy pre-multi-tenant DB migration: rebuild vaults so UNIQUE is (user_id, name) while preserving script_id (KI-01)
    if "user_id" not in vault_cols:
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
                script_id INTEGER,
                notes TEXT NOT NULL DEFAULT '',
                created_at REAL NOT NULL,
                UNIQUE(user_id, name),
                FOREIGN KEY (game_id) REFERENCES games(id) ON DELETE SET NULL
            )
            """
        )
        conn.execute(
            """
            INSERT INTO vaults_new (
                id, user_id, name, game_id, color, proxy_group,
                proxy_mode, proxy_countries_json, script_id, notes, created_at
            )
            SELECT id, NULL, name, game_id, color, proxy_group,
                   COALESCE(proxy_mode, 'smart'), COALESCE(proxy_countries_json, '[]'),
                   script_id, notes, created_at
            FROM vaults
            """
        )
        conn.execute("DROP TABLE vaults")
        conn.execute("ALTER TABLE vaults_new RENAME TO vaults")
        conn.execute("PRAGMA foreign_keys = ON")

    proxy_cols = _table_columns(conn, "proxies")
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


def _seed_defaults(conn: sqlite3.Connection) -> None:
    """Seed initial games, default Main vault, global game settings, starter script, and default profile."""
    now_boot = time.time()

    if conn.execute("SELECT COUNT(*) FROM games").fetchone()[0] == 0:
        first_prof = conn.execute("SELECT id FROM profiles ORDER BY id ASC LIMIT 1").fetchone()
        first_prof_id = int(first_prof["id"]) if first_prof else None
        conn.execute(
            """
            INSERT INTO games (slug, name, place_id, accent, mode, default_profile_id, notes, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                "animepixel",
                "Anime Pixel Legends",
                127888232241302,
                "#10b981",
                "animepixel",
                first_prof_id,
                "Auto-farm + Live Inventory Snapshot",
                now_boot,
            ),
        )
        conn.execute(
            """
            INSERT INTO games (slug, name, place_id, accent, mode, default_profile_id, notes, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                "universal",
                "Universal (Any Game)",
                0,
                "#38bdf8",
                "universal",
                None,
                "Custom Luau script & generic TrackStats",
                now_boot,
            ),
        )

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

    if conn.execute("SELECT id FROM game_settings WHERE id = 1").fetchone() is None:
        conn.execute(
            "INSERT INTO game_settings (id, settings_json, updated_at) VALUES (1, ?, ?)",
            (json.dumps(DEFAULT_GAME_SETTINGS), time.time()),
        )

    conn.execute(
        "UPDATE accounts SET status = 'idle' WHERE status IN ('waiting', 'joining', 'running')"
    )

    now = time.time()
    row = conn.execute("SELECT id FROM scripts LIMIT 1").fetchone()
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

    if conn.execute("SELECT id FROM profiles LIMIT 1").fetchone() is None:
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

    if conn.execute("SELECT COUNT(*) FROM billing_plans").fetchone()[0] == 0:
        starter_plans = (
            (
                "starter-7d",
                "Starter 10 Tab (7 Hari)",
                10,
                7,
                25000,
                20000,
                "PROMO AWAL",
                "Paket hemat 10 tab paralel aktif 7 hari + Smart Proxy gratis.",
                10,
            ),
            (
                "pro-7d",
                "Pro 20 Tab (7 Hari)",
                20,
                7,
                50000,
                40000,
                "POPULER",
                "20 tab paralel aktif 7 hari — cocok multi-folder & Auto-Trade.",
                20,
            ),
            (
                "scale-7d",
                "Scale 50 Tab (7 Hari)",
                50,
                7,
                120000,
                95000,
                "HEMAT",
                "50 tab paralel aktif 7 hari untuk farming skala besar.",
                30,
            ),
            (
                "starter-30d",
                "Starter 10 Tab (30 Hari)",
                10,
                30,
                95000,
                75000,
                "BULANAN",
                "10 tab aktif 30 hari penuh, jauh lebih hemat dari mingguan.",
                40,
            ),
        )
        conn.executemany(
            """
            INSERT INTO billing_plans (
                slug, name, tabs, duration_days, price_idr, promo_price_idr,
                badge, description, sort_order, enabled, created_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?)
            """,
            [(*row, now, now) for row in starter_plans],
        )


def init_db() -> None:
    """Idempotently initialize schema, apply non-destructive migrations, ensure indexes, and seed defaults."""
    with get_conn() as conn:
        create_tables(conn)
        _run_column_migrations(conn)
        create_indexes(conn)
        _seed_defaults(conn)
