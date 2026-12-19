"""Shared worker failure classification, fatal-auth detection, and resource watchdog guards.

Consolidates common retry backoff, OOM exit-code, and Roblox/Rove error classification
logic shared between the local `worker.py` orchestrator, remote `vps_worker.py` agent,
and backend telemetry views without pulling in database or network dependencies.
"""

from __future__ import annotations

import os
import random

TRACKSTATS_PREFIX = "[TRACKSTATS]"

FATAL_ERROR_MARKERS = (
    "http 401",
    "unauthorized",
    "invalid cookie",
    "did not authenticate this account session",
    "did not authenticate",
    'account_authenticated": false',
    "account_challenge_required",
    "challenge_required",
    "captcha",
    "two_step",
    "two-step",
    "facelock",
    "face_lock",
    "security_question",
    "security_lock",
    "account_locked",
    "account locked",
    "moderated",
    "banned from this experience",
    "banned",
    "terminated",
    "account_deleted",
    "error 280",
    "out of date",
)

# Auto-Reconnect & Resource Protection Watchdog defaults (overridable via env vars)
RAM_GUARD_HIGH_PCT = float(os.environ.get("NAATH_RAM_GUARD_PCT", "90.0"))
RAM_GUARD_RESUME_PCT = float(os.environ.get("NAATH_RAM_RESUME_PCT", "85.0"))
CPU_GUARD_HIGH_PCT = float(os.environ.get("NAATH_CPU_GUARD_PCT", "93.0"))
CPU_GUARD_RESUME_PCT = float(os.environ.get("NAATH_CPU_RESUME_PCT", "88.0"))
RAM_SHED_CRITICAL_PCT = float(os.environ.get("NAATH_RAM_SHED_PCT", "95.0"))
TAB_MAX_RAM_MB = float(os.environ.get("NAATH_TAB_MAX_RAM_MB", "380.0"))
MAX_TRANSIENT_RETRIES = int(os.environ.get("NAATH_MAX_RECONNECT_RETRIES", "5"))
MAX_PREJOIN_VERIFY_RETRIES = int(os.environ.get("NAATH_MAX_VERIFY_RETRIES", "3"))
OOM_EXIT_CODES = frozenset({-9, 137, -1073741819, 3221225477, -1073741571, 3221225725})
RECONNECT_BACKOFF_STEPS = (5.0, 10.0, 20.0, 35.0, 60.0)


def classify_issue_reason(last_error: str, activity: str = "") -> tuple[str, str]:
    """Classify a Roblox/Rove failure message into a structured `(code, label)` tuple."""
    raw = f"{last_error or ''} {activity or ''}".lower()
    if any(
        k in raw
        for k in (
            "facelock",
            "face_lock",
            "persona",
            "biometric",
            "age_verification",
            "id_verification",
            "identity_verification",
            "security_lock",
            "account_locked",
            "account locked",
        )
    ):
        return "facelock", "Facelock"
    if any(k in raw for k in ("twostep", "two-step", "two_step", "2fa", "authenticator")):
        return "2fa", "2FA Required"
    if any(
        k in raw
        for k in ("account_challenge_required", "challenge", "captcha", "arkose", "funcaptcha", "verify your account")
    ):
        return "captcha", "Captcha"
    if any(k in raw for k in ("moderated", "banned", "terminated", "account_deleted", "account deleted", "warned")):
        return "banned", "Banned"
    if any(
        k in raw
        for k in (
            "expired",
            "http 401",
            "status 401",
            "status: 401",
            "code 401",
            "error 401",
            "401 unauthorized",
            "unauthorized",
            "did not authenticate this account session",
            "did not authenticate",
            "invalid cookie",
            "invalid_credentials",
            "authentication_failed",
            "cookie tidak valid",
        )
    ):
        return "expired", "Cookie Expired"
    if any(
        k in raw
        for k in (
            "connection-failed",
            "connection-timeout",
            "bytecode-range-negotiation-unavailable",
            "capability-negotiation-missing",
        )
    ):
        return "server", "Game Server UDP"
    if any(
        k in raw
        for k in (
            "could not verify the account session",
            "https request failed",
            "proxy",
            "timed out",
            "timeout",
            "connection",
            "socket",
            "dns",
            "eof",
            "reset",
            "network",
        )
    ):
        return "proxy", "Proxy Error"
    if any(k in raw for k in ("private instance", "server is full", "restricted", "cannot join")):
        return "server", "Server Closed"
    if any(k in raw for k in ("kicked", "disconnect", "same account launched", "code 273", "code 267", "server closed")):
        return "kicked", "Disconnected"
    return "error", "Issue"


def is_fatal_marker(err_msg: str) -> bool:
    """Fast substring check against known non-recoverable auth/client markers."""
    if not err_msg:
        return False
    low = err_msg.lower()
    return any(m in low for m in FATAL_ERROR_MARKERS)


def is_fatal_account_error(err_msg: str) -> bool:
    """True only for non-recoverable account/auth errors (banned, expired cookie, captcha, 2FA, facelock)."""
    if not err_msg:
        return False
    code, _ = classify_issue_reason(err_msg)
    if code in ("facelock", "2fa", "captcha", "banned", "expired"):
        return True
    low = err_msg.lower()
    return any(
        m in low
        for m in (
            'account_authenticated": false',
            "error 280",
            "out of date",
            "security_question",
        )
    )


def compute_reconnect_backoff(attempt: int, exit_code: int | None = None) -> float:
    """Exponential backoff (5s -> 10s -> 20s -> 35s -> 60s) + jitter; extra cooldown on OOM kills."""
    idx = max(0, min(attempt - 1, len(RECONNECT_BACKOFF_STEPS) - 1))
    wait_s = RECONNECT_BACKOFF_STEPS[idx] + random.uniform(0.5, 3.5)
    if exit_code in OOM_EXIT_CODES:
        wait_s += 15.0
    return round(wait_s, 1)
