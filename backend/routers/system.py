"""Owner-only system benchmark and worker binary management routes."""

from __future__ import annotations

import asyncio
from typing import Any

from fastapi import APIRouter, HTTPException, Request

from backend.dependencies import require_owner
from backend.logging_config import get_logger
from backend.runtime import get_runtime
from backend.schemas.fleet import BenchNaathRequest
from backend.services.binary_service import download_worker_binary_sync
from config import ROVE_RELEASE_TAG

logger = get_logger("system")
router = APIRouter(prefix="/api/system", tags=["system"])


@router.post("/bench-naath")
async def bench_naath_engine(payload: BenchNaathRequest, request: Request) -> dict[str, Any]:
    rt = get_runtime()
    require_owner(request)
    try:
        return await rt.fleet.run_naath_benchmark(sessions=payload.sessions, seconds=payload.seconds)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception:
        logger.exception("Benchmark run failed")
        raise HTTPException(status_code=500, detail="Gagal menjalankan benchmark. Periksa log server.")


@router.post("/download-rove")
async def download_rove_binary(request: Request) -> dict[str, Any]:
    rt = get_runtime()
    require_owner(request)
    try:
        saved_path = await asyncio.to_thread(download_worker_binary_sync)
        rt.fleet.push_event("success", f"Engine worker siap di {saved_path}")
        return {"ok": True, "path": saved_path, "release": ROVE_RELEASE_TAG}
    except Exception:
        logger.exception("Worker binary download failed")
        raise HTTPException(status_code=500, detail="Gagal download engine worker. Periksa log server.")
