"""Pure-stdlib ASGI HTTP & WebSocket test client + isolated temp-DB environment helper.

Zero third-party dependencies (no httpx/pytest required). Guarantees production `data/`
and `data/panel.db` are never touched during tests.
"""

from __future__ import annotations

import asyncio
from http.cookies import SimpleCookie
import json
import os
from pathlib import Path
import sys
import tempfile
from typing import Any
from urllib.parse import urlsplit

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))


def create_isolated_temp_env() -> tuple[tempfile.TemporaryDirectory[str], Path]:
    """Configure env vars + config/db paths to an isolated temporary directory BEFORE importing app."""
    tmp = tempfile.TemporaryDirectory(prefix="naathfarm_test_")
    base = Path(tmp.name)
    data_dir = base / "data"
    data_dir.mkdir(parents=True, exist_ok=True)

    os.environ["ROVE_PANEL_KEY"] = "synthetic-test-master-key-do-not-use-prod"
    os.environ["NAATH_INGEST_TOKEN"] = "nf_test_ingest_token_1234567890abcdef"
    os.environ["NAATH_OWNER_KEY"] = "nf_owner_test_key_1234567890"
    os.environ["NAATH_SESSION_SECRET"] = "test-session-secret-0123456789abcdef0123456789"

    import config

    config.DATA_DIR = data_dir
    config.SECRETS_DIR = data_dir / "runtime_secrets"
    config.SCRIPTS_DIR = data_dir / "runtime_scripts"
    config.DB_PATH = data_dir / "panel.db"
    config.MASTER_KEY_PATH = data_dir / ".master.key"

    if "db" in sys.modules:
        import db as _db

        _db.DB_PATH = config.DB_PATH
        if "database.connection" in sys.modules:
            import database.connection as _conn

            _conn.set_db_path(config.DB_PATH)
    if "vault" in sys.modules:
        import vault as _vault

        _vault.MASTER_KEY_PATH = config.MASTER_KEY_PATH
        _vault.SECRETS_DIR = config.SECRETS_DIR
    if "worker" in sys.modules:
        import worker as _worker

        _worker.SECRETS_DIR = config.SECRETS_DIR
        _worker.SCRIPTS_DIR = config.SCRIPTS_DIR
        _worker.LOGS_DIR = config.DATA_DIR / "logs"
    return tmp, data_dir


class SimpleResponse:
    def __init__(self, status_code: int, headers: list[tuple[bytes, bytes]], body: bytes) -> None:
        self.status_code = status_code
        self.raw_headers = headers
        self.headers: dict[str, str] = {}
        self.set_cookies: list[str] = []
        for k, v in headers:
            kl = k.decode("latin-1").lower()
            vs = v.decode("latin-1")
            if kl == "set-cookie":
                self.set_cookies.append(vs)
            self.headers[kl] = vs
        self.content = body
        self.text = body.decode("utf-8", errors="replace")

    def json(self) -> Any:
        return json.loads(self.text)


class ASGIAppClient:
    """In-process ASGI HTTP & WebSocket client with cookie jar support."""

    def __init__(self, asgi_app: Any) -> None:
        self.asgi_app = asgi_app
        self.cookies: dict[str, str] = {}

    def clear_cookies(self) -> None:
        self.cookies.clear()

    def _apply_set_cookies(self, raw_list: list[str]) -> None:
        for sc in raw_list:
            jar = SimpleCookie()
            jar.load(sc)
            for name, morsel in jar.items():
                if morsel["max-age"] == "0" or morsel.value == "":
                    self.cookies.pop(name, None)
                else:
                    self.cookies[name] = morsel.value

    async def _request_async(
        self,
        method: str,
        url: str,
        json_body: Any = None,
        headers: dict[str, str] | None = None,
        client_host: str = "127.0.0.1",
    ) -> SimpleResponse:
        parts = urlsplit(url)
        body = b""
        req_headers: list[tuple[bytes, bytes]] = [(b"host", b"127.0.0.1:8080")]
        hdr_map = {k.lower(): v for k, v in (headers or {}).items()}
        if json_body is not None:
            body = json.dumps(json_body).encode("utf-8")
            hdr_map.setdefault("content-type", "application/json")
        hdr_map.setdefault("content-length", str(len(body)))
        if self.cookies and "cookie" not in hdr_map:
            hdr_map["cookie"] = "; ".join(f"{k}={v}" for k, v in self.cookies.items())
        for k, v in hdr_map.items():
            req_headers.append((k.encode("latin-1"), str(v).encode("latin-1")))

        scope = {
            "type": "http",
            "asgi": {"version": "3.0"},
            "http_version": "1.1",
            "method": method.upper(),
            "scheme": "http",
            "path": parts.path,
            "raw_path": parts.path.encode("ascii"),
            "query_string": parts.query.encode("ascii"),
            "headers": req_headers,
            "client": (client_host, 50000),
            "server": ("127.0.0.1", 8080),
        }

        sent = False
        done = asyncio.Event()

        async def receive() -> dict[str, Any]:
            nonlocal sent
            if not sent:
                sent = True
                return {"type": "http.request", "body": body, "more_body": False}
            await done.wait()
            return {"type": "http.disconnect"}

        status_code = 500
        resp_headers: list[tuple[bytes, bytes]] = []
        chunks: list[bytes] = []

        async def send(msg: dict[str, Any]) -> None:
            nonlocal status_code, resp_headers
            if msg["type"] == "http.response.start":
                status_code = int(msg["status"])
                resp_headers = list(msg.get("headers") or [])
            elif msg["type"] == "http.response.body":
                chunks.append(msg.get("body") or b"")
                if not msg.get("more_body", False):
                    done.set()

        await self.asgi_app(scope, receive, send)
        resp = SimpleResponse(status_code, resp_headers, b"".join(chunks))
        self._apply_set_cookies(resp.set_cookies)
        return resp

    def request(
        self,
        method: str,
        url: str,
        json_body: Any = None,
        headers: dict[str, str] | None = None,
        client_host: str = "127.0.0.1",
    ) -> SimpleResponse:
        return asyncio.run(self._request_async(method, url, json_body=json_body, headers=headers, client_host=client_host))

    def get(self, url: str, headers: dict[str, str] | None = None, client_host: str = "127.0.0.1") -> SimpleResponse:
        return self.request("GET", url, headers=headers, client_host=client_host)

    def post(self, url: str, json_body: Any = None, headers: dict[str, str] | None = None) -> SimpleResponse:
        return self.request("POST", url, json_body=json_body, headers=headers)

    def put(self, url: str, json_body: Any = None, headers: dict[str, str] | None = None) -> SimpleResponse:
        return self.request("PUT", url, json_body=json_body, headers=headers)

    def patch(self, url: str, json_body: Any = None, headers: dict[str, str] | None = None) -> SimpleResponse:
        return self.request("PATCH", url, json_body=json_body, headers=headers)

    def delete(self, url: str, headers: dict[str, str] | None = None) -> SimpleResponse:
        return self.request("DELETE", url, headers=headers)

    async def _ws_probe_async(self, path: str = "/ws") -> list[dict[str, Any]]:
        req_headers: list[tuple[bytes, bytes]] = [(b"host", b"127.0.0.1:8080")]
        if self.cookies:
            cookie_hdr = "; ".join(f"{k}={v}" for k, v in self.cookies.items())
            req_headers.append((b"cookie", cookie_hdr.encode("latin-1")))
        scope = {
            "type": "websocket",
            "asgi": {"version": "3.0"},
            "http_version": "1.1",
            "scheme": "ws",
            "path": path,
            "raw_path": path.encode("ascii"),
            "query_string": b"",
            "headers": req_headers,
            "client": ("127.0.0.1", 50001),
            "server": ("127.0.0.1", 8080),
            "subprotocols": [],
        }

        events_sent: list[dict[str, Any]] = []
        in_q: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
        await in_q.put({"type": "websocket.connect"})
        got_first = asyncio.Event()

        async def receive() -> dict[str, Any]:
            return await in_q.get()

        async def send(msg: dict[str, Any]) -> None:
            events_sent.append(msg)
            if msg["type"] in ("websocket.send", "websocket.close"):
                got_first.set()

        task = asyncio.create_task(self.asgi_app(scope, receive, send))
        try:
            await asyncio.wait_for(got_first.wait(), timeout=5.0)
        finally:
            if not task.done():
                task.cancel()
                try:
                    await task
                except (asyncio.CancelledError, Exception):
                    pass
        return events_sent

    def ws_connect_once(self, path: str = "/ws") -> list[dict[str, Any]]:
        return asyncio.run(self._ws_probe_async(path))
