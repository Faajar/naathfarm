import os
import platform
import shutil
import time
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
SECRETS_DIR = DATA_DIR / "runtime_secrets"
SCRIPTS_DIR = DATA_DIR / "runtime_scripts"
DB_PATH = DATA_DIR / "panel.db"
MASTER_KEY_PATH = DATA_DIR / ".master.key"
STATIC_DIR = BASE_DIR / "static"

IS_WINDOWS = platform.system().lower() == "windows"
IS_LINUX = platform.system().lower() == "linux"

ROVE_RELEASE_TAG = os.environ.get("ROVE_RELEASE_TAG", "rove-2026.12.09")
ROVE_LINUX_URL = (
    f"https://github.com/alexkkork/rove/releases/download/{ROVE_RELEASE_TAG}/rove-linux-x64"
)
ROVE_WINDOWS_ZIP_URL = (
    f"https://github.com/alexkkork/rove/releases/download/{ROVE_RELEASE_TAG}/Rove-Windows-x64-cli.zip"
)


def ensure_dirs() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    SECRETS_DIR.mkdir(parents=True, exist_ok=True)
    SCRIPTS_DIR.mkdir(parents=True, exist_ok=True)
    lock_directory_permissions(SECRETS_DIR)
    lock_directory_permissions(SCRIPTS_DIR)


def lock_directory_permissions(path: Path) -> None:
    """Apply owner-only permissions required by Rove's strict credential checks."""
    if not IS_WINDOWS:
        try:
            os.chmod(path, 0o700)
        except OSError:
            pass
    else:
        _apply_windows_private_acl(path, is_dir=True)


def lock_file_permissions(path: Path) -> None:
    """Apply owner-only file permissions (0o600 on Unix, user-only ACL on Windows)."""
    if not IS_WINDOWS:
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass
    else:
        _apply_windows_private_acl(path, is_dir=False)


_CACHED_WIN_SID: str | None = None


def _get_windows_user_sid() -> str | None:
    global _CACHED_WIN_SID
    if _CACHED_WIN_SID is not None:
        return _CACHED_WIN_SID
    import csv
    import io
    import subprocess

    try:
        out = subprocess.check_output(
            ["whoami", "/user", "/fo", "csv", "/nh"],
            stderr=subprocess.DEVNULL,
            text=True,
        ).strip()
        row = next(csv.reader(io.StringIO(out)), None)
        if row and len(row) >= 2 and row[1].startswith("S-"):
            _CACHED_WIN_SID = row[1].strip()
            return _CACHED_WIN_SID
    except Exception:
        pass
    return None


def _apply_windows_private_acl(path: Path, is_dir: bool) -> None:
    """Reset stray ACEs and set private ACL (Current User SID + SYSTEM + Builtin Administrators) via icacls."""
    import subprocess

    sid = _get_windows_user_sid()
    if not sid:
        return
    perm = "(OI)(CI)(F)" if is_dir else "(F)"
    try:
        subprocess.run(
            ["icacls", str(path), "/reset"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
        subprocess.run(
            [
                "icacls",
                str(path),
                "/inheritance:r",
                "/grant:r",
                f"*S-1-5-18:{perm}",
                "/grant:r",
                f"*S-1-5-32-544:{perm}",
                "/grant:r",
                f"*{sid}:{perm}",
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
    except OSError:
        pass


_BIN_CACHE_TTL_SEC = 5.0
_BIN_CACHE: dict[str, tuple[float, tuple[str, str, str], Path | None]] = {}


def clear_binary_cache() -> None:
    """Clear cached worker binary discovery results (called after downloading binaries)."""
    _BIN_CACHE.clear()


def _detect_binary_cached(
    cache_key: str,
    env_var: str,
    exe_name: str,
    candidates: list[Path],
) -> Path | None:
    env_bin = os.environ.get(env_var, "")
    sig = (env_bin, str(BASE_DIR), str(DATA_DIR))
    now = time.monotonic()
    cached = _BIN_CACHE.get(cache_key)
    if cached is not None and cached[1] == sig and (now - cached[0]) < _BIN_CACHE_TTL_SEC:
        val = cached[2]
        if val is None or val.is_file():
            return val

    result: Path | None = None
    if env_bin:
        p = Path(env_bin)
        if p.is_file():
            result = p
    if result is None:
        for c in candidates:
            if c.is_file():
                result = c
                break
    if result is None:
        found = shutil.which(exe_name)
        result = Path(found) if found else None

    _BIN_CACHE[cache_key] = (now, sig, result)
    return result


def detect_rove_binary() -> Path | None:
    """Find the rove CLI binary from env, local folder, or PATH (short TTL cached)."""
    exe_name = "rove.exe" if IS_WINDOWS else "rove"
    return _detect_binary_cached(
        "rove",
        "ROVE_BIN",
        exe_name,
        [
            BASE_DIR / exe_name,
            BASE_DIR / "bin" / exe_name,
            DATA_DIR / "bin" / exe_name,
            Path("/content/rove"),
        ],
    )


def detect_naath_engine_binary() -> Path | None:
    """Find the Pure-Rust naath-engine binary from env, sibling project, local folder, or PATH."""
    exe_name = "naath-engine.exe" if IS_WINDOWS else "naath-engine"
    return _detect_binary_cached(
        "naath",
        "NAATH_ENGINE_BIN",
        exe_name,
        [
            BASE_DIR / "naath-engine" / "target" / "release" / exe_name,
            BASE_DIR.parent / "naath-engine" / "target" / "release" / exe_name,
            BASE_DIR / exe_name,
            BASE_DIR / "bin" / exe_name,
            DATA_DIR / "bin" / exe_name,
            Path("/content/naath-engine"),
        ],
    )
