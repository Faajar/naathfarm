"""Standardized application logging configuration for NaathFarm."""

from __future__ import annotations

import logging
import os

_CONFIGURED = False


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
            logging.Formatter("[%(asctime)s] %(levelname)s %(name)s: %(message)s", "%H:%M:%S")
        )
        logger.addHandler(handler)
    logger.propagate = False
    _CONFIGURED = True


def get_logger(name: str) -> logging.Logger:
    """Return a namespaced logger under `naathfarm.*`."""
    configure_logging()
    return logging.getLogger(f"naathfarm.{name}")
