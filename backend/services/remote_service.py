"""Remote VPS/Colab node TrackStats and log ingestion service."""

from __future__ import annotations

import json
from typing import Any

from backend.runtime import get_runtime
from backend.schemas.remote import RemotePushPayload
import db

VALID_TAB_STATUSES = {"idle", "waiting", "joining", "running", "issue", "stopped"}


def apply_remote_tabs(payload: RemotePushPayload) -> list[int]:
    """Ingest live status, telemetry, parsed `[TRACKSTATS]`, and logs from a remote worker."""
    rt = get_runtime()
    updated_ids: list[int] = []
    with db.connection_scope():
        for tab in payload.tabs:
            status = tab.status if tab.status in VALID_TAB_STATUSES else "running"
            activity = tab.activity
            last_error = (tab.last_error or "").strip()

            if not last_error and tab.logs:
                for ln in reversed(tab.logs):
                    s = str(ln).strip()
                    if s.startswith("{") and s.endswith("}"):
                        _, parsed_err, _ = rt.fleet._inspect_rove_json_summary(tab.account_id or 0, s)
                        if parsed_err:
                            last_error = parsed_err
                            break

            if status == "joining" and (tab.uptime_sec or 0) >= 8 and (tab.ram_mb or 0.0) >= 15.0:
                status = "running"
                if not activity or activity.startswith("Connecting"):
                    activity = "Connected"

            if tab.account_id is not None and db.get_account_with_secret(tab.account_id):
                aid = tab.account_id
                db.set_account_status(aid, status, last_error[:200])
            else:
                aid = db.upsert_remote_account(
                    label=tab.label.strip(),
                    group_name=tab.group_name.strip() or payload.node_name,
                    status=status,
                    last_error=last_error[:200],
                )

            parsed_extra: dict[str, Any] | None = tab.extra
            if parsed_extra is None and tab.logs:
                for ln in reversed(tab.logs):
                    s = str(ln)
                    if "[TRACKSTATS]" in s:
                        raw_j = s.split("[TRACKSTATS]", 1)[1].strip()
                        try:
                            jobj = json.loads(raw_j)
                            if isinstance(jobj, dict):
                                ex = jobj.get("extra")
                                if isinstance(ex, dict):
                                    parsed_extra = ex
                                else:
                                    rest = {
                                        k: v
                                        for k, v in jobj.items()
                                        if k not in ("primary", "secondary", "activity")
                                    }
                                    if rest:
                                        parsed_extra = rest
                                break
                        except Exception:
                            pass

            db.update_telemetry(
                aid,
                primary_metric=tab.primary[:80] if tab.primary is not None else None,
                secondary_metric=tab.secondary[:80] if tab.secondary is not None else None,
                activity=activity[:80] if activity is not None else None,
                extra=parsed_extra,
                ram_mb=round(max(0.0, tab.ram_mb), 2) if tab.ram_mb is not None else None,
                cpu_pct=round(max(0.0, tab.cpu_pct), 1) if tab.cpu_pct is not None else None,
                uptime_sec=max(0, tab.uptime_sec) if tab.uptime_sec is not None else None,
            )
            if tab.logs:
                rt.fleet.append_remote_logs(aid, tab.logs)
            if status in ("stopped", "issue"):
                db.delete_remote_tab_assignment(aid)
            updated_ids.append(aid)

        if payload.proxy_bytes_delta > 0 or payload.direct_cdn_bytes_delta > 0:
            rt.fleet.record_remote_proxy_traffic(
                payload.node_name,
                proxy_bytes_delta=payload.proxy_bytes_delta,
                direct_cdn_bytes_delta=payload.direct_cdn_bytes_delta,
            )

    if payload.event_message:
        rt.fleet.push_event(
            payload.event_level if payload.event_level in ("info", "success", "warn", "error") else "info",
            f"[{payload.node_name}] {payload.event_message[:200]}",
        )
    return updated_ids
