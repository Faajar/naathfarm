"""Canonical idempotent SQLite DDL for all 13 NaathFarm tables.

Note (KI-01 documented in KNOWN_ISSUES.md): `vaults` now includes `user_id`,
`script_id`, and `UNIQUE(user_id, name)` directly in canonical DDL so fresh
databases initialize cleanly on a single `init_db()` call without dropping columns.
"""

from __future__ import annotations

import sqlite3

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS accounts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    label TEXT NOT NULL,
    group_name TEXT NOT NULL DEFAULT 'Default',
    vault_id INTEGER,
    assigned_proxy_id INTEGER,
    proxy_session_salt TEXT NOT NULL DEFAULT 's1',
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
    no_game_scripts INTEGER NOT NULL DEFAULT 0,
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
    user_id INTEGER,
    display TEXT NOT NULL,
    encrypted_url TEXT NOT NULL,
    group_name TEXT NOT NULL DEFAULT 'Default',
    pool_type TEXT NOT NULL DEFAULT 'custom',
    protocol TEXT NOT NULL DEFAULT 'http',
    country TEXT NOT NULL DEFAULT '',
    ping_ms REAL NOT NULL DEFAULT 0.0,
    health TEXT NOT NULL DEFAULT 'untested',
    exit_ip TEXT NOT NULL DEFAULT '',
    external_id TEXT NOT NULL DEFAULT '',
    bytes_used INTEGER NOT NULL DEFAULT 0,
    fail_count INTEGER NOT NULL DEFAULT 0,
    last_checked_at REAL NOT NULL DEFAULT 0,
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
    enabled INTEGER NOT NULL DEFAULT 1,
    created_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS vaults (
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


INDEX_SQL = """
CREATE INDEX IF NOT EXISTS idx_accounts_user_id ON accounts(user_id);
CREATE INDEX IF NOT EXISTS idx_accounts_vault_status ON accounts(vault_id, status);
CREATE INDEX IF NOT EXISTS idx_accounts_assigned_proxy ON accounts(assigned_proxy_id);
CREATE INDEX IF NOT EXISTS idx_vaults_game_id ON vaults(game_id);
CREATE INDEX IF NOT EXISTS idx_proxies_pool_user ON proxies(pool_type, user_id);
"""


def create_tables(conn: sqlite3.Connection) -> None:
    """Create all canonical NaathFarm tables if they do not yet exist."""
    conn.executescript(SCHEMA_SQL)


def create_indexes(conn: sqlite3.Connection) -> None:
    """Create non-destructive secondary indexes supporting dashboard snapshot queries."""
    conn.executescript(INDEX_SQL)
