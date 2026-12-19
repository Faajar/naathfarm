"""Async Rove process orchestrator: staggered launch, TrackStats parser, auto-restart, auto-swap, and demo simulation."""

import asyncio
from collections import deque
from dataclasses import dataclass, field
import hashlib
import json
import os
from pathlib import Path
import random
import re
import time
from typing import Any
import psutil

from backend.logging_config import redact_secrets
from config import (
    IS_LINUX,
    SCRIPTS_DIR,
    SECRETS_DIR,
    detect_naath_engine_binary,
    detect_rove_binary,
    lock_file_permissions,
)
import db
from proxy_bridge import SmartProxyBridge, expand_gateway_template, parse_country_pool, test_proxy_health
from urnetwork import REGION_COUNTRY_MEMBERS
from runtime_guards import (
    CPU_GUARD_HIGH_PCT,
    CPU_GUARD_RESUME_PCT,
    FATAL_ERROR_MARKERS,
    MAX_PREJOIN_VERIFY_RETRIES,
    MAX_TRANSIENT_RETRIES,
    OOM_EXIT_CODES,
    RAM_GUARD_HIGH_PCT,
    RAM_GUARD_RESUME_PCT,
    RAM_SHED_CRITICAL_PCT,
    TAB_MAX_RAM_MB,
    TRACKSTATS_PREFIX,
    classify_issue_reason,
    compute_reconnect_backoff,
    is_fatal_account_error,
)
from vault import CookieVault

LOGS_DIR = SCRIPTS_DIR.parent / "logs"
ASSET_CACHE_DIR = SCRIPTS_DIR.parent / "asset_cache"
CHOPTREE_PLACE_ID = 86473586185495
CHOPTREE_TUTORIAL_HELPER_PATH = Path(__file__).resolve().parent / "scripts" / "choptree_tutorial.luau"


def load_choptree_tutorial_helper() -> str:
    """Load the walk-only (zero-teleport) Chop a Tree tutorial helper if present."""
    if CHOPTREE_TUTORIAL_HELPER_PATH.is_file():
        return CHOPTREE_TUTORIAL_HELPER_PATH.read_text(encoding="utf-8")
    return ""


_CHOPTREE_WALK_FEATURES = (
    "ctAutoTutorial",
    "ctAutoChop",
    "ctAutoCollectMutated",
    "ctAutoCollectBestFruit",
    "ctAutoCollectFruits",
    "ctAutoFeedIncubator",
    "ctAutoHatchEggs",
    "ctAutoTrain",
)


def _choptree_needs_physics(user_id: int | None, vault_id: int | None) -> bool:
    """Return True if effective Game Settings enables any walk-only Chop a Tree feature."""
    eff = db.get_game_settings(user_id=user_id, vault_id=vault_id)
    feats = eff.get("features") if isinstance(eff, dict) else None
    if isinstance(feats, dict):
        return any(bool(feats.get(k)) for k in _CHOPTREE_WALK_FEATURES)
    return False


@dataclass
class ManagedWorker:
    account_id: int
    profile_id: int | None
    dry_run: bool = False
    profile_override: dict[str, Any] | None = None
    custom_script_code: str | None = None
    activity_label: str = ""
    process: asyncio.subprocess.Process | None = None
    task: asyncio.Task | None = None
    started_at: float = field(default_factory=time.time)
    stop_requested: bool = False
    restarts: int = 0
    consecutive_failures: int = 0
    recycle_reason: str = ""
    high_ram_ticks: int = 0
    logs: deque[str] = field(default_factory=lambda: deque(maxlen=500))
    _log_writes: int = 0

    _MAX_LOG_FILE_BYTES: int = 2 * 1024 * 1024
    _KEEP_LOG_FILE_BYTES: int = 512 * 1024

    def append_log(self, line: str) -> None:
        ts = time.strftime("%H:%M:%S")
        safe_line = redact_secrets(str(line))
        entry = f"[{ts}] {safe_line[:600]}"
        self.logs.append(entry)
        try:
            LOGS_DIR.mkdir(parents=True, exist_ok=True)
            lf = LOGS_DIR / f"acc_{self.account_id}.log"
            self._log_writes += 1
            if self._log_writes == 1 or self._log_writes % 50 == 0:
                if lf.is_file() and lf.stat().st_size > self._MAX_LOG_FILE_BYTES:
                    raw = lf.read_bytes()[-self._KEEP_LOG_FILE_BYTES :]
                    nl = raw.find(b"\n")
                    trimmed = raw[nl + 1 :] if nl >= 0 else raw
                    lf.write_bytes(trimmed)
            with lf.open("a", encoding="utf-8", errors="replace") as fh:
                fh.write(entry + "\n")
        except Exception:
            pass


_PLACEHOLDER_LABEL_RE = re.compile(r"^acc_\d+$", re.IGNORECASE)


def resolve_roblox_username_from_cookie(cookie: str, proxy_url: str | None = None) -> tuple[str | None, int | None]:
    """Resolve the real Roblox username & UserId from a .ROBLOSECURITY cookie."""
    import urllib.request

    c = (cookie or "").strip()
    if len(c) < 8:
        return None, None
    cookie_hdr = c if c.startswith(".ROBLOSECURITY=") else f".ROBLOSECURITY={c}"
    req = urllib.request.Request(
        "https://users.roblox.com/v1/users/authenticated",
        headers={
            "User-Agent": "Roblox/WinInet",
            "Cookie": cookie_hdr,
            "Accept": "application/json",
        },
    )
    handlers = []
    if proxy_url and proxy_url.startswith(("http://", "https://")):
        handlers.append(urllib.request.ProxyHandler({"http": proxy_url, "https": proxy_url}))
    opener = urllib.request.build_opener(*handlers)
    try:
        with opener.open(req, timeout=8) as resp:
            body = json.loads(resp.read().decode("utf-8", errors="replace"))
        uname = str(body.get("name") or "").strip()
        uid = int(body.get("id") or 0)
        if uname:
            return uname[:64], (uid if uid > 0 else None)
    except Exception:
        pass
    return None, None


class FleetManager:
    def __init__(self, vault: CookieVault, ingest_token: str = "", local_port: int = 8080) -> None:
        self.vault = vault
        self.ingest_token = ingest_token
        self.local_port = local_port
        self.workers: dict[int, ManagedWorker] = {}
        self._remote_logs: dict[int, deque[str]] = {}
        self._remote_nodes: dict[str, dict[str, Any]] = {}
        self._remote_commands: dict[str, deque[dict[str, Any]]] = {}
        self._remote_account_node: dict[int, str] = {}
        self._remote_account_profile: dict[int, int] = {}
        self._remote_pending_failover: dict[int, int] = {}
        self._remote_account_ids: set[int] = set()
        self._remote_node_dead_timeout: float = 30.0
        self._remote_failover_count: int = 0
        self._remote_proxied_bytes: int = 0
        self._remote_direct_cdn_bytes: int = 0
        self._naath_process: asyncio.subprocess.Process | None = None
        self._naath_task: asyncio.Task | None = None
        self._naath_account_ids: set[int] = set()
        self.events: deque[dict[str, Any]] = deque(maxlen=80)
        self._launch_task: asyncio.Task | None = None
        self._monitor_task: asyncio.Task | None = None
        self._running = False
        self.on_trade_line: Any = None
        self._last_gateway_rotate: dict[int, float] = {}
        self._critical_ram_ticks: int = 0
        self._last_ram_shed_at: float = 0.0
        self.proxy_bridge = SmartProxyBridge(
            resolve_upstream=self.resolve_account_upstream_proxy,
            on_traffic=self._on_proxy_traffic,
            on_failure=self._on_proxy_failure,
        )
        self._restore_remote_assignments()

    def _restore_remote_assignments(self) -> int:
        """Hydrate persisted remote VPS account->node mappings from SQLite after a panel restart."""
        restored = 0
        for row in db.list_remote_tab_assignments():
            aid = int(row["account_id"])
            node = str(row.get("node_name") or "").strip()
            if not node:
                continue
            self._remote_account_ids.add(aid)
            self._remote_account_node[aid] = node
            if row.get("profile_id") is not None:
                self._remote_account_profile[aid] = int(row["profile_id"])
            restored += 1
        return restored

    def record_remote_proxy_traffic(
        self,
        node_name: str,
        proxy_bytes_delta: int = 0,
        direct_cdn_bytes_delta: int = 0,
    ) -> None:
        """Accumulate remote VPS SmartProxy usage & CDN-bypass savings into panel metrics."""
        pb = max(0, int(proxy_bytes_delta or 0))
        cb = max(0, int(direct_cdn_bytes_delta or 0))
        if pb > 0:
            self._remote_proxied_bytes += pb
            try:
                db.add_provider_bytes("smart_gateway", pb)
            except Exception:
                pass
        if cb > 0:
            self._remote_direct_cdn_bytes += cb
        node = self._remote_nodes.get(node_name)
        if node is not None:
            node["proxy_bytes"] = int(node.get("proxy_bytes") or 0) + pb
            node["direct_cdn_bytes"] = int(node.get("direct_cdn_bytes") or 0) + cb

    def _on_proxy_traffic(self, proxy_id: int, delta_bytes: int) -> None:
        try:
            if proxy_id == -999:
                db.add_provider_bytes("premium_gateway", delta_bytes)
            elif proxy_id == -998:
                db.add_provider_bytes("smart_gateway", delta_bytes)
            elif proxy_id > 0:
                db.add_proxy_bytes(proxy_id, delta_bytes)
        except Exception:
            pass

    def _on_proxy_failure(self, account_id: int, proxy_id: int, err: str) -> None:
        try:
            if proxy_id in (-999, -998):
                now = time.monotonic()
                if now - self._last_gateway_rotate.get(account_id, 0.0) >= 10.0:
                    import secrets as _sec
                    self._last_gateway_rotate[account_id] = now
                    db.rotate_account_session_salt(account_id, _sec.token_hex(3))
                    gw_label = "Premium Gateway" if proxy_id == -999 else "Smart Proxy"
                    self.push_event(
                        "warn",
                        f"{gw_label}: IP peer timeout, rotate sticky session baru di region yang sama untuk akun #{account_id} ({err[:80]}).",
                        account_id,
                    )
                return
            p = db.get_proxy(proxy_id)
            fails = int(p.get("fail_count", 0)) + 1 if p else 1
            health = "dead" if fails >= 3 else "unstable"
            db.update_proxy_health(proxy_id, health=health, fail_delta=1)
            db.set_account_proxy(account_id, None)
            self.push_event("warn", f"SmartProxy failover: Proxy #{proxy_id} ({health}) -> pindah akun #{account_id}.", account_id)
        except Exception:
            pass

    def _candidates_for_vault(self, vault_obj: dict[str, Any] | None, all_proxies: list[dict[str, Any]]) -> list[dict[str, Any]]:
        enabled = [p for p in all_proxies if p["enabled"] and p.get("health") != "dead"]
        if not enabled:
            enabled = [p for p in all_proxies if p["enabled"]]
        if not enabled:
            return []

        mode = (vault_obj or {}).get("proxy_mode") or "smart"
        if mode == "direct":
            return []

        smart_pool = [p for p in enabled if p.get("pool_type") == "smart"]
        custom_pool = [p for p in enabled if p.get("pool_type") != "smart"]

        if mode == "custom":
            grp = ((vault_obj or {}).get("proxy_group") or "Default").strip()
            in_grp = [p for p in custom_pool if (p.get("group_name") or "Default") == grp]
            if in_grp:
                return in_grp
            if custom_pool:
                return custom_pool
            return smart_pool or enabled

        if mode == "countries":
            raw_wanted = {str(c).upper() for c in ((vault_obj or {}).get("proxy_countries") or []) if str(c).strip()}
            wanted = set(raw_wanted)
            for code in raw_wanted:
                wanted.update(REGION_COUNTRY_MEMBERS.get(code, ()))
            base = smart_pool or enabled
            if wanted:
                matched = [p for p in base if (p.get("country") or "").upper() in wanted]
                if matched:
                    return matched
            return base

        return smart_pool or enabled

    def _score_proxy(self, p: dict[str, Any]) -> float:
        health = p.get("health") or "untested"
        penalty = 0.0
        if health == "dead":
            penalty += 10000.0
        elif health == "unstable":
            penalty += 600.0
        elif health == "busy":
            penalty += 40.0
        penalty += float(p.get("fail_count") or 0) * 60.0
        # Strongly prioritize spreading accounts evenly across distinct IPs (prevents IP rate-limit/captcha!)
        load = float(p.get("assigned_accounts") or 0) * 250.0
        ping = min(float(p.get("ping_ms") or 120.0), 6000.0) / 100.0
        return penalty + load + ping

    def _resolve_gateway_config(
        self, provider_key: str, acc: dict[str, Any], vault_obj: dict[str, Any] | None
    ) -> tuple[str, str | None]:
        """Return (status, expanded_url) for 'smart_gateway' or 'premium_gateway'."""
        cfg = db.get_provider_config(provider_key)
        if not cfg or not cfg.get("encrypted_secret"):
            return "fallback_standard", None
        meta = cfg.get("meta") or {}
        quota_gb = float(meta.get("quota_gb") or 0.0)
        bytes_used = int(meta.get("bytes_used") or 0)
        used_gb = bytes_used / 1_000_000_000.0
        depletion = meta.get("depletion_mode") or "fallback_standard"
        if quota_gb > 0.0 and used_gb >= quota_gb:
            return ("pause" if depletion == "pause" else "fallback_standard"), None

        try:
            tpl = self.vault.decrypt(cfg["encrypted_secret"])
        except Exception:
            return "fallback_standard", None
        countries = (vault_obj or {}).get("proxy_countries") or []
        default_pool = parse_country_pool(meta.get("default_country"), fallback="ID")
        pool = countries if countries else default_pool
        cc = pool[acc["id"] % len(pool)]
        salt = acc.get("proxy_session_salt") or "s1"
        ttl = int(meta.get("session_ttl_min") or 1440)
        expanded = expand_gateway_template(tpl, acc["id"], session_salt=salt, country=cc, session_ttl_min=ttl)
        return "ok", expanded

    def resolve_account_upstream_proxy(self, account_id: int) -> tuple[int | None, str | None]:
        acc = db.get_account_with_secret(account_id)
        if not acc:
            return None, None
        vault_obj = db.get_vault(acc["vault_id"]) if acc.get("vault_id") else None
        mode = (vault_obj or {}).get("proxy_mode") or "smart"
        if mode == "direct":
            return None, None

        if mode == "premium":
            st, prem_url = self._resolve_gateway_config("premium_gateway", acc, vault_obj)
            if st == "ok" and prem_url:
                return -999, prem_url
            if st == "pause":
                return None, None
            # Else fall through gracefully to Smart Proxy

        if mode in ("smart", "countries", "premium"):
            st_sm, sm_url = self._resolve_gateway_config("smart_gateway", acc, vault_obj)
            if st_sm == "ok" and sm_url:
                return -998, sm_url
            if st_sm == "pause" and mode in ("smart", "countries"):
                return None, None

        all_proxies = db.list_proxies(include_secret=True)
        candidates = self._candidates_for_vault(vault_obj, all_proxies)
        if not candidates:
            return None, None

        assigned_id = acc.get("assigned_proxy_id")
        chosen = None
        if assigned_id:
            for c in candidates:
                if c["id"] == assigned_id and c.get("health") not in ("dead", "unstable"):
                    chosen = c
                    break

        if chosen is None:
            chosen = min(candidates, key=self._score_proxy)
            db.set_account_proxy(account_id, int(chosen["id"]))

        try:
            return int(chosen["id"]), self.vault.decrypt(chosen["encrypted_url"])
        except Exception:
            return None, None

    def pick_proxy_url(self, account_id: int) -> str | None:
        _, url = self.resolve_account_upstream_proxy(account_id)
        return url

    def get_worker_proxy_url(self, account_id: int) -> str | None:
        """Return local SmartProxy Bridge URL so rove.exe / urllib work with socks5h://, https:// (URnetwork), & http://."""
        pid, upstream = self.resolve_account_upstream_proxy(account_id)
        if not pid or not upstream:
            return None
        if self.proxy_bridge.port:
            return self.proxy_bridge.local_url_for_account(account_id)
        return upstream

    def spread_accounts_evenly(self, vault_id: int | None = None, user_id: int | None = None) -> dict[str, Any]:
        accounts = [a for a in db.list_accounts(user_id=user_id) if vault_id is None or a.get("vault_id") == vault_id]
        all_proxies = db.list_proxies(include_secret=False, user_id=user_id)
        vault_cache = {v["id"]: v for v in db.list_vaults(user_id=user_id)}
        load_map: dict[int, int] = {p["id"]: 0 for p in all_proxies}
        moved = 0
        for a in accounts:
            v = vault_cache.get(a.get("vault_id"))
            if v and v.get("proxy_mode") == "direct":
                if a.get("assigned_proxy_id") is not None:
                    db.set_account_proxy(a["id"], None)
                    moved += 1
                continue
            cands = self._candidates_for_vault(v, all_proxies)
            if not cands:
                continue
            chosen = min(
                cands,
                key=lambda p: (
                    1 if p.get("health") in ("unstable", "dead") else 0,
                    load_map.get(p["id"], 0),
                    float(p.get("ping_ms") or 120.0),
                ),
            )
            load_map[chosen["id"]] = load_map.get(chosen["id"], 0) + 1
            if a.get("assigned_proxy_id") != chosen["id"]:
                db.set_account_proxy(a["id"], int(chosen["id"]))
                moved += 1
        self.push_event("success", f"SmartProxy: {len(accounts)} akun disebar merata ({moved} berpindah proxy).")
        return {"total": len(accounts), "reassigned": moved}

    async def test_proxies(self, proxy_ids: list[int] | None = None, pool_type: str | None = None) -> dict[str, Any]:
        proxies = db.list_proxies(include_secret=True, pool_type=pool_type)
        if proxy_ids:
            wanted = set(proxy_ids)
            proxies = [p for p in proxies if p["id"] in wanted]
        if not proxies:
            return {"total": 0, "healthy": 0, "busy": 0, "dead": 0, "results": []}

        sem = asyncio.Semaphore(16)
        results: list[dict[str, Any]] = []
        counts = {"total": len(proxies), "healthy": 0, "busy": 0, "dead": 0}

        async def _probe_one(p: dict[str, Any]) -> None:
            pid = int(p["id"])
            try:
                raw_url = self.vault.decrypt(p["encrypted_url"])
            except Exception as exc:
                counts["dead"] += 1
                db.update_proxy_health(pid, health="dead", fail_delta=1)
                results.append({"id": pid, "ok": False, "error": f"Decrypt error: {exc}"})
                return
            async with sem:
                res = await test_proxy_health(raw_url, timeout=15.0)
            if res["ok"]:
                ping = float(res["ping_ms"])
                health = "busy" if ping >= 3500.0 else "healthy"
                counts[health] += 1
                db.update_proxy_health(
                    pid,
                    health=health,
                    ping_ms=ping,
                    country=res["country"] or p.get("country") or "",
                    exit_ip=res["exit_ip"] or "",
                    reset_fails=True,
                )
            else:
                counts["dead"] += 1
                db.update_proxy_health(pid, health="dead", ping_ms=float(res["ping_ms"]), fail_delta=1)
            results.append({"id": pid, **res})

        await asyncio.gather(*(_probe_one(p) for p in proxies))
        self.push_event(
            "success" if counts["healthy"] > 0 else "warn",
            f"Proxy Check ({counts['total']}): {counts['healthy']} Healthy · {counts['busy']} Slow/Busy · {counts['dead']} Dead",
        )
        return {**counts, "results": results}

    def register_remote_heartbeat(
        self,
        node_name: str,
        cpus: int = 0,
        ram_used_gb: float = 0.0,
        ram_total_gb: float = 0.0,
        active_tabs: int = 0,
    ) -> list[dict[str, Any]]:
        now = time.time()
        was_known = node_name in self._remote_nodes and (now - self._remote_nodes[node_name]["last_seen"] <= 15.0)
        self._remote_nodes[node_name] = {
            "node_name": node_name,
            "cpus": cpus,
            "ram_used_gb": round(ram_used_gb, 2),
            "ram_total_gb": round(ram_total_gb, 2),
            "active_tabs": active_tabs,
            "last_seen": now,
        }
        if not was_known:
            self.push_event(
                "success",
                f"Remote Node '{node_name}' terhubung ({cpus} vCPU · {ram_total_gb:.1f} GB RAM) — siap menerima Start Fleet!",
            )

        # Auto-Recover: if accounts were waiting for a backup VPS after another node died, dispatch immediately!
        if self._remote_pending_failover:
            self._drain_pending_failover(trigger_node=node_name)

        q = self._remote_commands.setdefault(node_name, deque(maxlen=2000))
        cmds: list[dict[str, Any]] = []
        while q:
            cmds.append(q.popleft())
        return cmds

    def _drain_pending_failover(self, trigger_node: str = "") -> int:
        """Dispatch any accounts waiting in _remote_pending_failover to currently online VPS nodes."""
        if not self._remote_pending_failover:
            return 0
        online_nodes = self.get_online_remote_nodes()
        if not online_nodes:
            return 0
        by_profile: dict[int, list[int]] = {}
        for aid, pid in list(self._remote_pending_failover.items()):
            acc = db.get_account_with_secret(aid)
            if not acc or acc.get("status") == "stopped":
                self._remote_pending_failover.pop(aid, None)
                continue
            by_profile.setdefault(int(pid), []).append(aid)

        recovered = 0
        for pid, aids in by_profile.items():
            try:
                res = self.enqueue_remote_launch(aids, pid, silent=True)
                recovered += int(res.get("queued", 0))
            except Exception as exc:
                self.push_event("error", f"Auto-Recover gagal (profile #{pid}): {str(exc)[:140]}")
        if recovered > 0:
            self._remote_failover_count += recovered
            node_lbl = trigger_node or ", ".join(n["node_name"] for n in online_nodes)
            self.push_event(
                "success",
                f"Auto-Recover: VPS '{node_lbl}' online — otomatis menjalankan kembali {recovered} akun (proxy tetap sama)!",
            )
        return recovered

    def check_remote_failover(self) -> int:
        """Detect dead/suspended VPS Worker nodes (>30s silent) and auto-migrate their accounts to healthy backup VPS."""
        now = time.time()
        dead_by_node: dict[str, list[int]] = {}
        for aid, n_name in list(self._remote_account_node.items()):
            node = self._remote_nodes.get(n_name)
            age = (now - float(node["last_seen"])) if node else (self._remote_node_dead_timeout + 1.0)
            if age > self._remote_node_dead_timeout:
                dead_by_node.setdefault(n_name, []).append(aid)

        if not dead_by_node:
            # Also try draining pending failover if any backup node is now online
            if self._remote_pending_failover and self.get_online_remote_nodes():
                return self._drain_pending_failover()
            return 0

        total_affected = 0
        for dead_node, aids in dead_by_node.items():
            # Queue stop commands for dead_node in case it merely had a brief network blip and wakes back up later
            # (prevents duplicate Roblox logins once accounts migrate to backup VPS)
            dq = self._remote_commands.setdefault(dead_node, deque(maxlen=2000))
            dq.clear()

            by_profile: dict[int, list[int]] = {}
            for aid in aids:
                self._remote_account_node.pop(aid, None)
                dq.append({"action": "stop", "account_id": aid})
                acc = db.get_account_with_secret(aid)
                if not acc or acc.get("status") == "stopped":
                    self._remote_account_profile.pop(aid, None)
                    self._remote_account_ids.discard(aid)
                    db.delete_remote_tab_assignment(aid)
                    continue
                pid = self._remote_account_profile.get(aid) or acc.get("profile_id")
                if not pid:
                    profs = db.list_profiles()
                    pid = profs[0]["id"] if profs else None
                if pid:
                    by_profile.setdefault(int(pid), []).append(aid)

            affected_count = sum(len(v) for v in by_profile.values())
            if affected_count == 0:
                continue

            total_affected += affected_count
            backups = [n for n in self.get_online_remote_nodes() if n["node_name"] != dead_node]
            if backups:
                migrated = 0
                for pid, group_aids in by_profile.items():
                    try:
                        res = self.enqueue_remote_launch(group_aids, pid, exclude_nodes={dead_node}, silent=True)
                        migrated += int(res.get("queued", 0))
                    except Exception as exc:
                        for aid in group_aids:
                            self._remote_pending_failover[aid] = pid
                        self.push_event("error", f"Auto-Failover error: {str(exc)[:140]}")
                self._remote_failover_count += migrated
                backup_names = ", ".join(n["node_name"] for n in backups)
                self.push_event(
                    "warn",
                    f"Auto-Failover: VPS '{dead_node}' offline (>30s) — memindahkan {migrated} akun ke {backup_names} (IP proxy tetap sama)!",
                )
            else:
                for pid, group_aids in by_profile.items():
                    for aid in group_aids:
                        self._remote_pending_failover[aid] = pid
                        db.set_account_status(aid, "waiting", "", pid)
                        db.update_telemetry(aid, activity="Waiting backup VPS...", ram_mb=0.0, cpu_pct=0.0, uptime_sec=0)
                self.push_event(
                    "warn",
                    f"VPS '{dead_node}' offline (>30s)! {affected_count} akun masuk antrean Auto-Recover — otomatis jalan begitu VPS backup online.",
                )

        return total_affected

    def get_online_remote_nodes(self) -> list[dict[str, Any]]:
        now = time.time()
        return [
            {**n, "age_sec": round(now - n["last_seen"], 1)}
            for n in self._remote_nodes.values()
            if now - n["last_seen"] <= 15.0
        ]

    def has_online_remote_node(self) -> bool:
        return len(self.get_online_remote_nodes()) > 0

    def enqueue_remote_launch(
        self,
        account_ids: list[int],
        profile_id: int,
        exclude_nodes: set[str] | None = None,
        silent: bool = False,
    ) -> dict[str, Any]:
        excl = exclude_nodes or set()
        online_nodes = [n for n in self.get_online_remote_nodes() if n["node_name"] not in excl]
        if not online_nodes:
            raise ValueError(
                "Belum ada VPS Worker yang online. Buka menu 'VPS Cluster' di sidebar lalu jalankan node dulu."
            )
        profile = db.get_profile(profile_id)
        if not profile:
            raise ValueError("Launch profile tidak ditemukan.")

        script_cache: dict[int, dict[str, Any] | None] = {}

        def _get_sc(sid: int | None) -> dict[str, Any] | None:
            if sid is None:
                return None
            sid_i = int(sid)
            if sid_i not in script_cache:
                script_cache[sid_i] = db.get_script(sid_i)
            return script_cache[sid_i]

        raw_sc_code = ""
        script_code = ""
        resolved_script_id: int | None = None
        script_hash = ""
        if profile.get("script_id"):
            sc = _get_sc(profile["script_id"])
            if sc:
                raw_sc_code = sc["code"]
                resolved_script_id = int(profile["script_id"])
                script_hash = self.compute_script_hash(f"{resolved_script_id}:{raw_sc_code}")
                script_code = self._settings_luau_header() + "\n" + raw_sc_code

        # Distribute accounts by most free RAM (least-loaded VPS balancer, ~0.055 GB projected per tab)
        per_node_jobs: dict[str, list[dict[str, Any]]] = {n["node_name"]: [] for n in online_nodes}
        free_ram_gb: dict[str, float] = {
            n["node_name"]: max(0.2, float(n.get("ram_total_gb") or 8.0) - float(n.get("ram_used_gb") or 0.0))
            for n in online_nodes
        }
        est_tab_gb = 0.055 if profile.get("no_game_scripts") else 0.30
        node_names = [n["node_name"] for n in online_nodes]
        total_jobs = 0

        for aid in account_ids:
            acc = db.get_account_with_secret(aid)
            if not acc or acc.get("encrypted_cookie") == "REMOTE_MANAGED":
                continue
            plaintext_cookie = self.vault.decrypt(acc["encrypted_cookie"])
            target_node = max(node_names, key=lambda nm: free_ram_gb[nm])
            free_ram_gb[target_node] -= est_tab_gb
            proxy_url = self.pick_proxy_url(aid)
            db.set_account_status(aid, "waiting", "", profile_id)
            db.update_telemetry(aid, activity=f"Queued -> {target_node}", ram_mb=0.0, cpu_pct=0.0, uptime_sec=0)
            self._remote_account_ids.add(aid)
            self._remote_account_node[aid] = target_node
            self._remote_account_profile[aid] = int(profile_id)
            self._remote_pending_failover.pop(aid, None)
            db.upsert_remote_tab_assignment(aid, target_node, int(profile_id))
            uid = acc.get("user_id")
            vid = acc.get("vault_id")
            eff_sid = db.resolve_effective_script_id(vid, profile.get("script_id"))
            if eff_sid == 0 or db.is_no_script_settings(user_id=uid, vault_id=vid):
                eff_sid = None
                eff_raw_code = ""
                eff_hash = ""
            else:
                eff_sc = _get_sc(eff_sid)
                eff_raw_code = eff_sc["code"] if eff_sc else ""
                eff_hash = self.compute_script_hash(f"{eff_sid}:{eff_raw_code}") if (eff_sid is not None and eff_raw_code) else ""
            acc_script = (
                self._settings_luau_header(user_id=uid, vault_id=vid) + "\n" + eff_raw_code
                if eff_raw_code
                else ""
            )
            per_node_jobs[target_node].append(
                {
                    "account_id": aid,
                    "label": acc["label"],
                    "group_name": acc["group_name"],
                    "user_id": uid,
                    "vault_id": vid,
                    "settings_hash": self.compute_settings_hash(user_id=uid, vault_id=vid),
                    "cookie": plaintext_cookie,
                    "proxy": proxy_url or "",
                    "script_id": eff_sid,
                    "script_hash": eff_hash,
                    "script_code": acc_script,
                }
            )
            total_jobs += 1

        if total_jobs == 0:
            raise ValueError("Tidak ada akun valid di Vault untuk dikirim ke Remote Node.")

        stagger = max(0.0, float(profile.get("stagger_seconds", 2.5)))
        place_id_int = int(profile["place_id"])
        ct_helper = load_choptree_tutorial_helper() if place_id_int == CHOPTREE_PLACE_ID else ""
        any_ct_physics = False
        if place_id_int == CHOPTREE_PLACE_ID:
            for jobs_list in per_node_jobs.values():
                for j_item in jobs_list:
                    if ct_helper and j_item.get("script_code") and "NAATH_CHOPTREE_AUTO_TUTORIAL" in j_item["script_code"] and "NAATH_CHOPTREE_AUTO_TUTORIAL =" not in j_item["script_code"]:
                        j_item["script_code"] = ct_helper + "\n" + j_item["script_code"]
                    if _choptree_needs_physics(j_item.get("user_id"), j_item.get("vault_id")):
                        any_ct_physics = True
        eff_remote_no_physics = False if any_ct_physics else bool(profile.get("no_physics", True))
        eff_remote_afk_fps = max(4, int(profile.get("afk_fps", 2))) if any_ct_physics else int(profile.get("afk_fps", 2))
        prof_payload = {
            "id": profile["id"],
            "name": profile["name"],
            "place_id": place_id_int,
            "job_id": profile.get("job_id", ""),
            "private_link": profile.get("private_link", ""),
            "session_seconds": int(profile.get("session_seconds", 3600)),
            "afk": bool(profile.get("afk", True)),
            "afk_fps": eff_remote_afk_fps,
            "no_physics": eff_remote_no_physics,
            "no_game_scripts": bool(profile.get("no_game_scripts", False)),
            "lua_memory_mib": int(profile.get("lua_memory_mib", 16)),
            "stagger_seconds": stagger,
            "auto_restart": bool(profile.get("auto_restart", True)),
            "use_tmpfs": bool(profile.get("use_tmpfs", True)),
            "script_id": resolved_script_id,
            "script_hash": script_hash,
            "script_code": script_code,
        }
        for n_name, jobs in per_node_jobs.items():
            if not jobs:
                continue
            q = self._remote_commands.setdefault(n_name, deque(maxlen=2000))
            q.append({"action": "start_batch", "profile": prof_payload, "accounts": jobs})

        if not silent:
            self.push_event(
                "info",
                f"Mengirim {total_jobs} akun ke {len(node_names)} node ({', '.join(node_names)}, stagger {stagger:.1f}s).",
            )
        return {"queued": total_jobs, "stagger_seconds": stagger, "target": "remote", "nodes": len(node_names)}

    def enqueue_remote_stop(self, account_id: int | None = None) -> None:
        if account_id is None:
            for n_name in list(self._remote_nodes.keys()):
                q = self._remote_commands.setdefault(n_name, deque(maxlen=2000))
                q.append({"action": "stop_all"})
            for aid in list(self._remote_account_ids | set(self._remote_pending_failover.keys())):
                db.set_account_status(aid, "stopped", "")
                db.update_telemetry(aid, activity="Stopped", ram_mb=0.0, cpu_pct=0.0, uptime_sec=0)
            self._remote_account_ids.clear()
            self._remote_account_node.clear()
            self._remote_account_profile.clear()
            self._remote_pending_failover.clear()
            db.clear_remote_tab_assignments()
        else:
            n_name = self._remote_account_node.pop(account_id, None)
            self._remote_account_profile.pop(account_id, None)
            self._remote_pending_failover.pop(account_id, None)
            db.delete_remote_tab_assignment(account_id)
            targets = [n_name] if n_name else list(self._remote_nodes.keys())
            for t in targets:
                q = self._remote_commands.setdefault(t, deque(maxlen=2000))
                q.append({"action": "stop", "account_id": account_id})
            self._remote_account_ids.discard(account_id)
            db.set_account_status(account_id, "stopped", "")
            db.update_telemetry(account_id, activity="Stopped", ram_mb=0.0, cpu_pct=0.0, uptime_sec=0)

    def push_event(self, level: str, message: str, account_id: int | None = None) -> None:
        self.events.appendleft(
            {
                "ts": time.time(),
                "time_str": time.strftime("%H:%M:%S"),
                "level": level,
                "message": redact_secrets(str(message)),
                "account_id": account_id,
            }
        )

    async def start_background_tasks(self) -> None:
        self._running = True
        await self.proxy_bridge.start()
        if self._monitor_task is None or self._monitor_task.done():
            self._monitor_task = asyncio.create_task(self._monitor_loop())

    async def shutdown(self) -> None:
        self._running = False
        if self._launch_task and not self._launch_task.done():
            self._launch_task.cancel()
        if self._monitor_task and not self._monitor_task.done():
            self._monitor_task.cancel()
        await self.stop_all()
        await self.proxy_bridge.stop()

    def get_logs(self, account_id: int) -> list[str]:
        worker = self.workers.get(account_id)
        if worker:
            return list(worker.logs)
        return list(self._remote_logs.get(account_id, []))

    def append_remote_logs(self, account_id: int, lines: list[str]) -> None:
        buf = self._remote_logs.setdefault(account_id, deque(maxlen=500))
        worker = self.workers.get(account_id)
        for line in lines[-100:]:
            text = redact_secrets(str(line))
            if self.on_trade_line and ("[TRADE_READY]" in text or "[TRADE_EVENT]" in text or "[TRADE_DONE]" in text):
                try:
                    self.on_trade_line(account_id, text)
                except Exception:
                    pass
            if "[TRACKSTATS]" in text and len(text) > 260:
                text = text[:240] + "... [full inventory synced]"
            else:
                text = text[:400]
            buf.append(text)
            if worker is not None:
                worker.append_log(text)

    def host_metrics(self) -> dict[str, Any]:
        vm = psutil.virtual_memory()
        cpu_pct = psutil.cpu_percent(interval=None)
        cpu_count = psutil.cpu_count(logical=True) or 1
        physical_cores = psutil.cpu_count(logical=False) or cpu_count
        disk = psutil.disk_usage("/")
        tmpfs_free_mb = None
        if IS_LINUX and Path("/dev/shm").exists():
            try:
                tmpfs_free_mb = round(psutil.disk_usage("/dev/shm").free / (1024 * 1024), 1)
            except OSError:
                pass
        rove_bin = detect_rove_binary()
        naath_bin = detect_naath_engine_binary()
        naath_pid = None
        naath_rss_mb = 0.0
        if self._naath_process and self._naath_process.returncode is None:
            naath_pid = self._naath_process.pid
            try:
                naath_rss_mb = round(psutil.Process(naath_pid).memory_info().rss / (1024 * 1024), 2)
            except (psutil.NoSuchProcess, psutil.AccessDenied, OSError):
                pass
        return {
            "cpu_pct": round(cpu_pct, 1),
            "logical_cpus": cpu_count,
            "physical_cores": physical_cores,
            "ram_used_gb": round(vm.used / (1024**3), 2),
            "ram_total_gb": round(vm.total / (1024**3), 2),
            "ram_pct": round(vm.percent, 1),
            "disk_free_gb": round(disk.free / (1024**3), 1),
            "tmpfs_free_mb": tmpfs_free_mb,
            "rove_binary": str(rove_bin) if rove_bin else None,
            "rove_ready": rove_bin is not None,
            "naath_engine_binary": str(naath_bin) if naath_bin else None,
            "naath_engine_ready": naath_bin is not None,
            "naath_engine_pid": naath_pid,
            "naath_engine_rss_mb": naath_rss_mb,
        }

    async def launch_naath_engine_fleet(
        self,
        account_ids: list[int],
        profile_id: int,
    ) -> dict[str, Any]:
        naath_bin = detect_naath_engine_binary()
        if naath_bin is None:
            raise ValueError(
                "Binary 'naath-engine' belum ditemukan. Build dulu di folder naath-engine dengan build.ps1."
            )
        profile = db.get_profile(profile_id)
        if not profile:
            raise ValueError("Launch profile tidak ditemukan.")

        await self.stop_naath_engine(silent=True)

        manifest_accounts: list[dict[str, Any]] = []
        for aid in account_ids:
            acc = db.get_account_with_secret(aid)
            if not acc or acc.get("encrypted_cookie") == "REMOTE_MANAGED":
                continue
            plaintext_cookie = self.vault.decrypt(acc["encrypted_cookie"])
            proxy_url = self.pick_proxy_url(aid)
            db.set_account_status(aid, "waiting", "", profile_id)
            db.update_telemetry(aid, activity="Queued (NaathEngine Rust)", ram_mb=0.0, cpu_pct=0.0, uptime_sec=0)
            manifest_accounts.append(
                {
                    "account_id": aid,
                    "label": acc["label"],
                    "group_name": acc["group_name"],
                    "cookie": plaintext_cookie,
                    "proxy": proxy_url,
                }
            )
            self._naath_account_ids.add(aid)

        if not manifest_accounts:
            raise ValueError("Tidak ada akun valid di Vault untuk dijalankan oleh NaathEngine.")

        stagger_sec = max(0.0, float(profile.get("stagger_seconds", 0.25)))
        stagger_ms = int(round(stagger_sec * 1000))
        manifest_data = {
            "place_id": int(profile["place_id"]),
            "job_id": (profile.get("job_id") or "").strip() or None,
            "max_concurrent": 25,
            "stagger_ms": stagger_ms,
            "session_seconds": int(profile.get("session_seconds", 3600)),
            "panel_url": f"http://127.0.0.1:{self.local_port}",
            "panel_token": self.ingest_token,
            "node_name": "NaathEngine-Windows",
            "accounts": manifest_accounts,
        }

        SECRETS_DIR.mkdir(parents=True, exist_ok=True)
        manifest_path = SECRETS_DIR / f"naath_manifest_{int(time.time())}.json"
        manifest_path.write_text(json.dumps(manifest_data), encoding="utf-8")
        lock_file_permissions(manifest_path)

        self._naath_task = asyncio.create_task(
            self._run_naath_engine_process(naath_bin, manifest_path, len(manifest_accounts))
        )
        self.push_event(
            "success",
            f"Menjalankan {len(manifest_accounts)} akun dalam 1 proses Pure-Rust NaathEngine (Place {profile['place_id']}, stagger {stagger_ms}ms).",
        )
        return {
            "queued": len(manifest_accounts),
            "stagger_seconds": round(stagger_ms / 1000.0, 2),
            "target": "naath-engine",
        }

    async def _run_naath_engine_process(
        self, naath_bin: Path, manifest_path: Path, count: int
    ) -> None:
        try:
            proc = await asyncio.create_subprocess_exec(
                str(naath_bin),
                "fleet",
                "--manifest",
                str(manifest_path),
                "--delete-manifest",
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.STDOUT,
            )
            self._naath_process = proc
            self.push_event(
                "info",
                f"NaathEngine PID {proc.pid} aktif ({count} sesi dalam 1 proses Rust).",
            )
            assert proc.stdout is not None
            while True:
                raw = await proc.stdout.readline()
                if not raw:
                    break
                line = raw.decode("utf-8", errors="replace").strip()
                if line:
                    self.push_event("info", line[:220])
            rc = await proc.wait()
            if rc not in (0, -15, 1):
                self.push_event("warn", f"NaathEngine berhenti (exit code {rc}).")
        except asyncio.CancelledError:
            pass
        except Exception as exc:
            self.push_event("error", f"NaathEngine error: {str(exc)[:180]}")
        finally:
            self._naath_process = None
            try:
                if manifest_path.is_file():
                    size = manifest_path.stat().st_size
                    manifest_path.write_bytes(b"\x00" * max(size, 64))
                    manifest_path.unlink(missing_ok=True)
            except OSError:
                pass

    async def stop_naath_engine(self, silent: bool = False) -> int:
        count = len(self._naath_account_ids)
        proc = self._naath_process
        if proc and proc.returncode is None:
            try:
                proc.terminate()
                await asyncio.wait_for(proc.wait(), timeout=3.0)
            except (ProcessLookupError, asyncio.TimeoutError):
                try:
                    proc.kill()
                except ProcessLookupError:
                    pass
        if self._naath_task and not self._naath_task.done() and self._naath_task is not asyncio.current_task():
            self._naath_task.cancel()
            try:
                await self._naath_task
            except asyncio.CancelledError:
                pass
        self._naath_process = None
        self._naath_task = None
        for aid in list(self._naath_account_ids):
            if db.get_account_with_secret(aid):
                db.set_account_status(aid, "stopped", "")
                db.update_telemetry(aid, activity="Stopped", ram_mb=0.0, cpu_pct=0.0, uptime_sec=0)
        self._naath_account_ids.clear()
        if count > 0 and not silent:
            self.push_event("info", f"Menghentikan 1 proses NaathEngine ({count} sesi).")
        return count

    async def run_naath_benchmark(self, sessions: int = 1200, seconds: int = 4) -> dict[str, Any]:
        naath_bin = detect_naath_engine_binary()
        if naath_bin is None:
            raise ValueError("Binary naath-engine.exe belum ditemukan.")
        proc = await asyncio.create_subprocess_exec(
            str(naath_bin),
            "bench",
            "--sessions",
            str(max(10, min(5000, sessions))),
            "--seconds",
            str(max(2, min(30, seconds))),
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
        )
        out_bytes, _ = await proc.communicate()
        text = out_bytes.decode("utf-8", errors="replace").strip()
        json_start = text.find("{")
        stats: dict[str, Any] = {}
        if json_start != -1:
            try:
                stats = json.loads(text[json_start:])
            except json.JSONDecodeError:
                pass
        if stats:
            self.push_event(
                "success",
                f"[Bench Rust] {stats.get('total_sessions', sessions)} sesi dalam 1 proses: RSS {stats.get('rss_mb', 0)} MB ({stats.get('kb_per_session', 0)} KB/tab) · CPU {stats.get('cpu_pct', 0)}%",
            )
        else:
            self.push_event("info", f"[Bench Rust] {text[-180:]}")
        return {"ok": proc.returncode == 0, "stats": stats, "output": text}

    async def check_all_cookies(self, vault_id: int | None = None, user_id: int | None = None) -> dict[str, Any]:
        """Validate stored non-demo Vault cookies (optionally scoped to one vault_id & user_id)."""
        import urllib.error
        import urllib.request

        accounts = [
            a
            for a in db.list_accounts(user_id=user_id)
            if not a.get("is_demo") and (vault_id is None or a.get("vault_id") == vault_id)
        ]
        if not accounts:
            return {"total": 0, "valid": 0, "moderated": 0, "expired": 0, "other_error": 0}

        sem = asyncio.Semaphore(12)
        counts = {"total": len(accounts), "valid": 0, "moderated": 0, "expired": 0, "other_error": 0}

        def _probe(cookie: str, proxy_url: str | None) -> tuple[str, str, str, str]:
            c = cookie.strip()
            cookie_hdr = c if c.startswith(".ROBLOSECURITY=") else f".ROBLOSECURITY={c}"
            req = urllib.request.Request(
                "https://users.roblox.com/v1/users/authenticated",
                headers={
                    "User-Agent": "Roblox/WinInet",
                    "Cookie": cookie_hdr,
                    "Accept": "application/json",
                },
            )
            handlers = []
            if proxy_url and proxy_url.startswith(("http://", "https://")):
                handlers.append(urllib.request.ProxyHandler({"http": proxy_url, "https": proxy_url}))
            opener = urllib.request.build_opener(*handlers)
            try:
                with opener.open(req, timeout=12) as resp:
                    body = json.loads(resp.read().decode("utf-8", errors="replace"))
                    uid = body.get("id", 0)
                    uname = body.get("name", "unknown")
                    return "valid", f"@{uname} (UID {uid})", "Cookie Valid", ""
            except urllib.error.HTTPError as exc:
                raw = exc.read().decode("utf-8", errors="replace")
                msg = ""
                try:
                    j = json.loads(raw)
                    errs = j.get("errors")
                    if isinstance(errs, list) and errs and isinstance(errs[0], dict):
                        msg = str(errs[0].get("message") or "")
                    elif isinstance(j.get("message"), str):
                        msg = j["message"]
                except Exception:
                    pass
                if not msg:
                    msg = "cookie expired/invalid" if exc.code == 401 else (raw[:100] or str(exc.reason))
                low = msg.lower()
                if "moderated" in low or "banned" in low:
                    return "moderated", "-", "Moderated", f"HTTP {exc.code}: {msg}"
                if exc.code == 401 or "unauthorized" in low or "invalid" in low:
                    return "expired", "-", "Expired", f"HTTP {exc.code}: {msg}"
                return "other_error", "-", f"HTTP {exc.code}", f"HTTP {exc.code}: {msg}"
            except Exception as exc:
                return "other_error", "-", "Check Error", str(exc)[:140]

        async def _check_one(acc: dict[str, Any]) -> None:
            aid = acc["id"]
            full = db.get_account_with_secret(aid)
            if not full or full.get("encrypted_cookie") == "REMOTE_MANAGED":
                return
            try:
                cookie = self.vault.decrypt(full["encrypted_cookie"])
            except Exception as exc:
                counts["other_error"] += 1
                db.set_account_status(aid, "issue", f"Decrypt error: {exc}")
                return
            proxy_url = self.get_worker_proxy_url(aid)
            async with sem:
                kind, primary, activity, err = await asyncio.to_thread(_probe, cookie, proxy_url)
            counts[kind] += 1
            if kind == "valid":
                db.set_account_status(aid, "idle", "")
                db.update_telemetry(aid, primary_metric=primary, activity=activity)
                # Auto-rename placeholder acc_001 labels to the real Roblox username
                if _PLACEHOLDER_LABEL_RE.match(str(acc.get("label") or "").strip()):
                    m_u = re.match(r"^@([A-Za-z0-9_]+)", primary or "")
                    if m_u:
                        db.update_account_meta(aid, label=m_u.group(1)[:64])
            else:
                db.set_account_status(aid, "issue", err)
                db.update_telemetry(aid, activity=activity, ram_mb=0.0, cpu_pct=0.0)

        await asyncio.gather(*(_check_one(a) for a in accounts))
        self.push_event(
            "success" if counts["valid"] > 0 else "warn",
            f"Cookie Check ({counts['total']} akun): {counts['valid']} Valid · {counts['moderated']} Moderated · {counts['expired']} Expired · {counts['other_error']} Error",
        )
        return counts

    async def launch_accounts(
        self,
        account_ids: list[int],
        profile_id: int,
        dry_run: bool = False,
    ) -> dict[str, Any]:
        profile = db.get_profile(profile_id)
        if not profile:
            raise ValueError("Launch profile not found")

        if not dry_run and detect_rove_binary() is None:
            raise ValueError(
                "Engine worker lokal belum tersedia dan belum ada VPS Worker yang online."
            )

        queued: list[int] = []
        for aid in account_ids:
            acc = db.get_account_with_secret(aid)
            if not acc:
                continue
            existing = self.workers.get(aid)
            if existing and existing.task and not existing.task.done():
                continue
            db.set_account_status(aid, "waiting", "", profile_id)
            db.update_telemetry(aid, activity="Queued (Stagger)", ram_mb=0.0, cpu_pct=0.0, uptime_sec=0)
            queued.append(aid)

        if not queued:
            return {"queued": 0}

        stagger = max(0.0, float(profile.get("stagger_seconds", 2.0)))
        if dry_run:
            stagger = min(stagger, 0.2)

        self.push_event(
            "info",
            f"Menjadwalkan {len(queued)} tab dengan profile '{profile['name']}' (stagger {stagger:.1f}s){' [DEMO]' if dry_run else ''}",
        )
        self._launch_task = asyncio.create_task(
            self._staggered_starter(queued, profile_id, stagger, dry_run)
        )
        return {"queued": len(queued), "stagger_seconds": stagger, "dry_run": dry_run}

    async def _staggered_starter(
        self, account_ids: list[int], profile_id: int, stagger: float, dry_run: bool
    ) -> None:
        for idx, aid in enumerate(account_ids):
            if not self._running:
                break
            acc = db.get_account_with_secret(aid)
            if not acc or acc["status"] == "stopped":
                continue
            await self.start_single(aid, profile_id, dry_run=dry_run)
            if idx < len(account_ids) - 1 and stagger > 0:
                await asyncio.sleep(stagger)

    async def start_single(self, account_id: int, profile_id: int, dry_run: bool = False) -> None:
        await self.stop_account(account_id, silent=True)
        worker = ManagedWorker(account_id=account_id, profile_id=profile_id, dry_run=dry_run)
        self.workers[account_id] = worker
        if dry_run:
            worker.task = asyncio.create_task(self._run_demo_worker(worker))
        else:
            worker.task = asyncio.create_task(self._run_real_worker(worker))

    async def start_custom_script(
        self,
        account_id: int,
        profile_override: dict[str, Any],
        script_code: str,
        activity_label: str = "Running",
    ) -> None:
        await self.stop_account(account_id, silent=True)
        worker = ManagedWorker(
            account_id=account_id,
            profile_id=None,
            dry_run=False,
            profile_override=profile_override,
            custom_script_code=script_code,
            activity_label=activity_label,
        )
        self.workers[account_id] = worker
        worker.task = asyncio.create_task(self._run_real_worker(worker))

    async def stop_single(self, account_id: int) -> None:
        await self.stop_account(account_id, silent=True)

    async def stop_account(self, account_id: int, silent: bool = False) -> None:
        worker = self.workers.get(account_id)
        if worker:
            worker.stop_requested = True
            if worker.process and worker.process.returncode is None:
                try:
                    worker.process.terminate()
                    await asyncio.wait_for(worker.process.wait(), timeout=3.0)
                except (ProcessLookupError, asyncio.TimeoutError):
                    try:
                        worker.process.kill()
                    except ProcessLookupError:
                        pass
            if worker.task and not worker.task.done() and worker.task is not asyncio.current_task():
                worker.task.cancel()
                try:
                    await worker.task
                except asyncio.CancelledError:
                    pass
            self.vault.cleanup_cookie_file(account_id)
            self.workers.pop(account_id, None)

        self._naath_account_ids.discard(account_id)
        acc = db.get_account_with_secret(account_id)
        if acc:
            db.set_account_status(account_id, "stopped", "")
            db.update_telemetry(account_id, activity="Stopped", ram_mb=0.0, cpu_pct=0.0, uptime_sec=0)
            if not silent:
                self.push_event("info", f"Tab {acc['label']} dihentikan.", account_id)

    async def stop_all(self) -> int:
        if self._launch_task and not self._launch_task.done():
            self._launch_task.cancel()
        naath_stopped = await self.stop_naath_engine()
        ids = list(self.workers.keys())
        # Also mark any queued accounts as stopped
        for acc in db.list_accounts():
            if acc["status"] in ("waiting", "joining", "running"):
                if acc["id"] not in ids:
                    db.set_account_status(acc["id"], "stopped", "")
                    db.update_telemetry(acc["id"], activity="Stopped", ram_mb=0.0, cpu_pct=0.0, uptime_sec=0)
        await asyncio.gather(*(self.stop_account(aid, silent=True) for aid in ids), return_exceptions=True)
        if ids:
            self.push_event("info", f"Menghentikan {len(ids)} tab aktif.")
        return len(ids) + naath_stopped

    async def _run_real_worker(self, worker: ManagedWorker) -> None:
        aid = worker.account_id
        acc = db.get_account_with_secret(aid)
        if not acc:
            return
        label = acc["label"]

        while not worker.stop_requested and self._running:
            profile = worker.profile_override or (db.get_profile(worker.profile_id) if worker.profile_id else None)
            rove_bin = detect_rove_binary()
            if not profile or not rove_bin:
                db.set_account_status(aid, "issue", "Profile atau engine worker hilang")
                return

            cookie_path = None
            script_path = None
            ps_link_path = None
            try:
                db.set_account_status(aid, "joining", "", worker.profile_id)
                db.update_telemetry(aid, activity=worker.activity_label or "Connecting...", restarts=worker.restarts)
                worker.append_log(f"Menyiapkan sesi NaathFarm (Place ID: {profile['place_id']})...")

                cookie_path = self.vault.materialize_cookie_file(aid, acc["encrypted_cookie"])
                priv_link = str(profile.get("private_link") or "").strip()

                if priv_link:
                    SECRETS_DIR.mkdir(parents=True, exist_ok=True)
                    ps_link_path = SECRETS_DIR / f"ps_link_{aid}.txt"
                    ps_link_path.write_text(priv_link + "\n", encoding="utf-8")
                    lock_file_permissions(ps_link_path)
                    cmd = [
                        str(rove_bin),
                        "join",
                        "--private-link-file",
                        str(ps_link_path),
                        "--credential-file",
                        str(cookie_path),
                        "--session-seconds",
                        str(max(1, min(86400, int(profile["session_seconds"])))),
                    ]
                else:
                    cmd = [
                        str(rove_bin),
                        "join",
                        "--place-id",
                        str(profile["place_id"]),
                        "--credential-file",
                        str(cookie_path),
                        "--session-seconds",
                        str(max(1, min(86400, int(profile["session_seconds"])))),
                    ]
                    if profile.get("job_id"):
                        cmd.extend(["--job-id", profile["job_id"].strip()])
                if profile.get("afk"):
                    cmd.append("--afk")
                else:
                    cmd.append("--lightweight")
                eff_no_physics = bool(profile.get("no_physics", True))
                eff_afk_fps = int(profile.get("afk_fps", 2))
                if (
                    int(profile.get("place_id") or 0) == CHOPTREE_PLACE_ID
                    and eff_no_physics
                    and _choptree_needs_physics(acc.get("user_id"), acc.get("vault_id"))
                ):
                    eff_no_physics = False
                    eff_afk_fps = max(4, eff_afk_fps)
                    worker.append_log(
                        "Chop a Tree Walk-Only Auto-Tutorial/Auto-Chop aktif -> mengaktifkan --physics otomatis agar karakter bisa berjalan."
                    )
                if eff_no_physics:
                    cmd.append("--no-physics")
                else:
                    cmd.append("--physics")

                raw_script_code = worker.custom_script_code
                script_tag = "custom"
                resolved_script_id: int | None = None
                if raw_script_code is None:
                    script_id = db.resolve_effective_script_id(acc.get("vault_id"), profile.get("script_id"))
                    if script_id == 0 or db.is_no_script_settings(user_id=acc.get("user_id"), vault_id=acc.get("vault_id")):
                        script_id = None
                    if script_id:
                        script = db.get_script(script_id)
                        if script:
                            raw_script_code = script["code"]
                            script_tag = str(script_id)
                            resolved_script_id = int(script_id)

                if (
                    raw_script_code
                    and int(profile.get("place_id") or 0) == CHOPTREE_PLACE_ID
                    and "NAATH_CHOPTREE_AUTO_TUTORIAL" in raw_script_code
                    and "NAATH_CHOPTREE_AUTO_TUTORIAL =" not in raw_script_code
                ):
                    ct_helper_lua = load_choptree_tutorial_helper()
                    if ct_helper_lua:
                        raw_script_code = ct_helper_lua + "\n" + raw_script_code

                if raw_script_code:
                    SCRIPTS_DIR.mkdir(parents=True, exist_ok=True)
                    script_path = SCRIPTS_DIR / f"script_{aid}_{script_tag}.luau"
                    wrapped = self._wrap_luau_with_live_bridge(
                        raw_script_code,
                        account_id=aid,
                        label=label,
                        group_name=acc.get("group_name", "Default"),
                        push_url=f"http://127.0.0.1:{self.local_port}/api/remote/push",
                        token=self.ingest_token,
                        user_id=acc.get("user_id"),
                        vault_id=acc.get("vault_id"),
                        script_id=resolved_script_id,
                    )
                    script_path.write_text(wrapped, encoding="utf-8")
                    lock_file_permissions(script_path)
                    cmd.extend(["--script", str(script_path)])
                    cmd.extend(["--lua-memory-mib", str(max(8, min(1536, int(profile["lua_memory_mib"]))))])

                env = os.environ.copy()
                data_root = rove_bin.parent / "data"
                vendor_dir = data_root / "vendor"
                if vendor_dir.is_dir() and any(vendor_dir.glob("roblox-player-scripts-*")):
                    env["ROVE_DATA_ROOT"] = str(data_root)
                try:
                    ASSET_CACHE_DIR.mkdir(parents=True, exist_ok=True)
                    env.setdefault("ROVE_ASSET_CACHE", str(ASSET_CACHE_DIR))
                except Exception:
                    pass
                if profile.get("no_game_scripts"):
                    env["ROVE_NO_GAME_SCRIPTS"] = "1"
                proxy_url = self.get_worker_proxy_url(aid)
                if proxy_url:
                    env["ROVE_PROXY"] = proxy_url
                # NaathFarm captchav2 solver (rove-slim/captcha-solver): read the
                # owner-configured solver settings from provider_configs
                # ("captcha_solver", AES-256-GCM key) and hand them to rove so the
                # fleet can clear Roblox's PerimeterX press-and-hold challenge on
                # join. ROVE_CAPTCHA_PROXY is pinned to the SAME sticky bridge as the
                # join so solve + redeem + join all exit from one IP (PerimeterX
                # scores IP coherence). Config lives in the dashboard: Owner panel.
                try:
                    _cap_cfg = db.get_provider_config("captcha_solver") or {}
                    _cap_meta = _cap_cfg.get("meta") or {}
                except Exception:
                    _cap_cfg, _cap_meta = {}, {}
                if _cap_meta.get("enabled"):
                    env["ROVE_CAPTCHA_ENABLED"] = "1"
                    env["ROVE_CAPTCHA_BACKEND"] = str(_cap_meta.get("backend") or "robloxsolver")
                    env["ROVE_CAPTCHA_SOLVER_URL"] = str(
                        _cap_meta.get("solver_url") or "https://api.robloxsolver.com"
                    )
                    if _cap_cfg.get("encrypted_secret"):
                        try:
                            env["ROVE_CAPTCHA_API_KEY"] = self.vault.decrypt(
                                _cap_cfg["encrypted_secret"]
                            )
                        except Exception:
                            pass
                    if proxy_url:
                        env["ROVE_CAPTCHA_PROXY"] = proxy_url
                    # BYOP: the PUBLIC FlameProxies URL (same sticky session/salt as
                    # the join) that RobloxSolver needs in its `proxy` field.
                    # pick_proxy_url expands the gateway template with the account's
                    # current salt -> the solver solves from the identical exit IP.
                    try:
                        _byop = self.pick_proxy_url(aid)
                    except Exception:
                        _byop = None
                    if _byop:
                        env["ROVE_CAPTCHA_BYOP_PROXY"] = _byop
                if profile.get("afk"):
                    env["ROVE_AFK"] = "1"
                    env["ROVE_AFK_FPS"] = str(max(2, min(30, eff_afk_fps)))
                    env.setdefault("ROVE_CPU_SAVER", "1")
                    env.setdefault("ROVE_LUAU_IDLE_GC", "1")
                if IS_LINUX and profile.get("use_tmpfs") and Path("/dev/shm").exists():
                    env["TMPDIR"] = "/dev/shm"

                # Guard host RAM/CPU headroom before spawning or reconnecting a tab
                if not await self._wait_for_resource_headroom(worker, label):
                    break

                worker.recycle_reason = ""
                worker.high_ram_ticks = 0
                worker.started_at = time.time()
                worker.process = await asyncio.create_subprocess_exec(
                    *cmd,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.STDOUT,
                    env=env,
                    limit=8 * 1024 * 1024,
                )
                worker.append_log(f"Proses PID {worker.process.pid} dimulai.")
                marked_running = False
                last_err_line = ""

                assert worker.process.stdout is not None
                summary_ok: bool | None = None
                while True:
                    raw_line = await worker.process.stdout.readline()
                    if not raw_line:
                        break
                    line = raw_line.decode("utf-8", errors="replace").strip()
                    if not line:
                        continue
                    worker.append_log(line)

                    # 1) Parse Rove's structured JSON summary FIRST (contains escaped [TRACKSTATS]/[LOG] inside script_evaluations!)
                    if line.startswith("{") and line.endswith("}"):
                        parsed_ok, parsed_err, parsed_stage = self._inspect_rove_json_summary(aid, line, worker=worker)
                        if parsed_ok is not None:
                            summary_ok = parsed_ok
                        if parsed_err:
                            last_err_line = parsed_err
                        elif parsed_stage and not marked_running and parsed_ok is True:
                            marked_running = True
                            db.set_account_status(aid, "running", "", worker.profile_id)
                            db.update_telemetry(aid, activity=f"Stage: {parsed_stage}")
                        continue

                    # 2) Direct stdout TrackStats line (non-JSON streaming mode)
                    if TRACKSTATS_PREFIX in line:
                        self._parse_trackstats_line(aid, line)
                        if not marked_running:
                            marked_running = True
                            worker.consecutive_failures = 0
                            db.set_account_status(aid, "running", "", worker.profile_id)
                            self.push_event("success", f"{label} aktif & mengirim TrackStats.", aid)
                        continue

                    # Forward trade protocol signals to TradeHub immediately
                    if self.on_trade_line and ("[TRADE_READY]" in line or "[TRADE_EVENT]" in line or "[TRADE_DONE]" in line):
                        try:
                            self.on_trade_line(aid, line)
                        except Exception:
                            pass

                    low = line.lower()
                    if not marked_running and (
                        "connected" in low or "joined" in low or "world" in low
                    ):
                        marked_running = True
                        worker.consecutive_failures = 0
                        db.set_account_status(aid, "running", "", worker.profile_id)
                        db.update_telemetry(aid, activity="Connected")
                    if not line.startswith("[LOG]") and any(m in low for m in FATAL_ERROR_MARKERS):
                        last_err_line = line[:180]

                exit_code = await worker.process.wait()
                worker.append_log(f"Proses berakhir dengan exit code {exit_code}.")

                if worker.stop_requested:
                    break

                elapsed = time.time() - worker.started_at
                recycle_reason = worker.recycle_reason
                worker.recycle_reason = ""
                is_fatal = is_fatal_account_error(last_err_line)
                session_completed_normally = (
                    exit_code == 0
                    and summary_ok is not False
                    and elapsed >= max(10, int(profile["session_seconds"]) - 15)
                )

                # 1) Graceful Resource/Memory-Leak Recycle -> wait for headroom & auto-reconnect cleanly
                if recycle_reason:
                    worker.restarts += 1
                    worker.consecutive_failures = 0
                    worker.append_log(f"Resource Guard recycle ({recycle_reason}) — auto-reconnect setelah RAM/CPU aman...")
                    db.set_account_status(aid, "waiting", "", worker.profile_id)
                    db.update_telemetry(aid, activity=f"Recycled ({recycle_reason})", ram_mb=0.0, cpu_pct=0.0, restarts=worker.restarts)
                    if not await self._sleep_interruptible(worker, 5.0 + random.uniform(0.5, 3.0)):
                        break
                    continue

                # 2) Normal session duration reached -> quick 3s rejoin
                if session_completed_normally and profile.get("auto_restart"):
                    worker.restarts += 1
                    worker.consecutive_failures = 0
                    worker.append_log("Batas durasi sesi tercapai — auto-restart dalam 3 detik...")
                    self.push_event("info", f"{label} auto-rejoin (sesi selesai).", aid)
                    db.set_account_status(aid, "waiting", "", worker.profile_id)
                    db.update_telemetry(aid, activity="Auto-rejoin (3s)...", ram_mb=0.0, cpu_pct=0.0, restarts=worker.restarts)
                    if not await self._sleep_interruptible(worker, 3.0):
                        break
                    continue

                # 3) Fatal account/auth error -> never loop; stop cleanly & optionally auto-swap
                if is_fatal:
                    err_msg = last_err_line or f"Exit code {exit_code}"
                    _, iss_lbl = classify_issue_reason(err_msg)
                    db.set_account_status(aid, "issue", err_msg, worker.profile_id)
                    db.update_telemetry(aid, activity=iss_lbl, ram_mb=0.0, cpu_pct=0.0)
                    self.push_event("error", f"{label} ({iss_lbl}): {err_msg}", aid)
                    if profile.get("auto_swap"):
                        await self._try_auto_swap(aid, worker.profile_id, dry_run=False)
                    break

                # 4) Transient DC / Kick / Network Blip / OOM -> bounded exponential-backoff reconnect!
                if profile.get("auto_restart", True):
                    # Reset failure streak if the tab had been stably online >= 45s before disconnecting
                    if elapsed >= 45.0:
                        worker.consecutive_failures = 0
                    worker.restarts += 1
                    worker.consecutive_failures += 1
                    iss_code, iss_lbl = classify_issue_reason(last_err_line)
                    # Cap pre-join proxy/verify failures tighter (default 3x) than in-game DC (default 5x) to protect proxy quota
                    retry_limit = MAX_PREJOIN_VERIFY_RETRIES if not marked_running else MAX_TRANSIENT_RETRIES
                    if worker.consecutive_failures > retry_limit:
                        err_msg = last_err_line or f"DC berulang {retry_limit}x (exit {exit_code})"
                        db.set_account_status(aid, "issue", err_msg, worker.profile_id)
                        db.update_telemetry(aid, activity=iss_lbl, ram_mb=0.0, cpu_pct=0.0)
                        self.push_event("error", f"{label} berhenti setelah {retry_limit}x gagal reconnect: {err_msg}", aid)
                        if profile.get("auto_swap"):
                            await self._try_auto_swap(aid, worker.profile_id, dry_run=False)
                        break

                    # If a pre-join proxy/verify failure occurred, rotate sticky session salt so next retry gets a fresh healthy exit IP
                    if not marked_running and iss_code == "proxy":
                        try:
                            new_salt = f"r{int(time.time()) % 99999}{worker.consecutive_failures}"
                            db.rotate_account_session_salt(aid, new_salt)
                            worker.append_log(f"SmartProxy: rotasi IP sticky otomatis (salt={new_salt}) sebelum retry #{worker.consecutive_failures}.")
                        except Exception:
                            pass

                    backoff = compute_reconnect_backoff(worker.consecutive_failures, exit_code)
                    oom_tag = " [OOM]" if exit_code in OOM_EXIT_CODES else ""
                    reason_hint = f" ({last_err_line[:60]})" if last_err_line else f" (exit {exit_code})"
                    worker.append_log(
                        f"DC/Terputus{oom_tag}{reason_hint} — auto-reconnect #{worker.consecutive_failures}/{retry_limit} dalam {backoff:.0f}s..."
                    )
                    if worker.consecutive_failures in (1, 3, 5):
                        self.push_event(
                            "warn",
                            f"{label} DC{oom_tag} — auto-reconnect #{worker.consecutive_failures}/{retry_limit} dalam {backoff:.0f}s.",
                            aid,
                        )
                    db.set_account_status(aid, "waiting", last_err_line, worker.profile_id)
                    db.update_telemetry(
                        aid,
                        activity=f"Reconnecting #{worker.consecutive_failures}/{retry_limit} ({backoff:.0f}s){oom_tag}...",
                        ram_mb=0.0,
                        cpu_pct=0.0,
                        restarts=worker.restarts,
                    )
                    if not await self._sleep_interruptible(worker, backoff):
                        break
                    continue
                else:
                    err_msg = last_err_line or f"Exit {exit_code}"
                    _, iss_lbl = classify_issue_reason(err_msg)
                    db.set_account_status(aid, "issue", err_msg, worker.profile_id)
                    db.update_telemetry(aid, activity=iss_lbl, ram_mb=0.0, cpu_pct=0.0)
                    break

            except asyncio.CancelledError:
                break
            except Exception as exc:
                err_msg = str(exc)[:180]
                worker.append_log(f"Exception: {err_msg}")
                db.set_account_status(aid, "issue", err_msg, worker.profile_id)
                self.push_event("error", f"{label} gagal dijalankan: {err_msg}", aid)
                break
            finally:
                self.vault.cleanup_cookie_file(aid)
                if ps_link_path is not None:
                    try:
                        ps_link_path.unlink(missing_ok=True)
                    except OSError:
                        pass
                if script_path is not None:
                    try:
                        if script_path.is_file():
                            size = script_path.stat().st_size
                            script_path.write_bytes(b"\x00" * max(size, 64))
                            script_path.unlink(missing_ok=True)
                    except OSError:
                        pass

    async def _run_demo_worker(self, worker: ManagedWorker) -> None:
        """Simulated tab so the user can test the NaathFarm dashboard & TrackStats immediately."""
        aid = worker.account_id
        acc = db.get_account_with_secret(aid)
        if not acc:
            return
        label = acc["label"]
        activities = [
            "AFK Farming",
            "Auto-Collect",
            "Quest Loop",
            "Server Monitoring",
            "Idle (2 FPS)",
        ]
        currency = random.randint(12_000, 185_000)
        level = random.randint(120, 2550)
        base_ram = random.uniform(34.0, 68.0)

        try:
            db.set_account_status(aid, "joining", "", worker.profile_id)
            db.update_telemetry(aid, activity="Joining server...", ram_mb=round(base_ram * 0.6, 1))
            worker.append_log("[DEMO] Handshaking & streaming minimal world (AFK 2 FPS)...")
            await asyncio.sleep(random.uniform(0.5, 1.8))
            if worker.stop_requested:
                return

            # Small chance to simulate an issue for auto-swap demonstration
            if random.random() < 0.04:
                err = "Simulated disconnect / session locked (Auto-swap test)"
                worker.append_log(f"[DEMO] {err}")
                db.set_account_status(aid, "issue", err, worker.profile_id)
                db.update_telemetry(aid, activity="Issue", ram_mb=0.0, cpu_pct=0.0)
                self.push_event("error", f"{label}: {err}", aid)
                profile = db.get_profile(worker.profile_id)
                if profile and profile.get("auto_swap"):
                    await self._try_auto_swap(aid, worker.profile_id, dry_run=True)
                return

            worker.started_at = time.time()
            act = random.choice(activities)
            db.set_account_status(aid, "running", "", worker.profile_id)
            worker.append_log(f"[DEMO] Connected! RAM={base_ram:.1f} MiB, mode=--afk --no-physics")

            while not worker.stop_requested and self._running:
                currency += random.randint(45, 320)
                ram_now = round(max(28.0, base_ram + random.uniform(-2.5, 3.0)), 1)
                cpu_now = round(random.uniform(0.4, 2.6), 1)
                uptime = int(time.time() - worker.started_at)
                payload = {
                    "primary": f"{currency:,} Coins",
                    "secondary": f"Lv. {level}",
                    "activity": act,
                }
                worker.append_log(f'{TRACKSTATS_PREFIX} {json.dumps(payload)}')
                db.update_telemetry(
                    aid,
                    primary_metric=payload["primary"],
                    secondary_metric=payload["secondary"],
                    activity=payload["activity"],
                    ram_mb=ram_now,
                    cpu_pct=cpu_now,
                    uptime_sec=uptime,
                    restarts=worker.restarts,
                )
                await asyncio.sleep(random.uniform(2.5, 4.5))
        except asyncio.CancelledError:
            pass

    async def _try_auto_swap(self, failed_id: int, profile_id: int, dry_run: bool) -> None:
        failed_acc = db.get_account_with_secret(failed_id)
        if not failed_acc:
            return
        failed_uid = failed_acc.get("user_id")
        failed_vid = failed_acc.get("vault_id")
        accounts = db.list_accounts(user_id=failed_uid) if failed_uid is not None else db.list_accounts()
        candidates = [
            a
            for a in accounts
            if a["is_spare"]
            and a["status"] in ("idle", "stopped")
            and a["id"] != failed_id
            and a.get("user_id") == failed_uid
        ]
        spare = next(
            (a for a in candidates if failed_vid is not None and a.get("vault_id") == failed_vid),
            None,
        ) or (candidates[0] if candidates else None)
        if not spare:
            return
        self.push_event(
            "warn",
            f"Auto-Swap: mengganti tab bermasalah #{failed_id} dengan akun cadangan {spare['label']}.",
            spare["id"],
        )
        await self.start_single(spare["id"], profile_id, dry_run=dry_run)

    def _to_luau_literal(self, val: Any) -> str:
        if isinstance(val, bool):
            return "true" if val else "false"
        if isinstance(val, (int, float)):
            return str(val)
        if isinstance(val, str):
            escaped = val.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n").replace("\r", "")
            return f'"{escaped}"'
        if isinstance(val, dict):
            parts = []
            for k, v in val.items():
                key = str(k).replace("\\", "\\\\").replace('"', '\\"')
                parts.append(f'["{key}"] = {self._to_luau_literal(v)}')
            return "{ " + ", ".join(parts) + " }"
        if isinstance(val, list):
            return "{ " + ", ".join(self._to_luau_literal(v) for v in val) + " }"
        return "nil"

    @staticmethod
    def compute_script_hash(code: str) -> str:
        return hashlib.sha256((code or "").encode("utf-8")).hexdigest()[:12]

    @staticmethod
    def compute_settings_hash(user_id: int | None = None, vault_id: int | None = None) -> str:
        settings = db.get_game_settings(user_id=user_id, vault_id=vault_id)
        return hashlib.sha256(json.dumps(settings, sort_keys=True).encode("utf-8")).hexdigest()[:12]

    def _settings_luau_header(self, user_id: int | None = None, vault_id: int | None = None) -> str:
        settings = db.get_game_settings(user_id=user_id, vault_id=vault_id)
        scope = f"folder #{vault_id}" if vault_id else "global"
        return (
            f"-- [NaathFarm Game Settings ({scope})]\n"
            f"NAATH_SETTINGS = {self._to_luau_literal(settings)}\n"
            f"_G.NAATH_SETTINGS = NAATH_SETTINGS\n"
        )

    def _wrap_luau_with_live_bridge(
        self,
        code: str,
        account_id: int,
        label: str,
        group_name: str,
        push_url: str,
        token: str,
        user_id: int | None = None,
        vault_id: int | None = None,
        script_id: int | None = None,
    ) -> str:
        """Prepend NAATH_SETTINGS + a live HTTP TrackStats/Log hook + Live Hot-Reload Watcher."""
        settings_hdr = self._settings_luau_header(user_id=user_id, vault_id=vault_id)
        if not token or not push_url:
            return settings_hdr + "\n" + code
        safe_label = label.replace("\\", "\\\\").replace('"', '\\"')
        safe_group = group_name.replace("\\", "\\\\").replace('"', '\\"')
        safe_url = push_url.replace("\\", "\\\\").replace('"', '\\"')
        safe_tok = token.replace("\\", "\\\\").replace('"', '\\"')

        hot_block = ""
        if script_id is not None and push_url.startswith("http://127.0.0.1:"):
            base_url = push_url.rsplit("/api/remote/push", 1)[0]
            qs_parts = [f"script_id={int(script_id)}"]
            if user_id is not None:
                qs_parts.append(f"user_id={int(user_id)}")
            if vault_id is not None:
                qs_parts.append(f"vault_id={int(vault_id)}")
            qs = "&".join(qs_parts)
            safe_check_url = f"{base_url}/api/internal/hot/check?{qs}".replace("\\", "\\\\").replace('"', '\\"')
            safe_pull_url = f"{base_url}/api/internal/hot/pull?{qs}".replace("\\", "\\\\").replace('"', '\\"')
            cur_sv = self.compute_script_hash(f"{int(script_id)}:{code}")
            cur_gv = self.compute_settings_hash(user_id=user_id, vault_id=vault_id)
            hot_block = f'''
    -- Live Zero-Restart Hot-Reload Watcher (polls local panel every 12s for Script & Game Settings updates)
    if _req and type(loadstring) == "function" and not _G.__NAATH_HOT_WATCHING then
        _G.__NAATH_HOT_WATCHING = true
        task.spawn(function()
            local cur_sv = "{cur_sv}"
            local cur_gv = "{cur_gv}"
            local check_url = "{safe_check_url}"
            local pull_base = "{safe_pull_url}"
            local hdrs = {{ ["X-Ingest-Token"] = "{safe_tok}" }}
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

        preamble = f'''-- [NaathFarm Live TrackStats Bridge]
do
    local _orig_print = print
    local _req = (type(request) == "function" and request) or (type(http_request) == "function" and http_request)
    local function _nf_esc(s)
        return tostring(s or "-"):gsub("\\\\", "\\\\\\\\"):gsub('"', '\\\\"'):gsub("\\n", " "):gsub("\\r", "")
    end
    local function _nf_push(primary, secondary, activity, raw_log)
        if not _req then return end
        local body = string.format(
            '{{"node_name":"Local Farm","tabs":[{{"account_id":{account_id},"label":"{safe_label}","group_name":"{safe_group}","status":"running","primary":"%s","secondary":"%s","activity":"%s","logs":["%s"]}}]}}',
            _nf_esc(primary), _nf_esc(secondary), _nf_esc(activity), _nf_esc(raw_log)
        )
        task.spawn(function()
            pcall(_req, {{
                Url = "{safe_url}",
                Method = "POST",
                Headers = {{ ["Content-Type"] = "application/json", ["X-Ingest-Token"] = "{safe_tok}" }},
                Body = body,
            }})
        end)
    end
    local function _nf_log(raw_log)
        if not _req then return end
        local body = string.format(
            '{{"node_name":"Local Farm","tabs":[{{"account_id":{account_id},"label":"{safe_label}","group_name":"{safe_group}","status":"running","logs":["%s"]}}]}}',
            _nf_esc(raw_log)
        )
        task.spawn(function()
            pcall(_req, {{
                Url = "{safe_url}",
                Method = "POST",
                Headers = {{ ["Content-Type"] = "application/json", ["X-Ingest-Token"] = "{safe_tok}" }},
                Body = body,
            }})
        end)
    end
    -- Initial online ping
    _nf_push("Connected", "-", "Script Started", "Luau script started")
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
        return settings_hdr + preamble + "\n" + code

    def _inspect_rove_json_summary(
        self, account_id: int, line: str, worker: "ManagedWorker | None" = None
    ) -> tuple[bool | None, str, str]:
        """Extract real status/errors AND unescaped [TRACKSTATS]/[LOG] lines from Rove's JSON summary."""
        try:
            data = json.loads(line)
        except json.JSONDecodeError:
            return None, "", ""
        if not isinstance(data, dict):
            return None, "", ""

        ok = data.get("ok") if isinstance(data.get("ok"), bool) else None
        stage = str(data.get("stage") or "")

        # Extract any real (non-null, non-empty) error message (including challenge / allocation details)
        err_parts: list[str] = []
        for key in ("error", "message", "disconnect_reason", "reason", "last_allocation_message", "challenge_type", "challenge_kind"):
            val = data.get(key)
            if isinstance(val, str) and val.strip():
                err_parts.append(val.strip())
        ch_obj = data.get("challenge") or data.get("account_challenge")
        if isinstance(ch_obj, dict):
            for ck in ("type", "kind", "challenge_type", "reason", "message"):
                cv = ch_obj.get(ck)
                if isinstance(cv, str) and cv.strip():
                    err_parts.append(cv.strip())

        ts_hits = 0

        def _process_output_blob(blob: str) -> None:
            nonlocal ts_hits
            for sub in blob.splitlines():
                sub = sub.strip()
                if not sub:
                    continue
                if TRACKSTATS_PREFIX in sub:
                    self._parse_trackstats_line(account_id, sub)
                    ts_hits += 1
                elif "[LOG]" in sub:
                    if worker is not None:
                        worker.append_log(sub)
                elif self.on_trade_line and ("[TRADE_READY]" in sub or "[TRADE_EVENT]" in sub or "[TRADE_DONE]" in sub):
                    if worker is not None:
                        worker.append_log(sub)
                    try:
                        self.on_trade_line(account_id, sub)
                    except Exception:
                        pass

        for live_key in ("live", "live_session"):
            live = data.get(live_key)
            if isinstance(live, dict):
                dn = live.get("disconnect_notification")
                if isinstance(dn, dict):
                    code = dn.get("reason_code")
                    kind = dn.get("kind") or "disconnect"
                    rsn = dn.get("reason")
                    msg = f"{kind} (code {code})" if code is not None else str(kind)
                    if isinstance(rsn, str) and rsn.strip():
                        msg += f": {rsn.strip()}"
                    err_parts.append(msg)
                ac = live.get("application_close")
                if isinstance(ac, dict) and not dn:
                    err_parts.append(f"server closed connection ({json.dumps(ac)})")
                er = live.get("engine_runtime")
                if isinstance(er, dict):
                    er_err = er.get("error")
                    if isinstance(er_err, str) and er_err.strip():
                        err_parts.append(f"VM: {er_err.strip()}")
                    sr = er.get("script_result")
                    if isinstance(sr, dict):
                        sr_err = sr.get("error")
                        if isinstance(sr_err, str) and sr_err.strip() and worker is not None:
                            worker.append_log(f"[SCRIPT_ERR] {sr_err.strip()[:260]}")
                        sr_out = sr.get("output")
                        if isinstance(sr_out, str) and sr_out:
                            _process_output_blob(sr_out)
                    ev_raw = er.get("events")
                    ev_list = ev_raw.get("events") if isinstance(ev_raw, dict) else ev_raw
                    if isinstance(ev_list, list):
                        for ev_item in ev_list:
                            if isinstance(ev_item, str):
                                _process_output_blob(ev_item)
                            elif isinstance(ev_item, dict):
                                for ek in ("output", "message", "text", "line"):
                                    ev_s = ev_item.get(ek)
                                    if isinstance(ev_s, str) and ev_s:
                                        _process_output_blob(ev_s)
                                te_list = ev_item.get("task_errors")
                                if isinstance(te_list, list) and worker is not None:
                                    for te in te_list[:5]:
                                        worker.append_log(f"[LUA_TASK_ERR] {str(te)[:220]}")
                for key in ("error", "disconnect_reason", "close_reason", "script_error"):
                    val = live.get(key)
                    if isinstance(val, str) and val.strip():
                        err_parts.append(f"{key}: {val.strip()}")

                # Parse Rove's primary script_evaluations[].output & errors!
                evals = live.get("script_evaluations")
                if isinstance(evals, list):
                    for ev in evals:
                        if not isinstance(ev, dict):
                            continue
                        ev_err = ev.get("error")
                        if isinstance(ev_err, str) and ev_err.strip() and worker is not None:
                            worker.append_log(f"[SCRIPT_ERR] {ev_err.strip()[:220]}")
                        ev_out = ev.get("output")
                        if isinstance(ev_out, str) and ev_out:
                            _process_output_blob(ev_out)
                task_errs = live.get("task_errors")
                if isinstance(task_errs, list) and worker is not None:
                    for te in task_errs[:5]:
                        worker.append_log(f"[LUA_TASK_ERR] {str(te)[:220]}")

                # Parse any legacy/alternate output arrays
                for out_key in ("script_output", "prints", "output", "console"):
                    out_val = live.get(out_key)
                    if isinstance(out_val, list):
                        for entry in out_val:
                            if isinstance(entry, str):
                                _process_output_blob(entry)
                            elif isinstance(entry, dict) and isinstance(entry.get("output"), str):
                                _process_output_blob(entry["output"])
                    elif isinstance(out_val, str) and out_val:
                        _process_output_blob(out_val)

        if worker is not None:
            try:
                LOGS_DIR.mkdir(parents=True, exist_ok=True)
                (LOGS_DIR / f"acc_{account_id}_summary.json").write_text(
                    json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8"
                )
            except OSError:
                pass
            ls_dbg = data.get("live_session") or data.get("live")
            if isinstance(ls_dbg, dict):
                er_dbg = ls_dbg.get("engine_runtime") if isinstance(ls_dbg.get("engine_runtime"), dict) else {}
                rej = ls_dbg.get("world_packet_reject_reasons")
                ms = ls_dbg.get("join_milestones_unix_ms")
                worker.append_log(
                    f"[SESSION_SUMMARY] ok={ok} stage={stage} ts_parsed={ts_hits} errs={len(err_parts)} "
                    f"players={ls_dbg.get('announced_players_service')} vm_init={er_dbg.get('initialized')} "
                    f"src_sub={er_dbg.get('source_submitted')} init_repl={er_dbg.get('initial_replication_complete')} "
                    f"lp_bound={er_dbg.get('local_player_bound')} tp={ls_dbg.get('teleport_requested')} "
                    f"rej={rej} milestones={ms}"
                )
            else:
                worker.append_log(
                    f"[SESSION_SUMMARY] ok={ok} stage={stage} ts_parsed={ts_hits} errs={len(err_parts)}"
                )
        if err_parts:
            return ok, " | ".join(err_parts)[:220], stage
        if ok is False:
            return False, f"Sesi gagal di stage: {stage or 'unknown'} (lihat Log untuk detail JSON)", stage
        return ok, "", stage

    def _parse_trackstats_line(self, account_id: int, line: str) -> None:
        idx = line.find(TRACKSTATS_PREFIX)
        if idx == -1:
            return
        raw_json = line[idx + len(TRACKSTATS_PREFIX) :].strip()
        try:
            data = json.loads(raw_json)
            if not isinstance(data, dict):
                return
            raw_extra = data.get("extra")
            extra_obj = (
                raw_extra
                if isinstance(raw_extra, dict)
                else {k: v for k, v in data.items() if k not in ("primary", "secondary", "activity")}
            )
            db.update_telemetry(
                account_id,
                primary_metric=str(data.get("primary", "-"))[:80],
                secondary_metric=str(data.get("secondary", "-"))[:80],
                activity=str(data.get("activity", "Running"))[:80],
                extra=extra_obj,
            )
        except json.JSONDecodeError:
            pass

    async def _sleep_interruptible(self, worker: ManagedWorker, seconds: float) -> bool:
        """Sleep up to `seconds`, waking early if stop_requested or fleet stops. Returns False if stopped."""
        deadline = time.monotonic() + max(0.0, seconds)
        while time.monotonic() < deadline:
            if worker.stop_requested or not self._running:
                return False
            await asyncio.sleep(min(1.0, max(0.05, deadline - time.monotonic())))
        return not (worker.stop_requested or not self._running)

    async def _wait_for_resource_headroom(self, worker: ManagedWorker, label: str) -> bool:
        """Pause spawn/reconnect when host RAM or CPU is saturated until safe headroom returns."""
        aid = worker.account_id
        announced = False
        while self._running and not worker.stop_requested:
            try:
                ram_pct = float(psutil.virtual_memory().percent)
                cpu_pct = float(psutil.cpu_percent(interval=None))
            except Exception:
                return True
            ram_thresh = RAM_GUARD_RESUME_PCT if announced else RAM_GUARD_HIGH_PCT
            cpu_thresh = CPU_GUARD_RESUME_PCT if announced else CPU_GUARD_HIGH_PCT
            if ram_pct < ram_thresh and cpu_pct < cpu_thresh:
                if announced:
                    worker.append_log(f"RAM/CPU kembali aman ({ram_pct:.0f}% RAM · {cpu_pct:.0f}% CPU) — melanjutkan reconnect.")
                return True
            if not announced:
                announced = True
                worker.append_log(
                    f"RAM/CPU Guard aktif ({ram_pct:.0f}% RAM · {cpu_pct:.0f}% CPU) — menahan start/reconnect sampai lega."
                )
                self.push_event(
                    "warn",
                    f"Resource Guard: menahan {label} ({ram_pct:.0f}% RAM · {cpu_pct:.0f}% CPU) sampai sistem lega.",
                    aid,
                )
            db.set_account_status(aid, "waiting", "", worker.profile_id)
            db.update_telemetry(
                aid,
                activity=f"RAM/CPU Guard ({ram_pct:.0f}% RAM · {cpu_pct:.0f}% CPU)",
                ram_mb=0.0,
                cpu_pct=0.0,
                restarts=worker.restarts,
            )
            if not await self._sleep_interruptible(worker, 4.0 + random.uniform(0.0, 2.0)):
                return False
        return False

    async def _monitor_loop(self) -> None:
        """Periodically samples real per-process RSS/CPU & uptime, plus RAM/memory-leak watchdog."""
        while self._running:
            try:
                now = time.time()
                heaviest: tuple[float, int, ManagedWorker] | None = None
                for aid, worker in list(self.workers.items()):
                    if worker.dry_run or worker.stop_requested:
                        continue
                    proc = worker.process
                    if proc and proc.returncode is None:
                        try:
                            p = psutil.Process(proc.pid)
                            rss_mb = round(p.memory_info().rss / (1024 * 1024), 1)
                            cpu_pct = round(p.cpu_percent(interval=None), 1)
                            uptime = int(now - worker.started_at)
                            db.update_telemetry(aid, ram_mb=rss_mb, cpu_pct=cpu_pct, uptime_sec=uptime)
                            if heaviest is None or rss_mb > heaviest[0]:
                                heaviest = (rss_mb, aid, worker)
                            # Promote joining -> running once process is stably alive > 8s
                            if uptime >= 8:
                                acc = db.get_account_with_secret(aid)
                                if acc and acc["status"] == "joining":
                                    db.set_account_status(aid, "running", "", worker.profile_id)
                                    db.update_telemetry(aid, activity="Connected")
                            # Per-tab memory-leak watchdog (3 consecutive ticks = ~6s above TAB_MAX_RAM_MB)
                            if TAB_MAX_RAM_MB > 0 and rss_mb >= TAB_MAX_RAM_MB and not worker.recycle_reason:
                                worker.high_ram_ticks += 1
                                if worker.high_ram_ticks >= 3:
                                    worker.recycle_reason = f"RAM tab {rss_mb:.0f} MB"
                                    worker.append_log(
                                        f"Memory-Leak Guard: RAM tab mencapai {rss_mb:.0f} MB (>= {TAB_MAX_RAM_MB:.0f} MB) — recycle bersih."
                                    )
                                    self.push_event(
                                        "warn",
                                        f"Memory Guard: akun #{aid} bengkak ({rss_mb:.0f} MB) — auto-recycle & reconnect.",
                                        aid,
                                    )
                                    try:
                                        proc.terminate()
                                    except Exception:
                                        pass
                            else:
                                worker.high_ram_ticks = 0
                        except (psutil.NoSuchProcess, psutil.AccessDenied):
                            pass

                # Host RAM critical protection (>=95% for 2 ticks): recycle single heaviest tab cleanly
                try:
                    host_ram_pct = float(psutil.virtual_memory().percent)
                except Exception:
                    host_ram_pct = 0.0
                if host_ram_pct >= RAM_SHED_CRITICAL_PCT and heaviest is not None:
                    self._critical_ram_ticks += 1
                    if self._critical_ram_ticks >= 2 and (now - self._last_ram_shed_at) >= 20.0:
                        top_mb, top_aid, top_w = heaviest
                        if not top_w.recycle_reason and top_w.process and top_w.process.returncode is None:
                            self._last_ram_shed_at = now
                            self._critical_ram_ticks = 0
                            top_w.recycle_reason = f"Host RAM {host_ram_pct:.0f}%"
                            top_w.append_log(
                                f"Host RAM Critical ({host_ram_pct:.0f}%) — mengistirahatkan sementara tab terberat ({top_mb:.0f} MB) hingga RAM < {RAM_GUARD_RESUME_PCT:.0f}%."
                            )
                            self.push_event(
                                "warn",
                                f"Host RAM penuh ({host_ram_pct:.0f}%): recycle sementara akun #{top_aid} ({top_mb:.0f} MB) biar sistem tidak hang.",
                                top_aid,
                            )
                            try:
                                top_w.process.terminate()
                            except Exception:
                                pass
                else:
                    self._critical_ram_ticks = 0

                # Auto-Failover & Auto-Recover for dead/suspended VPS Worker nodes
                self.check_remote_failover()
            except Exception:
                pass
            await asyncio.sleep(2.0)
