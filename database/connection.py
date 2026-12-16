"""SQLite connection and transaction management (WAL + foreign keys + safe rollback/close)."""

from __future__ import annotations

from contextlib import contextmanager
from pathlib import Path
import sqlite3
import sys
from typing import Iterator

import config

_custom_db_path: Path | None = None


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


@contextmanager
def get_conn() -> Iterator[sqlite3.Connection]:
    """Open a WAL-enabled SQLite connection with foreign keys, auto-commit, rollback on error, and guaranteed close."""
    conn = sqlite3.connect(get_db_path(), timeout=15.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


# Explicit alias for semantic transaction blocks
transaction = get_conn
