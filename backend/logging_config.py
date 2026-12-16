"""Standardized application logging configuration and secret redaction for NaathFarm."""

from __future__ import annotations

import logging
import os
import re

_CONFIGURED = False

_ROBLOX_COOKIE_RE = re.compile(r"_\|WARNING:[^\s\"'<>`]+")
_ROBLOSECURITY_RE = re.compile(r"(\.?ROBLOSECURITY\s*=\s*)[^\s;\"'<>`]+", re.IGNORECASE)
_URL_CREDS_RE = re.compile(r"((?:https?|socks5h?|socks4a?)://)([^/\s:@]+):([^/\s@]+)@", re.IGNORECASE)
_AUTH_HEADER_RE = re.compile(
    r"((?:X-Ingest-Token|X-Owner-Key|Authorization)\s*[:=]\s*(?:Bearer\s+)?)[^\s\"',;]+",
    re.IGNORECASE,
)


def redact_secrets(text: str) -> str:
    """Mask Roblox cookies, proxy credentials, and auth tokens before logging or surfacing errors."""
    if not text:
        return text
    out = _ROBLOX_COOKIE_RE.sub("[REDACTED_COOKIE]", text)
    out = _ROBLOSECURITY_RE.sub(r"\1[REDACTED_COOKIE]", out)
    out = _URL_CREDS_RE.sub(r"\1***:***@", out)
    out = _AUTH_HEADER_RE.sub(r"\1[REDACTED]", out)
    return out


class SecretRedactionFilter(logging.Filter):
    """Logging filter that redacts credentials from formatted log messages and exception text."""

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            rendered = record.getMessage()
            redacted = redact_secrets(rendered)
            if redacted != rendered:
                record.msg = redacted
                record.args = ()
            if record.exc_text:
                record.exc_text = redact_secrets(record.exc_text)
        except Exception:
            pass
        return True


class RedactingFormatter(logging.Formatter):
    """Formatter guaranteeing redaction of both log messages and rendered exception tracebacks."""

    def format(self, record: logging.LogRecord) -> str:
        return redact_secrets(super().format(record))


def configure_logging() -> None:
    """Configure root NaathFarm logger once without interfering with uvicorn handlers."""
    global _CONFIGURED
    if _CONFIGURED:
        return
    level_name = os.environ.get("NAATH_LOG_LEVEL", "INFO").upper()
    level = getattr(logging, level_name, logging.INFO)
    logger = logging.getLogger("naathfarm")
    logger.setLevel(level)
    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(
            RedactingFormatter("[%(asctime)s] %(levelname)s %(name)s: %(message)s", "%H:%M:%S")
        )
        handler.addFilter(SecretRedactionFilter())
        logger.addHandler(handler)
    else:
        for handler in logger.handlers:
            if not any(isinstance(f, SecretRedactionFilter) for f in handler.filters):
                handler.addFilter(SecretRedactionFilter())
            if not isinstance(handler.formatter, RedactingFormatter):
                handler.setFormatter(
                    RedactingFormatter("[%(asctime)s] %(levelname)s %(name)s: %(message)s", "%H:%M:%S")
                )
    logger.propagate = False
    _CONFIGURED = True


def get_logger(name: str) -> logging.Logger:
    """Return a namespaced logger under `naathfarm.*`."""
    configure_logging()
    return logging.getLogger(f"naathfarm.{name}")
