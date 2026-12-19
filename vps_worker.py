"""NaathFarm — Production Multi-VPS Worker Node Agent (Linux & Windows).

Connects outbound via HTTPS to the NaathFarm Master Dashboard using `X-Ingest-Token`
(no inbound firewall ports required on the worker VPS!).

Features:
  - Built-in local async `SmartProxyBridge` (handles socks5h://, https:// URnetwork, & http://)
  - Full `ROVE_NO_GAME_SCRIPTS=1` Ultra-Low RAM mode (~45-55 MB/tab), --afk, --no-physics
  - Linux `/dev/shm` RAM disk support + private owner-only cookie files (auto-wiped on exit)
  - Live RAM/CPU/TrackStats (`extra` inventory JSON) heartbeat & remote Start/Stop commands
  - Graceful SIGINT/SIGTERM cleanup

Usage (Linux VPS):
    PANEL_URL=https://panel.domainmu.com NODE_TOKEN=nf_... NODE_NAME=VPS-1 python3 vps_worker.py

Usage (Windows RDP PowerShell):
    $env:PANEL_URL="https://panel.domainmu.com"; $env:NODE_TOKEN="nf_..."; $env:NODE_NAME="RDP-1"; python vps_worker.py
"""

from __future__ import annotations

import argparse
import asyncio
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import platform
import random
import secrets
import signal
import subprocess
import threading
import time
from typing import Any
import urllib.error
import urllib.parse
import urllib.request

import psutil

from config import detect_rove_binary, lock_directory_permissions, lock_file_permissions
from proxy_bridge import SmartProxyBridge
from runtime_guards import (
    CPU_GUARD_HIGH_PCT,
    CPU_GUARD_RESUME_PCT,
    MAX_PREJOIN_VERIFY_RETRIES,
    MAX_TRANSIENT_RETRIES,
    OOM_EXIT_CODES,
    RAM_GUARD_HIGH_PCT,
    RAM_GUARD_RESUME_PCT,
    RAM_SHED_CRITICAL_PCT,
    TAB_MAX_RAM_MB,
    TRACKSTATS_PREFIX,
    classify_issue_reason,
    compute_reconnect_backoff as _compute_backoff,
    is_fatal_account_error as _is_fatal_error,
)

IS_WINDOWS = platform.system().lower() == "windows"
IS_LINUX = platform.system().lower() == "linux"


class VpsWorkerAgent:
    def __init__(
        self,
        panel_url: str,
        node_token: str,
        node_name: str,
        rove_bin: Path,
        work_dir: Path,
        poll_interval: float = 2.0,
    ) -> None:
        self.panel_url = panel_url.rstrip("/")
        self.node_token = node_token.strip()
        self.node_name = node_name.strip() or platform.node() or "VPS-Worker"
        self.rove_bin = rove_bin
        self.work_dir = work_dir
        self.secrets_dir = work_dir / ".runtime_secrets"
        self.scripts_dir = work_dir / ".runtime_scripts"
        self.poll_interval = max(1.0, poll_interval)

        self.secrets_dir.mkdir(parents=True, exist_ok=True)
        self.scripts_dir.mkdir(parents=True, exist_ok=True)
        lock_directory_permissions(self.secrets_dir)
        lock_directory_permissions(self.scripts_dir)

        self._lock = threading.Lock()
        self._workers: dict[int, dict[str, Any]] = {}
        self._psutil_procs: dict[int, psutil.Process] = {}
        self._account_proxies: dict[int, str] = {}
        self._pending_events: list[tuple[str, str]] = []
        self._stop_event = threading.Event()
        self._critical_ram_ticks: int = 0
        self._last_ram_shed_at: float = 0.0
        self._last_reported_proxy_bytes: int = 0
        self._last_reported_cdn_bytes: int = 0

        # Background asyncio loop exclusively for the local SmartProxyBridge
        self._bridge = SmartProxyBridge(resolve_upstream=self._resolve_upstream)
        self._bridge_loop: asyncio.AbstractEventLoop | None = None
        self._bridge_ready = threading.Event()

        # Localhost HTTP Relay for live Rove [TRACKSTATS]/[LOG] + Zero-Restart Live Hot-Reload!
        self._relay_token = secrets.token_urlsafe(18)
        self._relay_server: ThreadingHTTPServer | None = None
        self._relay_port: int = 0

    def _resolve_upstream(self, account_id: int) -> tuple[int | None, str | None]:
        with self._lock:
            url = self._account_proxies.get(account_id)
        if not url:
            return None, None
        return account_id, url

    def _run_bridge_thread(self) -> None:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        self._bridge_loop = loop
        try:
            loop.run_until_complete(self._bridge.start())
            self._bridge_ready.set()
            loop.run_forever()
        finally:
            try:
                loop.run_until_complete(self._bridge.stop())
            except Exception:
                pass
            loop.close()

    def start_bridge(self) -> int:
        t = threading.Thread(target=self._run_bridge_thread, daemon=True, name="SmartProxyBridge")
        t.start()
        self._bridge_ready.wait(timeout=5.0)
        return self._bridge.port

    def stop_bridge(self) -> None:
        if self._bridge_loop and self._bridge_loop.is_running():
            self._bridge_loop.call_soon_threadsafe(self._bridge_loop.stop)

    def start_relay(self) -> int:
        agent = self

        class _RelayHandler(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args: Any) -> None:
                return

            def _check_tok(self) -> bool:
                tok = (self.headers.get("X-Ingest-Token") or "").strip()
                return bool(tok and secrets.compare_digest(tok, agent._relay_token))

            def do_POST(self) -> None:
                if self.path != "/api/remote/push" or not self._check_tok():
                    self.send_response(401)
                    self.end_headers()
                    return
                try:
                    clen = int(self.headers.get("Content-Length") or "0")
                    raw = self.rfile.read(min(clen, 4 * 1024 * 1024))
                    payload = json.loads(raw.decode("utf-8", errors="replace"))
                    agent._ingest_local_push(payload)
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.end_headers()
                    self.wfile.write(b'{"ok":true}')
                except Exception:
                    self.send_response(500)
                    self.end_headers()

            def do_GET(self) -> None:
                if not self._check_tok():
                    self.send_response(401)
                    self.end_headers()
                    return
                parsed = urllib.parse.urlsplit(self.path)
                if parsed.path == "/api/internal/hot/check":
                    upstream = f"{agent.panel_url}/api/remote/hot/check?{parsed.query}"
                elif parsed.path == "/api/internal/hot/pull":
                    upstream = f"{agent.panel_url}/api/remote/hot/pull?{parsed.query}"
                else:
                    self.send_response(404)
                    self.end_headers()
                    return
                try:
                    req = urllib.request.Request(
                        upstream,
                        headers={
                            "X-Ingest-Token": agent.node_token,
                            "User-Agent": f"NaathFarm-VPS-Worker/1.0 ({agent.node_name})",
                        },
                        method="GET",
                    )
                    with urllib.request.urlopen(req, timeout=15) as resp:
                        body = resp.read()
                        ctype = resp.headers.get("Content-Type") or "text/plain; charset=utf-8"
                        self.send_response(resp.status)
                        self.send_header("Content-Type", ctype)
                        self.send_header("Content-Length", str(len(body)))
                        self.end_headers()
                        self.wfile.write(body)
                except urllib.error.HTTPError as exc:
                    self.send_response(exc.code)
                    self.end_headers()
                except Exception:
                    self.send_response(502)
                    self.end_headers()

        srv = ThreadingHTTPServer(("127.0.0.1", 0), _RelayHandler)
        srv.daemon_threads = True
        self._relay_server = srv
        self._relay_port = int(srv.server_address[1])
        threading.Thread(target=srv.serve_forever, daemon=True, name="LocalRelayHTTP").start()
        return self._relay_port

    def stop_relay(self) -> None:
        if self._relay_server is not None:
            try:
                self._relay_server.shutdown()
                self._relay_server.server_close()
            except Exception:
                pass
            self._relay_server = None

    def _ingest_local_push(self, payload: dict[str, Any]) -> None:
        """Update in-memory worker state from live Rove HTTP pushes so 2s poll_once stays 100% in sync."""
        tabs = payload.get("tabs") if isinstance(payload, dict) else None
        if not isinstance(tabs, list):
            return
        with self._lock:
            for tab in tabs:
                if not isinstance(tab, dict) or tab.get("account_id") is None:
                    continue
                aid = int(tab["account_id"])
                w = self._workers.get(aid)
                if not w:
                    continue
                if tab.get("status"):
                    w["status"] = str(tab["status"])
                if tab.get("primary") is not None:
                    w["primary"] = str(tab["primary"])
                if tab.get("secondary") is not None:
                    w["secondary"] = str(tab["secondary"])
                if tab.get("activity") is not None:
                    w["activity"] = str(tab["activity"])
                logs = tab.get("logs")
                if isinstance(logs, list):
                    for ln in logs:
                        s = str(ln)
                        if TRACKSTATS_PREFIX in s:
                            try:
                                d = json.loads(s.split(TRACKSTATS_PREFIX, 1)[1].strip())
                                if isinstance(d, dict):
                                    if "primary" in d:
                                        w["primary"] = str(d["primary"])
                                    if "secondary" in d:
                                        w["secondary"] = str(d["secondary"])
                                    if "activity" in d:
                                        w["activity"] = str(d["activity"])
                                    if isinstance(d.get("extra"), dict):
                                        w["extra"] = d["extra"]
                                    w["status"] = "running"
                            except Exception:
                                pass
                            w["logs"].append(s[:240] + ("..." if len(s) > 240 else ""))
                        else:
                            w["logs"].append(s[:380])

    def _wrap_script_with_local_relay(
        self,
        code: str,
        account_id: int,
        label: str,
        group_name: str,
        script_id: int | None,
        user_id: int | None,
        vault_id: int | None,
        cur_sv: str,
        cur_gv: str,
    ) -> str:
        """Inject localhost TrackStats/Log Bridge + 12s Live Hot-Reload Watcher pointing to this worker's relay."""
        if not self._relay_port or not code:
            return code
        safe_label = label.replace("\\", "\\\\").replace('"', '\\"')
        safe_group = group_name.replace("\\", "\\\\").replace('"', '\\"')
        safe_node = self.node_name.replace("\\", "\\\\").replace('"', '\\"')
        push_url = f"http://127.0.0.1:{self._relay_port}/api/remote/push"
        tok = self._relay_token

        hot_block = ""
        if script_id is not None:
            qs_parts = [f"script_id={int(script_id)}"]
            if user_id is not None:
                qs_parts.append(f"user_id={int(user_id)}")
            if vault_id is not None:
                qs_parts.append(f"vault_id={int(vault_id)}")
            qs = "&".join(qs_parts)
            check_url = f"http://127.0.0.1:{self._relay_port}/api/internal/hot/check?{qs}"
            pull_url = f"http://127.0.0.1:{self._relay_port}/api/internal/hot/pull?{qs}"
            hot_block = f'''
    if _req and type(loadstring) == "function" and not _G.__NAATH_HOT_WATCHING then
        _G.__NAATH_HOT_WATCHING = true
        task.spawn(function()
            local cur_sv = "{cur_sv}"
            local cur_gv = "{cur_gv}"
            local check_url = "{check_url}"
            local pull_base = "{pull_url}"
            local hdrs = {{ ["X-Ingest-Token"] = "{tok}" }}
            while true do
                task.wait(12)
                local ok, res = pcall(_req, {{ Url = check_url, Method = "GET", Headers = hdrs }})
                if ok and type(res) == "table" and tonumber(res.StatusCode) == 200 and type(res.Body) == "string" then
                    local sv = string.match(res.Body, '"sv"%s*:%s*"([^"]+)"')
                    local gv = string.match(res.Body, '"gv"%s*:%s*"([^"]+)"')
                    if sv and sv ~= cur_sv then
                        local pok, pres = pcall(_req, {{ Url = pull_base .. "&want=both", Method = "GET", Headers = hdrs }})
                        if pok and type(pres) == "table" and tonumber(pres.StatusCode) == 200 and type(pres.Body) == "string" and #pres.Body > 100 then
                            local fn, cerr = loadstring(pres.Body)
                            if type(fn) == "function" then
                                if type(setfenv) == "function" and type(getfenv) == "function" then
                                    pcall(setfenv, fn, getfenv(0))
                                end
                                if type(_G.__NAATH_TEARDOWN) == "function" then
                                    pcall(_G.__NAATH_TEARDOWN)
                                end
                                cur_sv = sv
                                if gv then cur_gv = gv end
                                _nf_log("[LOG] [BOT] Hot-Reloaded Script #{int(script_id)} LIVE (v=" .. sv .. ") — zero restart!")
                                task.spawn(function()
                                    local rok, rerr = pcall(fn)
                                    if not rok then
                                        _nf_log("[LOG] [BOT] Hot-Reload runtime err: " .. tostring(rerr))
                                    end
                                end)
                            else
                                _nf_log("[LOG] [BOT] Hot-Reload skipped (compile err): " .. tostring(cerr))
                            end
                        end
                    elseif gv and gv ~= cur_gv then
                        local pok, pres = pcall(_req, {{ Url = pull_base .. "&want=settings", Method = "GET", Headers = hdrs }})
                        if pok and type(pres) == "table" and tonumber(pres.StatusCode) == 200 and type(pres.Body) == "string" and #pres.Body > 10 then
                            local fn, cerr = loadstring(pres.Body)
                            if type(fn) == "function" then
                                if type(setfenv) == "function" and type(getfenv) == "function" then
                                    pcall(setfenv, fn, getfenv(0))
                                end
                                local rok = pcall(fn)
                                if rok then
                                    cur_gv = gv
                                    if type(_G.__NAATH_APPLY_SETTINGS) == "function" then
                                        pcall(_G.__NAATH_APPLY_SETTINGS)
                                        _nf_log("[LOG] [BOT] Hot-Reloaded Game Settings LIVE (v=" .. gv .. ") — zero restart!")
                                    else
                                        cur_sv = ""
                                    end
                                end
                            end
                        end
                    end
                end
            end
        end)
    end
'''

        preamble = f'''-- [NaathFarm Remote Worker Live Bridge + Hot-Reload]
do
    local _orig_print = print
    local _req = (type(request) == "function" and request) or (type(http_request) == "function" and http_request)
    local function _nf_esc(s)
        return tostring(s or "-"):gsub("\\\\", "\\\\\\\\"):gsub('"', '\\\\"'):gsub("\\n", " "):gsub("\\r", "")
    end
    local function _nf_push(primary, secondary, activity, raw_log)
        if not _req then return end
        local body = string.format(
            '{{"node_name":"{safe_node}","tabs":[{{"account_id":{account_id},"label":"{safe_label}","group_name":"{safe_group}","status":"running","primary":"%s","secondary":"%s","activity":"%s","logs":["%s"]}}]}}',
            _nf_esc(primary), _nf_esc(secondary), _nf_esc(activity), _nf_esc(raw_log)
        )
        task.spawn(function()
            pcall(_req, {{
                Url = "{push_url}",
                Method = "POST",
                Headers = {{ ["Content-Type"] = "application/json", ["X-Ingest-Token"] = "{tok}" }},
                Body = body,
            }})
        end)
    end
    local function _nf_log(raw_log)
        if not _req then return end
        local body = string.format(
            '{{"node_name":"{safe_node}","tabs":[{{"account_id":{account_id},"label":"{safe_label}","group_name":"{safe_group}","status":"running","logs":["%s"]}}]}}',
            _nf_esc(raw_log)
        )
        task.spawn(function()
            pcall(_req, {{
                Url = "{push_url}",
                Method = "POST",
                Headers = {{ ["Content-Type"] = "application/json", ["X-Ingest-Token"] = "{tok}" }},
                Body = body,
            }})
        end)
    end
    _nf_push("Connected", "-", "Script Started ({safe_node})", "Luau script started on {safe_node}")
    if not _G.__NAATH_PRINT_WRAPPED then
        _G.__NAATH_PRINT_WRAPPED = true
        getfenv(0).print = function(...)
            _orig_print(...)
            local parts = {{}}
            for i = 1, select("#", ...) do
                parts[i] = tostring(select(i, ...))
            end
            local line = table.concat(parts, " ")
            local idx = string.find(line, "[TRACKSTATS]", 1, true)
            if idx then
                local j = string.sub(line, idx + 12)
                local p = string.match(j, '"primary"%s*:%s*"([^"]*)"') or "-"
                local s = string.match(j, '"secondary"%s*:%s*"([^"]*)"') or "-"
                local a = string.match(j, '"activity"%s*:%s*"([^"]*)"') or "Running"
                _nf_push(p, s, a, line)
            elseif string.find(line, "[LOG]", 1, true)
                or string.find(line, "[TRADE_READY]", 1, true)
                or string.find(line, "[TRADE_EVENT]", 1, true)
                or string.find(line, "[TRADE_DONE]", 1, true)
            then
                _nf_log(line)
            end
        end
    end{hot_block}
end
-- [End Bridge]
'''
        return preamble + "\n" + code

    def _read_proc_metrics(self, pid: int) -> tuple[float, float]:
        try:
            proc = self._psutil_procs.get(pid)
            if proc is None:
                proc = psutil.Process(pid)
                proc.cpu_percent(interval=None)
                self._psutil_procs[pid] = proc
            rss_mb = round(proc.memory_info().rss / (1024 * 1024), 1)
            cpu_pct = round(max(0.0, float(proc.cpu_percent(interval=None))), 1)
            return rss_mb, cpu_pct
        except Exception:
            self._psutil_procs.pop(pid, None)
            return 0.0, 0.0

    def _read_rss_mb(self, pid: int) -> float:
        rss_mb, _ = self._read_proc_metrics(pid)
        return rss_mb

    def _cleanup_cookie(self, aid: int) -> None:
        p = self.secrets_dir / f"acc_{aid}.txt"
        try:
            if p.is_file():
                p.write_bytes(b"\x00" * 64)
                p.unlink()
        except OSError:
            pass

    def stop_worker(self, aid: int) -> None:
        with self._lock:
            w = self._workers.get(aid)
            if not w:
                return
            w["stop"] = True
            proc = w.get("proc")
        if proc and proc.poll() is None:
            try:
                proc.terminate()
                proc.wait(timeout=3)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass
        self._cleanup_cookie(aid)

    def stop_all_workers(self) -> None:
        with self._lock:
            aids = list(self._workers.keys())
        for aid in aids:
            self.stop_worker(aid)

    def _sleep_interruptible(self, w: dict[str, Any], seconds: float) -> bool:
        deadline = time.monotonic() + max(0.0, seconds)
        while time.monotonic() < deadline:
            if w["stop"] or self._stop_event.is_set():
                return False
            time.sleep(min(1.0, max(0.05, deadline - time.monotonic())))
        return not (w["stop"] or self._stop_event.is_set())

    def _wait_for_resource_headroom(self, w: dict[str, Any]) -> bool:
        announced = False
        while not w["stop"] and not self._stop_event.is_set():
            try:
                ram_pct = float(psutil.virtual_memory().percent)
                cpu_pct = float(psutil.cpu_percent(interval=None))
            except Exception:
                return True
            ram_thresh = RAM_GUARD_RESUME_PCT if announced else RAM_GUARD_HIGH_PCT
            cpu_thresh = CPU_GUARD_RESUME_PCT if announced else CPU_GUARD_HIGH_PCT
            if ram_pct < ram_thresh and cpu_pct < cpu_thresh:
                if announced:
                    with self._lock:
                        w["logs"].append(
                            f"RAM/CPU {self.node_name} kembali aman ({ram_pct:.0f}% RAM · {cpu_pct:.0f}% CPU) — lanjut reconnect."
                        )
                return True
            with self._lock:
                w["status"] = "waiting"
                w["activity"] = f"RAM/CPU Guard ({ram_pct:.0f}% RAM · {cpu_pct:.0f}% CPU)"
                w["ram_mb"] = 0.0
                if not announced:
                    announced = True
                    msg = f"Resource Guard ({self.node_name}): menahan {w['label']} ({ram_pct:.0f}% RAM · {cpu_pct:.0f}% CPU) sampai lega."
                    w["logs"].append(msg)
                    self._pending_events.append(("warn", msg))
            if not self._sleep_interruptible(w, 4.0 + random.uniform(0.0, 2.0)):
                return False
        return False

    @staticmethod
    def resolve_tab_script(acc: dict[str, Any], profile: dict[str, Any]) -> tuple[str, int | None, str]:
        """Resolve effective (script_code, script_id, script_hash) honoring explicit per-account No-Script overrides."""
        if "script_code" in acc:
            return (
                str(acc.get("script_code") or "").strip(),
                acc.get("script_id"),
                str(acc.get("script_hash") or ""),
            )
        return (
            str(profile.get("script_code") or "").strip(),
            profile.get("script_id"),
            str(profile.get("script_hash") or ""),
        )

    def _run_tab_loop(self, acc: dict[str, Any], profile: dict[str, Any]) -> None:
        aid = int(acc["account_id"])
        label = str(acc.get("label") or f"acc_{aid}")
        group = str(acc.get("group_name") or self.node_name)
        upstream_proxy = str(acc.get("proxy") or "").strip()

        w: dict[str, Any] = {
            "account_id": aid,
            "label": label,
            "group_name": group,
            "status": "joining",
            "primary": "-",
            "secondary": "-",
            "activity": f"Starting on {self.node_name}...",
            "extra": None,
            "ram_mb": 0.0,
            "cpu_pct": 0.0,
            "uptime_sec": 0,
            "last_error": "",
            "logs": [],
            "stop": False,
            "done": False,
            "proc": None,
            "start_ts": time.time(),
            "restarts": 0,
            "consecutive_failures": 0,
            "joined_once": False,
            "recycle_reason": "",
            "high_ram_ticks": 0,
        }
        with self._lock:
            self._workers[aid] = w
            if upstream_proxy:
                self._account_proxies[aid] = upstream_proxy
            else:
                self._account_proxies.pop(aid, None)

        cookie_path = self.secrets_dir / f"acc_{aid}.txt"
        script_path = self.scripts_dir / f"prof_{profile['id']}_{aid}.luau"

        while not w["stop"] and not self._stop_event.is_set():
            try:
                cookie_path.write_text(str(acc["cookie"]).strip() + "\n", encoding="utf-8")
                lock_file_permissions(cookie_path)

                priv_link = str(profile.get("private_link") or "").strip()
                if priv_link:
                    ps_path = self.secrets_dir / f"ps_{aid}.txt"
                    ps_path.write_text(priv_link + "\n", encoding="utf-8")
                    lock_file_permissions(ps_path)
                    cmd = [
                        str(self.rove_bin),
                        "join",
                        "--private-link-file",
                        str(ps_path),
                        "--credential-file",
                        str(cookie_path),
                        "--session-seconds",
                        str(int(profile.get("session_seconds", 86400))),
                    ]
                else:
                    cmd = [
                        str(self.rove_bin),
                        "join",
                        "--place-id",
                        str(int(profile["place_id"])),
                        "--credential-file",
                        str(cookie_path),
                        "--session-seconds",
                        str(int(profile.get("session_seconds", 86400))),
                    ]
                    if profile.get("job_id"):
                        cmd.extend(["--job-id", str(profile["job_id"]).strip()])
                cmd.append("--afk" if profile.get("afk", True) else "--lightweight")
                cmd.append("--no-physics" if profile.get("no_physics", True) else "--physics")

                code, eff_sid, eff_sv = self.resolve_tab_script(acc, profile)
                if code:
                    wrapped = self._wrap_script_with_local_relay(
                        code,
                        account_id=aid,
                        label=label,
                        group_name=group,
                        script_id=eff_sid,
                        user_id=acc.get("user_id"),
                        vault_id=acc.get("vault_id"),
                        cur_sv=eff_sv,
                        cur_gv=str(acc.get("settings_hash") or ""),
                    )
                    script_path.write_text(wrapped, encoding="utf-8")
                    cmd.extend(
                        [
                            "--script",
                            str(script_path),
                            "--lua-memory-mib",
                            str(int(profile.get("lua_memory_mib", 32))),
                        ]
                    )

                env = os.environ.copy()
                data_root = self.rove_bin.parent / "data"
                vendor_dir = data_root / "vendor"
                if vendor_dir.is_dir() and any(vendor_dir.glob("roblox-player-scripts-*")):
                    env["ROVE_DATA_ROOT"] = str(data_root)
                try:
                    cache_dir = self.work_dir / "asset_cache"
                    cache_dir.mkdir(parents=True, exist_ok=True)
                    env.setdefault("ROVE_ASSET_CACHE", str(cache_dir))
                except Exception:
                    pass
                if profile.get("no_game_scripts"):
                    env["ROVE_NO_GAME_SCRIPTS"] = "1"
                if profile.get("afk", True):
                    env["ROVE_AFK"] = "1"
                    env["ROVE_AFK_FPS"] = str(int(profile.get("afk_fps", 2)))
                    env.setdefault("ROVE_CPU_SAVER", "1")
                    env.setdefault("ROVE_LUAU_IDLE_GC", "1")
                if IS_LINUX and profile.get("use_tmpfs", True) and Path("/dev/shm").exists():
                    env["TMPDIR"] = "/dev/shm"
                if upstream_proxy and self._bridge.port:
                    local_url = self._bridge.local_url_for_account(aid)
                    if local_url:
                        env["ROVE_PROXY"] = local_url

                if not self._wait_for_resource_headroom(w):
                    break

                with self._lock:
                    w["status"] = "joining"
                    w["activity"] = f"Joining Place {profile['place_id']} ({self.node_name})..."
                    w["start_ts"] = time.time()
                    w["last_error"] = ""
                    w["recycle_reason"] = ""
                    w["high_ram_ticks"] = 0

                proc = subprocess.Popen(
                    cmd,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    env=env,
                )
                w["proc"] = proc

                assert proc.stdout is not None
                summary_ok: bool | None = None
                for raw in proc.stdout:
                    line = raw.strip()
                    if not line:
                        continue
                    with self._lock:
                        if TRACKSTATS_PREFIX in line:
                            try:
                                d = json.loads(line.split(TRACKSTATS_PREFIX, 1)[1].strip())
                                if isinstance(d, dict):
                                    w["primary"] = str(d.get("primary", w["primary"]))
                                    w["secondary"] = str(d.get("secondary", w["secondary"]))
                                    w["activity"] = str(d.get("activity", "Running"))
                                    ex = d.get("extra")
                                    if isinstance(ex, dict):
                                        w["extra"] = ex
                                    w["status"] = "running"
                                    w["consecutive_failures"] = 0
                            except Exception:
                                pass
                            w["logs"].append(line[:240] + ("..." if len(line) > 240 else ""))
                        elif line.startswith("{") and line.endswith("}"):
                            try:
                                sj = json.loads(line)
                                if isinstance(sj, dict):
                                    st = str(sj.get("stage") or "")
                                    er = str(sj.get("error") or sj.get("message") or "")
                                    if isinstance(sj.get("ok"), bool):
                                        summary_ok = sj.get("ok")
                                    if sj.get("ok") is False:
                                        w["last_error"] = (er or f"Sesi gagal di stage: {st}")[:180]
                                    w["logs"].append(f"[ROVE_SUMMARY] ok={sj.get('ok')} stage={st} err={er[:120]}")
                            except Exception:
                                w["logs"].append(line[:240])
                        else:
                            w["logs"].append(line[:380])
                            low = line.lower()
                            if any(k in low for k in ("connected", "joined", "world")):
                                w["status"] = "running"
                                w["joined_once"] = True
                                w["consecutive_failures"] = 0
                            elif not line.startswith("[LOG]") and _is_fatal_error(line):
                                w["last_error"] = line[:180]

                rc = proc.wait()
                self._psutil_procs.pop(proc.pid, None)
                self._cleanup_cookie(aid)
                if w["stop"] or self._stop_event.is_set():
                    with self._lock:
                        w["status"] = "stopped"
                        w["activity"] = "Stopped"
                        w["ram_mb"] = 0.0
                        w["cpu_pct"] = 0.0
                    break

                elapsed = time.time() - float(w.get("start_ts") or time.time())
                if elapsed >= 25.0 and summary_ok is not False:
                    w["joined_once"] = True
                recycle_reason = str(w.get("recycle_reason") or "")
                w["recycle_reason"] = ""
                err_msg = str(w.get("last_error") or "")

                # 1) Graceful Resource/Memory-Leak Recycle -> pause until RAM/CPU safe, then reconnect
                if recycle_reason:
                    with self._lock:
                        w["restarts"] += 1
                        w["consecutive_failures"] = 0
                        w["status"] = "waiting"
                        w["activity"] = f"Recycled ({recycle_reason})..."
                        w["ram_mb"] = 0.0
                        w["cpu_pct"] = 0.0
                        w["logs"].append(f"Resource Guard recycle ({recycle_reason}) — auto-reconnect setelah lega...")
                    if not self._sleep_interruptible(w, 5.0 + random.uniform(0.5, 3.0)):
                        break
                    continue

                # 2) Normal session duration finish -> quick 3s rejoin
                session_secs = int(profile.get("session_seconds", 86400))
                completed_normally = (
                    rc == 0
                    and summary_ok is not False
                    and elapsed >= max(10, session_secs - 15)
                )
                if completed_normally and profile.get("auto_restart", True):
                    with self._lock:
                        w["restarts"] += 1
                        w["consecutive_failures"] = 0
                        w["status"] = "waiting"
                        w["activity"] = "Auto-rejoin (3s)..."
                        w["ram_mb"] = 0.0
                        w["cpu_pct"] = 0.0
                    if not self._sleep_interruptible(w, 3.0):
                        break
                    continue

                # 3) Fatal account/auth error -> stop immediately, do not retry
                if _is_fatal_error(err_msg):
                    _, iss_lbl = classify_issue_reason(err_msg)
                    with self._lock:
                        w["status"] = "issue"
                        w["activity"] = f"Issue: {iss_lbl}"
                        w["ram_mb"] = 0.0
                        w["cpu_pct"] = 0.0
                        self._pending_events.append(("error", f"{label} ({self.node_name} · {iss_lbl}): {err_msg}"))
                    break

                # 4) Transient DC / Kick / Network Blip / OOM -> resilient exponential-backoff reconnect!
                if profile.get("auto_restart", True):
                    if elapsed >= 45.0:
                        w["consecutive_failures"] = 0
                    w["restarts"] += 1
                    w["consecutive_failures"] += 1
                    fails = w["consecutive_failures"]
                    retry_limit = MAX_TRANSIENT_RETRIES if w.get("joined_once") else MAX_PREJOIN_VERIFY_RETRIES
                    if fails > retry_limit:
                        with self._lock:
                            w["status"] = "issue"
                            w["activity"] = f"Exited ({rc})"
                            w["ram_mb"] = 0.0
                            w["cpu_pct"] = 0.0
                            w["last_error"] = err_msg or f"Gagal reconnect {retry_limit}x (exit {rc})"
                            self._pending_events.append(
                                ("error", f"{label} ({self.node_name}) berhenti setelah {retry_limit}x gagal reconnect (exit {rc})")
                            )
                        break
                    backoff = _compute_backoff(fails, rc)
                    oom_tag = " [OOM]" if rc in OOM_EXIT_CODES else ""
                    with self._lock:
                        w["status"] = "waiting"
                        w["activity"] = f"Reconnecting #{fails}/{retry_limit} ({backoff:.0f}s){oom_tag}..."
                        w["ram_mb"] = 0.0
                        w["cpu_pct"] = 0.0
                        w["logs"].append(f"DC/Exit {rc}{oom_tag} — auto-reconnect #{fails}/{retry_limit} dalam {backoff:.0f}s...")
                        if fails in (1, 3, 5):
                            self._pending_events.append(
                                ("warn", f"{label} ({self.node_name}) DC{oom_tag} — auto-reconnect #{fails}/{retry_limit} dalam {backoff:.0f}s.")
                            )
                    if not self._sleep_interruptible(w, backoff):
                        break
                    continue

                with self._lock:
                    w["status"] = "issue" if rc != 0 else "stopped"
                    w["activity"] = f"Exited ({rc})"
                    w["ram_mb"] = 0.0
                    w["cpu_pct"] = 0.0
                    self._pending_events.append(("error" if rc != 0 else "info", f"{label} selesai (exit {rc})"))
                break
            except Exception as exc:
                w["status"] = "issue"
                w["last_error"] = str(exc)[:180]
                with self._lock:
                    w["ram_mb"] = 0.0
                    w["cpu_pct"] = 0.0
                    w["logs"].append(f"Exception: {exc}")
                self._cleanup_cookie(aid)
                break
        with self._lock:
            w["done"] = True
            w["proc"] = None
            w["ram_mb"] = 0.0
            w["cpu_pct"] = 0.0

    def _handle_start_batch(self, cmd: dict[str, Any]) -> None:
        profile = cmd["profile"]
        stagger = max(0.0, float(profile.get("stagger_seconds", 2.0)))
        accounts = cmd.get("accounts") or []
        for i, acc in enumerate(accounts):
            if self._stop_event.is_set():
                break
            self.stop_worker(int(acc["account_id"]))
            threading.Thread(target=self._run_tab_loop, args=(acc, profile), daemon=True).start()
            if i < len(accounts) - 1 and stagger > 0:
                time.sleep(stagger)

    def poll_once(self) -> dict[str, Any]:
        vm = psutil.virtual_memory()
        now = time.time()
        tabs_payload: list[dict[str, Any]] = []
        to_terminate: list[subprocess.Popen[str]] = []
        with self._lock:
            heaviest: tuple[float, dict[str, Any], subprocess.Popen[str]] | None = None
            to_prune: list[int] = []
            for aid, w in list(self._workers.items()):
                proc = w.get("proc")
                if proc and proc.poll() is None:
                    rss_mb, cpu_pct = self._read_proc_metrics(proc.pid)
                    w["ram_mb"] = rss_mb
                    w["cpu_pct"] = cpu_pct
                    w["uptime_sec"] = int(now - w["start_ts"])
                    if heaviest is None or rss_mb > heaviest[0]:
                        heaviest = (rss_mb, w, proc)
                    # Per-tab memory-leak guard (3 consecutive ticks >= TAB_MAX_RAM_MB)
                    if TAB_MAX_RAM_MB > 0 and rss_mb >= TAB_MAX_RAM_MB and not w.get("recycle_reason") and not w.get("stop"):
                        w["high_ram_ticks"] = int(w.get("high_ram_ticks", 0)) + 1
                        if w["high_ram_ticks"] >= 3:
                            w["recycle_reason"] = f"RAM tab {rss_mb:.0f} MB"
                            msg = f"Memory Guard ({self.node_name}): {w['label']} bengkak ({rss_mb:.0f} MB) — recycle & auto-reconnect."
                            w["logs"].append(msg)
                            self._pending_events.append(("warn", msg))
                            to_terminate.append(proc)
                    else:
                        w["high_ram_ticks"] = 0
                logs_batch = w["logs"][-40:]
                w["logs"].clear()
                tab_item: dict[str, Any] = {
                    "account_id": aid,
                    "label": w["label"],
                    "group_name": w["group_name"],
                    "status": w["status"],
                    "primary": w["primary"],
                    "secondary": w["secondary"],
                    "activity": w["activity"],
                    "ram_mb": w["ram_mb"],
                    "cpu_pct": w.get("cpu_pct", 0.0),
                    "uptime_sec": w["uptime_sec"],
                    "last_error": w["last_error"],
                    "logs": logs_batch,
                }
                if w.get("extra") is not None:
                    tab_item["extra"] = w["extra"]
                tabs_payload.append(tab_item)
                if w.get("done") and w["status"] in ("stopped", "issue"):
                    to_prune.append(aid)
            for dead_aid in to_prune:
                self._workers.pop(dead_aid, None)
                self._account_proxies.pop(dead_aid, None)

            # Host RAM critical protection (>=95% for 2 ticks): shed single heaviest tab cleanly
            if float(vm.percent) >= RAM_SHED_CRITICAL_PCT and heaviest is not None:
                self._critical_ram_ticks += 1
                if self._critical_ram_ticks >= 2 and (now - self._last_ram_shed_at) >= 20.0:
                    top_mb, top_w, top_proc = heaviest
                    if not top_w.get("recycle_reason") and not top_w.get("stop"):
                        self._last_ram_shed_at = now
                        self._critical_ram_ticks = 0
                        top_w["recycle_reason"] = f"VPS RAM {vm.percent:.0f}%"
                        msg = (
                            f"VPS RAM penuh ({vm.percent:.0f}%) di {self.node_name}: "
                            f"recycle sementara {top_w['label']} ({top_mb:.0f} MB) hingga RAM < {RAM_GUARD_RESUME_PCT:.0f}%."
                        )
                        top_w["logs"].append(msg)
                        self._pending_events.append(("warn", msg))
                        to_terminate.append(top_proc)
            else:
                self._critical_ram_ticks = 0

            ev_level, ev_msg = self._pending_events.pop(0) if self._pending_events else ("info", None)

        for p in to_terminate:
            try:
                p.terminate()
            except Exception:
                pass

        cur_proxied = int(getattr(self._bridge, "proxied_bytes", 0) or 0)
        cur_cdn = int(getattr(self._bridge, "direct_cdn_bytes", 0) or 0)
        proxy_delta = max(0, cur_proxied - self._last_reported_proxy_bytes)
        cdn_delta = max(0, cur_cdn - self._last_reported_cdn_bytes)

        body = {
            "node_name": self.node_name,
            "cpus": os.cpu_count() or 1,
            "ram_used_gb": round(vm.used / (1024**3), 2),
            "ram_total_gb": round(vm.total / (1024**3), 2),
            "active_tabs": sum(1 for t in tabs_payload if t["status"] in ("running", "joining")),
            "tabs": tabs_payload,
            "proxy_bytes_delta": proxy_delta,
            "direct_cdn_bytes_delta": cdn_delta,
            "event_level": ev_level,
            "event_message": ev_msg,
        }
        req = urllib.request.Request(
            f"{self.panel_url}/api/remote/poll",
            data=json.dumps(body).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "X-Ingest-Token": self.node_token,
                "User-Agent": f"NaathFarm-VPS-Worker/1.0 ({self.node_name})",
            },
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            out = json.loads(resp.read().decode("utf-8"))
        self._last_reported_proxy_bytes = cur_proxied
        self._last_reported_cdn_bytes = cur_cdn
        return out

    def run_forever(self) -> None:
        bridge_port = self.start_bridge()
        relay_port = self.start_relay()
        vm = psutil.virtual_memory()
        print(f"[NaathFarm Worker] Node '{self.node_name}' starting...")
        print(f"  Master URL  : {self.panel_url}")
        print(f"  Worker Bin  : {self.rove_bin}")
        print(f"  Proxy Bridge: 127.0.0.1:{bridge_port} (HTTPS / SOCKS5h / HTTP)")
        print(f"  Live Relay  : 127.0.0.1:{relay_port} (TrackStats + Live Hot-Reload)")
        print(f"  Host Specs  : {os.cpu_count()} vCPU | {round(vm.total / (1024**3), 1)} GB RAM")

        backoff = self.poll_interval
        try:
            while not self._stop_event.is_set():
                try:
                    data = self.poll_once()
                    backoff = self.poll_interval
                    for cmd in data.get("commands", []):
                        act = cmd.get("action")
                        if act == "start_batch":
                            threading.Thread(target=self._handle_start_batch, args=(cmd,), daemon=True).start()
                        elif act == "stop":
                            self.stop_worker(int(cmd["account_id"]))
                        elif act == "stop_all":
                            self.stop_all_workers()
                except urllib.error.HTTPError as exc:
                    print(f"[POLL HTTP {exc.code}] Check NODE_TOKEN / PANEL_URL ({exc.reason})")
                    backoff = min(15.0, backoff * 1.5)
                except Exception as exc:
                    print(f"[POLL WARN] {exc}")
                    backoff = min(15.0, backoff * 1.5)
                self._stop_event.wait(backoff)
        finally:
            print("[NaathFarm Worker] Shutting down all tabs, Live Relay & SmartProxyBridge...")
            self.stop_all_workers()
            self.stop_relay()
            self.stop_bridge()


def main() -> None:
    parser = argparse.ArgumentParser(description="NaathFarm Multi-VPS Worker Agent")
    parser.add_argument("--panel-url", default=os.environ.get("PANEL_URL", ""), help="Master NaathFarm URL (https://...)")
    parser.add_argument("--token", default=os.environ.get("NODE_TOKEN", ""), help="X-Ingest-Token from Master Connect Node modal")
    parser.add_argument("--name", default=os.environ.get("NODE_NAME", platform.node()), help="Unique worker node name (e.g. VPS-1)")
    parser.add_argument("--bin", default=os.environ.get("ROVE_BIN", ""), help="Path to worker binary (auto-detected if omitted)")
    parser.add_argument("--work-dir", default=os.environ.get("WORKER_DIR", str(Path(__file__).resolve().parent / "data")), help="Working directory for runtime secrets/scripts")
    parser.add_argument("--once", action="store_true", help="Send a single authenticated heartbeat and exit (useful for connection tests)")
    args = parser.parse_args()

    if not args.panel_url or not args.token:
        raise SystemExit("PANEL_URL (--panel-url) dan NODE_TOKEN (--token) wajib diisi!")

    bin_path = Path(args.bin) if args.bin else detect_rove_binary()
    if not bin_path or not bin_path.is_file():
        if not args.once:
            raise SystemExit("Engine worker binary tidak ditemukan. Pastikan binary worker sudah terpasang atau set --bin /path/to/worker")
        bin_path = Path("rove")

    agent = VpsWorkerAgent(
        panel_url=args.panel_url,
        node_token=args.token,
        node_name=args.name,
        rove_bin=bin_path,
        work_dir=Path(args.work_dir),
    )

    if args.once:
        res = agent.poll_once()
        print("HEARTBEAT_OK:", json.dumps(res))
        return

    def _sig_handler(_signum, _frame):
        agent._stop_event.set()

    signal.signal(signal.SIGINT, _sig_handler)
    signal.signal(signal.SIGTERM, _sig_handler)
    agent.run_forever()


if __name__ == "__main__":
    main()
