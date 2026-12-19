/**
 * Chop a Tree and Grow an Egg & Universal multi-game telemetry aggregation.
 */

import { parseLabeledMetric, parseMetricNumber } from "../format.js";

export function isChopTreeGame(game) {
  if (!game) return false;
  return Number(game.place_id || 0) === 86473586185495 || /chop.*tree/i.test(String(game.name || game.slug || ""));
}

export function getAccountPlaytimeCoins(acc) {
  if (!acc) return 0;
  const ex = acc.extra || {};
  const explicitKeys = ["playtime_coins", "playtimeCoins", "playtime_points", "playtimePoints", "p_coins", "pCoins", "p_points"];
  for (const k of explicitKeys) {
    if (ex[k] !== undefined && ex[k] !== null && ex[k] !== "") {
      const n = parseMetricNumber(ex[k]);
      return n > 0 ? Math.floor(n) : 0;
    }
  }
  const fallbackKeys = ["points", "p"];
  for (const k of fallbackKeys) {
    if (ex[k] !== undefined && ex[k] !== null) {
      const n = parseMetricNumber(ex[k]);
      if (n > 0) return Math.floor(n);
    }
  }
  for (const bag of [ex.currencies, ex.resources, ex.stats, ex.items]) {
    if (!bag || typeof bag !== "object" || Array.isArray(bag)) continue;
    for (const [k, v] of Object.entries(bag)) {
      if (/playtime[\s_-]?(?:coin|point|token|curr)|p[\s_-]?coin|p[\s_-]?point|^p$/i.test(String(k).trim())) {
        const n = parseMetricNumber(v);
        if (n > 0) return Math.floor(n);
      }
    }
  }
  for (const raw of [acc.primary_metric, acc.secondary_metric]) {
    const s = String(raw || "").trim();
    if (!s) continue;
    const p = parseLabeledMetric(s);
    if (p && p.hasNum && /playtime[\s_-]?(?:coin|point)|p[\s_-]?coin|p[\s_-]?point|^playtime$|^p$/i.test(p.label)) {
      return Math.floor(p.num);
    }
    const suffixMatch = s.match(/(?:^|\s)(\d[\d,]*(?:\.\d+)?\s*[KMB]?)\s*P\b/);
    if (suffixMatch) {
      const n = parseMetricNumber(suffixMatch[1]);
      if (n > 0) return Math.floor(n);
    }
  }
  return 0;
}

export function extractAccountUniversalHoldings(acc) {
  const ex = acc?.extra || {};
  const eggs = [];
  const items = [];
  const resources = [];

  const pushEntry = (target, kind, raw, fallbackRarity = "Common") => {
    if (!raw) return;
    if (typeof raw === "string") {
      target.push({ id: `${kind}_${raw.toLowerCase().replace(/\s+/g, "_")}`, name: raw, kind, rarity: fallbackRarity, count: 1 });
      return;
    }
    if (typeof raw === "object") {
      const name = String(raw.name || raw.label || raw.id || "Item");
      const mut = raw.mutation ? ` [${raw.mutation}]` : "";
      const fullName = `${name}${mut}`;
      const id = String(raw.id || fullName.toLowerCase().replace(/[^a-z0-9]+/g, "_"));
      const cnt = Math.max(1, Number(raw.count ?? raw.qty ?? raw.amount ?? 1));
      const rar = String(raw.rarity || raw.tier || fallbackRarity);
      target.push({ id, name: fullName, kind, rarity: rar, count: cnt });
    }
  };

  const pushMap = (target, kind, obj, classifyFn) => {
    if (!obj || typeof obj !== "object" || Array.isArray(obj)) return;
    for (const [k, v] of Object.entries(obj)) {
      const num = parseMetricNumber(v);
      if (num <= 0) continue;
      const dest = classifyFn ? classifyFn(k) : target;
      const rar = /divine|krampus|secret/i.test(k)
        ? "Secret"
        : /mythic|limited|choco|reindeer|rainbow|gold/i.test(k)
        ? "Mythic"
        : /egg|legend|mount|axe|christmas/i.test(k)
        ? "Legendary"
        : /epic|fruit|seed|potion|ticket|token/i.test(k)
        ? "Epic"
        : "Common";
      dest.push({
        id: `${kind}_${k.toLowerCase().replace(/[^a-z0-9]+/g, "_")}`,
        name: k,
        kind: dest === eggs ? "Egg / Pet" : dest === resources ? "Resource" : "Item",
        rarity: rar,
        count: num,
      });
    }
  };

  for (const x of Array.isArray(ex.eggs) ? ex.eggs : []) pushEntry(eggs, "Egg", x, "Legendary");
  for (const x of Array.isArray(ex.pets) ? ex.pets : []) pushEntry(eggs, "Pet", x, "Epic");
  for (const x of Array.isArray(ex.mounts) ? ex.mounts : []) pushEntry(eggs, "Mount", x, "Mythic");
  for (const x of Array.isArray(ex.fruits) ? ex.fruits : []) pushEntry(items, "Fruit", x, "Epic");
  for (const x of Array.isArray(ex.axes) ? ex.axes : []) pushEntry(items, "Axe", x, "Legendary");
  for (const x of Array.isArray(ex.tools) ? ex.tools : []) pushEntry(items, "Tool", x, "Rare");
  for (const x of Array.isArray(ex.inventory) ? ex.inventory : []) pushEntry(items, "Item", x, "Common");

  pushMap(items, "item", ex.items, (k) => (/egg|pet|mount|reindeer|krampus/i.test(k) ? eggs : items));
  pushMap(resources, "res", ex.currencies || ex.resources || ex.stats);

  // Also harvest top-level numeric extra keys relevant to Chop a Tree / Universal games
  // Skip playtime_coins here so the canonical normalization block below always emits it with Epic rarity
  const SKIP_KEYS = new Set(["playtime_coins", "playtimeCoins", "gems", "ore", "story", "best_wave", "wave", "level", "power", "mythic_plus", "gems_per_hour", "kills", "battles", "ts", "updated_at"]);
  for (const [k, v] of Object.entries(ex)) {
    if (SKIP_KEYS.has(k) || v === null || typeof v === "object") continue;
    const num = parseMetricNumber(v);
    if (num > 0) {
      const pretty = k.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
      const resId = `res_${pretty.toLowerCase().replace(/[^a-z0-9]+/g, "_")}`;
      if (!resources.some((r) => r.id === resId)) {
        resources.push({ id: resId, name: pretty, kind: "Resource", rarity: "Rare", count: num });
      }
    }
  }

  // Fallback: extract labeled numeric stats from primary_metric & secondary_metric when extra is sparse
  for (const raw of [acc.primary_metric, acc.secondary_metric]) {
    const parsed = parseLabeledMetric(raw);
    if (parsed && parsed.hasNum && parsed.num > 0 && parsed.label !== "Metric") {
      const isPcoin = /playtime|p[\s_-]?coin|p[\s_-]?point|^p$|^points?$/i.test(parsed.label);
      const normName = isPcoin ? "Playtime Coins (P)" : parsed.label;
      const resId = isPcoin ? "res_playtime_coins" : `res_${parsed.label.toLowerCase().replace(/[^a-z0-9]+/g, "_")}`;
      if (!resources.some((r) => r.id === resId)) {
        resources.push({
          id: resId,
          name: normName,
          kind: "Resource",
          rarity: isPcoin ? "Epic" : "Rare",
          count: parsed.num,
        });
      }
    }
  }

  // Normalize any Playtime Coins resource entry under a single canonical key
  const pCoins = getAccountPlaytimeCoins(acc);
  if (pCoins > 0) {
    for (let i = resources.length - 1; i >= 0; i--) {
      if (/playtime|p[\s_-]?coin|p[\s_-]?point|^p$|^points?$/i.test(resources[i].name) && resources[i].id !== "res_playtime_coins") {
        resources.splice(i, 1);
      }
    }
    if (!resources.some((r) => r.id === "res_playtime_coins")) {
      resources.unshift({
        id: "res_playtime_coins",
        name: "Playtime Coins (P)",
        kind: "Resource",
        rarity: "Epic",
        count: pCoins,
      });
    }
  }

  return { eggs, items, resources, playtimeCoins: pCoins, totalHeld: eggs.reduce((s, x) => s + x.count, 0) + items.reduce((s, x) => s + x.count, 0) };
}

export function buildUniversalTrackStats(scopedAccs, game) {
  let running = 0;
  let stopped = 0;
  let issues = 0;
  let uptimeSum = 0;
  let uptimeCnt = 0;

  let playtimeTotal = 0;
  let playtimeBest = 0;
  let playtimeBestAcc = "";

  const primaryLabelVotes = new Map();
  let primaryTotal = 0;
  let primaryBest = 0;
  let primaryBestAcc = "";

  const eggMap = new Map();
  const itemMap = new Map();
  const resMap = new Map();

  const holderSets = new WeakMap();
  const mergeEntry = (map, entry, accId) => {
    const key = `${entry.kind}:${entry.id}`;
    let row = map.get(key);
    if (!row) {
      row = { id: entry.id, name: entry.name, kind: entry.kind, rarity: entry.rarity || "Common", total: 0, accounts: 0, holders: [] };
      map.set(key, row);
    }
    row.total += Number(entry.count || 0);
    let hset = holderSets.get(row);
    if (!hset) {
      hset = new Set();
      holderSets.set(row, hset);
    }
    if (!hset.has(accId)) {
      hset.add(accId);
      row.holders.push(accId);
      row.accounts = row.holders.length;
    }
  };

  for (const a of scopedAccs) {
    if (a.status === "running") running++;
    else if (a.status === "issue") issues++;
    else stopped++;

    if (Number(a.uptime_sec || 0) > 0) {
      uptimeSum += Number(a.uptime_sec || 0);
      uptimeCnt++;
    }

    const pCoins = getAccountPlaytimeCoins(a);
    playtimeTotal += pCoins;
    if (pCoins > playtimeBest) {
      playtimeBest = pCoins;
      playtimeBestAcc = a.label || "";
    }

    const pm = parseLabeledMetric(a.primary_metric);
    const sm = parseLabeledMetric(a.secondary_metric);
    const isPmPcoin =
      pm &&
      (/playtime|p[\s_-]?coin|p[\s_-]?point|^p$|^points?$/i.test(pm.label) ||
        /\d[\d.,]*\s*[kmb]?\s*P\b/.test(String(a.primary_metric || "")));
    const cashMetric = isPmPcoin && sm && sm.hasNum ? sm : isPmPcoin ? null : pm;
    if (cashMetric && cashMetric.hasNum) {
      primaryTotal += cashMetric.num;
      if (cashMetric.num > primaryBest) {
        primaryBest = cashMetric.num;
        primaryBestAcc = a.label || "";
      }
      if (cashMetric.label && cashMetric.label !== "Metric") {
        primaryLabelVotes.set(cashMetric.label, (primaryLabelVotes.get(cashMetric.label) || 0) + 1);
      }
    }

    const h = extractAccountUniversalHoldings(a);
    for (const e of h.eggs) mergeEntry(eggMap, e, a.id);
    for (const it of h.items) mergeEntry(itemMap, it, a.id);
    for (const r of h.resources) mergeEntry(resMap, r, a.id);
  }

  let primaryLabel = isChopTreeGame(game) ? "Coins / Cash" : "Primary Metric";
  let topVote = 0;
  for (const [lbl, cnt] of primaryLabelVotes.entries()) {
    if (cnt > topVote) {
      topVote = cnt;
      primaryLabel = lbl;
    }
  }

  const sortByTotal = (arr) =>
    arr.sort((a, b) => {
      if (a.id === "res_playtime_coins") return -1;
      if (b.id === "res_playtime_coins") return 1;
      return b.total - a.total || a.name.localeCompare(b.name);
    });
  const eggs = sortByTotal(Array.from(eggMap.values()));
  const items = sortByTotal(Array.from(itemMap.values()));
  const resources = sortByTotal(Array.from(resMap.values()));
  const allItems = sortByTotal([...eggs, ...items, ...resources]);

  return {
    accounts: scopedAccs.length,
    running,
    stopped,
    issues,
    avgUptimeSec: uptimeCnt > 0 ? Math.round(uptimeSum / uptimeCnt) : 0,
    playtimeTotal,
    playtimeAvg: scopedAccs.length > 0 ? Math.round(playtimeTotal / scopedAccs.length) : 0,
    playtimeBest,
    playtimeBestAcc,
    playtimePerHour: running * 60,
    primaryLabel,
    primaryTotal,
    primaryBest,
    primaryBestAcc,
    eggs,
    eggsTotal: eggs.reduce((s, x) => s + x.total, 0),
    items,
    itemsTotal: items.reduce((s, x) => s + x.total, 0),
    resources,
    allItems,
  };
}
