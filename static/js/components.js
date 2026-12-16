/**
 * Shared UI helpers, status/issue badges, rarity/tier controls, and SVG badges.
 */

import { store, hooks } from "./state.js";
import { escHtml } from "./format.js";

export const ISSUE_HINT = {
  captcha: "Needs manual Captcha verification",
  facelock: "Account locked (Facelock / ID check)",
  "2fa": "2FA / Two-Step Verification required",
  banned: "Account moderated or banned",
  expired: "Cookie expired or invalid — re-import",
  proxy: "Proxy or network timeout — retry or check proxy",
  kicked: "Disconnected / kicked from server",
  server: "Target server full or private",
  error: "Session error — open Log for details",
};

export function getIssueMeta(a) {
  if (!a || a.status !== "issue") return null;
  const code = a.issue_code || "error";
  const label = a.issue_label || "Issue";
  const cls = code && code !== "error" ? `issue issue-${code}` : "issue";
  const hint = ISSUE_HINT[code] || ISSUE_HINT.error;
  return { code, label, cls, hint };
}

export function renderAccStatusBadge(a, withDot = false) {
  const errTitle = a.last_error ? ` title="${escHtml(a.last_error)}"` : "";
  const im = getIssueMeta(a);
  if (im) {
    return `<span class="status-badge ${escHtml(im.cls)}"${errTitle}>${withDot ? '<i class="dot dot-issue"></i>' : ""}${escHtml(im.label)}</span>`;
  }
  if (a.activity === "Cookie Valid" && a.status === "idle") {
    return `<span class="status-badge running"${errTitle}>${withDot ? '<i class="dot dot-running"></i>' : ""}Valid</span>`;
  }
  const dotCls =
    a.status === "running"
      ? "dot-running"
      : ["waiting", "joining"].includes(a.status)
      ? "dot-waiting"
      : "dot-idle";
  return `<span class="status-badge ${escHtml(a.status)}"${errTitle}>${withDot ? `<i class="dot ${dotCls}"></i>` : ""}${escHtml(a.status)}</span>`;
}

export function setTxt(id, val) {
  const el = document.getElementById(id);
  if (el) el.textContent = val;
}

export const ALL_TIERS = ["Divine", "Secret", "Mythic", "Legendary", "Epic", "Rare", "Uncommon", "Common"];

export const DEFAULT_TIERS = ["Divine", "Secret", "Mythic", "Legendary"];

export function loadVisibleTiers() {
  try {
    const raw = localStorage.getItem("nf_visible_tiers");
    if (raw) {
      const arr = JSON.parse(raw);
      if (Array.isArray(arr) && arr.length > 0) {
        return new Set(arr.filter((t) => ALL_TIERS.includes(t)));
      }
    }
  } catch (_) {}
  return new Set(DEFAULT_TIERS);
}

export function saveVisibleTiers() {
  try {
    localStorage.setItem("nf_visible_tiers", JSON.stringify([...store.visibleTiers]));
  } catch (_) {}
}

export function isTierVisible(rarity) {
  if (!rarity || rarity === "No rarity") return true;
  if (!ALL_TIERS.includes(rarity)) return true;
  return store.visibleTiers.has(rarity);
}

export function toggleVisibleTier(tier) {
  if (store.visibleTiers.has(tier)) {
    if (store.visibleTiers.size === 1) return; // keep at least one tier active
    store.visibleTiers.delete(tier);
  } else {
    store.visibleTiers.add(tier);
  }
  saveVisibleTiers();
  hooks.renderTrackStatsView();
}

export function applyTierPreset(preset) {
  if (preset === "mythic") store.visibleTiers = new Set(["Divine", "Secret", "Mythic"]);
  else if (preset === "legendary") store.visibleTiers = new Set(["Divine", "Secret", "Mythic", "Legendary"]);
  else if (preset === "epic") store.visibleTiers = new Set(["Divine", "Secret", "Mythic", "Legendary", "Epic"]);
  else store.visibleTiers = new Set(ALL_TIERS);
  saveVisibleTiers();
  hooks.renderTrackStatsView();
}

export function renderGwTierBar() {
  const chipsEl = document.getElementById("gwTierChips");
  const presetsEl = document.getElementById("gwTierPresets");
  const barEl = document.getElementById("gwTierBar");
  if (barEl) barEl.classList.toggle("hidden", store.gwTab === "progress" || store.gwTab === "auction");
  if (chipsEl) {
    const chipsHtml =
      `<span class="ws-tier-lbl">Tiers</span>` +
      ALL_TIERS.map((t) => {
        const active = store.visibleTiers.has(t);
        const col = RARITY_COLOR[t] || "#94a3b8";
        return `<button type="button" class="ws-tier-chip ${active ? "active" : ""}" style="--tier-c:${col};" onclick="toggleVisibleTier('${t}')"><i class="ws-rar-dot" style="background:${col};"></i>${t}</button>`;
      }).join("");
    patchHtmlKeepScroll(chipsEl, chipsHtml, "gwTierChips");
  }
  if (presetsEl) {
    const sameSet = (arr) => arr.length === store.visibleTiers.size && arr.every((x) => store.visibleTiers.has(x));
    const presets = [
      ["mythic", "Mythic+", ["Divine", "Secret", "Mythic"]],
      ["legendary", "Legendary+", ["Divine", "Secret", "Mythic", "Legendary"]],
      ["epic", "Epic+", ["Divine", "Secret", "Mythic", "Legendary", "Epic"]],
      ["all", "All", ALL_TIERS],
    ];
    const pHtml = presets
      .map(
        ([key, lbl, arr]) =>
          `<button type="button" class="ws-tier-preset ${sameSet(arr) ? "active" : ""}" onclick="applyTierPreset('${key}')">${lbl}</button>`
      )
      .join("");
    patchHtmlKeepScroll(presetsEl, pHtml, "gwTierPresets");
  }
}

export function patchHtmlKeepScroll(el, newHtml, cacheKey, innerScrollSelector = null) {
  if (!el) return;
  if (store._htmlCache[cacheKey] === newHtml) return;
  const prevWinY = window.scrollY;
  const prevWinX = window.scrollX;
  const wrap = el.closest?.(".table-wrap");
  const prevWrapTop = wrap ? wrap.scrollTop : 0;
  const prevWrapLeft = wrap ? wrap.scrollLeft : 0;
  const savedInner = [];
  if (innerScrollSelector) {
    el.querySelectorAll(innerScrollSelector).forEach((node, idx) => {
      savedInner.push({ idx, top: node.scrollTop, left: node.scrollLeft });
    });
  }
  store._htmlCache[cacheKey] = newHtml;
  el.innerHTML = newHtml;
  if (innerScrollSelector && savedInner.length > 0) {
    const nextNodes = el.querySelectorAll(innerScrollSelector);
    for (const s of savedInner) {
      const n = nextNodes[s.idx];
      if (n) {
        if (s.top > 0) n.scrollTop = s.top;
        if (s.left > 0) n.scrollLeft = s.left;
      }
    }
  }
  if (wrap) {
    if (prevWrapTop > 0) wrap.scrollTop = prevWrapTop;
    if (prevWrapLeft > 0) wrap.scrollLeft = prevWrapLeft;
  }
  if (window.scrollY !== prevWinY || window.scrollX !== prevWinX) {
    window.scrollTo(prevWinX, prevWinY);
  }
}

export const FOLDER_COLORS = [
  { value: "#10b981", label: "Emerald" },
  { value: "#06b6d4", label: "Cyan" },
  { value: "#3b82f6", label: "Blue" },
  { value: "#a855f7", label: "Violet" },
  { value: "#f59e0b", label: "Amber" },
  { value: "#f43f5e", label: "Rose" },
  { value: "#64748b", label: "Slate" },
];

export function folderIconSvg(color = "#10b981", size = 15) {
  return `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="${escHtml(color)}28" stroke="${escHtml(color)}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7z"/></svg>`;
}

export function renderColorSwatches(containerId, inputId, activeVal) {
  const box = document.getElementById(containerId);
  const inp = document.getElementById(inputId);
  const val = activeVal || "#10b981";
  if (inp) inp.value = val;
  if (!box) return;
  box.innerHTML = FOLDER_COLORS.map(
    (c) =>
      `<button type="button" class="nf-swatch ${c.value === val ? "active" : ""}" style="background:${c.value};" title="${c.label}" aria-label="${c.label}" onclick="pickColorSwatch('${containerId}','${inputId}','${c.value}')"></button>`
  ).join("");
}

export function pickColorSwatch(containerId, inputId, val) {
  renderColorSwatches(containerId, inputId, val);
}

export const PCOIN_SVG = `<svg class="pcoin-ico" width="16" height="16" viewBox="0 0 24 24" fill="none" aria-hidden="true"><circle cx="12" cy="12" r="10" fill="url(#pcoinGrad)" stroke="#d8b4fe" stroke-width="1.6"/><circle cx="12" cy="12" r="7.2" fill="none" stroke="rgba(255,255,255,0.28)" stroke-width="1"/><text x="12" y="16" text-anchor="middle" fill="#ffffff" font-family="Inter,system-ui,sans-serif" font-size="12" font-weight="800">P</text><defs><linearGradient id="pcoinGrad" x1="3" y1="3" x2="21" y2="21"><stop stop-color="#c084fc"/><stop offset="1" stop-color="#7c3aed"/></linearGradient></defs></svg>`;

export const RARITY_COLOR = {
  Divine: "#f43f5e",
  Secret: "#c084fc",
  Mythic: "#fb7185",
  Legendary: "#facc15",
  Epic: "#a855f7",
  Rare: "#38bdf8",
  Uncommon: "#34d399",
  Common: "#94a3b8",
  "No rarity": "#64748b",
};

export const ITEM_ICONS = {
  Ore: "🪨",
  Gems: "💎",
  "WB Bags": "🎒",
  "Guild Bags": "🎁",
  "Pet Eggs": "🥚",
  Pork: "🍖",
  Nori: "🍙",
  Egg: "🥚",
  Garlic: "🧄",
  Scallion: "🧅",
  Bamboo: "🎍",
  Tokens: "🪙",
  Rice: "🍚",
  Wheat: "🌾",
  Tuna: "🐟",
  Blossom: "🌸",
  Dragonmeat: "🥩",
  Flamepepper: "🌶️",
  Plum: "🍑",
};

export const GEM_SVG = `<svg width="14" height="14" viewBox="0 0 24 24" fill="none" style="vertical-align:-2px;"><path d="M6 4h12l4 5.5L12 21 2 9.5 6 4Z" fill="#38bdf8" stroke="#0c4a6e" stroke-width="1.6" stroke-linejoin="round"/><path d="M6 4l3 5.5L12 21l3-11.5L18 4M2 9.5h20" stroke="#bae6fd" stroke-width="1.2"/></svg>`;

export function itemIcon(name) {
  return ITEM_ICONS[name] || "📦";
}

export function rarClass(r) {
  return RARITY_COLOR[r] ? `rar-${r.replace(/\s+/g, "")}` : "rar-None";
}

export function rarDot(r) {
  const c = RARITY_COLOR[r] || "#64748b";
  return `<i class="ws-rar-dot" style="background:${c};"></i>`;
}
