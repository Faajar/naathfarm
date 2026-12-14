"""AES-256-GCM encrypted cookie vault with zero plaintext display."""

import base64
import hashlib
import os
from pathlib import Path
import threading
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from config import MASTER_KEY_PATH, SECRETS_DIR, lock_directory_permissions, lock_file_permissions


class CookieVault:
    def __init__(self) -> None:
        self._key = self._load_or_create_key()
        self._aes = AESGCM(self._key)
        self._io_lock = threading.Lock()
        self._dir_locked = False

    def _load_or_create_key(self) -> bytes:
        env_key = os.environ.get("ROVE_PANEL_KEY", "").strip()
        if env_key:
            return hashlib.sha256(env_key.encode("utf-8")).digest()

        MASTER_KEY_PATH.parent.mkdir(parents=True, exist_ok=True)
        if MASTER_KEY_PATH.is_file():
            raw = MASTER_KEY_PATH.read_bytes().strip()
            decoded = base64.urlsafe_b64decode(raw)
            if len(decoded) == 32:
                return decoded

        key = os.urandom(32)
        MASTER_KEY_PATH.write_bytes(base64.urlsafe_b64encode(key))
        lock_file_permissions(MASTER_KEY_PATH)
        return key

    def encrypt(self, plaintext_cookie: str) -> str:
        nonce = os.urandom(12)
        ct = self._aes.encrypt(nonce, plaintext_cookie.strip().encode("utf-8"), None)
        return base64.b64encode(nonce + ct).decode("ascii")

    def decrypt(self, token: str) -> str:
        blob = base64.b64decode(token.encode("ascii"))
        nonce, ct = blob[:12], blob[12:]
        return self._aes.decrypt(nonce, ct, None).decode("utf-8")

    def fingerprint(self, plaintext_cookie: str) -> str:
        """Short non-reversible hash for deduplication / display."""
        return hashlib.sha256(plaintext_cookie.strip().encode("utf-8")).hexdigest()[:10]

    def materialize_cookie_file(self, account_id: int, encrypted_cookie: str) -> Path:
        """Write a temporary owner-only cookie file for a live rove worker (thread-safe ACLs)."""
        with self._io_lock:
            SECRETS_DIR.mkdir(parents=True, exist_ok=True)
            if not self._dir_locked:
                lock_directory_permissions(SECRETS_DIR)
                self._dir_locked = True
            path = SECRETS_DIR / f"acc_{account_id}.txt"
            plaintext = self.decrypt(encrypted_cookie)
            path.write_text(plaintext + "\n", encoding="utf-8")
            lock_file_permissions(path)
            return path

    def cleanup_cookie_file(self, account_id: int) -> None:
        path = SECRETS_DIR / f"acc_{account_id}.txt"
        try:
            if path.is_file():
                # Overwrite before unlink
                size = path.stat().st_size
                path.write_bytes(b"\x00" * max(size, 64))
                path.unlink()
        except OSError:
            pass
