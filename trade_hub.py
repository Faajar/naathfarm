"""NaathFarm Auto-Trade Hub — Multi-Banker Parallel Lanes + Auto-Follow JobId (Per-User Isolated)."""

from __future__ import annotations

import asyncio
import json
import re
import time
import urllib.request
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import db

SCRIPTS_REPO_DIR = Path(__file__).resolve().parent / "scripts"
RECEIVER_SCRIPT_PATH = SCRIPTS_REPO_DIR / "apl_trade_receiver.luau"
SENDER_SCRIPT_PATH = SCRIPTS_REPO_DIR / "apl_trade_sender.luau"
CHOPTREE_TUTORIAL_HELPER_PATH = SCRIPTS_REPO_DIR / "choptree_tutorial.luau"
_PLACEHOLDER_LABEL_RE = re.compile(r"^acc_\d+$", re.IGNORECASE)
_ROBLOX_USERNAME_RE = re.compile(r"^[A-Za-z0-9_]{3,20}$")


def derive_allowed_sender_usernames(sender_ids: list[int]) -> tuple[list[str], int]:
    """Derive a strict Banker trade whitelist when every sender has a real Roblox username.

    If any sender still uses a placeholder label (`acc_###`) or non-username custom label,
    returns `([], unresolved_count)` so Banker falls back safely instead of rejecting own senders.
    """
    names: list[str] = []
    seen: set[str] = set()
    unresolved = 0
    for sid in sender_ids:
        acc = db.get_account_with_secret(int(sid))
        raw_lbl = str((acc or {}).get("label") or "").strip().lstrip("@")
        if _ROBLOX_USERNAME_RE.match(raw_lbl) and not _PLACEHOLDER_LABEL_RE.match(raw_lbl):
            low = raw_lbl.lower()
            if low not in seen:
                seen.add(low)
                names.append(raw_lbl)
        else:
            unresolved += 1
    if unresolved > 0 or not names:
        return [], unresolved
    return names, 0

GAME_TRADE_SCRIPTS: dict[int, tuple[Path, Path]] = {
    127888232241302: (
        SCRIPTS_REPO_DIR / "apl_trade_receiver.luau",
        SCRIPTS_REPO_DIR / "apl_trade_sender.luau",
    ),
    86473586185495: (
        SCRIPTS_REPO_DIR / "choptree_trade_receiver.luau",
        SCRIPTS_REPO_DIR / "choptree_trade_sender.luau",
    ),
}

DEFAULT_TRADE_FILTERS: dict[str, bool] = {
    "secret_units": True,
    "mythic_units": False,
    "secret_divine_gear": True,
    "mythic_gear": False,
    "legendary_pets": True,
    "shiny_pets": True,
    "pet_eggs": True,
    "beast_eggs": True,
    "wb_bags": True,
    "mythic_tokens": True,
    "protect_team": True,
}

CHOPTREE_DEFAULT_TRADE_FILTERS: dict[str, bool] = {
    "timepoints": True,
    "chocolate": True,
    "eggs": True,
    "pets": True,
    "mutated_fruits": True,
    "all_fruits": False,
    "protect_team": True,
}


def get_installed_trade_places() -> list[int]:
    ready: list[int] = []
    for pid, (rec_p, snd_p) in GAME_TRADE_SCRIPTS.items():
        if rec_p.is_file() and snd_p.is_file():
            ready.append(pid)
    return ready


def resolve_trade_scripts(
    place_id: int,
    receiver_script_id: int | None = None,
    sender_script_id: int | None = None,
    require_receiver: bool = True,
) -> tuple[str, str]:
    """Resolve (receiver_luau, sender_luau) from custom DB script IDs or game-specific files."""
    rec_code: str | None = None
    snd_code: str | None = None

    if receiver_script_id:
        s = db.get_script(int(receiver_script_id))
        if not s or not (s.get("code") or "").strip():
            raise ValueError(f"Receiver script #{receiver_script_id} tidak ditemukan atau kosong.")
        rec_code = str(s["code"])
    if sender_script_id:
        s = db.get_script(int(sender_script_id))
        if not s or not (s.get("code") or "").strip():
            raise ValueError(f"Sender script #{sender_script_id} tidak ditemukan atau kosong.")
        snd_code = str(s["code"])

    pair = GAME_TRADE_SCRIPTS.get(int(place_id))
    if rec_code is None and pair and pair[0].is_file():
        rec_code = pair[0].read_text(encoding="utf-8")
    if snd_code is None and pair and pair[1].is_file():
        snd_code = pair[1].read_text(encoding="utf-8")

    missing_rec = require_receiver and not rec_code
    if missing_rec or not snd_code:
        if int(place_id) == 86473586185495:
            need = "Sender script" if not require_receiver else "Receiver & Sender script"
            raise ValueError(
                f"Script Auto-Trade untuk Chop a Tree belum terpasang. Pilih {need} di panel Auto-Trade atau simpan scripts/choptree_trade_receiver.luau & scripts/choptree_trade_sender.luau."
            )
        raise ValueError(
            f"Belum ada script Auto-Trade untuk Place {place_id}. Pilih script custom di panel Auto-Trade."
        )
    return rec_code or "", snd_code


def resolve_roblox_bankers(raw_entries: list[str]) -> list[dict[str, Any]]:
    """Resolve Roblox usernames or numeric user IDs into [{user_id, username, display_name}]."""
    cleaned: list[str] = []
    seen: set[str] = set()
    for raw in raw_entries or []:
        for part in str(raw or "").replace(",", "\n").splitlines():
            tok = part.strip().lstrip("@")
            if tok and tok.lower() not in seen:
                seen.add(tok.lower())
                cleaned.append(tok)
    if not cleaned:
        return []

    usernames = [t for t in cleaned if not t.isdigit()]
    user_ids = [int(t) for t in cleaned if t.isdigit() and int(t) > 0]
    resolved_by_key: dict[str, dict[str, Any]] = {}

    if usernames:
        body = json.dumps({"usernames": usernames[:50], "excludeBannedUsers": False}).encode("utf-8")
        req = urllib.request.Request(
            "https://users.roblox.com/v1/usernames/users",
            data=body,
            method="POST",
            headers={
                "Content-Type": "application/json",
                "Accept": "application/json",
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) NaathFarm/1.0",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                payload = json.loads(resp.read().decode("utf-8", errors="replace"))
            for row in payload.get("data") or []:
                uid = int(row.get("id") or 0)
                uname = str(row.get("name") or "").strip()
                req_name = str(row.get("requestedUsername") or uname).strip().lower()
                if uid > 0 and uname:
                    item = {"user_id": uid, "username": uname, "display_name": str(row.get("displayName") or uname)}
                    resolved_by_key[req_name] = item
                    resolved_by_key[uname.lower()] = item
        except Exception as exc:
            raise ValueError(f"Gagal lookup username Roblox Banker: {str(exc)[:100]}")

    for uid in user_ids[:50]:
        req = urllib.request.Request(
            f"https://users.roblox.com/v1/users/{uid}",
            headers={
                "Accept": "application/json",
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) NaathFarm/1.0",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                row = json.loads(resp.read().decode("utf-8", errors="replace"))
            uname = str(row.get("name") or "").strip()
            if uname:
                resolved_by_key[str(uid)] = {
                    "user_id": uid,
                    "username": uname,
                    "display_name": str(row.get("displayName") or uname),
                }
        except Exception:
            pass

    out: list[dict[str, Any]] = []
    missing: list[str] = []
    seen_uid: set[int] = set()
    for tok in cleaned:
        hit = resolved_by_key.get(tok.lower())
        if not hit:
            missing.append(tok)
            continue
        if hit["user_id"] not in seen_uid:
            seen_uid.add(hit["user_id"])
            out.append(hit)
    if missing:
        raise ValueError(f"Username/ID Banker tidak ditemukan di Roblox: {', '.join(missing[:5])}")
    return out


_QUIET_SRVS_CACHE: dict[int, tuple[float, list[dict[str, Any]]]] = {}


def find_quiet_public_servers(place_id: int, count: int = 1) -> list[dict[str, Any]]:
    """Find up to `count` distinct quiet, guaranteed-open Roblox public servers (prefer 2..maxPlayers-5)."""
    pid = int(place_id)
    want = max(1, min(50, int(count or 1)))
    now = time.time()
    cached = _QUIET_SRVS_CACHE.get(pid)
    if cached and (now - cached[0]) < 15.0 and len(cached[1]) >= want:
        return [dict(x) for x in cached[1][:want]]

    url = f"https://games.roblox.com/v1/games/{pid}/servers/Public?sortOrder=Asc&limit=100"
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) NaathFarm/1.0",
            "Accept": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
        servers = data.get("data") or []
        open_cands: list[dict[str, Any]] = []
        single_cands: list[dict[str, Any]] = []
        seen: set[str] = set()
        for srv in servers:
            jid = str(srv.get("id") or "").strip()
            playing = int(srv.get("playing") or 0)
            max_p = int(srv.get("maxPlayers") or 12)
            if not jid or jid in seen or playing <= 0 or playing >= max(2, max_p - 5):
                continue
            seen.add(jid)
            cand = {"job_id": jid, "playing": playing, "max_players": max_p}
            if playing >= 2:
                open_cands.append(cand)
            else:
                single_cands.append(cand)
        open_cands.sort(key=lambda x: x["playing"])
        single_cands.sort(key=lambda x: x["playing"])
        merged = open_cands + single_cands
        if merged:
            _QUIET_SRVS_CACHE[pid] = (now, merged)
        return [dict(x) for x in merged[:want]]
    except Exception:
        if cached:
            return [dict(x) for x in cached[1][:want]]
        return []


def find_quiet_public_server(place_id: int) -> dict[str, Any] | None:
    """Backward-compatible single quiet server lookup."""
    srvs = find_quiet_public_servers(place_id, count=1)
    return srvs[0] if srvs else None


def parse_target_servers(raw: str) -> list[tuple[str, str]]:
    """Parse 0, 1, or multiple target servers (PS links or Job IDs separated by newline or comma).
    Returns list of `(job_id, private_link)` tuples."""
    out: list[tuple[str, str]] = []
    if not raw or not raw.strip():
        return out
    for chunk in raw.replace(",", "\n").splitlines():
        item = chunk.strip()
        if not item:
            continue
        if item.lower().startswith(("http://", "https://")) and "roblox.com" in item.lower():
            out.append(("", item))
        else:
            out.append((item, ""))
    return out


@dataclass
class ReceiverLane:
    account_id: int
    label: str
    target_job_id: str = ""
    private_link: str = ""
    user_id: int = 0
    username: str = ""
    is_external: bool = False
    status: str = "starting"  # starting | ready | error | stopped
    ready_at: float = 0.0
    receiver_pos: list[float] | None = None
    error: str = ""
    active_senders: dict[int, float] = field(default_factory=dict)  # sender_id -> started_ts
    completed_count: int = 0
    failed_count: int = 0
    items_received: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "account_id": self.account_id,
            "label": self.label,
            "user_id": self.user_id,
            "username": self.username,
            "is_external": self.is_external,
            "job_id": self.target_job_id,
            "is_private": bool(self.private_link),
            "status": self.status,
            "error": self.error,
            "active_count": len(self.active_senders),
            "completed_count": self.completed_count,
            "failed_count": self.failed_count,
            "items_received": self.items_received,
        }


@dataclass
class TradeJob:
    user_id: int
    place_id: int
    lanes: dict[int, ReceiverLane]
    farm_profile_id: int | None
    filters: dict[str, bool]
    batch_size: int = 3  # concurrent senders PER banker lane
    max_total_active_senders: int | None = None  # optional global concurrent sender cap (member tab quota)
    resume_farming: bool = True
    receiver_script_code: str = ""
    sender_script_code: str = ""
    status: str = "starting_receiver"  # starting_receiver | running | completed | stopped | error
    started_at: float = field(default_factory=time.time)
    queue: deque[int] = field(default_factory=deque)
    sender_to_receiver: dict[int, int] = field(default_factory=dict)  # active sender_id -> receiver_account_id
    retry_counts: dict[int, int] = field(default_factory=dict)
    completed: list[dict[str, Any]] = field(default_factory=list)
    failed: list[dict[str, Any]] = field(default_factory=list)
    logs: deque[dict[str, str]] = field(default_factory=lambda: deque(maxlen=120))
    total_items_sent: int = 0
    allowed_usernames: list[str] = field(default_factory=list)
    task: asyncio.Task | None = None

    def push_log(self, msg: str, level: str = "info") -> None:
        self.logs.appendleft(
            {
                "time": time.strftime("%H:%M:%S"),
                "level": level,
                "message": msg[:220],
            }
        )

    def primary_lane(self) -> ReceiverLane | None:
        for ln in self.lanes.values():
            if ln.status == "ready":
                return ln
        for ln in self.lanes.values():
            return ln
        return None

    def total_active_senders(self) -> int:
        return sum(len(ln.active_senders) for ln in self.lanes.values())

    def to_dict(self) -> dict[str, Any]:
        primary = self.primary_lane()
        ready_cnt = sum(1 for ln in self.lanes.values() if ln.status == "ready")
        starting_cnt = sum(1 for ln in self.lanes.values() if ln.status == "starting")
        max_conc = max(ready_cnt, 1) * self.batch_size
        if self.max_total_active_senders is not None:
            max_conc = min(max_conc, self.max_total_active_senders)
        return {
            "active": self.status in ("starting_receiver", "running"),
            "status": self.status,
            "place_id": self.place_id,
            "receiver_account_id": primary.account_id if primary else None,
            "receiver_account_ids": list(self.lanes.keys()),
            "receiver_label": primary.label if primary else "",
            "receiver_user_id": primary.user_id if primary else 0,
            "receiver_username": primary.username if primary else "",
            "receiver_count": len(self.lanes),
            "ready_receiver_count": ready_cnt,
            "starting_receiver_count": starting_cnt,
            "receivers": [ln.to_dict() for ln in self.lanes.values()],
            "job_id": primary.target_job_id if primary else "",
            "batch_size": self.batch_size,
            "max_concurrent_senders": max_conc,
            "resume_farming": self.resume_farming,
            "filters": self.filters,
            "queued_count": len(self.queue),
            "active_count": self.total_active_senders(),
            "completed_count": len(self.completed),
            "failed_count": len(self.failed),
            "total_items_sent": self.total_items_sent,
            "completed": self.completed[-20:],
            "failed": self.failed[-20:],
            "logs": list(self.logs)[:60],
            "installed_places": get_installed_trade_places(),
        }


class TradeHubManager:
    """Coordinates 1..N parallel Receiver/Banker lanes and a shared batched Sender queue per user."""

    def __init__(self, fleet: Any) -> None:
        self.fleet = fleet
        self._jobs: dict[int, TradeJob] = {}  # user_id -> TradeJob
        self._account_to_user: dict[int, int] = {}
        self._loop: asyncio.AbstractEventLoop | None = None

    def get_status(self, user_id: int) -> dict[str, Any]:
        job = self._jobs.get(user_id)
        if not job:
            return {
                "active": False,
                "status": "idle",
                "receiver_account_id": None,
                "receiver_account_ids": [],
                "receiver_label": "",
                "receiver_user_id": 0,
                "receiver_username": "",
                "receiver_count": 0,
                "ready_receiver_count": 0,
                "starting_receiver_count": 0,
                "receivers": [],
                "job_id": "",
                "batch_size": 3,
                "max_concurrent_senders": 3,
                "resume_farming": True,
                "filters": dict(DEFAULT_TRADE_FILTERS),
                "queued_count": 0,
                "active_count": 0,
                "completed_count": 0,
                "failed_count": 0,
                "total_items_sent": 0,
                "completed": [],
                "failed": [],
                "logs": [],
                "installed_places": get_installed_trade_places(),
            }
        return job.to_dict()

    def _build_config_lua(self, cfg: dict[str, Any]) -> str:
        return f"-- [NaathFarm Trade Config]\nNAATH_TRADE_CONFIG = {self.fleet._to_luau_literal(cfg)}\n"

    def _build_trade_script(self, place_id: int, cfg: dict[str, Any], template_code: str) -> str:
        parts = [self._build_config_lua(cfg)]
        # Inject walk-only (zero-teleport, anti-ban safe) tutorial helper for Chop a Tree trade tabs
        if int(place_id) == 86473586185495 and CHOPTREE_TUTORIAL_HELPER_PATH.is_file():
            parts.append(CHOPTREE_TUTORIAL_HELPER_PATH.read_text(encoding="utf-8"))
        parts.append(template_code)
        return "\n".join(parts)

    async def start_sweep(
        self,
        user_id: int,
        receiver_account_id: int | None = None,
        sender_account_ids: list[int] | None = None,
        place_id: int = 127888232241302,
        farm_profile_id: int | None = None,
        filters: dict[str, bool] | None = None,
        batch_size: int = 3,
        manual_job_id: str = "",
        resume_farming: bool = True,
        receiver_script_id: int | None = None,
        sender_script_id: int | None = None,
        receiver_account_ids: list[int] | None = None,
        external_bankers: list[str] | None = None,
        max_total_active_senders: int | None = None,
    ) -> dict[str, Any]:
        self._loop = asyncio.get_running_loop()
        # Normalize 1..N unique panel receiver/banker IDs
        raw_recs: list[int] = []
        if receiver_account_ids:
            raw_recs.extend(int(x) for x in receiver_account_ids)
        elif receiver_account_id is not None:
            raw_recs.append(int(receiver_account_id))

        unique_rec_ids: list[int] = []
        seen_rec: set[int] = set()
        for rid in raw_recs:
            if rid > 0 and rid not in seen_rec:
                seen_rec.add(rid)
                unique_rec_ids.append(rid)

        ext_resolved: list[dict[str, Any]] = []
        if external_bankers:
            ext_resolved = await asyncio.to_thread(resolve_roblox_bankers, external_bankers)

        if not unique_rec_ids and not ext_resolved:
            raise ValueError("Pilih minimal 1 akun Banker (Panel Account atau External Banker Username).")

        manual_targets = parse_target_servers(manual_job_id)
        if ext_resolved and not manual_targets:
            raise ValueError(
                "External Banker membutuhkan Target Server (tempel link Private Server atau Job ID tempat Banker sedang online)."
            )

        rec_code, snd_code = resolve_trade_scripts(
            place_id=place_id,
            receiver_script_id=receiver_script_id,
            sender_script_id=sender_script_id,
            require_receiver=bool(unique_rec_ids),
        )
        await self.stop_sweep(user_id)

        rec_records: list[dict[str, Any]] = []
        for rid in unique_rec_ids:
            rec = db.get_account_with_secret(rid)
            if not rec:
                raise ValueError(f"Akun Banker #{rid} tidak ditemukan.")
            rec_records.append(rec)

        rec_id_set = set(unique_rec_ids)
        senders: list[int] = []
        seen_snd: set[int] = set()
        for sid in (sender_account_ids or []):
            isid = int(sid)
            if isid not in rec_id_set and isid not in seen_snd:
                seen_snd.add(isid)
                senders.append(isid)

        if not senders:
            raise ValueError("Tidak ada akun Sender tersisa (minimal 1 akun selain Banker diperlukan).")

        base_filters = CHOPTREE_DEFAULT_TRADE_FILTERS if int(place_id) == 86473586185495 else DEFAULT_TRADE_FILTERS
        merged_filters = {**base_filters, **(filters or {})}

        # Resolve target servers for panel Banker lanes (external lanes always use manual_targets)
        quiet_pool: list[dict[str, Any]] = []
        if rec_records and not manual_targets:
            quiet_pool = await asyncio.to_thread(find_quiet_public_servers, place_id, len(rec_records))

        lanes: dict[int, ReceiverLane] = {}
        lane_idx = 0
        for idx, rec in enumerate(rec_records):
            jid = ""
            ps_link = ""
            if manual_targets:
                jid, ps_link = manual_targets[lane_idx % len(manual_targets)]
            elif idx < len(quiet_pool):
                jid = str(quiet_pool[idx].get("job_id") or "")
            lanes[rec["id"]] = ReceiverLane(
                account_id=rec["id"],
                label=rec["label"],
                target_job_id=jid,
                private_link=ps_link,
                is_external=False,
            )
            lane_idx += 1

        now_ts = time.time()
        for e_idx, eb in enumerate(ext_resolved):
            virt_id = -(e_idx + 1)
            jid, ps_link = manual_targets[lane_idx % len(manual_targets)]
            lanes[virt_id] = ReceiverLane(
                account_id=virt_id,
                label=f"@{eb['username']}",
                target_job_id=jid,
                private_link=ps_link,
                user_id=int(eb["user_id"]),
                username=str(eb["username"]),
                is_external=True,
                status="ready",
                ready_at=now_ts,
            )
            lane_idx += 1

        allowed_usernames, unresolved_senders = derive_allowed_sender_usernames(senders)
        initial_status = "running" if any(ln.status == "ready" for ln in lanes.values()) else "starting_receiver"
        job = TradeJob(
            user_id=user_id,
            place_id=place_id,
            lanes=lanes,
            farm_profile_id=farm_profile_id,
            filters=merged_filters,
            batch_size=max(1, min(10, int(batch_size))),
            max_total_active_senders=max(1, int(max_total_active_senders)) if max_total_active_senders is not None else None,
            resume_farming=bool(resume_farming),
            receiver_script_code=rec_code,
            sender_script_code=snd_code,
            status=initial_status,
            queue=deque(senders),
            allowed_usernames=allowed_usernames,
        )
        self._jobs[user_id] = job
        for rid in unique_rec_ids:
            self._account_to_user[rid] = user_id
        for sid in senders:
            self._account_to_user[sid] = user_id

        if rec_records:
            if allowed_usernames:
                job.push_log(
                    f"Banker strict whitelist active ({len(allowed_usernames)} sender username{'s' if len(allowed_usernames) > 1 else ''}).",
                    "info",
                )
            elif unresolved_senders > 0:
                job.push_log(
                    f"Banker open-accept fallback: {unresolved_senders} sender(s) still have placeholder/custom labels — run Check Cookies or farm once to enable strict whitelist.",
                    "warn",
                )

        n_bankers = len(lanes)
        if ext_resolved and not rec_records:
            b_names = ", ".join(f"@{e['username']}" for e in ext_resolved[:4])
            if len(ext_resolved) > 4:
                b_names += f" (+{len(ext_resolved) - 4})"
            job.push_log(
                f"External Banker ready ({b_names}) — dispatching {len(senders)} senders immediately.",
                "success",
            )
        elif manual_targets:
            if len(manual_targets) == 1:
                kind = "Private Server" if manual_targets[0][1] else f"Job {manual_targets[0][0][:10]}…"
                job.push_log(
                    f"Starting {n_bankers} Banker{'s' if n_bankers > 1 else ''} on shared target ({kind}) for {len(senders)} senders.",
                    "info",
                )
            else:
                job.push_log(
                    f"Starting {n_bankers} Bankers across {len(manual_targets)} custom servers for {len(senders)} senders.",
                    "info",
                )
        elif quiet_pool:
            job.push_log(
                f"Starting {n_bankers} Banker{'s' if n_bankers > 1 else ''} across {len(quiet_pool)} distinct quiet server{'s' if len(quiet_pool) > 1 else ''} ({len(senders)} senders queued).",
                "info",
            )
        else:
            job.push_log(
                f"Starting {n_bankers} Banker{'s' if n_bankers > 1 else ''} via open matchmaking ({len(senders)} senders queued)…",
                "info",
            )

        job.task = asyncio.create_task(self._run_job(job))
        return job.to_dict()

    async def stop_sweep(self, user_id: int) -> dict[str, Any]:
        job = self._jobs.get(user_id)
        if not job:
            return self.get_status(user_id)
        job.status = "stopped"
        task = job.task
        if task and not task.done():
            task.cancel()
            if task is not asyncio.current_task():
                try:
                    await task
                except asyncio.CancelledError:
                    pass
                except Exception:
                    pass

        to_stop: list[int] = []
        for ln in job.lanes.values():
            if not ln.is_external and ln.account_id > 0:
                to_stop.append(ln.account_id)
            to_stop.extend(list(ln.active_senders.keys()))
            ln.active_senders.clear()
            if ln.status in ("starting", "ready"):
                ln.status = "stopped"

        for aid in set(to_stop):
            try:
                await self.fleet.stop_single(aid)
            except Exception:
                pass
            self._account_to_user.pop(aid, None)

        for aid in list(job.queue):
            self._account_to_user.pop(aid, None)
        job.sender_to_receiver.clear()
        job.queue.clear()
        job.push_log("Trade sweep stopped.", "warn")
        return job.to_dict()

    async def shutdown(self) -> None:
        for uid in list(self._jobs.keys()):
            try:
                await self.stop_sweep(uid)
            except Exception:
                pass

    def handle_script_line(self, account_id: int, line: str) -> bool:
        """Called by worker.py whenever a tab prints [TRADE_READY], [TRADE_EVENT], or [TRADE_DONE].

        Thread-safe: when invoked from a worker thread (e.g. remote TrackStats ingestion via
        `asyncio.to_thread`), all TradeJob state mutations are marshaled onto the event loop.
        """
        if "[TRADE_READY]" not in line and "[TRADE_EVENT]" not in line and "[TRADE_DONE]" not in line:
            return False
        try:
            running_loop = asyncio.get_running_loop()
        except RuntimeError:
            running_loop = None
        if running_loop is None and self._loop is not None and self._loop.is_running():
            if account_id not in self._account_to_user:
                return False
            self._loop.call_soon_threadsafe(self._handle_script_line_on_loop, account_id, line)
            return True
        return self._handle_script_line_on_loop(account_id, line)

    def _handle_script_line_on_loop(self, account_id: int, line: str) -> bool:
        uid = self._account_to_user.get(account_id)
        if uid is None:
            return False
        job = self._jobs.get(uid)
        if not job or job.status not in ("starting_receiver", "running"):
            return False

        # 1. Receiver / Banker ready handshake
        if "[TRADE_READY]" in line and account_id in job.lanes:
            lane = job.lanes[account_id]
            try:
                payload = json.loads(line.split("[TRADE_READY]", 1)[1].strip())
                ruid = int(payload.get("user_id") or 0)
                jid = str(payload.get("job_id") or "").strip()
                rname = str(payload.get("username") or "").strip()
                rpos = payload.get("pos")
                if isinstance(rpos, list) and len(rpos) == 3:
                    try:
                        lane.receiver_pos = [float(rpos[0]), float(rpos[1]), float(rpos[2])]
                    except Exception:
                        pass
                if ruid > 0:
                    lane.user_id = ruid
                if rname:
                    lane.username = rname
                if jid:
                    lane.target_job_id = jid
                if lane.status == "starting" and lane.user_id > 0 and lane.target_job_id:
                    lane.status = "ready"
                    lane.ready_at = time.time()
                    if job.status == "starting_receiver":
                        job.status = "running"
                    ready_cnt = sum(1 for x in job.lanes.values() if x.status == "ready")
                    job.push_log(
                        f"Banker {lane.label} (@{lane.username or lane.user_id}) ready in Job {lane.target_job_id[:10]}… ({ready_cnt}/{len(job.lanes)} bankers live)",
                        "success",
                    )
            except Exception:
                pass
            return True

        # 2. General trade progress event
        if "[TRADE_EVENT]" in line:
            msg = line.split("[TRADE_EVENT]", 1)[1].strip()
            acc = db.get_account_with_secret(account_id)
            lbl = acc["label"] if acc else f"#{account_id}"
            job.push_log(f"[{lbl}] {msg}", "info")
            return True

        # 3. Sender completion handshake
        if "[TRADE_DONE]" in line and account_id in job.sender_to_receiver:
            rec_id = job.sender_to_receiver.pop(account_id, None)
            lane = job.lanes.get(rec_id) if rec_id is not None else None
            if lane:
                lane.active_senders.pop(account_id, None)
            try:
                payload = json.loads(line.split("[TRADE_DONE]", 1)[1].strip())
            except Exception:
                payload = {"ok": False, "sent": 0, "summary": "Invalid trade response"}
            ok = bool(payload.get("ok"))
            sent = int(payload.get("sent") or 0)
            summary = str(payload.get("summary") or "")
            acc = db.get_account_with_secret(account_id)
            lbl = acc["label"] if acc else f"#{account_id}"
            rec_lbl = lane.label if lane else "Banker"
            if ok:
                job.total_items_sent += sent
                if lane:
                    lane.completed_count += 1
                    lane.items_received += sent
                job.completed.append(
                    {
                        "account_id": account_id,
                        "label": lbl,
                        "receiver_label": rec_lbl,
                        "sent": sent,
                        "summary": summary,
                    }
                )
                job.push_log(f"✓ {lbl} → {rec_lbl}: {summary}", "success")
            else:
                if lane:
                    lane.failed_count += 1
                job.failed.append(
                    {
                        "account_id": account_id,
                        "label": lbl,
                        "receiver_label": rec_lbl,
                        "reason": summary or "Trade failed",
                    }
                )
                job.push_log(f"✕ {lbl} → {rec_lbl}: {summary or 'Trade failed'}", "error")
            try:
                loop = asyncio.get_running_loop()
            except RuntimeError:
                loop = None
            if loop is not None:
                loop.create_task(self._finish_sender(job, account_id))
            elif self._loop is not None and self._loop.is_running():
                asyncio.run_coroutine_threadsafe(self._finish_sender(job, account_id), self._loop)
            return True

        return False

    async def _finish_sender(self, job: TradeJob, account_id: int) -> None:
        try:
            await self.fleet.stop_single(account_id)
        except Exception:
            pass
        self._account_to_user.pop(account_id, None)
        if job.resume_farming and job.farm_profile_id:
            try:
                await self.fleet.start_single(account_id, job.farm_profile_id)
            except Exception:
                pass

    async def _launch_trade_tab(
        self,
        account_id: int,
        place_id: int,
        job_id: str,
        script_code: str,
        label_activity: str,
        private_link: str = "",
    ) -> None:
        is_choptree = int(place_id) == 86473586185495
        base_profile = {
            "id": None,
            "name": label_activity,
            "place_id": place_id,
            "job_id": job_id,
            "private_link": private_link,
            "session_seconds": 3600,
            "afk": True,
            "afk_fps": 4 if is_choptree else 2,
            "no_physics": False if is_choptree else True,
            "no_game_scripts": True,
            "lua_memory_mib": 32,
            "stagger_seconds": 1.0,
            "auto_restart": False,
            "auto_swap": False,
            "use_tmpfs": True,
        }
        await self.fleet.start_custom_script(
            account_id=account_id,
            profile_override=base_profile,
            script_code=script_code,
            activity_label=label_activity,
        )

    async def _boot_receiver_lane(
        self,
        job: TradeJob,
        lane: ReceiverLane,
        rec_code: str,
        stagger_sec: float,
    ) -> None:
        if stagger_sec > 0:
            await asyncio.sleep(stagger_sec)
        if job.status not in ("starting_receiver", "running"):
            lane.status = "stopped"
            return

        max_attempts = 2 if (lane.target_job_id and not lane.private_link) else 1
        for rec_try in range(max_attempts):
            if job.status not in ("starting_receiver", "running") or lane.status != "starting":
                break
            if rec_try == 0:
                job.push_log(f"Launching Banker '{lane.label}'…", "info")
            else:
                lane.target_job_id = ""
                job.push_log(f"Banker '{lane.label}' auto-switching to an open public server…", "warn")

            try:
                await self._launch_trade_tab(
                    lane.account_id,
                    job.place_id,
                    lane.target_job_id,
                    rec_code,
                    "Trade Banker",
                    private_link=lane.private_link,
                )
            except Exception as exc:
                lane.error = str(exc)[:120]
                job.push_log(f"Banker '{lane.label}' launch error: {lane.error}", "error")
                break

            boot_timeout = 165 if int(job.place_id) == 86473586185495 else 45
            t0 = time.time()
            early_err = ""
            while (
                job.status in ("starting_receiver", "running")
                and lane.status == "starting"
                and (time.time() - t0) < boot_timeout
            ):
                await asyncio.sleep(0.5)
                w = self.fleet.workers.get(lane.account_id)
                if w is None or (w.task and w.task.done()):
                    acc_now = db.get_account_with_secret(lane.account_id)
                    early_err = (acc_now or {}).get("last_error") or "Banker exited before joining"
                    break
                acc_now = db.get_account_with_secret(lane.account_id)
                if acc_now and acc_now.get("status") == "issue":
                    early_err = acc_now.get("last_error") or "Banker join issue"
                    break

            if lane.status == "ready" and lane.target_job_id and lane.user_id > 0:
                return

            if early_err:
                lane.error = early_err[:120]
                job.push_log(f"Banker '{lane.label}' join rejected ({lane.error})", "warn")
                try:
                    await self.fleet.stop_single(lane.account_id)
                except Exception:
                    pass
                if rec_try + 1 < max_attempts:
                    _QUIET_SRVS_CACHE.pop(int(job.place_id), None)
                    await asyncio.sleep(1.0)
                    continue
            break

        if lane.status == "starting":
            lane.status = "error"
            if not lane.error:
                boot_timeout = 165 if int(job.place_id) == 86473586185495 else 45
                lane.error = f"Timed out waiting for [TRADE_READY] ({boot_timeout}s)"
            job.push_log(f"✕ Banker '{lane.label}' failed to join: {lane.error}", "error")
            try:
                await self.fleet.stop_single(lane.account_id)
            except Exception:
                pass
            self._account_to_user.pop(lane.account_id, None)

    def _pick_ready_lane(self, job: TradeJob) -> ReceiverLane | None:
        """Pick the least-loaded ready Banker lane that has free sender slots."""
        if job.max_total_active_senders is not None and job.total_active_senders() >= job.max_total_active_senders:
            return None
        candidates = [
            ln
            for ln in job.lanes.values()
            if ln.status == "ready" and len(ln.active_senders) < job.batch_size
        ]
        if not candidates:
            return None
        candidates.sort(key=lambda ln: (len(ln.active_senders), ln.completed_count, ln.account_id))
        return candidates[0]

    async def _run_job(self, job: TradeJob) -> None:
        self._loop = asyncio.get_running_loop()
        boot_tasks: list[asyncio.Task] = []
        try:
            rec_tpl = job.receiver_script_code
            snd_tpl = job.sender_script_code or SENDER_SCRIPT_PATH.read_text(encoding="utf-8")

            rec_cfg = {"allowed_usernames": job.allowed_usernames}
            rec_code = self._build_trade_script(job.place_id, rec_cfg, rec_tpl) if rec_tpl else ""

            # Boot all panel Bankers concurrently; external Bankers are already ready!
            boot_idx = 0
            for lane in job.lanes.values():
                if lane.is_external:
                    continue
                boot_tasks.append(
                    asyncio.create_task(self._boot_receiver_lane(job, lane, rec_code, boot_idx * 1.2))
                )
                boot_idx += 1

            while job.status in ("starting_receiver", "running"):
                any_booting = any(not t.done() for t in boot_tasks)
                ready_lanes = [ln for ln in job.lanes.values() if ln.status == "ready"]

                # If all bankers finished booting and ZERO succeeded -> fail job cleanly
                if not any_booting and not ready_lanes:
                    if job.status in ("starting_receiver", "running"):
                        job.status = "error"
                        job.push_log("All Bankers failed to join & report JobId/UserId.", "error")
                    break

                # Detect mid-sweep panel Banker crash/disconnect (skip external manual Bankers)
                now = time.time()
                for ln in ready_lanes:
                    if ln.is_external or now - ln.ready_at < 5.0:
                        continue
                    w_r = self.fleet.workers.get(ln.account_id)
                    acc_r = db.get_account_with_secret(ln.account_id)
                    if w_r is None or (w_r.task and w_r.task.done()) or (acc_r and acc_r.get("status") == "issue"):
                        ln.status = "error"
                        ln.error = (acc_r or {}).get("last_error") or "Banker disconnected mid-sweep"
                        job.push_log(
                            f"⚠ Banker '{ln.label}' disconnected ({ln.error[:90]}) — moving its active senders back to queue.",
                            "warn",
                        )
                        self._account_to_user.pop(ln.account_id, None)
                        for orphaned_sid in list(ln.active_senders.keys()):
                            ln.active_senders.pop(orphaned_sid, None)
                            job.sender_to_receiver.pop(orphaned_sid, None)
                            try:
                                await self.fleet.stop_single(orphaned_sid)
                            except Exception:
                                pass
                            job.queue.appendleft(orphaned_sid)

                # Monitor active senders across all lanes (90s APL / 210s Chop a Tree walk-only tutorial + trade)
                sender_timeout = 210 if int(job.place_id) == 86473586185495 else 90
                for ln in list(job.lanes.values()):
                    for sid, started_ts in list(ln.active_senders.items()):
                        elapsed = now - started_ts
                        w_s = self.fleet.workers.get(sid)
                        acc_s = db.get_account_with_secret(sid)
                        crashed = elapsed > 4.0 and (
                            w_s is None
                            or (w_s.task and w_s.task.done())
                            or (acc_s and acc_s.get("status") == "issue")
                        )
                        if elapsed > sender_timeout or crashed:
                            ln.active_senders.pop(sid, None)
                            job.sender_to_receiver.pop(sid, None)
                            lbl = acc_s["label"] if acc_s else f"#{sid}"
                            reason = (
                                (acc_s.get("last_error") or "Sender exited early")
                                if crashed
                                else f"Timed out ({sender_timeout}s)"
                            )
                            low_r = reason.lower()
                            is_net_err = any(
                                k in low_r
                                for k in ("https", "timeout", "timed out", "connection", "proxy", "socket", "reset", "eof")
                            )
                            if is_net_err and job.retry_counts.get(sid, 0) < 1:
                                job.retry_counts[sid] = job.retry_counts.get(sid, 0) + 1
                                job.push_log(f"↻ {lbl}: {reason[:90]} — retrying once…", "warn")
                                try:
                                    await self.fleet.stop_single(sid)
                                except Exception:
                                    pass
                                job.queue.append(sid)
                            else:
                                ln.failed_count += 1
                                job.failed.append(
                                    {
                                        "account_id": sid,
                                        "label": lbl,
                                        "receiver_label": ln.label,
                                        "reason": reason[:120],
                                    }
                                )
                                job.push_log(f"✕ {lbl} → {ln.label}: {reason[:120]}", "warn")
                                asyncio.create_task(self._finish_sender(job, sid))

                # Dispatch senders onto least-loaded ready Banker lanes
                dispatched_this_tick = 0
                while job.status == "running" and job.queue:
                    target_lane = self._pick_ready_lane(job)
                    if target_lane is None:
                        break
                    sid = job.queue.popleft()
                    target_lane.active_senders[sid] = time.time()
                    job.sender_to_receiver[sid] = target_lane.account_id
                    snd_cfg = {
                        "receiver_user_id": target_lane.user_id,
                        "receiver_username": target_lane.username,
                        "receiver_pos": target_lane.receiver_pos,
                        "filters": job.filters,
                    }
                    snd_code = self._build_trade_script(job.place_id, snd_cfg, snd_tpl)
                    acc = db.get_account_with_secret(sid)
                    lbl = acc["label"] if acc else f"#{sid}"
                    srv_lbl = "Private Server" if target_lane.private_link else f"Job {target_lane.target_job_id[:8]}…"
                    job.push_log(
                        f"Sending {lbl} → {target_lane.label} ({srv_lbl})",
                        "info",
                    )
                    try:
                        await self._launch_trade_tab(
                            sid,
                            job.place_id,
                            "" if target_lane.private_link else target_lane.target_job_id,
                            snd_code,
                            f"Trading → {target_lane.label}",
                            private_link=target_lane.private_link,
                        )
                    except Exception as exc:
                        target_lane.active_senders.pop(sid, None)
                        job.sender_to_receiver.pop(sid, None)
                        target_lane.failed_count += 1
                        job.failed.append(
                            {
                                "account_id": sid,
                                "label": lbl,
                                "receiver_label": target_lane.label,
                                "reason": str(exc)[:120],
                            }
                        )
                        job.push_log(f"✕ {lbl}: launch failed ({str(exc)[:80]})", "error")
                    dispatched_this_tick += 1
                    await asyncio.sleep(1.2)
                    if dispatched_this_tick >= 6:
                        break

                # Completion check: all senders processed & queue empty
                if job.status == "running" and not job.queue and job.total_active_senders() == 0:
                    break

                await asyncio.sleep(1.0)

            for t in boot_tasks:
                if not t.done():
                    t.cancel()

            if job.status == "running":
                job.status = "completed"
                job.push_log(
                    f"Trade sweep complete across {len(job.lanes)} Banker{'s' if len(job.lanes) > 1 else ''}! {len(job.completed)} done · {len(job.failed)} failed · {job.total_items_sent} items transferred.",
                    "success",
                )
                for ln in job.lanes.values():
                    if not ln.is_external and ln.account_id > 0:
                        try:
                            await self.fleet.stop_single(ln.account_id)
                        except Exception:
                            pass
                        self._account_to_user.pop(ln.account_id, None)
                        if job.resume_farming and job.farm_profile_id:
                            try:
                                await self.fleet.start_single(ln.account_id, job.farm_profile_id)
                                job.push_log(f"Resumed farming on Banker '{ln.label}'.", "info")
                            except Exception:
                                pass
                    if ln.status in ("starting", "ready"):
                        ln.status = "stopped"
        except asyncio.CancelledError:
            for t in boot_tasks:
                if not t.done():
                    t.cancel()
        except Exception as exc:
            for t in boot_tasks:
                if not t.done():
                    t.cancel()
            job.status = "error"
            job.push_log(f"Trade Hub error: {str(exc)[:160]}", "error")
