"""Worker engine binary download helper."""

from __future__ import annotations

import io
import os
import urllib.request
import zipfile

import config


def download_worker_binary_sync() -> str:
    """Download the official engine worker binary for the active OS into `DATA_DIR/bin`."""
    target_dir = config.DATA_DIR / "bin"
    target_dir.mkdir(parents=True, exist_ok=True)
    req_headers = {"User-Agent": "NaathFarm/1.0"}

    if config.IS_WINDOWS:
        req = urllib.request.Request(config.ROVE_WINDOWS_ZIP_URL, headers=req_headers)
        with urllib.request.urlopen(req, timeout=120) as resp:
            raw_zip = resp.read()
        with zipfile.ZipFile(io.BytesIO(raw_zip)) as zf:
            for member in zf.namelist():
                if member.lower().endswith("rove.exe"):
                    dest = target_dir / "rove.exe"
                    dest.write_bytes(zf.read(member))
                    config.clear_binary_cache()
                    return str(dest)
        raise RuntimeError("Binary engine worker tidak ditemukan di dalam arsip rilis.")

    dest = target_dir / "rove"
    req = urllib.request.Request(config.ROVE_LINUX_URL, headers=req_headers)
    with urllib.request.urlopen(req, timeout=120) as resp:
        dest.write_bytes(resp.read())
    os.chmod(dest, 0o755)
    config.clear_binary_cache()
    return str(dest)
