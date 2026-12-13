"""Standalone Google Colab -> Local NaathFarm TrackStats Bridge (supports 1 or multiple accounts).

Usage inside Google Colab:
    !python colab_worker.py --panel-url https://xxxx.trycloudflare.com --token nf_... --place-id 123456789 --cookies /content/.rove_secrets/acc1.txt
"""

import argparse
import json
import os
from pathlib import Path
import subprocess
import threading
import time
import urllib.request

ROVE_URL = "https://github.com/alexkkork/rove/releases/download/rove-2026.12.09/rove-linux-x64"
DEFAULT_LUAU = r"""
local Players = game:GetService("Players")
local lp = Players.LocalPlayer

local function esc(s)
    return tostring(s or "-")
        :gsub("\\", "\\\\")
        :gsub('"', '\\"')
        :gsub("\n", " ")
        :gsub("\r", "")
end

local function report(primary, secondary, activity)
    print(string.format(
        '[TRACKSTATS] {"primary":"%s","secondary":"%s","activity":"%s"}',
        esc(primary), esc(secondary), esc(activity)
    ))
end

report("Connected", "0 Players", "Initializing")
local ticks = 0
while true do
    ticks += 1
    local p1 = "Tick #" .. tostring(ticks)
    local p2 = tostring(#Players:GetPlayers()) .. " Players"
    local ls = lp and lp:FindFirstChild("leaderstats")
    if ls then
        local ch = ls:GetChildren()
        if ch[1] then p1 = ch[1].Name .. ": " .. tostring(ch[1].Value) end
        if ch[2] then p2 = ch[2].Name .. ": " .. tostring(ch[2].Value) end
    end
    report(p1, p2, "AFK Colab")
    task.wait(10)
end
"""


def read_rss_mb(pid: int) -> float:
    try:
        with open(f"/proc/{pid}/status", "r", encoding="utf-8") as f:
            for line in f:
                if line.startswith("VmRSS:"):
                    return round(int(line.split()[1]) / 1024.0, 1)
    except OSError:
        pass
    return 0.0


def push_to_panel(panel_url: str, token: str, payload: dict) -> None:
    req = urllib.request.Request(
        panel_url.rstrip("/") + "/api/remote/push",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "X-Ingest-Token": token,
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=8):
            pass
    except Exception as exc:
        print(f"[NaathFarm Bridge Warn] {exc}")


def run_account(
    rove_bin: Path,
    cookie_file: Path,
    script_file: Path,
    label: str,
    group_name: str,
    place_id: int,
    session_seconds: int,
    afk_fps: int,
    lua_mem: int,
    panel_url: str,
    token: str,
) -> None:
    env = os.environ.copy()
    env["ROVE_AFK"] = "1"
    env["ROVE_AFK_FPS"] = str(afk_fps)
    if Path("/dev/shm").exists():
        env["TMPDIR"] = "/dev/shm"

    cmd = [
        str(rove_bin),
        "join",
        "--place-id",
        str(place_id),
        "--credential-file",
        str(cookie_file),
        "--session-seconds",
        str(session_seconds),
        "--afk",
        "--no-physics",
        "--script",
        str(script_file),
        "--lua-memory-mib",
        str(lua_mem),
    ]

    state = {
        "status": "joining",
        "primary": "-",
        "secondary": "-",
        "activity": "Connecting...",
        "err": "",
        "logs": [],
    }
    lock = threading.Lock()
    start_ts = time.time()

    proc = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        env=env,
    )
    push_to_panel(
        panel_url,
        token,
        {
            "node_name": "Google Colab",
            "tabs": [
                {
                    "label": label,
                    "group_name": group_name,
                    "status": "joining",
                    "activity": "Connecting...",
                }
            ],
            "event_message": f"{label} mulai connect ke Place {place_id}",
        },
    )

    def heartbeat():
        while proc.poll() is None:
            with lock:
                logs_batch = state["logs"][:]
                state["logs"].clear()
                snap = dict(state)
            push_to_panel(
                panel_url,
                token,
                {
                    "node_name": "Google Colab",
                    "tabs": [
                        {
                            "label": label,
                            "group_name": group_name,
                            "status": snap["status"],
                            "primary": snap["primary"],
                            "secondary": snap["secondary"],
                            "activity": snap["activity"],
                            "ram_mb": read_rss_mb(proc.pid),
                            "uptime_sec": int(time.time() - start_ts),
                            "last_error": snap["err"],
                            "logs": logs_batch,
                        }
                    ],
                },
            )
            time.sleep(3)

    threading.Thread(target=heartbeat, daemon=True).start()

    assert proc.stdout is not None
    for raw in proc.stdout:
        line = raw.strip()
        if not line:
            continue
        print(f"[{label}] {line}")
        with lock:
            state["logs"].append(line)
            if "[TRACKSTATS]" in line:
                try:
                    data = json.loads(line.split("[TRACKSTATS]", 1)[1].strip())
                    state["primary"] = str(data.get("primary", "-"))
                    state["secondary"] = str(data.get("secondary", "-"))
                    state["activity"] = str(data.get("activity", "Running"))
                    state["status"] = "running"
                except json.JSONDecodeError:
                    pass
            elif any(k in line.lower() for k in ("connected", "joined", "session")):
                state["status"] = "running"
            elif "error" in line.lower():
                state["err"] = line[:180]

    rc = proc.wait()
    with lock:
        logs_batch = state["logs"][:]
        err_text = state["err"]
    push_to_panel(
        panel_url,
        token,
        {
            "node_name": "Google Colab",
            "tabs": [
                {
                    "label": label,
                    "group_name": group_name,
                    "status": "stopped" if rc == 0 else "issue",
                    "activity": f"Exited ({rc})",
                    "last_error": err_text,
                    "logs": logs_batch + [f"Process exited with code {rc}"],
                }
            ],
            "event_level": "info" if rc == 0 else "error",
            "event_message": f"{label} selesai (exit code {rc})",
        },
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Colab -> Local NaathFarm Bridge")
    parser.add_argument("--panel-url", required=True, help="Local NaathFarm tunnel URL (e.g. https://xxx.trycloudflare.com)")
    parser.add_argument("--token", required=True, help="X-Ingest-Token from NaathFarm Colab Bridge modal")
    parser.add_argument("--place-id", type=int, required=True)
    parser.add_argument("--cookies", nargs="+", required=True, help="One or more chmod-600 cookie file paths")
    parser.add_argument("--script", default="/content/trackstats.luau")
    parser.add_argument("--group", default="Colab")
    parser.add_argument("--session-seconds", type=int, default=3600)
    parser.add_argument("--afk-fps", type=int, default=2)
    parser.add_argument("--lua-mem", type=int, default=16)
    parser.add_argument("--stagger", type=float, default=3.0)
    args = parser.parse_args()

    rove_bin = Path("/content/rove")
    if not rove_bin.is_file():
        print("Downloading Rove Linux binary...")
        subprocess.run(["wget", "-qO", str(rove_bin), ROVE_URL], check=True)
        os.chmod(rove_bin, 0o755)

    script_path = Path(args.script)
    if not script_path.is_file():
        script_path.write_text(DEFAULT_LUAU, encoding="utf-8")

    threads: list[threading.Thread] = []
    for idx, cpath in enumerate(args.cookies, start=1):
        p = Path(cpath)
        label = p.stem or f"colab_{idx:02d}"
        t = threading.Thread(
            target=run_account,
            args=(
                rove_bin,
                p,
                script_path,
                label,
                args.group,
                args.place_id,
                args.session_seconds,
                args.afk_fps,
                args.lua_mem,
                args.panel_url,
                args.token,
            ),
        )
        t.start()
        threads.append(t)
        if idx < len(args.cookies):
            time.sleep(args.stagger)

    for t in threads:
        t.join()


if __name__ == "__main__":
    main()
