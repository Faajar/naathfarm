"""Rolling TrackStats gains tracker and multi-account RPG telemetry aggregation."""

from __future__ import annotations

import time
from typing import Any

RARITY_ORDER = {
    "Divine": 0,
    "Secret": 1,
    "Mythic": 2,
    "Legendary": 3,
    "Epic": 4,
    "Rare": 5,
    "Uncommon": 6,
    "Common": 7,
    "No rarity": 8,
}

# Rolling TrackStats baseline history per account for 1h / 24h Gains & Gems/h
_TRACK_HISTORY: dict[int, list[tuple[float, int, int, int, int]]] = {}


def clear_track_history(account_id: int | None = None) -> None:
    """Clear rolling telemetry history for one account (or all accounts when `account_id` is None)."""
    if account_id is None:
        _TRACK_HISTORY.clear()
    else:
        _TRACK_HISTORY.pop(int(account_id), None)


def record_track_point(aid: int, gems: int, story: int, best_wave: int, mythic_plus: int) -> None:
    """Append a sampled telemetry point at most once every 30s, pruning entries older than 24h."""
    now = time.time()
    hist = _TRACK_HISTORY.setdefault(aid, [])
    if not hist or (now - hist[-1][0]) >= 30.0:
        hist.append((now, gems, story, best_wave, mythic_plus))
        cutoff = now - 86400.0
        while len(hist) > 2 and hist[0][0] < cutoff:
            hist.pop(0)


def compute_gain(
    aid: int,
    cur_gems: int,
    cur_story: int,
    cur_wave: int,
    cur_mythic: int,
    window_sec: float,
) -> tuple[int, int, int, int, float]:
    """Compute gross positive gem gains and progression deltas across a rolling time window."""
    hist = _TRACK_HISTORY.get(aid)
    if not hist:
        return 0, 0, 0, 0, 0.0
    now = time.time()
    target_ts = now - window_sec
    base = hist[0]
    for pt in hist:
        if pt[0] <= target_ts:
            base = pt
        else:
            break
    elapsed_h = max(1.0 / 3600.0, (now - base[0]) / 3600.0)
    gross_dg = 0
    prev_g = base[1]
    for pt in hist:
        if pt[0] > base[0]:
            if pt[1] > prev_g:
                gross_dg += pt[1] - prev_g
            prev_g = pt[1]
    if cur_gems > prev_g:
        gross_dg += cur_gems - prev_g
    dg = max(gross_dg, cur_gems - base[1], 0)
    ds = max(0, cur_story - base[2])
    dw = max(0, cur_wave - base[3])
    dm = max(0, cur_mythic - base[4])
    gph = dg / elapsed_h if (now - base[0]) >= 15.0 else 0.0
    return dg, ds, dw, dm, gph


def _acc_entry(
    bucket: dict[str, dict[str, Any]],
    key: str,
    name: str,
    rarity: str,
    kind: str,
    qty: int,
    aid: int,
) -> None:
    if qty <= 0:
        return
    row = bucket.get(key)
    if row is None:
        row = {
            "id": key,
            "name": name,
            "rarity": rarity,
            "kind": kind,
            "total": 0,
            "holders": [],
            "_holder_set": set(),
        }
        bucket[key] = row
    row["total"] += qty
    hset: set[int] = row["_holder_set"]
    if aid not in hset:
        hset.add(aid)
        row["holders"].append(aid)


def _finalize_bucket(bucket: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    out = [
        {
            "id": row["id"],
            "name": row["name"],
            "rarity": row["rarity"],
            "kind": row["kind"],
            "total": row["total"],
            "holders": row["holders"],
            "accounts": len(row["holders"]),
        }
        for row in bucket.values()
    ]
    out.sort(key=lambda x: (RARITY_ORDER.get(x["rarity"], 9), -x["total"], x["name"]))
    return out


def aggregate_trackstats(accounts: list[dict[str, Any]], running: int) -> dict[str, Any]:
    """Aggregate KPIs, rolling 1h/24h gains, and Game Windows catalogs across accounts."""
    total_gems = total_ore = total_kills = total_battles = total_power = total_mythic_plus = 0
    story_sum = story_cnt = best_story = 0
    best_wave_sum = best_wave_cnt = max_best_wave = 0
    level_sum = level_cnt = best_level = 0
    gain_1h = {"gems": 0, "story": 0, "wave": 0, "mythic": 0}
    gain_24h = {"gems": 0, "story": 0, "wave": 0, "mythic": 0}
    gph_sum = 0.0
    gph_cnt = 0
    best_gph = 0.0

    heroes_agg: dict[str, dict[str, Any]] = {}
    gear_agg: dict[str, dict[str, Any]] = {}
    pets_agg: dict[str, dict[str, Any]] = {}
    curr_agg: dict[str, dict[str, Any]] = {}
    rarity_holders: dict[str, set[int]] = {
        r: set() for r in ("Divine", "Secret", "Mythic", "Legendary", "Epic", "Rare")
    }

    for a in accounts:
        ex = a.get("extra") if isinstance(a.get("extra"), dict) else {}
        if not ex:
            continue
        aid = a["id"]
        gems_v = max(0, int(ex.get("gems") or 0))
        ore_v = max(0, int(ex.get("ore") or 0))
        kills_v = max(0, int(ex.get("kills") or 0))
        battles_v = max(0, int(ex.get("battles") or 0))
        power_v = max(0, int(ex.get("power") or 0))
        wave_v = max(0, int(ex.get("best_wave") or ex.get("wave") or 0))
        story_v = max(0, int(ex.get("story") or 0))
        lvl_v = max(0, int(ex.get("level") or 0))
        mythic_v = max(0, int(ex.get("mythic_plus") or 0))

        record_track_point(aid, gems_v, story_v, wave_v, mythic_v)
        g1 = compute_gain(aid, gems_v, story_v, wave_v, mythic_v, 3600.0)
        g24 = compute_gain(aid, gems_v, story_v, wave_v, mythic_v, 86400.0)
        gain_1h["gems"] += g1[0]
        gain_1h["story"] += g1[1]
        gain_1h["wave"] += g1[2]
        gain_1h["mythic"] += g1[3]
        gain_24h["gems"] += g24[0]
        gain_24h["story"] += g24[1]
        gain_24h["wave"] += g24[2]
        gain_24h["mythic"] += g24[3]

        acc_gph = int(ex.get("gems_per_hour") or 0)
        if acc_gph <= 0 and g1[4] > 0:
            acc_gph = round(g1[4])
            ex["gems_per_hour"] = acc_gph
        if acc_gph > 0:
            gph_sum += acc_gph
            gph_cnt += 1
            best_gph = max(best_gph, acc_gph)

        total_gems += gems_v
        total_ore += ore_v
        total_kills += kills_v
        total_battles += battles_v
        total_power += power_v
        total_mythic_plus += mythic_v
        if story_v > 0:
            story_sum += story_v
            story_cnt += 1
            best_story = max(best_story, story_v)
        if wave_v > 0:
            best_wave_sum += wave_v
            best_wave_cnt += 1
            max_best_wave = max(max_best_wave, wave_v)
        if lvl_v > 0:
            level_sum += lvl_v
            level_cnt += 1
            best_level = max(best_level, lvl_v)

        if gems_v > 0:
            _acc_entry(curr_agg, "currency:gems", "Gems", "No rarity", "Currency", gems_v, aid)

        for h in ex.get("heroes") or []:
            if not isinstance(h, dict):
                continue
            hid = str(h.get("id") or h.get("name") or "")
            hname = str(h.get("name") or hid)
            hrar = str(h.get("rarity") or "Rare")
            hcnt = int(h.get("count") or 1)
            if hid:
                _acc_entry(heroes_agg, f"hero:{hid}", hname, hrar, "Hero", hcnt, aid)
                if hrar in rarity_holders:
                    rarity_holders[hrar].add(aid)

        for g in ex.get("gear") or []:
            if not isinstance(g, dict):
                continue
            gid = str(g.get("id") or g.get("name") or "")
            gname = str(g.get("name") or gid)
            grar = str(g.get("rarity") or "Legendary")
            gcnt = int(g.get("count") or 1)
            if gid:
                _acc_entry(gear_agg, f"gear:{gid}", gname, grar, "Gear", gcnt, aid)

        for p in ex.get("pets") or []:
            if not isinstance(p, dict):
                continue
            pid = str(p.get("id") or p.get("name") or "")
            pname = str(p.get("name") or pid)
            prar = str(p.get("rarity") or "Epic")
            pcnt = int(p.get("count") or 1)
            if pid:
                _acc_entry(pets_agg, f"pet:{pid}", pname, prar, "Pet", pcnt, aid)

        it_map = ex.get("items")
        if isinstance(it_map, dict):
            for k, v in it_map.items():
                try:
                    iv = int(v)
                except (TypeError, ValueError):
                    continue
                if iv > 0:
                    _acc_entry(curr_agg, f"item:{k.lower()}", str(k), "No rarity", "Currency", iv, aid)

    heroes_list = _finalize_bucket(heroes_agg)
    gear_list = _finalize_bucket(gear_agg)
    pets_list = _finalize_bucket(pets_agg)
    curr_list = _finalize_bucket(curr_agg)
    all_items = sorted(
        heroes_list + gear_list + pets_list + curr_list,
        key=lambda x: (-x["total"], x["name"]),
    )
    acc_denom = max(1, len(accounts))
    rarity_dist = [
        {
            "rarity": r,
            "accounts": len(rarity_holders[r]),
            "pct": round(len(rarity_holders[r]) * 100.0 / acc_denom),
        }
        for r in ("Divine", "Secret", "Mythic", "Legendary", "Epic", "Rare")
        if len(rarity_holders[r]) > 0 or r in ("Secret", "Mythic", "Legendary", "Epic", "Rare")
    ]

    return {
        "accounts": len(accounts),
        "running": running,
        "total_gems": total_gems,
        "total_ore": total_ore,
        "total_kills": total_kills,
        "total_battles": total_battles,
        "total_power": total_power,
        "total_mythic_plus": total_mythic_plus,
        "avg_story": round(story_sum / story_cnt) if story_cnt > 0 else 0,
        "best_story": best_story,
        "avg_best_wave": round(best_wave_sum / best_wave_cnt, 1) if best_wave_cnt > 0 else 0,
        "max_best_wave": max_best_wave,
        "avg_level": round(level_sum / level_cnt, 1) if level_cnt > 0 else 0,
        "best_level": best_level,
        "gems_per_hour": round(gph_sum / gph_cnt) if gph_cnt > 0 else 0,
        "best_gems_per_hour": round(best_gph),
        "gains": {"1h": gain_1h, "24h": gain_24h},
        "heroes": heroes_list,
        "heroes_held_total": sum(h["total"] for h in heroes_list),
        "gear": gear_list,
        "pets": pets_list,
        "currencies": curr_list,
        "rarity_dist": rarity_dist,
        "all_items": all_items,
        "items": [{"name": c["name"], "total": c["total"], "holders": c["accounts"]} for c in curr_list],
    }
