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
import json
import os
from pathlib import Path
import platform
import shutil
import signal
import subprocess
import sys
import threading
import time
from typing import Any
import urllib.error
import urllib.request

import psutil

from config import detect_rove_binary, lock_directory_permissions, lock_file_permissions
from proxy_bridge import SmartProxyBridge

IS_WINDOWS = platform.system().lower() == "windows"
IS_LINUX = platform.system().lower() == "linux"
TRACKSTATS_PREFIX = "[TRACKSTATS]"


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

        self._lock = threading.Lock()
        self._workers: dict[int, dict[str, Any]] = {}
        self._account_proxies: dict[int, str] = {}
        self._pending_events: list[tuple[str, str]] = []
        self._stop_event = threading.Event()

        # Background asyncio loop exclusively for the local SmartProxyBridge
        self._bridge = SmartProxyBridge(resolve_upstream=self._resolve_upstream)
        self._bridge_loop: asyncio.AbstractEventLoop | None = None
        self._bridge_ready = threading.Event()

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

    def _read_rss_mb(self, pid: int) -> float:
        try:
            return round(psutil.Process(pid).memory_info().rss / (1024 * 1024), 1)
        except Exception:
            return 0.0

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
            "uptime_sec": 0,
            "last_error": "",
            "logs": [],
            "stop": False,
            "proc": None,
            "start_ts": time.time(),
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

                code = str(profile.get("script_code") or "").strip()
                if code:
                    script_path.write_text(code, encoding="utf-8")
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
                if (data_root / "vendor" / "roblox-player-scripts-745").is_dir():
                    env["ROVE_DATA_ROOT"] = str(data_root)
                if profile.get("no_game_scripts"):
                    env["ROVE_NO_GAME_SCRIPTS"] = "1"
                if profile.get("afk", True):
                    env["ROVE_AFK"] = "1"
                    env["ROVE_AFK_FPS"] = str(int(profile.get("afk_fps", 2)))
                if IS_LINUX and profile.get("use_tmpfs", True) and Path("/dev/shm").exists():
                    env["TMPDIR"] = "/dev/shm"
                if upstream_proxy and self._bridge.port:
                    local_url = self._bridge.local_url_for_account(aid)
                    if local_url:
                        env["ROVE_PROXY"] = local_url

                w["status"] = "joining"
                w["activity"] = f"Joining Place {profile['place_id']} ({self.node_name})..."
                w["start_ts"] = time.time()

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
                            except Exception:
                                pass
                            w["logs"].append(line[:240] + ("..." if len(line) > 240 else ""))
                        else:
                            w["logs"].append(line[:380])
                            low = line.lower()
                            if any(k in low for k in ("connected", "joined", "world")):
                                w["status"] = "running"
                            elif any(k in low for k in ("401", "403", "moderated", "unauthorized", "invalid cookie")):
                                w["last_error"] = line[:180]

                rc = proc.wait()
                self._cleanup_cookie(aid)
                if w["stop"] or self._stop_event.is_set():
                    w["status"] = "stopped"
                    w["activity"] = "Stopped"
                    w["ram_mb"] = 0.0
                    break
                if rc == 0 and profile.get("auto_restart", True):
                    w["status"] = "waiting"
                    w["activity"] = "Auto-rejoin (3s)..."
                    time.sleep(3)
                    continue
                w["status"] = "issue" if rc != 0 else "stopped"
                w["activity"] = f"Exited ({rc})"
                w["ram_mb"] = 0.0
                with self._lock:
                    self._pending_events.append(("error" if rc != 0 else "info", f"{label} selesai (exit {rc})"))
                break
            except Exception as exc:
                w["status"] = "issue"
                w["last_error"] = str(exc)[:180]
                with self._lock:
                    w["logs"].append(f"Exception: {exc}")
                self._cleanup_cookie(aid)
                break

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
        tabs_payload: list[dict[str, Any]] = []
        with self._lock:
            for aid, w in self._workers.items():
                proc = w.get("proc")
                if proc and proc.poll() is None:
                    w["ram_mb"] = self._read_rss_mb(proc.pid)
                    w["uptime_sec"] = int(time.time() - w["start_ts"])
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
                    "uptime_sec": w["uptime_sec"],
                    "last_error": w["last_error"],
                    "logs": logs_batch,
                }
                if w.get("extra") is not None:
                    tab_item["extra"] = w["extra"]
                tabs_payload.append(tab_item)
            ev_level, ev_msg = self._pending_events.pop(0) if self._pending_events else ("info", None)

        body = {
            "node_name": self.node_name,
            "cpus": os.cpu_count() or 1,
            "ram_used_gb": round(vm.used / (1024**3), 2),
            "ram_total_gb": round(vm.total / (1024**3), 2),
            "active_tabs": sum(1 for t in tabs_payload if t["status"] in ("running", "joining")),
            "tabs": tabs_payload,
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
            return json.loads(resp.read().decode("utf-8"))

    def run_forever(self) -> None:
        bridge_port = self.start_bridge()
        vm = psutil.virtual_memory()
        print(f"[NaathFarm Worker] Node '{self.node_name}' starting...")
        print(f"  Master URL  : {self.panel_url}")
        print(f"  Worker Bin  : {self.rove_bin}")
        print(f"  Proxy Bridge: 127.0.0.1:{bridge_port} (HTTPS / SOCKS5h / HTTP)")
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
            print("[NaathFarm Worker] Shutting down all tabs & SmartProxyBridge...")
            self.stop_all_workers()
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
