"""External provider configuration repository (URnetwork, Smart Gateway, Premium Gateway)."""

from __future__ import annotations

import json
import time
from typing import Any

from database.connection import get_conn
from database.serializers import serialize_provider_row


def get_provider_config(provider: str) -> dict[str, Any] | None:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM provider_configs WHERE provider = ?", (provider,)).fetchone()
        return serialize_provider_row(row) if row else None


def get_provider_configs(providers: tuple[str, ...] | list[str]) -> dict[str, dict[str, Any]]:
    """Batch-fetch multiple provider config rows in a single SQLite query."""
    keys = [str(p) for p in providers if p]
    if not keys:
        return {}
    placeholders = ",".join("?" for _ in keys)
    with get_conn() as conn:
        rows = conn.execute(
            f"SELECT * FROM provider_configs WHERE provider IN ({placeholders})",
            tuple(keys),
        ).fetchall()
        return {str(r["provider"]): serialize_provider_row(r) for r in rows}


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
