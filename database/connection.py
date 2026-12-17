"""SQLite connection and transaction management (WAL + foreign keys + safe rollback/close)."""

from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path
import sqlite3
import sys
from typing import Iterator

import config

_custom_db_path: Path | None = None
_scoped_conn: ContextVar[tuple[Path, sqlite3.Connection] | None] = ContextVar("_scoped_conn", default=None)
_wal_initialized: set[Path] = set()


def set_db_path(path: Path | str | None) -> None:
    """Explicitly override the active SQLite file path (used by isolated tests)."""
    global _custom_db_path
    _custom_db_path = Path(path) if path is not None else None


def get_db_path() -> Path:
    """Resolve active SQLite path, staying synchronized with `db.DB_PATH` and `config.DB_PATH`."""
    if _custom_db_path is not None:
        return _custom_db_path
    db_mod = sys.modules.get("db")
    if db_mod is not None:
        mod_path = getattr(db_mod, "DB_PATH", None)
        if mod_path is not None and Path(mod_path) != Path(config.DB_PATH):
            return Path(mod_path)
    return Path(config.DB_PATH)


def _open_connection(db_path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path, timeout=15.0)
    conn.row_factory = sqlite3.Row
    resolved = db_path.resolve()
    if resolved not in _wal_initialized:
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA wal_autocheckpoint=4000;")
        _wal_initialized.add(resolved)
    conn.execute("PRAGMA synchronous=NORMAL;")
    conn.execute("PRAGMA temp_store=MEMORY;")
    conn.execute("PRAGMA cache_size=-16000;")
    conn.execute("PRAGMA busy_timeout=15000;")
    conn.execute("PRAGMA foreign_keys=ON;")
    return conn


@contextmanager
def connection_scope() -> Iterator[sqlite3.Connection]:
    """Reuse a single SQLite connection across nested `get_conn()` calls in one unit of work."""
    db_path = get_db_path()
    active = _scoped_conn.get()
    if active is not None and active[0] == db_path:
        yield active[1]
        return
    conn = _open_connection(db_path)
    token = _scoped_conn.set((db_path, conn))
    try:
        yield conn
        if conn.in_transaction:
            conn.commit()
    except Exception:
        if conn.in_transaction:
            conn.rollback()
        raise
    finally:
        _scoped_conn.reset(token)
        conn.close()


@contextmanager
def get_conn() -> Iterator[sqlite3.Connection]:
    """Open (or join an active scoped) WAL-enabled SQLite connection with auto-commit/rollback and close."""
    db_path = get_db_path()
    active = _scoped_conn.get()
    if active is not None and active[0] == db_path:
        yield active[1]
        return
    conn = _open_connection(db_path)
    try:
        yield conn
        if conn.in_transaction:
            conn.commit()
    except Exception:
        if conn.in_transaction:
            conn.rollback()
        raise
    finally:
        conn.close()


# Explicit alias for semantic transaction blocks
transaction = get_conn
