"""NaathFarm — URnetwork (ur.io) Operator API Client.

Supports https://api.bringyour.com documented at https://ur.io/docs/api:
  - Authenticate with long-lived `urn_...` API key (or exchange 5-min auth code)
  - Search provider locations (`POST /network/find-provider-locations`)
  - List existing hosted proxies (`GET /network/proxies`)
  - Provision sticky residential SOCKS5 / HTTPS proxies (`POST /network/auth-client`)
  - Rotate a proxy's exit IP (`POST /network/proxy/rotate-exit`)
"""

from __future__ import annotations

import asyncio
import json
from typing import Any
import urllib.error
import urllib.request

UR_API_BASE = "https://api.bringyour.com"

POPULAR_COUNTRIES: list[dict[str, str]] = [
    {"code": "ASIA", "name": "Asia (All)", "query": "Asia"},
    {"code": "EU", "name": "Europe (All)", "query": "Europe"},
    {"code": "ID", "name": "Indonesia", "query": "Indonesia"},
    {"code": "SG", "name": "Singapore", "query": "Singapore"},
    {"code": "MY", "name": "Malaysia", "query": "Malaysia"},
    {"code": "JP", "name": "Japan", "query": "Japan"},
    {"code": "KR", "name": "South Korea", "query": "South Korea"},
    {"code": "TH", "name": "Thailand", "query": "Thailand"},
    {"code": "VN", "name": "Vietnam", "query": "Vietnam"},
    {"code": "PH", "name": "Philippines", "query": "Philippines"},
    {"code": "US", "name": "United States", "query": "United States"},
    {"code": "NL", "name": "Netherlands", "query": "Netherlands"},
    {"code": "DE", "name": "Germany", "query": "Germany"},
    {"code": "GB", "name": "United Kingdom", "query": "United Kingdom"},
    {"code": "FR", "name": "France", "query": "France"},
    {"code": "ES", "name": "Spain", "query": "Spain"},
    {"code": "IT", "name": "Italy", "query": "Italy"},
    {"code": "PL", "name": "Poland", "query": "Poland"},
    {"code": "SE", "name": "Sweden", "query": "Sweden"},
    {"code": "CH", "name": "Switzerland", "query": "Switzerland"},
    {"code": "IE", "name": "Ireland", "query": "Ireland"},
    {"code": "FI", "name": "Finland", "query": "Finland"},
    {"code": "AT", "name": "Austria", "query": "Austria"},
    {"code": "AU", "name": "Australia", "query": "Australia"},
    {"code": "CA", "name": "Canada", "query": "Canada"},
    {"code": "BR", "name": "Brazil", "query": "Brazil"},
]

REGION_COUNTRY_MEMBERS: dict[str, set[str]] = {
    "ASIA": {"ID", "SG", "MY", "JP", "KR", "TH", "VN", "PH", "TW", "HK", "IN"},
    "EU": {"NL", "DE", "GB", "FR", "ES", "IT", "PL", "SE", "CH", "IE", "FI", "AT", "BE", "NO", "DK", "CZ", "PT", "RO", "GR", "HU"},
    "EUROPE": {"NL", "DE", "GB", "FR", "ES", "IT", "PL", "SE", "CH", "IE", "FI", "AT", "BE", "NO", "DK", "CZ", "PT", "RO", "GR", "HU"},
    "NA": {"US", "CA", "MX"},
}


def _ur_request_sync(
    path: str,
    method: str = "GET",
    token: str | None = None,
    payload: dict[str, Any] | None = None,
    timeout: float = 15.0,
) -> dict[str, Any]:
    url = UR_API_BASE + path
    headers = {
        "Accept": "application/json",
        "User-Agent": "NaathFarm/1.0",
    }
    if token:
        headers["Authorization"] = f"Bearer {token.strip()}"
    data = None
    if payload is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(payload).encode("utf-8")

    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            return json.loads(raw) if raw.strip() else {}
    except urllib.error.HTTPError as exc:
        body = ""
        try:
            body = exc.read().decode("utf-8", errors="replace")[:300]
        except Exception:
            pass
        raise RuntimeError(f"URnetwork API HTTP {exc.code}: {body or exc.reason}")
    except Exception as exc:
        raise RuntimeError(f"URnetwork API error: {exc}")


async def ur_request(
    path: str,
    method: str = "GET",
    token: str | None = None,
    payload: dict[str, Any] | None = None,
    timeout: float = 15.0,
) -> dict[str, Any]:
    return await asyncio.to_thread(_ur_request_sync, path, method, token, payload, timeout)


async def exchange_auth_code_for_api_key(auth_code: str, name: str = "NaathFarm SmartProxy") -> str:
    """Exchange a 5-min ur.io auth code (from /app/account/settings) into a permanent urn_... API key."""
    login = await ur_request("/auth/code-login", method="POST", payload={"auth_code": auth_code.strip()})
    jwt = login.get("by_jwt") or login.get("token") or (login.get("network") or {}).get("by_jwt")
    if not jwt:
        err = (login.get("error") or {}).get("message") or str(login)[:180]
        raise RuntimeError(f"Gagal login auth code URnetwork: {err}")
    try:
        created = await ur_request("/account/api-key", method="POST", token=jwt, payload={"name": name})
        api_key = created.get("api_key") or created.get("key")
        if api_key:
            return str(api_key)
    except Exception:
        pass
    return str(jwt)


async def list_ur_proxies(token: str) -> list[dict[str, Any]]:
    """List existing hosted proxies from URnetwork (`GET /network/proxies` -> `clients`)."""
    data = await ur_request("/network/proxies", method="GET", token=token)
    raw_list = data.get("clients") or data.get("proxies") or data.get("items") or []
    result: list[dict[str, Any]] = []
    for item in raw_list:
        if not isinstance(item, dict):
            continue
        pcr = item.get("proxy_client") or item.get("proxy_config_result") or item
        https_url = pcr.get("https_proxy_url") or item.get("https_proxy_url") or ""
        socks_url = pcr.get("socks_proxy_url") or item.get("socks_proxy_url") or ""
        auth_tok = pcr.get("auth_token") or item.get("auth_token") or ""
        if socks_url and "@" not in socks_url and auth_tok:
            _, rest = socks_url.split("://", 1) if "://" in socks_url else ("socks5h", socks_url)
            socks_url = f"socks5h://{auth_tok}:x@{rest}"
        exit_info = item.get("exit") or pcr.get("exit") or {}
        country = (
            exit_info.get("country_code")
            or item.get("country_code")
            or item.get("country")
            or ""
        ).upper()
        proxy_id = str(
            item.get("client_id")
            or pcr.get("client_id")
            or pcr.get("proxy_id")
            or item.get("id")
            or ""
        )
        result.append(
            {
                "external_id": proxy_id,
                "name": item.get("device_name") or item.get("description") or f"UR-{country or 'AUTO'}",
                "https_url": https_url,
                "socks_url": socks_url,
                "country": country,
                "raw": item,
            }
        )
    return result


async def find_location_id(token: str, query: str, country_code: str = "") -> tuple[str | None, str]:
    """Resolve a country name/code to a URnetwork location_id (preferring location_type == 'country')."""
    data = await ur_request(
        "/network/find-provider-locations",
        method="POST",
        token=token,
        payload={"query": query},
    )
    locs = data.get("locations") or []
    wanted_cc = country_code.upper()
    # 1. Exact country-level match
    for loc in locs:
        if not isinstance(loc, dict):
            continue
        if loc.get("location_type") == "country" and loc.get("location_id"):
            cc = (loc.get("country_code") or "").upper()
            if not wanted_cc or cc == wanted_cc:
                return str(loc["location_id"]), cc or wanted_cc
    # 2. Any location matching country_code
    for loc in locs:
        if not isinstance(loc, dict):
            continue
        lid = loc.get("country_location_id") or loc.get("location_id")
        if lid:
            cc = (loc.get("country_code") or wanted_cc or query[:2]).upper()
            if not wanted_cc or cc == wanted_cc:
                return str(lid), cc
    return None, (wanted_cc or query[:2]).upper()


async def create_ur_proxy(
    token: str,
    country_query: str = "",
    protocol: str = "socks5h",
    residential_only: bool = True,
    unique_exit: bool = True,
    device_name: str = "NaathFarm-SmartProxy",
) -> dict[str, Any]:
    """Provision a new sticky URnetwork hosted proxy via POST /network/auth-client."""
    loc_obj: dict[str, Any] = {"best_available": True}
    resolved_cc = "AUTO"
    exit_loc_ids: list[str] = []

    if country_query and country_query.upper() not in ("AUTO", "BEST", "ANY"):
        match = next(
            (c for c in POPULAR_COUNTRIES if c["code"].upper() == country_query.upper() or c["name"].lower() == country_query.lower()),
            None,
        )
        q_str = match["query"] if match else country_query
        cc_hint = match["code"] if match else country_query[:2].upper()
        lid, cc = await find_location_id(token, q_str, country_code=cc_hint)
        if lid:
            loc_obj = {"location_id": lid}
            exit_loc_ids = [lid]
            resolved_cc = cc or cc_hint

    def _build_payload(use_residential: bool, use_unique: bool) -> dict[str, Any]:
        proxy_cfg: dict[str, Any] = {
            "initial_device_state": {
                "location": {
                    "connect_location_id": loc_obj,
                }
            },
        }
        if use_unique:
            proxy_cfg["unique_exit"] = True
            proxy_cfg["unique_exit_replace"] = "auto"
            if exit_loc_ids:
                proxy_cfg["exit_location_ids"] = exit_loc_ids
        if use_residential:
            proxy_cfg["exit_class"] = "residential"
        return {
            "description": device_name,
            "proxy_config": proxy_cfg,
        }

    res = await ur_request("/network/auth-client", method="POST", token=token, payload=_build_payload(residential_only, unique_exit))
    err_obj = res.get("error") if isinstance(res.get("error"), dict) else {}
    # Graceful fallback if a country has no residential-only supply
    if err_obj.get("no_residential_supply") and residential_only:
        res = await ur_request("/network/auth-client", method="POST", token=token, payload=_build_payload(False, unique_exit))
        err_obj = res.get("error") if isinstance(res.get("error"), dict) else {}
    if err_obj.get("no_unique_supply") and unique_exit:
        res = await ur_request("/network/auth-client", method="POST", token=token, payload=_build_payload(False, False))
        err_obj = res.get("error") if isinstance(res.get("error"), dict) else {}

    pcr = res.get("proxy_config_result") or {}
    https_url = pcr.get("https_proxy_url") or ""
    socks_url = pcr.get("socks_proxy_url") or ""
    auth_tok = pcr.get("auth_token") or ""
    if socks_url and "@" not in socks_url and auth_tok:
        _, rest = socks_url.split("://", 1) if "://" in socks_url else ("socks5h", socks_url)
        socks_url = f"socks5h://{auth_tok}:x@{rest}"

    chosen_url = socks_url if (protocol.startswith("socks") and socks_url) else (https_url or socks_url)
    if not chosen_url:
        err = err_obj.get("message") or str(res)[:220]
        raise RuntimeError(f"URnetwork gagal membuat proxy: {err}")

    exit_info = pcr.get("exit") or {}
    final_cc = (exit_info.get("country_code") or resolved_cc or "AUTO").upper()
    ext_id = str(res.get("client_id") or pcr.get("client_id") or pcr.get("proxy_id") or "")
    return {
        "external_id": ext_id,
        "url": chosen_url,
        "https_url": https_url,
        "socks_url": socks_url,
        "country": final_cc,
    }


async def rotate_ur_proxy_exit(token: str, external_id: str) -> dict[str, Any]:
    """Rotate exit IP of an existing unique-exit URnetwork proxy."""
    return await ur_request(
        "/network/proxy/rotate-exit",
        method="POST",
        token=token,
        payload={"client_id": external_id},
    )
