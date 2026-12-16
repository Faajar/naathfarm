/**
 * Anime Pixel Legends (APL) sprite manifest, RPG emblems, GPH tracking, and TrackStats aggregation.
 */

import { store, hooks } from "../state.js";
import { escHtml } from "../format.js";
import { ALL_TIERS, RARITY_COLOR, rarDot } from "../components.js";

export async function loadAplSpriteManifest() {
  try {
    const res = await fetch("/static/apl_sprites/manifest.json?v=20261215w");
    if (!res.ok) return;
    const data = await res.json();
    store.aplSpriteManifest = {
      heroes: new Set((data.heroes || []).map((s) => String(s).toLowerCase())),
      gears: new Set((data.gears || []).map((s) => String(s).toLowerCase())),
      pets: new Set((data.pets || []).map((s) => String(s).toLowerCase())),
      loaded: true,
    };
    if (typeof hooks.renderTrackStatsView === "function" && store.state) {
      hooks.renderTrackStatsView();
    }
  } catch {
    // fallback silently to SVG emblems
  }
}

export function getAplSpriteUrl(id, kind, evo = false) {
  const key = String(id || "").toLowerCase().trim();
  if (!key) return null;
  if (kind === "Hero") {
    if (evo && store.aplSpriteManifest.heroes.has(`${key}_evo`)) return `/static/apl_sprites/heroes/${encodeURIComponent(key)}_evo.png`;
    if (store.aplSpriteManifest.heroes.has(key)) return `/static/apl_sprites/heroes/${encodeURIComponent(key)}.png`;
  } else if (kind === "Gear") {
    if (store.aplSpriteManifest.gears.has(key)) return `/static/apl_sprites/gears/${encodeURIComponent(key)}.png`;
  } else if (kind === "Pet") {
    if (store.aplSpriteManifest.pets.has(key)) return `/static/apl_sprites/pets/${encodeURIComponent(key)}.png`;
  }
  return null;
}

export function renderAplSprite(id, name, kind, rarity, evo = false) {
  const url = getAplSpriteUrl(id, kind, evo);
  if (url) {
    return `<img class="ws-sprite-img" src="${url}" alt="${escHtml(name || id)}" loading="lazy" decoding="async" />`;
  }
  return rpgEmblemSvg(name, kind, rarity);
}

export function renderAplPillIcon(id, kind, rarity, evo = false) {
  const url = getAplSpriteUrl(id, kind, evo);
  if (url) {
    return `<img class="ws-pill-sprite" src="${url}" alt="" loading="lazy" decoding="async" />`;
  }
  return rarDot(rarity);
}

export function rpgEmblemSvg(name, kind, rarity) {
  const low = String(name || "").toLowerCase();
  const accent = RARITY_COLOR[rarity] || "#38bdf8";
  if (kind === "Currency") {
    if (low === "gems") {
      return `<svg width="30" height="30" viewBox="0 0 24 24" fill="none"><path d="M6 4h12l4 5.5L12 21 2 9.5 6 4Z" fill="#38bdf8" stroke="#0c4a6e" stroke-width="1.5"/><path d="M6 4l3 5.5L12 21l3-11.5L18 4M2 9.5h20" stroke="#e0f2fe" stroke-width="1.2"/></svg>`;
    }
    if (low === "ore") {
      return `<svg width="30" height="30" viewBox="0 0 24 24" fill="none"><polygon points="12,2 20,8 17,20 7,20 4,8" fill="#64748b" stroke="#0f172a" stroke-width="1.5"/><polygon points="12,5 17,9 15,17 9,17 7,9" fill="#f59e0b"/><path d="M12 5v12M7 9l10 0" stroke="#fef3c7" stroke-width="1.2"/></svg>`;
    }
    if (low.includes("bag")) {
      return `<svg width="30" height="30" viewBox="0 0 24 24" fill="none"><path d="M8 7l2-3h4l2 3" stroke="#fde047" stroke-width="1.8" stroke-linecap="round"/><path d="M5 10c0-2 2-3 7-3s7 1 7 3l1 7a4 4 0 0 1-4 4H8a4 4 0 0 1-4-4l1-7Z" fill="#b45309" stroke="#1e1033" stroke-width="1.5"/><circle cx="12" cy="14" r="2.2" fill="#fde047"/></svg>`;
    }
    if (low.includes("token") || low.includes("coin") || low.includes("gold")) {
      return `<svg width="30" height="30" viewBox="0 0 24 24" fill="none"><circle cx="12" cy="12" r="9" fill="#facc15" stroke="#713f12" stroke-width="1.6"/><circle cx="12" cy="12" r="6" fill="#eab308" stroke="#fef08a" stroke-width="1.2"/><path d="M12 8v8M9.5 10.5L12 8l2.5 2.5" stroke="#fff" stroke-width="1.5" stroke-linecap="round"/></svg>`;
    }
    if (low.includes("egg")) {
      return `<svg width="30" height="30" viewBox="0 0 24 24" fill="none"><path d="M12 3C8.2 3 5.5 9 5.5 14a6.5 6.5 0 0 0 13 0C18.5 9 15.8 3 12 3Z" fill="#fef3c7" stroke="#451a03" stroke-width="1.5"/><circle cx="9.5" cy="12" r="1.7" fill="#a855f7"/><circle cx="14.5" cy="14.5" r="1.8" fill="#38bdf8"/></svg>`;
    }
    return `<svg width="30" height="30" viewBox="0 0 24 24" fill="none"><path d="M4 11h16a8 8 0 0 1-16 0Z" fill="#f97316" stroke="#1e1033" stroke-width="1.5"/><path d="M7 11c0-3 2.5-5 5-5s5 2 5 5" fill="#fef3c7"/><path d="M8 19h8" stroke="#fde047" stroke-width="2" stroke-linecap="round"/></svg>`;
  }
  if (kind === "Gear") {
    if (low.includes("katana") || low.includes("blade") || low.includes("sword")) {
      return `<svg width="30" height="30" viewBox="0 0 24 24" fill="none"><path d="M19 4L8 15" stroke="#e2e8f0" stroke-width="2.6" stroke-linecap="round"/><path d="M19 4l-2 5-6 6" stroke="${accent}" stroke-width="1.2"/><path d="M6.5 13.5l4 4M7 16l-3 3" stroke="#facc15" stroke-width="2.2" stroke-linecap="round"/></svg>`;
    }
    if (low.includes("gun") || low.includes("cannon")) {
      return `<svg width="30" height="30" viewBox="0 0 24 24" fill="none"><rect x="4" y="8" width="15" height="6" rx="2" fill="#cbd5e1" stroke="#0f172a" stroke-width="1.5"/><path d="M19 9.5h2.5v3H19M8 14l-1.5 5H10l1.5-5" fill="${accent}" stroke="#0f172a" stroke-width="1.3"/></svg>`;
    }
    if (low.includes("shroud") || low.includes("core") || low.includes("helm") || low.includes("armor")) {
      return `<svg width="30" height="30" viewBox="0 0 24 24" fill="none"><path d="M12 3l7 3v5c0 5-3 8.5-7 10-4-1.5-7-5-7-10V6l7-3Z" fill="${accent}" stroke="#0f172a" stroke-width="1.5"/><circle cx="12" cy="11" r="3" fill="#fff" opacity="0.85"/></svg>`;
    }
    return `<svg width="30" height="30" viewBox="0 0 24 24" fill="none"><path d="M12 3l3 6 6 1-4.5 4 1.2 6L12 17l-5.7 3 1.2-6L3 10l6-1 3-6Z" fill="${accent}" stroke="#0f172a" stroke-width="1.4"/></svg>`;
  }
  // Hero / Pet stylized RPG anime silhouette crest (deterministic variant per name)
  let h = 0;
  for (let i = 0; i < low.length; i++) h = (h * 31 + low.charCodeAt(i)) >>> 0;
  const variant = h % 4;
  if (low.includes("moon") || low.includes("shadow") || variant === 0) {
    return `<svg width="32" height="32" viewBox="0 0 24 24" fill="none"><circle cx="12" cy="12" r="9" fill="${accent}" fill-opacity="0.22"/><path d="M15.5 5.5A7 7 0 1 0 18.5 16a5.6 5.6 0 1 1-3-10.5Z" fill="#fef08a" stroke="#1e1033" stroke-width="1.3"/><circle cx="15" cy="9" r="1.4" fill="#fff"/></svg>`;
  }
  if (low.includes("flame") || low.includes("fire") || low.includes("dragon") || variant === 1) {
    return `<svg width="32" height="32" viewBox="0 0 24 24" fill="none"><path d="M12 3c3 3.5 6 6.2 6 10.2A6 6 0 1 1 6 13.2C6 10 8 7.5 9.5 6c0 2 1 3 2 3.5-.5-2.5-.5-4.5.5-6.5Z" fill="${accent}" stroke="#1e1033" stroke-width="1.3"/><path d="M12 11c1.8 1.8 2.8 3.2 2.8 5a2.8 2.8 0 1 1-5.6 0c0-1.5 1-2.8 2.8-5Z" fill="#fef08a"/></svg>`;
  }
  if (low.includes("shield") || low.includes("knight") || low.includes("paladin") || low.includes("hero") || variant === 2) {
    return `<svg width="32" height="32" viewBox="0 0 24 24" fill="none"><path d="M12 3l7.5 3v5.5c0 5-3.2 8.2-7.5 9.5-4.3-1.3-7.5-4.5-7.5-9.5V6L12 3Z" fill="${accent}" stroke="#1e1033" stroke-width="1.4"/><path d="M12 7v9M8.5 10.5h7" stroke="#fef08a" stroke-width="2" stroke-linecap="round"/></svg>`;
  }
  return `<svg width="32" height="32" viewBox="0 0 24 24" fill="none"><path d="M4 17l2.5-9 5.5 4 5.5-4L20 17H4Z" fill="${accent}" stroke="#1e1033" stroke-width="1.4" stroke-linejoin="round"/><circle cx="6.5" cy="7" r="1.4" fill="#fde047"/><circle cx="12" cy="5.5" r="1.6" fill="#fde047"/><circle cx="17.5" cy="7" r="1.4" fill="#fde047"/></svg>`;
}

export function updateLiveGphTracker(accounts) {
  const now = Date.now() / 1000;
  const winCut = now - 900; // 15-min rolling window
  for (const a of accounts || []) {
    const ex = a.extra || {};
    const gems = Number(ex.gems || 0);
    if (!a.id) continue;
    let tr = store.liveGphTracker.get(a.id);
    if (!tr) {
      tr = { startAt: now, lastGems: gems, samples: [] };
      store.liveGphTracker.set(a.id, tr);
    } else {
      const dg = gems - tr.lastGems;
      if (dg > 0) tr.samples.push({ t: now, d: dg });
      tr.lastGems = gems;
      while (tr.samples.length > 0 && tr.samples[0].t < winCut) tr.samples.shift();
    }
  }
}

export function getAccountGph(a) {
  if (!a) return 0;
  const ex = a.extra || {};
  const reported = Math.floor(Number(ex.gems_per_hour || 0));
  if (reported > 0) return reported;
  const tr = store.liveGphTracker.get(a.id);
  if (!tr || tr.samples.length === 0) return 0;
  const now = Date.now() / 1000;
  const elapsed = Math.min(900, Math.max(15, now - tr.startAt));
  let sum = 0;
  for (const s of tr.samples) sum += s.d;
  return sum > 0 ? Math.floor((sum * 3600) / elapsed) : 0;
}

export function buildScopedTrackStats(scopedAccs, rawTs, useRawGains) {
  updateLiveGphTracker(scopedAccs);
  const n = scopedAccs.length;
  let running = 0, totalGems = 0, totalOre = 0, totalMythic = 0;
  let sumStory = 0, bestStory = 0, sumWave = 0, maxWave = 0, sumLv = 0, bestLv = 0;
  let totalPower = 0, bestPower = 0;
  let totalGph = 0, bestGph = 0;

  const heroMap = new Map();
  const gearMap = new Map();
  const petMap = new Map();
  const currMap = new Map();
  const eqHeroMap = new Map();
  const eqGearMap = new Map();
  const unopenedMap = new Map();
  const auctionListings = [];
  const rarHolders = {};
  const addItem = (map, kind, id, name, rarity, qty, accId) => {
    const cnt = Number(qty || 0);
    if (cnt <= 0) return;
    const key = `${kind}:${id}`;
    let row = map.get(key);
    if (!row) {
      row = { id: String(id), name: String(name || id), kind, rarity: String(rarity || "No rarity"), total: 0, accounts: 0, holders: [] };
      map.set(key, row);
    }
    row.total += cnt;
    if (!row.holders.includes(accId)) {
      row.holders.push(accId);
      row.accounts = row.holders.length;
    }
  };

  for (const a of scopedAccs) {
    if (a.status === "running") running++;
    const ex = a.extra || {};
    const gems = Number(ex.gems || 0);
    const ore = Number(ex.ore || 0);
    const story = Number(ex.story || 0);
    const bw = Number(ex.best_wave || ex.wave || 0);
    const lv = Number(ex.level || 0);
    const pwr = Number(ex.power || 0);
    const mplus = Number(ex.mythic_plus || 0);
    const gph = getAccountGph(a);

    totalGems += gems;
    totalOre += ore;
    totalMythic += mplus;
    sumStory += story;
    if (story > bestStory) bestStory = story;
    sumWave += bw;
    if (bw > maxWave) maxWave = bw;
    sumLv += lv;
    if (lv > bestLv) bestLv = lv;
    totalPower += pwr;
    if (pwr > bestPower) bestPower = pwr;
    totalGph += gph;
    if (gph > bestGph) bestGph = gph;

    if (gems > 0) addItem(currMap, "Currency", "curr_gems", "Gems", "Rare", gems, a.id);
    if (ore > 0) addItem(currMap, "Currency", "curr_ore", "Ore", "Rare", ore, a.id);
    for (const [ik, iv] of Object.entries(ex.items || {})) {
      if (ik.toLowerCase() === "ore") continue;
      const lowIk = ik.toLowerCase();
      const itemRar = /egg|mythic|secret|divine|wb bag|world boss/i.test(lowIk)
        ? "Legendary"
        : /token|key|scroll|ticket|potion|shard|crystal/i.test(lowIk)
        ? "Epic"
        : "Common";
      addItem(currMap, "Currency", `item_${lowIk.replace(/\s+/g, "_")}`, ik, itemRar, iv, a.id);
    }

    for (const h of ex.heroes || []) {
      const r = h.rarity || "Rare";
      addItem(heroMap, "Hero", h.id || h.name, h.name || h.id, r, h.count || 1, a.id);
      if (!rarHolders[r]) rarHolders[r] = new Set();
      rarHolders[r].add(a.id);
    }
    for (const g of ex.gear || []) {
      addItem(gearMap, "Gear", g.id || g.name, g.name || g.id, g.rarity || "Legendary", g.count || 1, a.id);
    }
    for (const p of ex.pets || []) {
      addItem(petMap, "Pet", p.id || p.name, p.name || p.id, p.rarity || "Common", p.count || 1, a.id);
    }
    for (const eh of ex.equipped_heroes || []) {
      const id = String(eh.id || eh.name || "");
      if (!id) continue;
      let row = eqHeroMap.get(id);
      if (!row) {
        row = { id, name: String(eh.name || id), kind: "Hero", rarity: String(eh.rarity || "Rare"), total: 0, accounts: 0, holders: [], usages: [], maxLv: 0, sumLv: 0 };
        eqHeroMap.set(id, row);
      }
      const ulv = Number(eh.lv || 1);
      row.total += 1;
      row.sumLv += ulv;
      if (ulv > row.maxLv) row.maxLv = ulv;
      if (!row.holders.includes(a.id)) {
        row.holders.push(a.id);
        row.accounts = row.holders.length;
      }
      row.usages.push({
        accId: a.id,
        label: a.label,
        group_name: a.group_name || "-",
        status: a.status,
        accLv: lv,
        accPower: pwr,
        activity: a.activity || a.status || "-",
        lv: ulv,
        evo: Boolean(eh.evo),
      });
    }
    for (const eg of ex.equipped_gear || []) {
      const id = String(eg.id || eg.name || "");
      if (!id) continue;
      let row = eqGearMap.get(id);
      if (!row) {
        row = { id, name: String(eg.name || id), kind: "Gear", rarity: String(eg.rarity || "Epic"), total: 0, accounts: 0, holders: [], usages: [], maxLv: 0, minLv: 999 };
        eqGearMap.set(id, row);
      }
      const glv = Math.max(0, Number(eg.lv || 0));
      row.total += 1;
      if (glv > row.maxLv) row.maxLv = glv;
      if (glv < row.minLv) row.minLv = glv;
      if (!row.holders.includes(a.id)) {
        row.holders.push(a.id);
        row.accounts = row.holders.length;
      }
      row.usages.push({
        accId: a.id,
        label: a.label,
        group_name: a.group_name || "-",
        status: a.status,
        accLv: lv,
        accPower: pwr,
        activity: a.activity || a.status || "-",
        lv: glv,
        hero: String(eg.hero || "-"),
        grade: String(eg.grade || ""),
      });
    }
    for (const uu of ex.unopened_units || []) {
      const id = String(uu.id || uu.name || "");
      const cnt = Math.max(1, Number(uu.count || 1));
      if (!id) continue;
      let row = unopenedMap.get(id);
      if (!row) {
        row = { id, name: String(uu.name || id), kind: "Hero", rarity: String(uu.rarity || "Secret"), total: 0, accounts: 0, holders: [], usages: [] };
        unopenedMap.set(id, row);
      }
      row.total += cnt;
      if (!row.holders.includes(a.id)) {
        row.holders.push(a.id);
        row.accounts = row.holders.length;
      }
      row.usages.push({
        accId: a.id,
        label: a.label,
        group_name: a.group_name || "-",
        status: a.status,
        accLv: lv,
        accPower: pwr,
        activity: a.activity || a.status || "-",
        count: cnt,
        lv: cnt,
      });
    }
    for (const al of ex.auction_listings || []) {
      auctionListings.push({
        id: String(al.id || ""),
        item_id: String(al.item_id || al.id || ""),
        name: String(al.name || al.item_id || "Item"),
        kind: String(al.kind || "Item"),
        rarity: String(al.rarity || "Mythic"),
        qty: Math.max(1, Number(al.qty || 1)),
        lv: Math.max(0, Number(al.lv || 0)),
        start: Number(al.start || 0),
        cur: Number(al.cur || 0),
        bids: Number(al.bids || 0),
        buyout: Number(al.buyout || 0),
        exp: Number(al.exp || 0),
        st: String(al.st || "open"),
        accId: a.id,
        accLabel: a.label,
        group_name: a.group_name || "-",
        accStatus: a.status,
      });
    }
  }

  const sortByRarTotal = (a, b) => {
    const ra = ALL_TIERS.indexOf(a.rarity);
    const rb = ALL_TIERS.indexOf(b.rarity);
    if (ra !== rb) return (ra < 0 ? 99 : ra) - (rb < 0 ? 99 : rb);
    return (b.total || 0) - (a.total || 0);
  };
  const heroes = [...heroMap.values()].sort(sortByRarTotal);
  const gear = [...gearMap.values()].sort(sortByRarTotal);
  const pets = [...petMap.values()].sort(sortByRarTotal);
  const currencies = [...currMap.values()].sort((a, b) => (b.total || 0) - (a.total || 0));
  const equipped_heroes = [...eqHeroMap.values()]
    .map((r) => ({ ...r, avgLv: r.total > 0 ? Math.round(r.sumLv / r.total) : 1 }))
    .sort(sortByRarTotal);
  const equipped_gear = [...eqGearMap.values()]
    .map((r) => ({ ...r, minLv: r.minLv === 999 ? 0 : r.minLv }))
    .sort((a, b) => {
      const ra = ALL_TIERS.indexOf(a.rarity);
      const rb = ALL_TIERS.indexOf(b.rarity);
      if (ra !== rb) return (ra < 0 ? 99 : ra) - (rb < 0 ? 99 : rb);
      if (b.maxLv !== a.maxLv) return b.maxLv - a.maxLv;
      return b.total - a.total;
    });
  const unopened_units = [...unopenedMap.values()].sort(sortByRarTotal);
  auctionListings.sort((a, b) => {
    if (b.bids !== a.bids) return b.bids - a.bids;
    if (a.exp !== b.exp) return (a.exp || 9e15) - (b.exp || 9e15);
    return (b.cur || b.start) - (a.cur || a.start);
  });
  const all_items = [...heroes, ...gear, ...pets, ...currencies];
  const denom = Math.max(1, n);
  const rarity_dist = ALL_TIERS.map((r) => {
    const cnt = rarHolders[r] ? rarHolders[r].size : 0;
    return { rarity: r, accounts: cnt, pct: Math.round((cnt / denom) * 100) };
  });

  return {
    accounts: n,
    running,
    total_gems: totalGems,
    total_ore: totalOre,
    avg_story: n > 0 ? Math.round((sumStory / n) * 10) / 10 : 0,
    best_story: bestStory,
    avg_best_wave: n > 0 ? Math.round((sumWave / n) * 10) / 10 : 0,
    max_best_wave: maxWave,
    avg_level: n > 0 ? Math.round((sumLv / n) * 10) / 10 : 0,
    best_level: bestLv,
    total_power: totalPower,
    avg_power: n > 0 ? Math.round(totalPower / n) : 0,
    best_power: bestPower,
    total_mythic_plus: totalMythic,
    gems_per_hour: totalGph,
    best_gems_per_hour: bestGph,
    heroes,
    gear,
    pets,
    currencies,
    equipped_heroes,
    equipped_gear,
    unopened_units,
    auction_listings: auctionListings,
    all_items,
    rarity_dist,
    gains: useRawGains && rawTs?.gains ? rawTs.gains : { "1h": { gems: 0, story: 0, wave: 0, mythic: 0 }, "24h": { gems: 0, story: 0, wave: 0, mythic: 0 } },
  };
}
