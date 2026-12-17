"""Runtime singleton managing secrets, encryption vault, fleet, and trade hub.

Centralizes previously import-time side effects (KI-04) so submodules can import cleanly
without touching production directories, while keeping `app:app` fully compatible.
"""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import hmac
import os
from pathlib import Path
import secrets

import config
import db
from trade_hub import TradeHubManager
from vault import CookieVault
from worker import FleetManager

SESSION_COOKIE_NAME = "nf_session"
OWNER_COOKIE_NAME = "nf_owner_session"


def _write_private_text(path: Path, content: str) -> None:
    """Write a secret file with owner-only creation mode on POSIX and strict ACLs on Windows."""
    if not config.IS_WINDOWS:
        fd = os.open(str(path), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                fh.write(content)
        except Exception:
            try:
                os.close(fd)
            except OSError:
                pass
            raise
    else:
        path.write_text(content, encoding="utf-8")
    config.lock_file_permissions(path)


def _load_or_create_secret(env_var: str, filename: str, min_len: int, prefix: str, token_bytes: int) -> str:
    env_val = os.environ.get(env_var, "").strip()
    if env_val:
        return env_val
    path = config.DATA_DIR / filename
    if path.is_file():
        existing = path.read_text(encoding="utf-8").strip()
        if len(existing) >= min_len:
            return existing
    created = prefix + secrets.token_urlsafe(token_bytes)
    _write_private_text(path, created + "\n")
    return created


@dataclass
class AppRuntime:
    vault: CookieVault
    fleet: FleetManager
    trade_hub: TradeHubManager
    ingest_token: str
    owner_key: str
    session_secret: str
    owner_session_token: str
    local_port: int

    def rotate_ingest_token(self) -> str:
        """Rotate X-Ingest-Token on disk and in live FleetManager immediately."""
        new_tok = "nf_" + secrets.token_urlsafe(24)
        tok_path = config.DATA_DIR / ".ingest.token"
        _write_private_text(tok_path, new_tok + "\n")
        self.ingest_token = new_tok
        self.fleet.ingest_token = new_tok
        return new_tok


_runtime: AppRuntime | None = None


def init_runtime(*, force_reinit: bool = False) -> AppRuntime:
    """Initialize directories, SQLite schema, vault, secrets, fleet, and trade hub."""
    global _runtime
    if _runtime is not None and not force_reinit:
        return _runtime

    config.ensure_dirs()
    db.init_db()
    vault = CookieVault()

    ingest_token = _load_or_create_secret("NAATH_INGEST_TOKEN", ".ingest.token", 16, "nf_", 24)
    owner_key = _load_or_create_secret("NAATH_OWNER_KEY", ".owner.key", 12, "nf_owner_", 18)
    session_secret = _load_or_create_secret("NAATH_SESSION_SECRET", ".session.secret", 24, "", 36)
    owner_session_token = hmac.new(
        owner_key.encode("utf-8"), b"naathfarm-owner-v1", hashlib.sha256
    ).hexdigest()
    local_port = int(os.environ.get("ROVE_PANEL_PORT", "8080"))

    fleet = FleetManager(vault, ingest_token=ingest_token, local_port=local_port)
    trade_hub = TradeHubManager(fleet)
    fleet.on_trade_line = trade_hub.handle_script_line

    _runtime = AppRuntime(
        vault=vault,
        fleet=fleet,
        trade_hub=trade_hub,
        ingest_token=ingest_token,
        owner_key=owner_key,
        session_secret=session_secret,
        owner_session_token=owner_session_token,
        local_port=local_port,
    )
    return _runtime


def get_runtime() -> AppRuntime:
    """Return active AppRuntime, lazily initializing if not yet started."""
    if _runtime is None:
        return init_runtime()
    return _runtime


def reset_runtime() -> None:
    """Reset runtime singleton (intended for isolated test teardown)."""
    global _runtime
    _runtime = None
