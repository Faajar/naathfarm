"""NaathFarm Auto-Trade Hub — Auto-Follow JobId + Batched Sender Queue (Per-User Isolated)."""

from __future__ import annotations

import asyncio
import json
import time
import urllib.request
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

import db

SCRIPTS_REPO_DIR = Path(__file__).resolve().parent / "scripts"
RECEIVER_SCRIPT_PATH = SCRIPTS_REPO_DIR / "apl_trade_receiver.luau"
SENDER_SCRIPT_PATH = SCRIPTS_REPO_DIR / "apl_trade_sender.luau"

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


_QUIET_SRV_CACHE: dict[int, tuple[float, dict[str, Any]]] = {}


def find_quiet_public_server(place_id: int) -> dict[str, Any] | None:
    """Find the quietest open Roblox public server (1..maxPlayers-5) for a clean Trade Room."""
    pid = int(place_id)
    now = time.time()
    cached = _QUIET_SRV_CACHE.get(pid)
    if cached and (now - cached[0]) < 15.0:
        return dict(cached[1])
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
        best = None
        for srv in servers:
            jid = str(srv.get("id") or "").strip()
            playing = int(srv.get("playing") or 0)
            max_p = int(srv.get("maxPlayers") or 12)
            if not jid or playing >= max(2, max_p - 4):
                continue
            if best is None or playing < best["playing"]:
                best = {"job_id": jid, "playing": playing, "max_players": max_p}
        if best:
            _QUIET_SRV_CACHE[pid] = (now, best)
        return best
    except Exception:
        return dict(cached[1]) if cached else None


@dataclass
class TradeJob:
    user_id: int
    place_id: int
    receiver_account_id: int
    receiver_label: str
    farm_profile_id: int | None
    filters: dict[str, bool]
    batch_size: int = 3
    resume_farming: bool = True
    target_job_id: str = ""
    receiver_user_id: int = 0
    receiver_username: str = ""
    status: str = "starting_receiver"  # starting_receiver | running | completed | stopped | error
    started_at: float = field(default_factory=time.time)
    receiver_ready_at: float = 0.0
    queue: deque[int] = field(default_factory=deque)
    active_senders: dict[int, float] = field(default_factory=dict)  # account_id -> started_ts
    completed: list[dict[str, Any]] = field(default_factory=list)
    failed: list[dict[str, Any]] = field(default_factory=list)
    logs: deque[dict[str, str]] = field(default_factory=lambda: deque(maxlen=80))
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

    def to_dict(self) -> dict[str, Any]:
        return {
            "active": self.status in ("starting_receiver", "running"),
            "status": self.status,
            "place_id": self.place_id,
            "receiver_account_id": self.receiver_account_id,
            "receiver_label": self.receiver_label,
            "receiver_user_id": self.receiver_user_id,
            "receiver_username": self.receiver_username,
            "job_id": self.target_job_id,
            "batch_size": self.batch_size,
            "resume_farming": self.resume_farming,
            "filters": self.filters,
            "queued_count": len(self.queue),
            "active_count": len(self.active_senders),
            "completed_count": len(self.completed),
            "failed_count": len(self.failed),
            "total_items_sent": self.total_items_sent,
            "completed": self.completed[-20:],
            "failed": self.failed[-20:],
            "logs": list(self.logs)[:40],
        }


class TradeHubManager:
    """Coordinates Receiver JobId discovery and batched Sender queues per user."""

    def __init__(self, fleet: Any) -> None:
        self.fleet = fleet
        self._jobs: dict[int, TradeJob] = {}  # user_id -> TradeJob
        self._account_to_user: dict[int, int] = {}

    def get_status(self, user_id: int) -> dict[str, Any]:
        job = self._jobs.get(user_id)
        if not job:
            return {
                "active": False,
                "status": "idle",
                "receiver_account_id": None,
                "receiver_label": "",
                "receiver_user_id": 0,
                "job_id": "",
                "batch_size": 3,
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
            }
        return job.to_dict()

    def _build_config_lua(self, cfg: dict[str, Any]) -> str:
        return f"-- [NaathFarm Trade Config]\nNAATH_TRADE_CONFIG = {self.fleet._to_luau_literal(cfg)}\n"

    async def start_sweep(
        self,
        user_id: int,
        receiver_account_id: int,
        sender_account_ids: list[int],
        place_id: int,
        farm_profile_id: int | None,
        filters: dict[str, bool] | None = None,
        batch_size: int = 3,
        manual_job_id: str = "",
        resume_farming: bool = True,
    ) -> dict[str, Any]:
        await self.stop_sweep(user_id)

        rec = db.get_account_with_secret(receiver_account_id)
        if not rec:
            raise ValueError("Receiver account not found.")

        senders = [aid for aid in sender_account_ids if aid != receiver_account_id]
        if not senders:
            raise ValueError("No sender accounts selected (at least 1 account other than Receiver is required).")

        merged_filters = {**DEFAULT_TRADE_FILTERS, **(filters or {})}
        # Resolve quiet public server if user didn't provide a manual JobId
        chosen_jid = (manual_job_id or "").strip()
        if not chosen_jid:
            quiet = await asyncio.to_thread(find_quiet_public_server, place_id)
            if quiet and quiet.get("job_id"):
                chosen_jid = quiet["job_id"]

        # Collect labels as allowed hints (Receiver also allows any fleet sender)
        allowed_names: list[str] = []
        for sid in senders:
            sa = db.get_account_with_secret(sid)
            if sa and sa.get("label"):
                allowed_names.append(sa["label"])

        job = TradeJob(
            user_id=user_id,
            place_id=place_id,
            receiver_account_id=receiver_account_id,
            receiver_label=rec["label"],
            farm_profile_id=farm_profile_id,
            filters=merged_filters,
            batch_size=max(1, min(6, int(batch_size))),
            resume_farming=bool(resume_farming),
            target_job_id=chosen_jid,
            queue=deque(senders),
            allowed_usernames=[],  # Allow fleet UIDs dynamically; Receiver stays in quiet/private server
        )
        self._jobs[user_id] = job
        self._account_to_user[receiver_account_id] = user_id
        for sid in senders:
            self._account_to_user[sid] = user_id

        if chosen_jid:
            job.push_log(f"Selected quiet Trade Server: {chosen_jid[:12]}…", "info")
        else:
            job.push_log("Starting Receiver to allocate Trade Server…", "info")

        job.task = asyncio.create_task(self._run_job(job))
        return job.to_dict()

    async def stop_sweep(self, user_id: int) -> dict[str, Any]:
        job = self._jobs.get(user_id)
        if not job:
            return self.get_status(user_id)
        job.status = "stopped"
        if job.task and not job.task.done():
            job.task.cancel()
        # Stop receiver and active senders cleanly
        to_stop = [job.receiver_account_id, *list(job.active_senders.keys())]
        for aid in to_stop:
            try:
                await self.fleet.stop_single(aid)
            except Exception:
                pass
            self._account_to_user.pop(aid, None)
        for aid in list(job.queue):
            self._account_to_user.pop(aid, None)
        job.active_senders.clear()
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
        """Called by worker.py whenever a tab prints [TRADE_READY], [TRADE_EVENT], or [TRADE_DONE]."""
        uid = self._account_to_user.get(account_id)
        if uid is None:
            return False
        job = self._jobs.get(uid)
        if not job or job.status not in ("starting_receiver", "running"):
            return False

        if "[TRADE_READY]" in line and account_id == job.receiver_account_id:
            try:
                payload = json.loads(line.split("[TRADE_READY]", 1)[1].strip())
                ruid = int(payload.get("user_id") or 0)
                jid = str(payload.get("job_id") or "").strip()
                rname = str(payload.get("username") or "").strip()
                if ruid > 0:
                    job.receiver_user_id = ruid
                if rname:
                    job.receiver_username = rname
                if jid:
                    job.target_job_id = jid
                if job.status == "starting_receiver" and job.receiver_user_id > 0 and job.target_job_id:
                    job.status = "running"
                    job.receiver_ready_at = time.time()
                    job.push_log(
                        f"Receiver {job.receiver_label} (@{job.receiver_username or job.receiver_user_id}) ready in Job {job.target_job_id[:10]}…",
                        "success",
                    )
            except Exception:
                pass
            return True

        if "[TRADE_EVENT]" in line:
            msg = line.split("[TRADE_EVENT]", 1)[1].strip()
            acc = db.get_account_with_secret(account_id)
            lbl = acc["label"] if acc else f"#{account_id}"
            job.push_log(f"[{lbl}] {msg}", "info")
            return True

        if "[TRADE_DONE]" in line and account_id in job.active_senders:
            try:
                payload = json.loads(line.split("[TRADE_DONE]", 1)[1].strip())
            except Exception:
                payload = {"ok": False, "sent": 0, "summary": "Invalid trade response"}
            ok = bool(payload.get("ok"))
            sent = int(payload.get("sent") or 0)
            summary = str(payload.get("summary") or "")
            acc = db.get_account_with_secret(account_id)
            lbl = acc["label"] if acc else f"#{account_id}"
            job.active_senders.pop(account_id, None)
            if ok:
                job.total_items_sent += sent
                job.completed.append({"account_id": account_id, "label": lbl, "sent": sent, "summary": summary})
                job.push_log(f"✓ {lbl} → {job.receiver_label}: {summary}", "success")
            else:
                job.failed.append({"account_id": account_id, "label": lbl, "reason": summary or "Trade failed"})
                job.push_log(f"✕ {lbl}: {summary or 'Trade failed'}", "error")
            asyncio.create_task(self._finish_sender(job, account_id))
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

    async def _launch_trade_tab(self, account_id: int, place_id: int, job_id: str, script_code: str, label_activity: str) -> None:
        base_profile = {
            "id": None,
            "name": label_activity,
            "place_id": place_id,
            "job_id": job_id,
            "session_seconds": 3600,
            "afk": True,
            "afk_fps": 2,
            "no_physics": True,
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

    async def _run_job(self, job: TradeJob) -> None:
        try:
            rec_tpl = RECEIVER_SCRIPT_PATH.read_text(encoding="utf-8")
            snd_tpl = SENDER_SCRIPT_PATH.read_text(encoding="utf-8")

            rec_cfg = {"allowed_usernames": job.allowed_usernames}
            rec_code = self._build_config_lua(rec_cfg) + "\n" + rec_tpl
            job.push_log(f"Launching Receiver '{job.receiver_label}'…", "info")
            await self._launch_trade_tab(
                job.receiver_account_id,
                job.place_id,
                job.target_job_id,
                rec_code,
                "Trade Receiver",
            )

            # Wait up to 45s for Receiver to report JobId & UserId
            t0 = time.time()
            while job.status == "starting_receiver" and (time.time() - t0) < 45:
                await asyncio.sleep(0.5)

            if job.status != "running" or not job.target_job_id or job.receiver_user_id <= 0:
                if job.status == "starting_receiver":
                    job.status = "error"
                    job.push_log("Receiver failed to report JobId/UserId within 45s.", "error")
                    await self.fleet.stop_single(job.receiver_account_id)
                return

            # Dispatch batched senders into Receiver's JobId
            while job.status == "running" and (job.queue or job.active_senders):
                # Enforce 90s per-sender timeout so queue never stalls
                now = time.time()
                for sid, started_ts in list(job.active_senders.items()):
                    if now - started_ts > 90:
                        job.active_senders.pop(sid, None)
                        acc = db.get_account_with_secret(sid)
                        lbl = acc["label"] if acc else f"#{sid}"
                        job.failed.append({"account_id": sid, "label": lbl, "reason": "Timed out (90s)"})
                        job.push_log(f"✕ {lbl}: timed out after 90s", "warn")
                        asyncio.create_task(self._finish_sender(job, sid))

                while len(job.active_senders) < job.batch_size and job.queue and job.status == "running":
                    sid = job.queue.popleft()
                    job.active_senders[sid] = time.time()
                    snd_cfg = {
                        "receiver_user_id": job.receiver_user_id,
                        "receiver_username": job.receiver_username,
                        "filters": job.filters,
                    }
                    snd_code = self._build_config_lua(snd_cfg) + "\n" + snd_tpl
                    acc = db.get_account_with_secret(sid)
                    lbl = acc["label"] if acc else f"#{sid}"
                    job.push_log(f"Sending {lbl} → Job {job.target_job_id[:8]}…", "info")
                    try:
                        await self._launch_trade_tab(sid, job.place_id, job.target_job_id, snd_code, "Auto-Trading")
                    except Exception as exc:
                        job.active_senders.pop(sid, None)
                        job.failed.append({"account_id": sid, "label": lbl, "reason": str(exc)[:120]})
                        job.push_log(f"✕ {lbl}: launch failed ({str(exc)[:80]})", "error")
                    await asyncio.sleep(2.0)

                await asyncio.sleep(1.0)

            if job.status == "running":
                job.status = "completed"
                job.push_log(
                    f"Trade sweep complete! {len(job.completed)} done · {len(job.failed)} failed · {job.total_items_sent} items transferred.",
                    "success",
                )
                await self.fleet.stop_single(job.receiver_account_id)
                self._account_to_user.pop(job.receiver_account_id, None)
        except asyncio.CancelledError:
            pass
        except Exception as exc:
            job.status = "error"
            job.push_log(f"Trade Hub error: {str(exc)[:160]}", "error")
