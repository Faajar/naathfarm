"""NaathFarm — Async SmartProxy Local Bridge & Health Tester.

Translates standard local HTTP CONNECT (`http://acc_<id>:<secret>@127.0.0.1:<port>`)
from worker processes into ANY upstream proxy protocol without external dependencies:
  - `socks5h://` & `socks5://` (RFC 1928 with user/pass auth & remote DNS — URnetwork UR Pro!)
  - `https://` (TLS-to-proxy HTTP CONNECT — URnetwork Free/Pro HTTPS Proxy!)
  - `http://` (Standard HTTP CONNECT with Basic Auth)

Also tracks real-time bytes transferred, measures upstream proxy latency/exit IP,
and supports graceful failover when an upstream proxy is down.
"""

from __future__ import annotations

import asyncio
import base64
import json
import secrets
import ssl
import struct
import time
from typing import Any, Callable
from urllib.parse import unquote, urlparse

# Cookieless public static CDN & telemetry hosts that NEVER require account IP stickiness.
# Routing these directly (while keeping auth/users/gamejoin/apis/assetdelivery/www 100% on
# the sticky residential proxy) cuts residential proxy bandwidth by ~80-95% per join/rejoin.
CDN_DIRECT_EXACT_HOSTS: frozenset[str] = frozenset(
    {
        "rbxcdn.com",
        "contentdelivery.roblox.com",
        "clientsettings.roblox.com",
        "clientsettingscdn.roblox.com",
        "thumbnails.roblox.com",
        "ecsv2.roblox.com",
        "ephemeralcounters.api.roblox.com",
        "metrics.roblox.com",
        "tracing.roblox.com",
    }
)
CDN_DIRECT_HOST_SUFFIXES: tuple[str, ...] = (".rbxcdn.com",)


def is_cdn_direct_host(host: str) -> bool:
    """Return True iff `host` is a cookieless static CDN / telemetry domain safe to fetch directly."""
    h = (host or "").strip().lower().rstrip(".")
    if not h:
        return False
    if h in CDN_DIRECT_EXACT_HOSTS:
        return True
    return h.endswith(CDN_DIRECT_HOST_SUFFIXES)


def parse_proxy_url(raw_url: str) -> dict[str, Any]:
    """Parse http://, https://, socks5://, socks5h://, or ip:port[:user:pass]."""
    text = (raw_url or "").strip()
    if not text:
        raise ValueError("Empty proxy URL")

    if "://" not in text:
        parts = text.split(":")
        if len(parts) == 2:
            text = f"http://{parts[0]}:{parts[1]}"
        elif len(parts) == 4:
            text = f"http://{parts[2]}:{parts[3]}@{parts[0]}:{parts[1]}"
        else:
            raise ValueError(f"Unsupported proxy format: {text[:40]}")

    parsed = urlparse(text)
    scheme = (parsed.scheme or "http").lower()
    if scheme not in ("http", "https", "socks5", "socks5h"):
        raise ValueError(f"Unsupported proxy scheme: {scheme}")
    host = parsed.hostname
    if not host:
        raise ValueError("Missing proxy host")
    port = parsed.port or (443 if scheme == "https" else (1080 if scheme.startswith("socks") else 8080))
    username = unquote(parsed.username) if parsed.username is not None else None
    password = unquote(parsed.password) if parsed.password is not None else None
    return {
        "scheme": scheme,
        "host": host,
        "port": int(port),
        "username": username,
        "password": password,
        "url": text,
    }


def mask_proxy_display(raw_url: str) -> tuple[str, str]:
    """Return (masked_display, protocol_label) without exposing tokens/passwords."""
    p = parse_proxy_url(raw_url)
    scheme = p["scheme"]
    host = p["host"]
    port = p["port"]
    # URnetwork HTTPS proxy embeds token in the first subdomain label: https://<token>.<host>:<port>
    labels = host.split(".")
    if scheme == "https" and len(labels) >= 3 and len(labels[0]) >= 12:
        masked_host = f"{labels[0][:5]}…{labels[0][-3:]}.{'.'.join(labels[1:])}"
    else:
        masked_host = host
    return f"{scheme}://{masked_host}:{port}", scheme


REGION_ALIASES: dict[str, str] = {
    "ASIA": "asia",
    "EU": "eu",
    "EUROPE": "eu",
    "NA": "na",
    "LATAM": "latam",
    "SA": "sa",
    "AF": "af",
    "OC": "oc",
    "T1": "t1",
}


def parse_country_pool(raw: str | list[str] | None, fallback: str = "SG") -> list[str]:
    """Parse single or comma-separated country/region codes (e.g. 'ID', 'EU', 'ASIA,EU')."""
    if isinstance(raw, list):
        tokens = [str(x).strip().upper() for x in raw if str(x).strip()]
    else:
        tokens = [t.strip().upper() for t in str(raw or "").replace(";", ",").split(",") if t.strip()]
    cleaned = [t for t in tokens if t not in ("AUTO", "ANY", "BEST")]
    if cleaned:
        return cleaned
    fb = (fallback or "SG").strip().upper()
    return [fb if fb not in ("", "AUTO", "ANY", "BEST") else "SG"]


def expand_gateway_template(
    template_url: str,
    account_id: int,
    session_salt: str = "a1",
    country: str = "SG",
    session_ttl_min: int = 60,
) -> str:
    """Expand a Residential Gateway sticky proxy template with per-account session & country placeholders.

    Supported placeholders:
      {session}       -> unique alphanumeric sticky session id (e.g. nf312a1)
      {account_id}    -> numeric account id (e.g. 312)
      {country}       -> uppercase ISO country / region code (e.g. SG, EU)
      {country_lower} -> lowercase ISO country / region code (e.g. sg, eu)
      {ttl}           -> sticky session duration in minutes (e.g. 60)
    """
    pool = parse_country_pool(country, fallback="SG")
    cc = pool[int(account_id) % len(pool)]
    safe_salt = "".join(ch for ch in (session_salt or "a1") if ch.isalnum())[:8] or "a1"
    sess_id = f"nf{int(account_id)}{safe_salt}"
    out = (template_url or "").strip()
    reg = REGION_ALIASES.get(cc.upper())
    if reg:
        out = out.replace("-country-{country_lower}", f"-region-{reg}")
        out = out.replace("-country-{country}", f"-region-{reg}")
        out = out.replace("-region-{country_lower}", f"-region-{reg}")
        out = out.replace("-region-{country}", f"-region-{reg}")
        cc_lower = reg
        cc_upper = reg.upper()
    else:
        cc_lower = cc.lower()
        cc_upper = cc.upper()
    out = out.replace("{session}", sess_id)
    out = out.replace("{account_id}", str(int(account_id)))
    out = out.replace("{country}", cc_upper)
    out = out.replace("{country_lower}", cc_lower)
    out = out.replace("{ttl}", str(max(10, int(session_ttl_min or 60))))
    return out


async def open_upstream_tunnel(
    proxy_url: str,
    target_host: str,
    target_port: int,
    timeout: float = 12.0,
) -> tuple[asyncio.StreamReader, asyncio.StreamWriter]:
    """Open a TCP tunnel to (target_host, target_port) via HTTP, HTTPS (TLS), or SOCKS5/SOCKS5h proxy."""
    p = parse_proxy_url(proxy_url)
    scheme = p["scheme"]
    phost = p["host"]
    pport = p["port"]
    user = p["username"]
    pwd = p["password"]

    if scheme in ("socks5", "socks5h"):
        reader, writer = await asyncio.wait_for(asyncio.open_connection(phost, pport), timeout=timeout)
        try:
            # Greeting: offer No-Auth (0x00) and Username/Password (0x02) if credentials given
            if user is not None:
                writer.write(b"\x05\x02\x00\x02")
            else:
                writer.write(b"\x05\x01\x00")
            await writer.drain()

            ver, method = await asyncio.wait_for(reader.readexactly(2), timeout=timeout)
            if ver != 5:
                raise ConnectionError(f"Invalid SOCKS5 version: {ver}")
            if method == 0xFF:
                raise ConnectionError("SOCKS5 proxy rejected authentication methods")
            if method == 0x02:
                u_bytes = (user or "").encode("utf-8")[:255]
                p_bytes = (pwd if pwd is not None else "x").encode("utf-8")[:255]
                writer.write(bytes([1, len(u_bytes)]) + u_bytes + bytes([len(p_bytes)]) + p_bytes)
                await writer.drain()
                auth_ver, status = await asyncio.wait_for(reader.readexactly(2), timeout=timeout)
                if auth_ver != 1 or status != 0:
                    raise ConnectionError(f"SOCKS5 auth failed (status={status})")

            # CONNECT request using domain name ATYP=0x03 (remote DNS resolution = socks5h)
            host_bytes = target_host.encode("idna")
            if len(host_bytes) > 255:
                raise ValueError("Target hostname too long")
            req = b"\x05\x01\x00\x03" + bytes([len(host_bytes)]) + host_bytes + struct.pack("!H", target_port)
            writer.write(req)
            await writer.drain()

            hdr = await asyncio.wait_for(reader.readexactly(4), timeout=timeout)
            if hdr[0] != 5 or hdr[1] != 0:
                raise ConnectionError(f"SOCKS5 CONNECT failed (rep={hdr[1]})")
            atyp = hdr[3]
            if atyp == 1:  # IPv4
                await asyncio.wait_for(reader.readexactly(4 + 2), timeout=timeout)
            elif atyp == 3:  # Domain
                dlen = (await asyncio.wait_for(reader.readexactly(1), timeout=timeout))[0]
                await asyncio.wait_for(reader.readexactly(dlen + 2), timeout=timeout)
            elif atyp == 4:  # IPv6
                await asyncio.wait_for(reader.readexactly(16 + 2), timeout=timeout)
            else:
                raise ConnectionError(f"Unknown SOCKS5 ATYP {atyp}")
            return reader, writer
        except Exception:
            writer.close()
            try:
                await writer.wait_closed()
            except Exception:
                pass
            raise

    # HTTP or HTTPS (TLS-to-proxy) CONNECT
    ssl_ctx = ssl.create_default_context() if scheme == "https" else None
    server_hostname = phost if scheme == "https" else None
    reader, writer = await asyncio.wait_for(
        asyncio.open_connection(phost, pport, ssl=ssl_ctx, server_hostname=server_hostname),
        timeout=timeout,
    )
    try:
        lines = [
            f"CONNECT {target_host}:{target_port} HTTP/1.1",
            f"Host: {target_host}:{target_port}",
            "Proxy-Connection: keep-alive",
        ]
        if user is not None:
            raw_cred = f"{user}:{pwd or ''}".encode("utf-8")
            b64 = base64.b64encode(raw_cred).decode("ascii")
            lines.append(f"Proxy-Authorization: Basic {b64}")
        raw_req = ("\r\n".join(lines) + "\r\n\r\n").encode("ascii")
        writer.write(raw_req)
        await writer.drain()

        status_line = await asyncio.wait_for(reader.readline(), timeout=timeout)
        if not status_line:
            raise ConnectionError("Empty response from HTTP/HTTPS proxy")
        parts = status_line.decode("latin-1", errors="replace").strip().split(" ", 2)
        code = int(parts[1]) if len(parts) >= 2 and parts[1].isdigit() else 0
        # Consume remaining response headers
        while True:
            hdr_line = await asyncio.wait_for(reader.readline(), timeout=timeout)
            if not hdr_line or hdr_line in (b"\r\n", b"\n"):
                break
        if code != 200:
            raise ConnectionError(f"Proxy CONNECT rejected: {status_line.decode('latin-1', errors='replace').strip()}")
        return reader, writer
    except Exception:
        writer.close()
        try:
            await writer.wait_closed()
        except Exception:
            pass
        raise


async def test_proxy_health(proxy_url: str, timeout: float = 10.0) -> dict[str, Any]:
    """Probe an upstream proxy via HTTPS tunnel to ipinfo.io/json and measure real latency & exit IP/country."""
    t0 = time.perf_counter()
    target_host = "ipinfo.io"
    target_port = 443
    try:
        reader, writer = await open_upstream_tunnel(proxy_url, target_host, target_port, timeout=timeout)
        try:
            # Upgrade tunnel to TLS for target_host
            ssl_ctx = ssl.create_default_context()
            loop = asyncio.get_running_loop()
            transport = writer.transport
            protocol = transport.get_protocol()
            new_transport = await asyncio.wait_for(
                loop.start_tls(transport, protocol, ssl_ctx, server_hostname=target_host),
                timeout=timeout,
            )
            # Send minimal HTTPS GET
            req = (
                f"GET /json HTTP/1.1\r\n"
                f"Host: {target_host}\r\n"
                f"User-Agent: NaathFarm-HealthCheck/1.0\r\n"
                f"Accept: application/json\r\n"
                f"Connection: close\r\n\r\n"
            ).encode("ascii")
            new_transport.write(req)
            raw_resp = await asyncio.wait_for(reader.read(8192), timeout=timeout)
            ping_ms = round((time.perf_counter() - t0) * 1000.0, 1)

            text = raw_resp.decode("utf-8", errors="replace")
            body = text.split("\r\n\r\n", 1)[1] if "\r\n\r\n" in text else ""
            # Handle chunked encoding if present
            if body and not body.lstrip().startswith("{"):
                idx = body.find("{")
                if idx >= 0:
                    body = body[idx:]
                end = body.rfind("}")
                if end >= 0:
                    body = body[: end + 1]
            info = json.loads(body) if body.strip().startswith("{") else {}
            return {
                "ok": True,
                "ping_ms": ping_ms,
                "exit_ip": info.get("ip", ""),
                "country": (info.get("country") or "").upper(),
                "city": info.get("city", ""),
                "org": info.get("org", ""),
                "error": "",
            }
        finally:
            try:
                writer.close()
            except Exception:
                pass
    except Exception as exc:
        return {
            "ok": False,
            "ping_ms": round((time.perf_counter() - t0) * 1000.0, 1),
            "exit_ip": "",
            "country": "",
            "city": "",
            "org": "",
            "error": str(exc)[:180],
        }


class SmartProxyBridge:
    """Localhost HTTP-CONNECT proxy server routing each account to its sticky upstream proxy."""

    def __init__(
        self,
        resolve_upstream: Callable[[int], tuple[int | None, str | None]],
        on_traffic: Callable[[int, int], None] | None = None,
        on_failure: Callable[[int, int, str], None] | None = None,
        cdn_bypass: bool = True,
    ) -> None:
        self._resolve_upstream = resolve_upstream
        self._on_traffic = on_traffic
        self._on_failure = on_failure
        self.cdn_bypass = bool(cdn_bypass)
        self.direct_cdn_bytes: int = 0
        self.proxied_bytes: int = 0
        self.secret = secrets.token_urlsafe(12)
        self.port: int = 0
        self._server: asyncio.AbstractServer | None = None

    async def start(self) -> int:
        if self._server is not None:
            return self.port
        self._server = await asyncio.start_server(self._handle_client, "127.0.0.1", 0)
        sock = self._server.sockets[0]
        self.port = int(sock.getsockname()[1])
        return self.port

    async def stop(self) -> None:
        if self._server is not None:
            self._server.close()
            try:
                await self._server.wait_closed()
            except Exception:
                pass
            self._server = None
            self.port = 0

    def local_url_for_account(self, account_id: int) -> str | None:
        if not self.port:
            return None
        return f"http://acc_{account_id}:{self.secret}@127.0.0.1:{self.port}"

    def _extract_account_id(self, headers: dict[str, str]) -> int | None:
        auth = headers.get("proxy-authorization", "")
        if not auth.lower().startswith("basic "):
            return None
        try:
            decoded = base64.b64decode(auth.split(" ", 1)[1].strip()).decode("utf-8")
            user, pwd = decoded.split(":", 1)
            if not secrets.compare_digest(pwd, self.secret):
                return None
            if user.startswith("acc_"):
                return int(user[4:])
        except Exception:
            return None
        return None

    async def _pipe(
        self,
        src: asyncio.StreamReader,
        dst: asyncio.StreamWriter,
        proxy_id: int | None,
        is_direct_cdn: bool = False,
    ) -> None:
        pending = 0
        try:
            while True:
                chunk = await src.read(16384)
                if not chunk:
                    break
                dst.write(chunk)
                await dst.drain()
                n = len(chunk)
                pending += n
                if is_direct_cdn:
                    self.direct_cdn_bytes += n
                elif proxy_id:
                    self.proxied_bytes += n
                    if pending >= 65536 and self._on_traffic:
                        try:
                            self._on_traffic(proxy_id, pending)
                        except Exception:
                            pass
                        pending = 0
        except Exception:
            pass
        finally:
            if not is_direct_cdn and proxy_id and pending > 0 and self._on_traffic:
                try:
                    self._on_traffic(proxy_id, pending)
                except Exception:
                    pass
            try:
                dst.close()
            except Exception:
                pass

    async def _handle_client(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        up_writer: asyncio.StreamWriter | None = None
        try:
            req_line = await asyncio.wait_for(reader.readline(), timeout=10.0)
            if not req_line:
                return
            parts = req_line.decode("latin-1", errors="replace").strip().split(" ")
            if len(parts) < 3:
                writer.write(b"HTTP/1.1 400 Bad Request\r\n\r\n")
                await writer.drain()
                return
            method, target, _http_ver = parts[0].upper(), parts[1], parts[2]
            headers: dict[str, str] = {}
            raw_headers: list[bytes] = []
            while True:
                line = await asyncio.wait_for(reader.readline(), timeout=10.0)
                if not line or line in (b"\r\n", b"\n"):
                    break
                raw_headers.append(line)
                if b":" in line:
                    k, v = line.decode("latin-1", errors="replace").split(":", 1)
                    headers[k.strip().lower()] = v.strip()

            aid = self._extract_account_id(headers)
            if aid is None:
                writer.write(b"HTTP/1.1 407 Proxy Authentication Required\r\n\r\n")
                await writer.drain()
                return

            proxy_id, upstream_url = self._resolve_upstream(aid)

            if method == "CONNECT":
                if ":" in target:
                    t_host, t_port_s = target.rsplit(":", 1)
                    t_port = int(t_port_s)
                else:
                    t_host, t_port = target, 443

                bypass_cdn = self.cdn_bypass and is_cdn_direct_host(t_host)
                try:
                    if upstream_url and not bypass_cdn:
                        up_reader, up_writer = await open_upstream_tunnel(upstream_url, t_host, t_port, timeout=14.0)
                    else:
                        up_reader, up_writer = await asyncio.wait_for(asyncio.open_connection(t_host, t_port), timeout=14.0)
                except Exception as exc:
                    if bypass_cdn:
                        writer.write(b"HTTP/1.1 502 Bad Gateway\r\n\r\n")
                        await writer.drain()
                        return
                    if proxy_id and self._on_failure:
                        try:
                            self._on_failure(aid, proxy_id, str(exc))
                        except Exception:
                            pass
                    # Retry once with failover proxy if resolver provides another one
                    retry_pid, retry_url = self._resolve_upstream(aid)
                    if retry_url and retry_url != upstream_url:
                        try:
                            up_reader, up_writer = await open_upstream_tunnel(retry_url, t_host, t_port, timeout=14.0)
                            proxy_id = retry_pid
                        except Exception:
                            writer.write(b"HTTP/1.1 502 Bad Gateway\r\n\r\n")
                            await writer.drain()
                            return
                    else:
                        writer.write(b"HTTP/1.1 502 Bad Gateway\r\n\r\n")
                        await writer.drain()
                        return

                writer.write(b"HTTP/1.1 200 Connection Established\r\n\r\n")
                await writer.drain()

                eff_pid = None if bypass_cdn else proxy_id
                t1 = asyncio.create_task(self._pipe(reader, up_writer, eff_pid, is_direct_cdn=bypass_cdn))
                t2 = asyncio.create_task(self._pipe(up_reader, writer, eff_pid, is_direct_cdn=bypass_cdn))
                await asyncio.gather(t1, t2, return_exceptions=True)
            else:
                # Plain HTTP proxy request
                parsed = urlparse(target)
                t_host = parsed.hostname or headers.get("host", "").split(":")[0]
                t_port = parsed.port or 80
                path = parsed.path or "/"
                if parsed.query:
                    path += "?" + parsed.query
                bypass_cdn = self.cdn_bypass and is_cdn_direct_host(t_host)
                if upstream_url and not bypass_cdn:
                    up_reader, up_writer = await open_upstream_tunnel(upstream_url, t_host, t_port, timeout=14.0)
                else:
                    up_reader, up_writer = await asyncio.wait_for(asyncio.open_connection(t_host, t_port), timeout=14.0)

                fwd_headers = [
                    h for h in raw_headers if not h.lower().startswith((b"proxy-authorization:", b"proxy-connection:"))
                ]
                up_writer.write(f"{method} {path} HTTP/1.1\r\n".encode("ascii"))
                for h in fwd_headers:
                    up_writer.write(h)
                up_writer.write(b"\r\n")
                await up_writer.drain()

                eff_pid = None if bypass_cdn else proxy_id
                t1 = asyncio.create_task(self._pipe(reader, up_writer, eff_pid, is_direct_cdn=bypass_cdn))
                t2 = asyncio.create_task(self._pipe(up_reader, writer, eff_pid, is_direct_cdn=bypass_cdn))
                await asyncio.gather(t1, t2, return_exceptions=True)
        except Exception:
            pass
        finally:
            for w in (up_writer, writer):
                if w is not None:
                    try:
                        w.close()
                    except Exception:
                        pass
