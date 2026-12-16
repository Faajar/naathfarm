let state = null;
let statusFilter = "all";
let selectedScriptId = null;
let selectedProfileId = null;
let activeConsoleAccountId = null;
let consolePollTimer = null;
let ws = null;
let gsSection = "general";
let gsDraft = null;
let tsGainWin = "24h";
let gwTab = "heroes"; // "heroes" | "bag" | "pets" | "progress"
let uniTab = "overview"; // "overview" | "eggs" | "items" | "resources"
let tsTableMode = "accounts"; // "accounts" | "items"
let gwSelectedItem = null; // { id, name, rarity, kind, total, accounts, holders }
let uniSelectedItem = null;
let lastUniversalStats = null;
let _lastTsSchemaMode = null;
let tsRarityFilter = null;
let tsHolderFilterIds = null; // Set<number> | null
let lastScopedAccounts = [];
let lastScopedFolderLabel = "All Folders";
let avgBreakdownMetric = "power"; // "level" | "power" | "story" | "wave"
let eqUsageSelection = null; // { kind: "hero" | "gear", id: string } | null
let resultsSubTab = "trackstats"; // "performance" | "trackstats"
let selectedVaultId = null; // null = All Vaults
let selectedGameId = null; // null = first game (Anime Pixel Legends)
let isOwner = false;
let currentUser = null;
let authTab = "login"; // "login" | "register"
let adminGames = [];
let adminUsers = [];
let adminKeys = [];
let proxySubTab = "smart"; // "smart" | "custom"
let vaultSelectedCountries = new Set();
let accStatusFilter = "all"; // "all" | "running" | "valid" | "issue" | "spare"
let accIssueCodeFilter = null; // null | "captcha" | "facelock" | "2fa" | "banned" | "expired" | "proxy" | "kicked" | "server" | "error"

const ISSUE_HINT = {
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

function getIssueMeta(a) {
  if (!a || a.status !== "issue") return null;
  const code = a.issue_code || "error";
  const label = a.issue_label || "Issue";
  const cls = code && code !== "error" ? `issue issue-${code}` : "issue";
  const hint = ISSUE_HINT[code] || ISSUE_HINT.error;
  return { code, label, cls, hint };
}

function renderAccStatusBadge(a, withDot = false) {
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

function setAccIssueFilter(code) {
  accIssueCodeFilter = accIssueCodeFilter === code ? null : code;
  if (accIssueCodeFilter) {
    accStatusFilter = "issue";
    document.querySelectorAll("#accStatusFilterPills .pill").forEach((b) => {
      b.classList.toggle("active", b.dataset.accfilter === "issue");
    });
  }
  renderVault();
}

function setTxt(id, val) {
  const el = document.getElementById(id);
  if (el) el.textContent = val;
}

const ALL_TIERS = ["Divine", "Secret", "Mythic", "Legendary", "Epic", "Rare", "Uncommon", "Common"];
const DEFAULT_TIERS = ["Divine", "Secret", "Mythic", "Legendary"];
const _htmlCache = {};

function loadVisibleTiers() {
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

let visibleTiers = loadVisibleTiers();

function saveVisibleTiers() {
  try {
    localStorage.setItem("nf_visible_tiers", JSON.stringify([...visibleTiers]));
  } catch (_) {}
}

function isTierVisible(rarity) {
  if (!rarity || rarity === "No rarity") return true;
  if (!ALL_TIERS.includes(rarity)) return true;
  return visibleTiers.has(rarity);
}

function toggleVisibleTier(tier) {
  if (visibleTiers.has(tier)) {
    if (visibleTiers.size === 1) return; // keep at least one tier active
    visibleTiers.delete(tier);
  } else {
    visibleTiers.add(tier);
  }
  saveVisibleTiers();
  renderTrackStatsView();
}

function applyTierPreset(preset) {
  if (preset === "mythic") visibleTiers = new Set(["Divine", "Secret", "Mythic"]);
  else if (preset === "legendary") visibleTiers = new Set(["Divine", "Secret", "Mythic", "Legendary"]);
  else if (preset === "epic") visibleTiers = new Set(["Divine", "Secret", "Mythic", "Legendary", "Epic"]);
  else visibleTiers = new Set(ALL_TIERS);
  saveVisibleTiers();
  renderTrackStatsView();
}

function renderGwTierBar() {
  const chipsEl = document.getElementById("gwTierChips");
  const presetsEl = document.getElementById("gwTierPresets");
  const barEl = document.getElementById("gwTierBar");
  if (barEl) barEl.classList.toggle("hidden", gwTab === "progress" || gwTab === "auction");
  if (chipsEl) {
    const chipsHtml =
      `<span class="ws-tier-lbl">Tiers</span>` +
      ALL_TIERS.map((t) => {
        const active = visibleTiers.has(t);
        const col = RARITY_COLOR[t] || "#94a3b8";
        return `<button type="button" class="ws-tier-chip ${active ? "active" : ""}" style="--tier-c:${col};" onclick="toggleVisibleTier('${t}')"><i class="ws-rar-dot" style="background:${col};"></i>${t}</button>`;
      }).join("");
    patchHtmlKeepScroll(chipsEl, chipsHtml, "gwTierChips");
  }
  if (presetsEl) {
    const sameSet = (arr) => arr.length === visibleTiers.size && arr.every((x) => visibleTiers.has(x));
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

function patchHtmlKeepScroll(el, newHtml, cacheKey, innerScrollSelector = null) {
  if (!el) return;
  if (_htmlCache[cacheKey] === newHtml) return;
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
  _htmlCache[cacheKey] = newHtml;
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

const FOLDER_COLORS = [
  { value: "#10b981", label: "Emerald" },
  { value: "#06b6d4", label: "Cyan" },
  { value: "#3b82f6", label: "Blue" },
  { value: "#a855f7", label: "Violet" },
  { value: "#f59e0b", label: "Amber" },
  { value: "#f43f5e", label: "Rose" },
  { value: "#64748b", label: "Slate" },
];

function folderIconSvg(color = "#10b981", size = 15) {
  return `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="${escHtml(color)}28" stroke="${escHtml(color)}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7z"/></svg>`;
}

function renderColorSwatches(containerId, inputId, activeVal) {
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

function pickColorSwatch(containerId, inputId, val) {
  renderColorSwatches(containerId, inputId, val);
}

const VIEW_BREADCRUMBS = {
  overview: ["Home", "Fleet"],
  trackstats: ["Results", "Track stats"],
  gamesettings: ["Settings", "Game Settings"],
  accounts: ["Workspace", "Accounts"],
  proxies: ["Network", "Proxies"],
  trade: ["Automation", "Auto-Trade"],
  scripts: ["Owner", "Scripts"],
  profiles: ["Owner", "Profiles"],
  "admin-games": ["Owner", "Game Catalog"],
  "admin-users": ["Owner", "Users"],
};

function switchMainView(viewName) {
  const btn = document.querySelector(`.nav-tab[data-view="${viewName}"]`);
  if (btn) btn.click();
}

function updateBreadcrumb(viewName) {
  const el = document.getElementById("topBreadcrumb");
  if (!el) return;
  let [root, cur] = VIEW_BREADCRUMBS[viewName] || ["NaathFarm", viewName];
  if (viewName === "trackstats" && resultsSubTab === "performance") {
    cur = "Performance";
  }
  el.innerHTML = `<span class="ws-bc-root">${escHtml(root)}</span><span class="ws-bc-sep">›</span><strong class="ws-bc-cur">${escHtml(cur)}</strong>`;
}

function switchResultsSub(sub) {
  resultsSubTab = sub;
  document.getElementById("btnResPerf")?.classList.toggle("active", sub === "performance");
  document.getElementById("btnResTrack")?.classList.toggle("active", sub === "trackstats");
  document.getElementById("resSubPerf")?.classList.toggle("hidden", sub !== "performance");
  document.getElementById("resSubTrack")?.classList.toggle("hidden", sub !== "trackstats");
  updateBreadcrumb("trackstats");
  renderTrackStatsView();
}

function jumpToVault(vaultId) {
  selectedVaultId = vaultId;
  switchMainView("accounts");
  renderVault();
}

function selectGameTrack(gameId) {
  selectedGameId = gameId;
  tsHolderFilterIds = null;
  tsRarityFilter = null;
  gwSelectedItem = null;
  uniSelectedItem = null;
  delete _htmlCache["gwBody"];
  delete _htmlCache["uniPanelBody"];
  renderTrackStatsView();
}

const PCOIN_SVG = `<svg class="pcoin-ico" width="16" height="16" viewBox="0 0 24 24" fill="none" aria-hidden="true"><circle cx="12" cy="12" r="10" fill="url(#pcoinGrad)" stroke="#d8b4fe" stroke-width="1.6"/><circle cx="12" cy="12" r="7.2" fill="none" stroke="rgba(255,255,255,0.28)" stroke-width="1"/><text x="12" y="16" text-anchor="middle" fill="#ffffff" font-family="Inter,system-ui,sans-serif" font-size="12" font-weight="800">P</text><defs><linearGradient id="pcoinGrad" x1="3" y1="3" x2="21" y2="21"><stop stop-color="#c084fc"/><stop offset="1" stop-color="#7c3aed"/></linearGradient></defs></svg>`;

function isChopTreeGame(game) {
  if (!game) return false;
  return Number(game.place_id || 0) === 86473586185495 || /chop.*tree/i.test(String(game.name || game.slug || ""));
}

function getAccountPlaytimeCoins(acc) {
  if (!acc) return 0;
  const ex = acc.extra || {};
  const directKeys = ["playtime_coins", "playtimeCoins", "playtime_points", "playtime", "p_coins", "pCoins", "points", "p_points", "p"];
  for (const k of directKeys) {
    if (ex[k] !== undefined && ex[k] !== null) {
      const n = parseMetricNumber(ex[k]);
      if (n > 0) return Math.floor(n);
    }
  }
  for (const bag of [ex.currencies, ex.resources, ex.stats, ex.items]) {
    if (!bag || typeof bag !== "object" || Array.isArray(bag)) continue;
    for (const [k, v] of Object.entries(bag)) {
      if (/playtime|p[\s_-]?coin|p[\s_-]?point|^p$|^points?$/i.test(String(k).trim())) {
        const n = parseMetricNumber(v);
        if (n > 0) return Math.floor(n);
      }
    }
  }
  for (const raw of [acc.primary_metric, acc.secondary_metric]) {
    const s = String(raw || "").trim();
    if (!s) continue;
    const p = parseLabeledMetric(s);
    if (p && p.hasNum && /playtime|p[\s_-]?coin|p[\s_-]?point|^p$|^points?$/i.test(p.label)) {
      return Math.floor(p.num);
    }
    const suffixMatch = s.match(/(?:^|\s)(\d[\d,]*(?:\.\d+)?\s*[kmb]?)\s*P\b/);
    if (suffixMatch) {
      const n = parseMetricNumber(suffixMatch[1]);
      if (n > 0) return Math.floor(n);
    }
  }
  return 0;
}

function onUniKpi2Click() {
  const games = state?.games || [];
  const activeGame = games.find((g) => g.id === selectedGameId) || games[0];
  setTsSort(isChopTreeGame(activeGame) ? "playtime" : "primary");
}

function onUniKpi3Click() {
  const games = state?.games || [];
  const activeGame = games.find((g) => g.id === selectedGameId) || games[0];
  if (isChopTreeGame(activeGame)) setTsSort("primary");
  else switchUniTab("eggs");
}

function parseMetricNumber(val) {
  if (typeof val === "number" && Number.isFinite(val)) return val;
  const s = String(val || "").replace(/,/g, "").trim();
  if (!s) return 0;
  const m = s.match(/(-?\d+(?:\.\d+)?)\s*([kmbqKtMBQ])?/);
  if (!m) return 0;
  let n = parseFloat(m[1]);
  if (!Number.isFinite(n)) return 0;
  const suf = (m[2] || "").toLowerCase();
  if (suf === "k") n *= 1e3;
  else if (suf === "m") n *= 1e6;
  else if (suf === "b") n *= 1e9;
  else if (suf === "t") n *= 1e12;
  else if (suf === "q") n *= 1e15;
  return n;
}

function parseLabeledMetric(raw) {
  const s = String(raw || "").trim();
  if (!s || s === "-" || /^waiting/i.test(s) || /^joined/i.test(s) || /^loading/i.test(s)) return null;
  const idx = s.indexOf(":");
  if (idx > 0 && idx < 28) {
    const label = s.slice(0, idx).trim();
    const valStr = s.slice(idx + 1).trim();
    const num = parseMetricNumber(valStr);
    return { label, rawVal: valStr, num, hasNum: /\d/.test(valStr) };
  }
  const num = parseMetricNumber(s);
  return { label: "Metric", rawVal: s, num, hasNum: /\d/.test(s) };
}

function switchUniTab(tab) {
  uniTab = tab;
  delete _htmlCache["uniPanelBody"];
  document.querySelectorAll("#uniTabBar .uni-tab-btn").forEach((b) => {
    b.classList.toggle("active", b.dataset.unitab === tab);
  });
  renderTrackStatsView();
}

function filterAccountsByUniItem(itemId, itemKind = null) {
  const pool = lastUniversalStats?.allItems || [];
  const found =
    (itemKind ? pool.find((x) => x.id === itemId && x.kind === itemKind) : null) ||
    pool.find((x) => x.id === itemId);
  if (!found) return;
  uniSelectedItem = found;
  gwSelectedItem = null;
  tsHolderFilterIds = new Set(found.holders || []);
  tsRarityFilter = null;
  switchTsTableMode("accounts");
  document.getElementById("tsTableSection")?.scrollIntoView({ behavior: "smooth" });
}

function startSelectedGameFolder() {
  const folderVal = document.getElementById("tsFolderFilter")?.value || "ALL";
  const games = state?.games || [];
  const activeGame = games.find((g) => g.id === selectedGameId) || games[0];
  const gameVaults = (state?.vaults || []).filter((v) => activeGame && v.game_id === activeGame.id);
  const target =
    folderVal !== "ALL"
      ? gameVaults.find((v) => String(v.id) === String(folderVal))
      : gameVaults[0];
  if (!target) return showToast("Belum ada folder untuk game ini.", true);
  startVaultFleet(target.id);
}

function toggleVaultProxyFields() {
  const mode = document.getElementById("vaultProxyModeSelect")?.value || "smart";
  document.getElementById("vaultProxyGroupWrap")?.classList.toggle("hidden", mode !== "custom");
  document.getElementById("vaultProxyCountriesWrap")?.classList.toggle("hidden", mode !== "countries");
  if (mode === "countries") renderVaultCountryPicker();
}

function toggleVaultCountry(code) {
  const cc = String(code || "").toUpperCase();
  if (vaultSelectedCountries.has(cc)) vaultSelectedCountries.delete(cc);
  else vaultSelectedCountries.add(cc);
  renderVaultCountryPicker();
}

function renderVaultCountryPicker() {
  const box = document.getElementById("vaultCountryPicker");
  if (!box) return;
  const countries = state?.smartproxy?.countries || [];
  box.innerHTML = countries
    .map((c) => {
      const sel = vaultSelectedCountries.has(c.code);
      return `<button type="button" class="nf-cc-chip ${sel ? "selected" : ""}" onclick="toggleVaultCountry('${escHtml(c.code)}')">
        <span class="mono">${escHtml(c.code)}</span>
        <span>${escHtml(c.name)}</span>
        <span class="nf-load-pill ${escHtml(c.status.toLowerCase())}" style="padding:1px 5px;font-size:9.5px;">${escHtml(c.status)}</span>
      </button>`;
    })
    .join("");
}

function openVaultModal(vaultId = null) {
  const games = state?.games || [];
  const gSel = document.getElementById("vaultGameSelect");
  if (gSel) {
    gSel.innerHTML = games
      .map((g) => `<option value="${g.id}">${escHtml(g.name)}${g.place_id ? ` (${g.place_id})` : ""}</option>`)
      .join("");
  }
  const existing = vaultId ? (state?.vaults || []).find((v) => v.id === vaultId) : null;
  document.getElementById("vaultModalTitle").textContent = existing ? `Edit Folder: ${existing.name}` : "New Folder";
  document.getElementById("vaultEditId").value = existing ? String(existing.id) : "";
  document.getElementById("vaultNameInput").value = existing ? existing.name : "";
  document.getElementById("vaultNotesInput").value = existing ? existing.notes || "" : "";
  if (existing && existing.game_id && gSel) gSel.value = String(existing.game_id);
  else if (selectedGameId && gSel) gSel.value = String(selectedGameId);
  renderColorSwatches("vaultColorSwatches", "vaultColorSelect", existing ? existing.color || "#10b981" : "#10b981");
  const pmSel = document.getElementById("vaultProxyModeSelect");
  if (pmSel) pmSel.value = existing ? existing.proxy_mode || "smart" : "smart";
  const pgInp = document.getElementById("vaultProxyGroupInput");
  if (pgInp) pgInp.value = existing ? existing.proxy_group || "Default" : "Default";
  vaultSelectedCountries = new Set((existing?.proxy_countries || []).map((x) => String(x).toUpperCase()));
  toggleVaultProxyFields();
  document.getElementById("vaultModal").classList.remove("hidden");
}

function closeVaultModal() {
  document.getElementById("vaultModal").classList.add("hidden");
}

function openImportAccountsModal() {
  const vaults = state?.vaults || [];
  const impSel = document.getElementById("importVaultSelect");
  if (impSel) {
    impSel.innerHTML = vaults
      .map((v) => `<option value="${v.id}">${escHtml(v.name)} — ${escHtml(v.game_name)}</option>`)
      .join("");
    if (selectedVaultId !== null && vaults.some((v) => v.id === selectedVaultId)) {
      impSel.value = String(selectedVaultId);
    }
  }
  updateImportLineCount();
  document.getElementById("importAccountsModal")?.classList.remove("hidden");
  setTimeout(() => document.getElementById("bulkCookiesInput")?.focus(), 40);
}

function closeImportAccountsModal() {
  document.getElementById("importAccountsModal")?.classList.add("hidden");
}

function clearImportTextarea() {
  const ta = document.getElementById("bulkCookiesInput");
  if (ta) ta.value = "";
  const fi = document.getElementById("importTxtInput");
  if (fi) fi.value = "";
  const badge = document.getElementById("importTxtBadge");
  if (badge) {
    badge.textContent = "";
    badge.classList.add("hidden");
  }
  updateImportLineCount();
}

async function handleImportTxtFiles(fileList) {
  const files = Array.from(fileList || []).filter((f) => f && (f.name.toLowerCase().endsWith(".txt") || (f.type || "").startsWith("text/")));
  if (files.length === 0) {
    showToast("Pilih file .txt terlebih dahulu.", true);
    return;
  }
  const ta = document.getElementById("bulkCookiesInput");
  if (!ta) return;
  const chunks = [];
  let loadedLines = 0;
  for (const f of files) {
    try {
      const txt = await f.text();
      const cleaned = txt.replace(/\r\n/g, "\n").replace(/\r/g, "\n").trim();
      if (cleaned) {
        chunks.push(cleaned);
        loadedLines += cleaned.split("\n").map((l) => l.trim()).filter((l) => l && !l.startsWith("#")).length;
      }
    } catch (_) {}
  }
  if (chunks.length === 0) {
    showToast("File .txt kosong atau tidak ada baris valid.", true);
    return;
  }
  const existing = ta.value.trim();
  ta.value = existing ? `${existing}\n${chunks.join("\n")}` : chunks.join("\n");
  updateImportLineCount();
  const badge = document.getElementById("importTxtBadge");
  if (badge) {
    const label = files.length === 1 ? files[0].name : `${files.length} files`;
    badge.textContent = `${label} (+${loadedLines})`;
    badge.classList.remove("hidden");
  }
  const fi = document.getElementById("importTxtInput");
  if (fi) fi.value = "";
  showToast(`Loaded ${loadedLines} line(s) from ${files.length === 1 ? files[0].name : `${files.length} .txt files`}.`);
}

function handleImportTxtDrop(event) {
  event.preventDefault();
  document.getElementById("importTxtDropzone")?.classList.remove("drag-over");
  if (event.dataTransfer?.files?.length) {
    handleImportTxtFiles(event.dataTransfer.files);
  }
}

let copyCookieFormat = "usn_pw_cookie";
const copySelectedIds = new Set();

function openCopyCookiesModal(preselectIds = null) {
  const modal = document.getElementById("copyCookiesModal");
  if (!modal) return;
  const vaults = state?.vaults || [];
  const fSel = document.getElementById("copyFolderFilter");
  if (fSel) {
    fSel.innerHTML =
      `<option value="ALL">All Folders (${(state?.accounts || []).length})</option>` +
      vaults
        .map((v) => {
          const cnt = (state?.accounts || []).filter((a) => a.vault_id === v.id).length;
          return `<option value="${v.id}">${escHtml(v.name)} (${cnt})</option>`;
        })
        .join("");
    if (Array.isArray(preselectIds) && preselectIds.length > 0) {
      fSel.value = "ALL";
    } else if (selectedVaultId !== null && vaults.some((v) => v.id === selectedVaultId)) {
      fSel.value = String(selectedVaultId);
    } else {
      fSel.value = "ALL";
    }
  }
  const searchEl = document.getElementById("copySearchInput");
  if (searchEl) searchEl.value = "";

  copySelectedIds.clear();
  const allIdSet = new Set((state?.accounts || []).map((a) => Number(a.id)));
  if (Array.isArray(preselectIds) && preselectIds.length > 0) {
    for (const id of preselectIds) {
      if (allIdSet.has(Number(id))) copySelectedIds.add(Number(id));
    }
  } else if (selectedAccountIds.size > 0) {
    for (const id of selectedAccountIds) {
      if (allIdSet.has(Number(id))) copySelectedIds.add(Number(id));
    }
  }

  setCopyCookieFormat(copyCookieFormat);
  renderCopyCookiesList();
  modal.classList.remove("hidden");
}

function closeCopyCookiesModal() {
  document.getElementById("copyCookiesModal")?.classList.add("hidden");
}

function setCopyCookieFormat(fmt) {
  copyCookieFormat = fmt === "cookie" ? "cookie" : "usn_pw_cookie";
  document.querySelectorAll("#copyFormatPicker .nf-copy-fmt-card").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.fmt === copyCookieFormat);
  });
  updateCopyCookieSummary();
}

function getVisibleCopyAccounts() {
  const all = state?.accounts || [];
  const fv = document.getElementById("copyFolderFilter")?.value || "ALL";
  const q = (document.getElementById("copySearchInput")?.value || "").toLowerCase().trim();
  return all.filter((a) => {
    if (fv !== "ALL" && String(a.vault_id || "") !== String(fv)) return false;
    if (q && !`${a.label} ${a.group_name} ${a.status}`.toLowerCase().includes(q)) return false;
    return true;
  });
}

function updateCopyCookieSummary() {
  const all = state?.accounts || [];
  const chosen = all.filter((a) => copySelectedIds.has(Number(a.id)));
  const cnt = chosen.length;
  setTxt("copySelectedSummary", `${cnt} account${cnt === 1 ? "" : "s"} selected`);
  const copyBtn = document.getElementById("btnCopyCookiesRun");
  const dlBtn = document.getElementById("btnDownloadCookiesTxt");
  if (copyBtn) copyBtn.disabled = cnt === 0;
  if (dlBtn) dlBtn.disabled = cnt === 0;

  const notice = document.getElementById("copyPwNotice");
  if (notice) {
    if (copyCookieFormat === "usn_pw_cookie") {
      const noPw = chosen.filter((a) => !a.has_password).length;
      if (cnt > 0 && noPw > 0) {
        notice.textContent = `Catatan: ${noPw}/${cnt} akun terpilih di-import tanpa password (akan terformat usn::cookie). Import baru dengan usn:pw:cookie otomatis menyimpan password terenkripsi.`;
      } else {
        notice.textContent = "Format baris: username:password:cookie";
      }
    } else {
      notice.textContent = "Format baris: hanya .ROBLOSECURITY cookie";
    }
  }
}

function toggleCopyAccountId(aid, checked) {
  const id = Number(aid);
  if (checked) copySelectedIds.add(id);
  else copySelectedIds.delete(id);
  const row = document.querySelector(`#copyCookiesList .nf-copy-row[data-aid="${id}"]`);
  if (row) row.classList.toggle("selected", checked);
  updateCopyCookieSummary();
}

function copyCookiesSelectVisible(selectAll) {
  const vis = getVisibleCopyAccounts();
  for (const a of vis) {
    if (selectAll) copySelectedIds.add(Number(a.id));
    else copySelectedIds.delete(Number(a.id));
  }
  renderCopyCookiesList();
}

function renderCopyCookiesList() {
  const box = document.getElementById("copyCookiesList");
  if (!box) return;
  const vis = getVisibleCopyAccounts();
  if (vis.length === 0) {
    box.innerHTML = `<div class="muted-xs" style="text-align:center;padding:24px 12px;">Tidak ada akun yang cocok.</div>`;
    updateCopyCookieSummary();
    return;
  }
  box.innerHTML = vis
    .map((a) => {
      const checked = copySelectedIds.has(Number(a.id));
      return `
        <label class="nf-copy-row ${checked ? "selected" : ""}" data-aid="${a.id}">
          <input type="checkbox" class="nf-sel-cb" ${checked ? "checked" : ""} onchange="toggleCopyAccountId(${a.id}, this.checked)" />
          <div class="nf-copy-row-main">
            <strong class="mono">${escHtml(a.label)}</strong>
            <span class="muted-xs">${escHtml(a.vault_name || a.group_name)}</span>
          </div>
          <div class="nf-copy-row-badges">
            ${a.has_password ? `<span class="nf-pw-pill mono" title="Password tersimpan terenkripsi">pw</span>` : ""}
            ${renderAccStatusBadge(a, false)}
          </div>
        </label>`;
    })
    .join("");
  updateCopyCookieSummary();
}

async function copyTextToClipboard(text) {
  if (navigator.clipboard && window.isSecureContext) {
    try {
      await navigator.clipboard.writeText(text);
      return true;
    } catch (_) {}
  }
  const ta = document.createElement("textarea");
  ta.value = text;
  ta.setAttribute("readonly", "");
  ta.style.position = "fixed";
  ta.style.top = "-9999px";
  ta.style.left = "-9999px";
  document.body.appendChild(ta);
  ta.select();
  ta.setSelectionRange(0, text.length);
  let ok = false;
  try {
    ok = document.execCommand("copy");
  } catch (_) {
    ok = false;
  }
  document.body.removeChild(ta);
  return ok;
}

async function executeCopyCookies(mode = "copy") {
  const ids = [...copySelectedIds];
  if (ids.length === 0) return showToast("Pilih minimal 1 akun dulu.", true);
  const copyBtn = document.getElementById("btnCopyCookiesRun");
  const dlBtn = document.getElementById("btnDownloadCookiesTxt");
  if (copyBtn) copyBtn.disabled = true;
  if (dlBtn) dlBtn.disabled = true;
  try {
    const res = await api("/api/accounts/export-cookies", {
      method: "POST",
      body: JSON.stringify({ account_ids: ids, format: copyCookieFormat }),
    });
    const fmtLabel = res.format === "usn_pw_cookie" ? "usn:pw:cookie" : "cookie";
    if (mode === "download") {
      const blob = new Blob([res.text + "\n"], { type: "text/plain;charset=utf-8" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `naathfarm_${res.format === "usn_pw_cookie" ? "usn_pw_cookie" : "cookies"}_${res.count}.txt`;
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      URL.revokeObjectURL(url);
      showToast(`Downloaded ${res.count} account(s) (${fmtLabel}).`);
      closeCopyCookiesModal();
    } else {
      const copied = await copyTextToClipboard(res.text);
      if (!copied) {
        showToast("Gagal akses clipboard browser — coba pakai Download .txt.", true);
        return;
      }
      const pwWarn =
        res.format === "usn_pw_cookie" && res.missing_password > 0
          ? ` (${res.missing_password} tanpa pw tersimpan)`
          : "";
      showToast(`Copied ${res.count} account(s) [${fmtLabel}]${pwWarn}.`);
      closeCopyCookiesModal();
    }
  } catch (err) {
    showToast(err.message || "Gagal export cookie.", true);
  } finally {
    updateCopyCookieSummary();
  }
}

function updateImportLineCount() {
  const txt = document.getElementById("bulkCookiesInput")?.value || "";
  const lines = txt.split("\n").map((l) => l.trim()).filter((l) => l && !l.startsWith("#"));
  const el = document.getElementById("importLineCount");
  if (el) el.textContent = `${lines.length} ${lines.length === 1 ? "line" : "lines"}`;
}

async function saveVaultForm() {
  const editId = document.getElementById("vaultEditId").value;
  const name = document.getElementById("vaultNameInput").value.trim();
  const game_id = Number(document.getElementById("vaultGameSelect").value) || null;
  const color = document.getElementById("vaultColorSelect").value || "#10b981";
  const proxy_mode = document.getElementById("vaultProxyModeSelect")?.value || "smart";
  const proxy_group = document.getElementById("vaultProxyGroupInput")?.value.trim() || "Default";
  const proxy_countries = [...vaultSelectedCountries];
  const notes = document.getElementById("vaultNotesInput").value.trim();
  if (!name) return showToast("Folder name is required.", true);
  try {
    if (editId) {
      await api(`/api/vaults/${editId}`, {
        method: "PUT",
        body: JSON.stringify({ name, game_id, color, proxy_mode, proxy_group, proxy_countries, notes }),
      });
      showToast(`Folder '${name}' updated.`);
    } else {
      const res = await api("/api/vaults", {
        method: "POST",
        body: JSON.stringify({ name, game_id, color, proxy_mode, proxy_group, proxy_countries, notes }),
      });
      selectedVaultId = res.id;
      showToast(`Folder '${name}' created.`);
    }
    closeVaultModal();
    await refreshOnce();
  } catch (err) {
    showToast(err.message, true);
  }
}

async function deleteVaultById(vaultId) {
  const v = (state?.vaults || []).find((x) => x.id === vaultId);
  if (!v) return;
  if (!confirm(`Delete folder '${v.name}'? Its accounts will move to your main folder.`)) return;
  try {
    await api(`/api/vaults/${vaultId}`, { method: "DELETE" });
    if (selectedVaultId === vaultId) selectedVaultId = null;
    showToast(`Folder '${v.name}' deleted.`);
    await refreshOnce();
  } catch (err) {
    showToast(err.message, true);
  }
}

async function startVaultFleet(vaultId) {
  const v = (state?.vaults || []).find((x) => x.id === vaultId);
  const g = v ? (state?.games || []).find((x) => x.id === v.game_id) : null;
  const profId =
    (g && g.default_profile_id) ||
    Number(document.getElementById("launchProfileSelect")?.value) ||
    state?.profiles?.[0]?.id;
  if (!profId) return showToast("No launch profile available.", true);
  try {
    const res = await api("/api/fleet/start", {
      method: "POST",
      body: JSON.stringify({ profile_id: profId, vault_id: vaultId, target: "local" }),
    });
    showToast(`Started ${res.queued} accounts in '${v?.name || vaultId}'.`);
  } catch (err) {
    showToast(err.message, true);
  }
}

async function moveAccountVault(accountId, newVaultId) {
  try {
    await api(`/api/accounts/${accountId}`, {
      method: "PATCH",
      body: JSON.stringify({ vault_id: Number(newVaultId) }),
    });
    showToast("Moved account to folder.");
    await refreshOnce();
  } catch (err) {
    showToast(err.message, true);
  }
}

function fmtExpiry(ts) {
  if (!ts) return "No expiry";
  const diff = ts - Date.now() / 1000;
  if (diff <= 0) return "Expired";
  const days = Math.floor(diff / 86400);
  const hrs = Math.floor((diff % 86400) / 3600);
  if (days > 0) return `${days}d ${hrs}h left`;
  return `${Math.max(1, hrs)}h left`;
}

function showAuthOverlay(needsSetup) {
  document.body.classList.add("nf-auth-locked");
  document.getElementById("authOverlay")?.classList.remove("hidden");
  document.getElementById("authSetupBox")?.classList.toggle("hidden", !needsSetup);
  document.getElementById("authNormalBox")?.classList.toggle("hidden", needsSetup);
  const sub = document.getElementById("authBrandSub");
  if (sub) sub.textContent = needsSetup ? "Initial Owner Account Setup" : "Sign in to your NaathFarm workspace";
}

function hideAuthOverlay() {
  document.body.classList.remove("nf-auth-locked");
  document.getElementById("authOverlay")?.classList.add("hidden");
}

function switchAuthTab(tab) {
  authTab = tab;
  const isReg = tab === "register";
  document.getElementById("btnAuthTabLogin")?.classList.toggle("active", !isReg);
  document.getElementById("btnAuthTabRegister")?.classList.toggle("active", isReg);
  document.getElementById("authEmailFieldWrap")?.classList.toggle("hidden", !isReg);
  document.getElementById("authKeyFieldWrap")?.classList.toggle("hidden", !isReg);
  const lbl = document.getElementById("authUserLabel");
  if (lbl) lbl.textContent = isReg ? "Username" : "Username or Gmail";
  const uInp = document.getElementById("authUsername");
  if (uInp) uInp.placeholder = isReg ? "Choose a username" : "Enter username or Gmail";
  const pInp = document.getElementById("authPassword");
  if (pInp) pInp.autocomplete = isReg ? "new-password" : "current-password";
  const btn = document.getElementById("btnAuthSubmit");
  if (btn) btn.textContent = isReg ? "Create Account" : "Sign In";
  document.getElementById("authErrorBanner")?.classList.add("hidden");
}

async function submitOwnerSetup() {
  const username = (document.getElementById("setupUsername")?.value || "").trim();
  const password = document.getElementById("setupPassword")?.value || "";
  const password2 = document.getElementById("setupPassword2")?.value || "";
  const errEl = document.getElementById("authSetupError");
  const showErr = (m) => {
    if (errEl) {
      errEl.textContent = m;
      errEl.classList.remove("hidden");
    }
  };
  if (username.length < 3) return showErr("Username minimal 3 karakter.");
  if (password.length < 6) return showErr("Password minimal 6 karakter.");
  if (password !== password2) return showErr("Konfirmasi password tidak cocok.");
  errEl?.classList.add("hidden");
  try {
    const res = await api("/api/auth/setup-owner", {
      method: "POST",
      body: JSON.stringify({ username, password }),
    });
    currentUser = res.user;
    isOwner = true;
    hideAuthOverlay();
    await onAuthenticatedBoot();
    showToast(`Selamat datang Owner ${username}!`);
  } catch (err) {
    showErr(err.message);
  }
}

async function submitAuthForm() {
  const username = (document.getElementById("authUsername")?.value || "").trim();
  const email = (document.getElementById("authEmail")?.value || "").trim().toLowerCase();
  const password = document.getElementById("authPassword")?.value || "";
  const license_key = (document.getElementById("authLicenseKey")?.value || "").trim();
  const errEl = document.getElementById("authErrorBanner");
  const showErr = (m) => {
    if (errEl) {
      errEl.textContent = m;
      errEl.classList.remove("hidden");
    }
  };
  if (!username || !password) return showErr(authTab === "register" ? "Username & password wajib diisi." : "Username/Gmail & password wajib diisi.");
  if (authTab === "register") {
    if (!email || !/^[A-Za-z0-9._%+-]{1,64}@(?:gmail|googlemail)\.com$/i.test(email)) {
      return showErr("Masukkan alamat Gmail (@gmail.com) yang valid.");
    }
  }
  errEl?.classList.add("hidden");
  try {
    const endpoint = authTab === "register" ? "/api/auth/register" : "/api/auth/login";
    const body = authTab === "register" ? { username, email, password, license_key } : { username, password };
    const res = await api(endpoint, { method: "POST", body: JSON.stringify(body) });
    currentUser = res.user;
    isOwner = !!res.is_owner;
    hideAuthOverlay();
    await onAuthenticatedBoot();
    if (res.key_warning) {
      showToast(`Akun dibuat, tapi key gagal: ${res.key_warning}`, true);
    } else if (res.redeemed) {
      showToast(`Selamat datang ${currentUser.username}! +${res.redeemed.added_tabs} tabs aktif.`);
    } else {
      showToast(`Login berhasil sebagai ${currentUser.username}!`);
    }
  } catch (err) {
    showErr(err.message);
  }
}

async function logoutCurrentUser() {
  try {
    await api("/api/auth/logout", { method: "POST" });
  } catch (_) {}
  if (ws) {
    try { ws.onclose = null; ws.close(); } catch (_) {}
    ws = null;
  }
  currentUser = null;
  isOwner = false;
  state = null;
  adminGames = [];
  adminUsers = [];
  adminKeys = [];
  closeOwnerAuthModal();
  showAuthOverlay(false);
}

async function bootstrapAuth() {
  try {
    const res = await api("/api/auth/me");
    if (res.needs_setup) {
      showAuthOverlay(true);
      return;
    }
    if (!res.authenticated) {
      showAuthOverlay(false);
      return;
    }
    currentUser = res.user;
    isOwner = !!res.is_owner;
    hideAuthOverlay();
    await onAuthenticatedBoot();
  } catch (_) {
    showAuthOverlay(false);
  }
}

async function onAuthenticatedBoot() {
  if (isOwner) {
    await Promise.all([fetchAdminGames(), fetchAdminUsersAndKeys()]);
  }
  renderOwnerUi();
  await refreshOnce();
  connectWS();
}

async function fetchAdminGames() {
  if (!isOwner) return;
  try {
    const res = await api("/api/admin/games");
    adminGames = res.games || [];
    renderAdminGames();
  } catch (_) {
    adminGames = [];
  }
}

async function fetchAdminUsersAndKeys() {
  if (!isOwner) return;
  try {
    const [uRes, kRes] = await Promise.all([api("/api/admin/users"), api("/api/admin/keys")]);
    adminUsers = uRes.users || [];
    adminKeys = kRes.keys || [];
    renderAdminUsers();
  } catch (_) {}
}

function handleSidebarPrimaryCta() {
  switchMainView("overview");
}

function renderOwnerUi() {
  document.body.classList.toggle("is-owner", isOwner);
  document.getElementById("navAdminGames")?.classList.toggle("hidden", !isOwner);
  document.getElementById("navAdminUsers")?.classList.toggle("hidden", !isOwner);
  document.getElementById("navConnectNode")?.classList.toggle("hidden", !isOwner);
  // Hide Owner-only Scripts & Profiles editing tabs from non-owner members
  document.querySelector('.nav-tab[data-view="scripts"]')?.classList.toggle("hidden", !isOwner);
  document.querySelector('.nav-tab[data-view="profiles"]')?.classList.toggle("hidden", !isOwner);
  document.getElementById("gsOwnerScriptBar")?.classList.toggle("hidden", !isOwner);
  document.getElementById("gsNavOwnerSep")?.classList.toggle("hidden", !isOwner);
  document.getElementById("gsNavScripts")?.classList.toggle("hidden", !isOwner);
  if (!isOwner && gsSection === "scripts") {
    gsSection = "general";
    document.querySelectorAll("#gsNav .gs-nav-btn").forEach((b) => {
      b.classList.toggle("active", b.dataset.sec === "general");
    });
  }
  const ramOpt = document.getElementById("tsSortRamOpt");
  if (ramOpt) ramOpt.hidden = !isOwner;

  const card = document.getElementById("ownerProfileCard");
  if (card) card.classList.toggle("owner-active", isOwner);
  const ava = document.getElementById("ownerProfileAva");
  const nameEl = document.getElementById("ownerProfileName");
  const roleEl = document.getElementById("ownerProfileRole");
  const uname = currentUser?.username || (isOwner ? "Owner" : "Member");
  if (ava) ava.textContent = uname[0]?.toUpperCase() || "U";
  if (nameEl) nameEl.textContent = uname;
  if (roleEl) {
    if (isOwner) roleEl.textContent = "Workspace Owner";
    else roleEl.textContent = `${currentUser?.max_tabs || 0} tabs · ${fmtExpiry(currentUser?.expires_at)}`;
  }

  const ctaLabel = document.getElementById("sbPrimaryCtaLabel");
  if (ctaLabel) {
    ctaLabel.textContent = "Manage Fleet";
  }

  if (
    !isOwner &&
    (document.getElementById("view-admin-games")?.classList.contains("active") ||
      document.getElementById("view-admin-users")?.classList.contains("active") ||
      document.getElementById("view-scripts")?.classList.contains("active") ||
      document.getElementById("view-profiles")?.classList.contains("active"))
  ) {
    switchMainView("trackstats");
  }
  renderAdminGames();
  renderAdminUsers();
  renderProxies();
}

function openOwnerAuthModal() {
  const title = document.getElementById("ownerAuthTitle");
  const sub = document.getElementById("ownerAuthSub");
  const sum = document.getElementById("acctModalSummary");
  const uname = currentUser?.username || "User";
  if (title) title.textContent = uname;
  if (sub) sub.textContent = currentUser?.email ? `${isOwner ? "Workspace Owner" : "Member"} · ${currentUser.email}` : (isOwner ? "Workspace Owner" : "Member Account");
  if (sum) {
    sum.innerHTML = isOwner
      ? `<strong>Owner</strong> · Unlimited tabs · Full access to Scripts, Game Catalog, Users, Proxies, and VPS Cluster.`
      : `Tab limit: <strong>${currentUser?.max_tabs || 0} tabs</strong> · Expires: <strong>${fmtExpiry(currentUser?.expires_at)}</strong>.`;
  }
  document.getElementById("ownerAuthModal")?.classList.remove("hidden");
}

function closeOwnerAuthModal() {
  document.getElementById("ownerAuthModal")?.classList.add("hidden");
}

async function submitRedeemKey() {
  const code = (document.getElementById("redeemKeyInput")?.value || "").trim();
  if (!code) return showToast("Masukkan License Key dulu.", true);
  try {
    const res = await api("/api/auth/redeem", {
      method: "POST",
      body: JSON.stringify({ code }),
    });
    currentUser = res.user;
    const rkEl = document.getElementById("redeemKeyInput");
    if (rkEl) rkEl.value = "";
    renderOwnerUi();
    await refreshOnce();
    showToast(`Berhasil! +${res.added_tabs} tabs (${res.duration_days} hari) aktif.`);
    closeOwnerAuthModal();
  } catch (err) {
    showToast(err.message, true);
  }
}

function renderAdminUsers() {
  const uBody = document.getElementById("adminUsersBody");
  const uCnt = document.getElementById("adminUsersCount");
  if (uCnt) uCnt.textContent = `${adminUsers.length} users`;
  if (uBody) {
    uBody.innerHTML =
      adminUsers.length === 0
        ? `<tr><td colspan="7" style="text-align:center;color:var(--muted);padding:18px;">Belum ada user.</td></tr>`
        : adminUsers
            .map((u) => {
              const expTxt = u.is_owner ? "Unlimited" : fmtExpiry(u.expires_at);
              const stCls = u.is_banned ? "issue" : u.is_expired ? "waiting" : "running";
              const stTxt = u.is_banned ? "Banned" : u.is_expired ? "Expired" : "Active";
              return `
            <tr>
              <td>
                <div class="mono" style="font-weight:700;">${escHtml(u.username)}</div>
                ${u.email ? `<div class="muted-xs mono">${escHtml(u.email)}</div>` : ""}
              </td>
              <td><span class="ws-rarity-tag ${u.is_owner ? "rar-Mythic" : "rar-Rare"}">${u.is_owner ? "OWNER" : "MEMBER"}</span></td>
              <td class="mono">${u.active_tabs || 0} / ${u.is_owner ? "∞" : u.max_tabs}</td>
              <td class="mono muted-xs">${u.vault_count || 0} folders · ${u.total_accounts || 0} accounts</td>
              <td class="mono muted-xs">${escHtml(expTxt)}</td>
              <td><span class="status-badge ${stCls}">${stTxt}</span></td>
              <td class="text-right">
                ${
                  u.is_owner
                    ? `<span class="muted-xs">-</span>`
                    : `<button class="btn-xs btn-ghost" onclick="editUserQuota(${u.id}, ${u.max_tabs})">Set Tabs</button>
                       <button class="btn-xs btn-cyan" onclick="extendUserDays(${u.id}, 7)">+7 Days</button>
                       <button class="btn-xs btn-danger-ghost" onclick="toggleUserBan(${u.id}, ${!u.is_banned})">${u.is_banned ? "Unban" : "Ban"}</button>`
                }
              </td>
            </tr>`;
            })
            .join("");
  }

  const kBody = document.getElementById("adminKeysBody");
  const kCnt = document.getElementById("adminKeysCount");
  if (kCnt) kCnt.textContent = `${adminKeys.length} keys`;
  if (kBody) {
    kBody.innerHTML =
      adminKeys.length === 0
        ? `<tr><td colspan="4" style="text-align:center;color:var(--muted);padding:18px;">Belum ada License Key. Generate di kiri untuk kirim ke buyer.</td></tr>`
        : adminKeys
            .map((k) => {
              const used = !!k.redeemed_by;
              return `
            <tr>
              <td>
                <div class="mono" style="font-weight:700;color:${used ? "var(--muted)" : "var(--emerald)"};">${escHtml(k.code)}</div>
                ${k.note ? `<div class="muted-xs">${escHtml(k.note)}</div>` : ""}
              </td>
              <td class="mono">${k.tabs} tabs · ${k.duration_days}d</td>
              <td><span class="status-badge ${used ? "idle" : "running"}">${used ? `Used (${escHtml(k.redeemed_by_username || "?")})` : "Available"}</span></td>
              <td class="text-right">
                ${
                  used
                    ? ""
                    : `<button class="btn-xs btn-cyan" onclick="copyText('${escHtml(k.code)}')">Copy</button>
                       <button class="btn-xs btn-danger-ghost" onclick="deleteLicenseKey(${k.id})">Hapus</button>`
                }
              </td>
            </tr>`;
            })
            .join("");
  }
}

function copyText(txt) {
  navigator.clipboard.writeText(txt);
  showToast(`Disalin: ${txt}`);
}

async function generateLicenseKeys() {
  const tabs = Number(document.getElementById("genKeyTabs")?.value) || 100;
  const duration_days = Number(document.getElementById("genKeyDays")?.value) || 7;
  const count = Number(document.getElementById("genKeyCount")?.value) || 1;
  const note = (document.getElementById("genKeyNote")?.value || "").trim();
  try {
    const res = await api("/api/admin/keys", {
      method: "POST",
      body: JSON.stringify({ tabs, duration_days, count, note }),
    });
    const gnEl = document.getElementById("genKeyNote");
    if (gnEl) gnEl.value = "";
    await fetchAdminUsersAndKeys();
    const first = res.keys?.[0]?.code || "";
    showToast(`${res.keys.length} License Key dibuat${first ? ` (${first})` : ""}!`);
  } catch (err) {
    showToast(err.message, true);
  }
}

async function deleteLicenseKey(keyId) {
  try {
    await api(`/api/admin/keys/${keyId}`, { method: "DELETE" });
    await fetchAdminUsersAndKeys();
    showToast("License Key dihapus.");
  } catch (err) {
    showToast(err.message, true);
  }
}

async function editUserQuota(uid, curTabs) {
  const raw = prompt("Masukkan kuota Max Tabs baru untuk user ini:", String(curTabs || 100));
  if (raw === null) return;
  const max_tabs = Number(raw);
  if (!Number.isFinite(max_tabs) || max_tabs < 0) return showToast("Angka tidak valid.", true);
  try {
    await api(`/api/admin/users/${uid}`, {
      method: "PATCH",
      body: JSON.stringify({ max_tabs }),
    });
    await fetchAdminUsersAndKeys();
    showToast(`Kuota user diperbarui ke ${max_tabs} tabs.`);
  } catch (err) {
    showToast(err.message, true);
  }
}

async function extendUserDays(uid, days) {
  try {
    await api(`/api/admin/users/${uid}`, {
      method: "PATCH",
      body: JSON.stringify({ extend_days: days }),
    });
    await fetchAdminUsersAndKeys();
    showToast(`Masa aktif user ditambah +${days} hari!`);
  } catch (err) {
    showToast(err.message, true);
  }
}

async function toggleUserBan(uid, is_banned) {
  try {
    await api(`/api/admin/users/${uid}`, {
      method: "PATCH",
      body: JSON.stringify({ is_banned }),
    });
    await fetchAdminUsersAndKeys();
    showToast(is_banned ? "User di-ban." : "User diaktifkan kembali.");
  } catch (err) {
    showToast(err.message, true);
  }
}

function renderAdminGames() {
  const tbody = document.getElementById("adminGamesBody");
  const cntEl = document.getElementById("adminGamesCount");
  if (!tbody) return;
  const list = adminGames || [];
  if (cntEl) cntEl.textContent = `${list.length} ${list.length === 1 ? "game" : "games"}`;
  if (list.length === 0) {
    tbody.innerHTML = `<tr><td colspan="6" style="text-align:center;color:var(--muted);padding:20px;">Belum ada game di katalog.</td></tr>`;
    return;
  }
  tbody.innerHTML = list
    .map(
      (g) => `
    <tr>
      <td>
        <div style="display:flex;align-items:center;gap:8px;">
          <span class="nf-vault-dot" style="background:${escHtml(g.accent || "#10b981")};"></span>
          <div>
            <div style="font-weight:700;">${escHtml(g.name)}</div>
            <div class="muted-xs">${escHtml(g.notes || g.slug)}</div>
          </div>
        </div>
      </td>
      <td class="mono">${g.place_id ? g.place_id : "Any"}</td>
      <td><span class="ws-rarity-tag ${g.mode === "animepixel" ? "rar-Mythic" : "rar-Rare"}">${g.mode === "animepixel" ? "Anime Pixel RPG" : "Universal"}</span></td>
      <td class="mono">${g.vault_count || 0} folders · ${g.account_count || 0} accounts</td>
      <td>
        <span class="status-badge ${g.enabled ? "running" : "idle"}">${g.enabled ? "Published" : "Hidden"}</span>
      </td>
      <td class="text-right">
        <button class="btn-xs btn-ghost" onclick="toggleGameEnabled(${g.id}, ${!g.enabled})">${g.enabled ? "Hide" : "Publish"}</button>
        <button class="btn-xs btn-ghost" onclick="openGameModal(${g.id})">Edit</button>
        <button class="btn-xs btn-danger-ghost" onclick="deleteGameById(${g.id})">Delete</button>
      </td>
    </tr>`
    )
    .join("");
}

function openGameModal(gameId = null) {
  if (!isOwner) return showToast("Owner access required.", true);
  const existing = gameId ? (adminGames || []).find((g) => g.id === gameId) : null;
  document.getElementById("gameEditId").value = existing ? String(existing.id) : "";
  document.getElementById("gameModalTitle").textContent = existing ? `Edit Game: ${existing.name}` : "Add Game";
  document.getElementById("btnSaveGame").textContent = existing ? "Save Changes" : "Add Game";
  document.getElementById("gameNameInput").value = existing ? existing.name : "";
  document.getElementById("gamePlaceInput").value = existing && existing.place_id ? String(existing.place_id) : "";
  document.getElementById("gameModeSelect").value = existing ? existing.mode || "universal" : "universal";
  renderColorSwatches("gameAccentSwatches", "gameAccentSelect", existing ? existing.accent || "#10b981" : "#06b6d4");
  document.getElementById("gameNotesInput").value = existing ? existing.notes || "" : "";
  document.getElementById("gameAutoProfile").checked = true;
  document.getElementById("gameAutoProfileWrap")?.classList.toggle("hidden", !!existing);
  document.getElementById("gameModal").classList.remove("hidden");
}

function closeGameModal() {
  document.getElementById("gameModal").classList.add("hidden");
}

async function saveGameForm() {
  if (!isOwner) return showToast("Hanya Owner yang dapat mengelola Game Catalog.", true);
  const editId = document.getElementById("gameEditId").value;
  const name = document.getElementById("gameNameInput").value.trim();
  const place_id = Number(document.getElementById("gamePlaceInput").value) || 0;
  const mode = document.getElementById("gameModeSelect").value || "universal";
  const accent = document.getElementById("gameAccentSelect").value || "#10b981";
  const notes = document.getElementById("gameNotesInput")?.value.trim() || "";
  const create_profile = document.getElementById("gameAutoProfile").checked;
  if (!name) return showToast("Nama game wajib diisi.", true);
  try {
    if (editId) {
      const prev = adminGames.find((g) => String(g.id) === editId);
      await api(`/api/games/${editId}`, {
        method: "PUT",
        body: JSON.stringify({
          name,
          place_id,
          mode,
          accent,
          notes,
          enabled: prev ? !!prev.enabled : true,
          create_profile: false,
        }),
      });
      showToast(`Game '${name}' diperbarui!`);
    } else {
      const res = await api("/api/games", {
        method: "POST",
        body: JSON.stringify({ name, place_id, mode, accent, notes, enabled: true, create_profile }),
      });
      selectedGameId = res.id;
      showToast(`Game '${name}' berhasil ditambahkan ke katalog!`);
    }
    closeGameModal();
    await fetchAdminGames();
    await refreshOnce();
  } catch (err) {
    showToast(err.message, true);
  }
}

async function toggleGameEnabled(gameId, enabled) {
  if (!isOwner) return showToast("Hanya Owner yang dapat mengubah visibilitas game.", true);
  try {
    await api(`/api/games/${gameId}/toggle`, {
      method: "PATCH",
      body: JSON.stringify({ enabled }),
    });
    showToast(enabled ? "Game ditampilkan ke user." : "Game disembunyikan dari user.");
    await fetchAdminGames();
    await refreshOnce();
  } catch (err) {
    showToast(err.message, true);
  }
}

async function deleteGameById(gameId) {
  if (!isOwner) return showToast("Hanya Owner yang dapat menghapus game.", true);
  const g = adminGames.find((x) => x.id === gameId);
  if (!confirm(`Hapus game '${g?.name || gameId}' dari katalog NaathFarm?`)) return;
  try {
    await api(`/api/games/${gameId}`, { method: "DELETE" });
    if (selectedGameId === gameId) selectedGameId = null;
    showToast(`Game '${g?.name || gameId}' dihapus.`);
    await fetchAdminGames();
    await refreshOnce();
  } catch (err) {
    showToast(err.message, true);
  }
}

function handleSidebarJump(raw) {
  const q = (raw || "").toLowerCase().trim();
  if (!q) return;
  if (q.includes("home") || q.includes("fleet")) switchMainView("overview");
  else if (q.includes("perf")) { switchMainView("trackstats"); switchResultsSub("performance"); }
  else if (q.includes("track") || q.includes("hero") || q.includes("bag") || q.includes("result")) { switchMainView("trackstats"); switchResultsSub("trackstats"); }
  else if (q.includes("set")) switchMainView("gamesettings");
  else if (q.includes("acc") || q.includes("fold") || q.includes("cook")) switchMainView("accounts");
  else if (q.includes("prox")) switchMainView("proxies");
  else if (q.includes("trad")) switchMainView("trade");
  else if (isOwner && q.includes("scr")) switchMainView("scripts");
  else if (isOwner && q.includes("prof")) switchMainView("profiles");
}

document.addEventListener("keydown", (ev) => {
  if ((ev.ctrlKey || ev.metaKey) && ev.key.toLowerCase() === "k") {
    ev.preventDefault();
    const inp = document.getElementById("sidebarJumpInput");
    if (inp) {
      inp.focus();
      inp.select();
    }
  }
});

const RARITY_COLOR = {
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

const ITEM_ICONS = {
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

const GEM_SVG = `<svg width="14" height="14" viewBox="0 0 24 24" fill="none" style="vertical-align:-2px;"><path d="M6 4h12l4 5.5L12 21 2 9.5 6 4Z" fill="#38bdf8" stroke="#0c4a6e" stroke-width="1.6" stroke-linejoin="round"/><path d="M6 4l3 5.5L12 21l3-11.5L18 4M2 9.5h20" stroke="#bae6fd" stroke-width="1.2"/></svg>`;

let aplSpriteManifest = { heroes: new Set(), gears: new Set(), pets: new Set(), loaded: false };
(async function loadAplSpriteManifest() {
  try {
    const res = await fetch("/static/apl_sprites/manifest.json?v=20261215w");
    if (!res.ok) return;
    const data = await res.json();
    aplSpriteManifest = {
      heroes: new Set((data.heroes || []).map((s) => String(s).toLowerCase())),
      gears: new Set((data.gears || []).map((s) => String(s).toLowerCase())),
      pets: new Set((data.pets || []).map((s) => String(s).toLowerCase())),
      loaded: true,
    };
    if (typeof renderTrackStatsView === "function" && state) renderTrackStatsView();
  } catch {
    // fallback silently to SVG emblems
  }
})();

function getAplSpriteUrl(id, kind, evo = false) {
  const key = String(id || "").toLowerCase().trim();
  if (!key) return null;
  if (kind === "Hero") {
    if (evo && aplSpriteManifest.heroes.has(`${key}_evo`)) return `/static/apl_sprites/heroes/${encodeURIComponent(key)}_evo.png`;
    if (aplSpriteManifest.heroes.has(key)) return `/static/apl_sprites/heroes/${encodeURIComponent(key)}.png`;
  } else if (kind === "Gear") {
    if (aplSpriteManifest.gears.has(key)) return `/static/apl_sprites/gears/${encodeURIComponent(key)}.png`;
  } else if (kind === "Pet") {
    if (aplSpriteManifest.pets.has(key)) return `/static/apl_sprites/pets/${encodeURIComponent(key)}.png`;
  }
  return null;
}

function renderAplSprite(id, name, kind, rarity, evo = false) {
  const url = getAplSpriteUrl(id, kind, evo);
  if (url) {
    return `<img class="ws-sprite-img" src="${url}" alt="${escHtml(name || id)}" loading="lazy" decoding="async" />`;
  }
  return rpgEmblemSvg(name, kind, rarity);
}

function renderAplPillIcon(id, kind, rarity, evo = false) {
  const url = getAplSpriteUrl(id, kind, evo);
  if (url) {
    return `<img class="ws-pill-sprite" src="${url}" alt="" loading="lazy" decoding="async" />`;
  }
  return rarDot(rarity);
}

function rpgEmblemSvg(name, kind, rarity) {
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

function fmtNum(n) {
  const v = Number(n || 0);
  if (!Number.isFinite(v)) return "0";
  return Math.round(v).toLocaleString("en-US");
}

function fmtCompact(n) {
  const v = Number(n || 0);
  if (!Number.isFinite(v)) return "0";
  if (Math.abs(v) >= 1_000_000) return `${(v / 1_000_000).toFixed(1)}M`;
  if (Math.abs(v) >= 1_000) return `${(v / 1_000).toFixed(1)}K`;
  return String(Math.round(v));
}

function itemIcon(name) {
  return ITEM_ICONS[name] || "📦";
}

function rarClass(r) {
  return RARITY_COLOR[r] ? `rar-${r.replace(/\s+/g, "")}` : "rar-None";
}

function rarDot(r) {
  const c = RARITY_COLOR[r] || "#64748b";
  return `<i class="ws-rar-dot" style="background:${c};"></i>`;
}

function initialsOf(name) {
  const words = String(name || "?").trim().split(/\s+/);
  return words
    .slice(0, 2)
    .map((w) => w[0]?.toUpperCase() || "")
    .join("");
}

function setTsGainWindow(win) {
  tsGainWin = win;
  document.querySelectorAll("#tsGainsToggle .ws-seg-btn").forEach((b) => {
    b.classList.toggle("active", b.dataset.win === win);
  });
  renderTrackStatsView();
}

function switchGwTab(tab) {
  gwTab = tab;
  gwSelectedItem = null;
  delete _htmlCache["gwBody"];
  document.querySelectorAll(".ws-gw-tab").forEach((b) => {
    b.classList.toggle("active", b.dataset.gw === tab);
  });
  renderTrackStatsView();
  const sc = document.querySelector("#gwBody .ws-gw-list-scroll");
  if (sc) sc.scrollTop = 0;
}

function switchTsTableMode(mode) {
  tsTableMode = mode;
  document.getElementById("btnTsModeAccounts")?.classList.toggle("active", mode === "accounts");
  document.getElementById("btnTsModeItems")?.classList.toggle("active", mode === "items");
  document.getElementById("tsAccountsTableWrap")?.classList.toggle("hidden", mode !== "accounts");
  document.getElementById("tsItemsTableWrap")?.classList.toggle("hidden", mode !== "items");
  renderTrackStatsView();
}

function setTsSort(key) {
  const sel = document.getElementById("tsSortSelect");
  if (sel) sel.value = key;
  if (tsTableMode !== "accounts") {
    switchTsTableMode("accounts");
    return;
  }
  renderTrackStatsView();
}

let lastScopedTrackStats = null;

function selectGwItem(id, kind = null) {
  const ts = lastScopedTrackStats || state?.trackstats || {};
  const all = ts.all_items || [];
  const inferredKind = kind || (gwTab === "heroes" ? "Hero" : gwTab === "gear" ? "Gear" : gwTab === "pets" ? "Pet" : gwTab === "bag" ? "Currency" : null);
  gwSelectedItem =
    (inferredKind ? all.find((x) => x.id === id && x.kind === inferredKind) : null) ||
    all.find((x) => x.id === id) ||
    null;
  renderTrackStatsView();
}

function onTsFolderChange() {
  gwSelectedItem = null;
  uniSelectedItem = null;
  tsHolderFilterIds = null;
  tsRarityFilter = null;
  delete _htmlCache["gwBody"];
  delete _htmlCache["uniPanelBody"];
  renderTrackStatsView();
}

function extractAccountUniversalHoldings(acc) {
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
  const SKIP_KEYS = new Set(["gems", "ore", "story", "best_wave", "wave", "level", "power", "mythic_plus", "gems_per_hour", "kills", "battles", "ts", "updated_at"]);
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

function buildUniversalTrackStats(scopedAccs, game) {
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

  const mergeEntry = (map, entry, accId) => {
    const key = `${entry.kind}:${entry.id}`;
    let row = map.get(key);
    if (!row) {
      row = { id: entry.id, name: entry.name, kind: entry.kind, rarity: entry.rarity || "Common", total: 0, accounts: 0, holders: [] };
      map.set(key, row);
    }
    row.total += Number(entry.count || 0);
    if (!row.holders.includes(accId)) {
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

function syncTsTableSchema(isApl, activeGame) {
  const modeKey = isApl ? "apl" : isChopTreeGame(activeGame) ? "choptree" : "universal";
  if (_lastTsSchemaMode === modeKey) return;
  _lastTsSchemaMode = modeKey;

  const headRow = document.getElementById("tsAccountsHeadRow");
  if (headRow) {
    if (isApl) {
      headRow.innerHTML = `
        <th style="width:36px;text-align:center;"><input type="checkbox" class="nf-sel-cb" id="tsSelectAllCb" onchange="toggleSelectAllVisible('results', this.checked)" title="Select All Visible" /></th>
        <th>Account</th>
        <th>Gems &amp; Rate</th>
        <th>Story</th>
        <th>Best Wave</th>
        <th>Mythic+</th>
        <th>Holds</th>
        <th>Updated</th>
        <th class="text-right">Actions</th>`;
    } else if (modeKey === "choptree") {
      headRow.innerHTML = `
        <th style="width:36px;text-align:center;"><input type="checkbox" class="nf-sel-cb" id="tsSelectAllCb" onchange="toggleSelectAllVisible('results', this.checked)" title="Select All Visible" /></th>
        <th>Account</th>
        <th>Playtime (P)</th>
        <th>Coins &amp; Stats</th>
        <th>Activity</th>
        <th>Eggs &amp; Fruits</th>
        <th>Uptime</th>
        <th class="text-right">Actions</th>`;
    } else {
      headRow.innerHTML = `
        <th style="width:36px;text-align:center;"><input type="checkbox" class="nf-sel-cb" id="tsSelectAllCb" onchange="toggleSelectAllVisible('results', this.checked)" title="Select All Visible" /></th>
        <th>Account</th>
        <th>Primary Stat</th>
        <th>Secondary Stat</th>
        <th>Activity</th>
        <th>Tracked Items</th>
        <th>Uptime</th>
        <th class="text-right">Actions</th>`;
    }
  }

  const sortSel = document.getElementById("tsSortSelect");
  if (sortSel) {
    if (isApl) {
      sortSel.innerHTML = `
        <option value="gems">Sort: Gems ↓</option>
        <option value="gph">Sort: Gems/h ↓</option>
        <option value="power">Sort: Power ↓</option>
        <option value="level">Sort: Level ↓</option>
        <option value="story">Sort: Story ↓</option>
        <option value="wave">Sort: Best Wave ↓</option>
        <option value="mythic">Sort: Mythic+ ↓</option>
        ${isOwner ? `<option value="ram" id="tsSortRamOpt">Sort: RAM ↑</option>` : ""}`;
    } else if (modeKey === "choptree") {
      sortSel.innerHTML = `
        <option value="playtime">Sort: Playtime Coins (P) ↓</option>
        <option value="status">Sort: Status (Live)</option>
        <option value="primary">Sort: Coins / Stat ↓</option>
        <option value="items">Sort: Eggs &amp; Fruits ↓</option>
        <option value="uptime">Sort: Uptime ↓</option>
        <option value="label">Sort: Label (A-Z)</option>
        ${isOwner ? `<option value="ram" id="tsSortRamOpt">Sort: RAM ↑</option>` : ""}`;
    } else {
      sortSel.innerHTML = `
        <option value="status">Sort: Status (Live)</option>
        <option value="primary">Sort: Primary Stat ↓</option>
        <option value="items">Sort: Items Held ↓</option>
        <option value="uptime">Sort: Uptime ↓</option>
        <option value="label">Sort: Label (A-Z)</option>
        ${isOwner ? `<option value="ram" id="tsSortRamOpt">Sort: RAM ↑</option>` : ""}`;
    }
  }
}

const liveGphTracker = new Map();

function updateLiveGphTracker(accounts) {
  const now = Date.now() / 1000;
  const winCut = now - 900; // 15-min rolling window
  for (const a of accounts || []) {
    const ex = a.extra || {};
    const gems = Number(ex.gems || 0);
    if (!a.id) continue;
    let tr = liveGphTracker.get(a.id);
    if (!tr) {
      tr = { startAt: now, lastGems: gems, samples: [] };
      liveGphTracker.set(a.id, tr);
    } else {
      const dg = gems - tr.lastGems;
      if (dg > 0) tr.samples.push({ t: now, d: dg });
      tr.lastGems = gems;
      while (tr.samples.length > 0 && tr.samples[0].t < winCut) tr.samples.shift();
    }
  }
}

function getAccountGph(a) {
  if (!a) return 0;
  const ex = a.extra || {};
  const reported = Math.floor(Number(ex.gems_per_hour || 0));
  if (reported > 0) return reported;
  const tr = liveGphTracker.get(a.id);
  if (!tr || tr.samples.length === 0) return 0;
  const now = Date.now() / 1000;
  const elapsed = Math.min(900, Math.max(15, now - tr.startAt));
  let sum = 0;
  for (const s of tr.samples) sum += s.d;
  return sum > 0 ? Math.floor((sum * 3600) / elapsed) : 0;
}

function buildScopedTrackStats(scopedAccs, rawTs, useRawGains) {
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

function filterAccountsBySelectedItem() {
  if (!gwSelectedItem) return;
  tsHolderFilterIds = new Set(gwSelectedItem.holders || []);
  tsRarityFilter = null;
  switchTsTableMode("accounts");
  document.getElementById("tsTableSection")?.scrollIntoView({ behavior: "smooth" });
}

function toggleRarityFilter(rar) {
  tsRarityFilter = tsRarityFilter === rar ? null : rar;
  tsHolderFilterIds = null;
  switchTsTableMode("accounts");
  renderTrackStatsView();
}

function clearTsFilters() {
  gwSelectedItem = null;
  uniSelectedItem = null;
  tsRarityFilter = null;
  tsHolderFilterIds = null;
  renderTrackStatsView();
}

function openAvgBreakdownModal(metric = "power") {
  avgBreakdownMetric = metric || "power";
  const modal = document.getElementById("avgBreakdownModal");
  if (!modal) return;
  modal.classList.remove("hidden");
  renderAvgBreakdownModal();
}

function switchAvgBreakdownMetric(metric) {
  avgBreakdownMetric = metric || "power";
  renderAvgBreakdownModal();
}

function closeAvgBreakdownModal() {
  document.getElementById("avgBreakdownModal")?.classList.add("hidden");
}

function renderAvgBreakdownModal() {
  const modal = document.getElementById("avgBreakdownModal");
  if (!modal || modal.classList.contains("hidden")) return;
  const accs = lastScopedAccounts || [];
  const ts = lastScopedTrackStats || {};
  const metric = avgBreakdownMetric || "power";
  const q = (document.getElementById("avgModalSearch")?.value || "").toLowerCase().trim();

  const metaMap = {
    level: { title: "Average Level Breakdown", valFn: (a) => Number(a.extra?.level || 0), fmt: (v) => `Lv.${fmtNum(v)}`, avg: ts.avg_level || 0, best: ts.best_level || 0, totalLabel: "Tracked Accounts", totalVal: fmtNum(accs.length) },
    power: { title: "Average Power Breakdown", valFn: (a) => Number(a.extra?.power || 0), fmt: (v) => fmtNum(v), avg: ts.avg_power || 0, best: ts.best_power || 0, totalLabel: "Total Power", totalVal: fmtCompact(ts.total_power || 0) },
    gph:   { title: "Gems / Hour Breakdown", valFn: (a) => getAccountGph(a), fmt: (v) => `${fmtCompact(v)}/h`, avg: accs.length > 0 ? Math.round((ts.gems_per_hour || 0) / accs.length) : 0, best: ts.best_gems_per_hour || 0, totalLabel: "Total Fleet Gems/h", totalVal: `${fmtCompact(ts.gems_per_hour || 0)}/h` },
    story: { title: "Average Story Breakdown", valFn: (a) => Number(a.extra?.story || 0), fmt: (v) => fmtNum(v), avg: ts.avg_story || 0, best: ts.best_story || 0, totalLabel: "Total Power", totalVal: fmtCompact(ts.total_power || 0) },
    wave:  { title: "Average Best Wave Breakdown", valFn: (a) => Number(a.extra?.best_wave || a.extra?.wave || 0), fmt: (v) => `W${fmtNum(v)}`, avg: ts.avg_best_wave || 0, best: ts.max_best_wave || 0, totalLabel: "Total Power", totalVal: fmtCompact(ts.total_power || 0) },
  };
  const cfg = metaMap[metric] || metaMap.power;

  setTxt("avgModalTitle", `${cfg.title} · ${lastScopedFolderLabel}`);
  setTxt("avgModalSub", `${accs.length} akun · klik akun untuk lihat detail inventory`);

  document.querySelectorAll("#avgModalMetricTabs .ws-seg-btn").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.metric === metric);
  });

  const allVals = accs.map(cfg.valFn);
  const minVal = allVals.length > 0 ? Math.min(...allVals) : 0;
  const maxVal = Math.max(1, cfg.best || (allVals.length > 0 ? Math.max(...allVals) : 1));

  const sumEl = document.getElementById("avgModalSummary");
  if (sumEl) {
    const sumHtml = `
      <div class="ws-avg-pill">
        <div class="ws-avg-pill-label">Average</div>
        <div class="ws-avg-pill-val mono" style="color:#fde047;">${metric === "power" ? fmtCompact(cfg.avg) : cfg.fmt(cfg.avg)}</div>
      </div>
      <div class="ws-avg-pill">
        <div class="ws-avg-pill-label">${cfg.totalLabel}</div>
        <div class="ws-avg-pill-val mono" style="color:#fb923c;">${cfg.totalVal}</div>
      </div>
      <div class="ws-avg-pill">
        <div class="ws-avg-pill-label">Highest</div>
        <div class="ws-avg-pill-val mono text-cyan">${metric === "power" ? fmtCompact(cfg.best) : cfg.fmt(cfg.best)}</div>
      </div>
      <div class="ws-avg-pill">
        <div class="ws-avg-pill-label">Lowest</div>
        <div class="ws-avg-pill-val mono">${metric === "power" ? fmtCompact(minVal) : cfg.fmt(minVal)}</div>
      </div>`;
    patchHtmlKeepScroll(sumEl, sumHtml, "avgModalSummary");
  }

  const rows = [...accs]
    .filter((a) => !q || `${a.label} ${a.group_name} ${a.activity}`.toLowerCase().includes(q))
    .sort((a, b) => cfg.valFn(b) - cfg.valFn(a));

  const tbody = document.getElementById("avgModalBody");
  if (tbody) {
    const rowsHtml =
      rows.length === 0
        ? `<tr><td colspan="7" style="text-align:center;color:var(--muted);padding:20px;">Tidak ada akun di scope ini.</td></tr>`
        : rows
            .map((a, idx) => {
              const ex = a.extra || {};
              const lv = Number(ex.level || 0);
              const pwr = Number(ex.power || 0);
              const gph = getAccountGph(a);
              const story = Number(ex.story || 0);
              const bw = Number(ex.best_wave || ex.wave || 0);
              const pct = Math.min(100, Math.round((cfg.valFn(a) / maxVal) * 100));
              const act = a.activity || a.status || "-";
              return `
                <tr style="cursor:pointer;" onclick="closeAvgBreakdownModal(); openInvModal(${a.id});">
                  <td class="mono muted-xs">#${idx + 1}</td>
                  <td>
                    <div style="display:flex;align-items:center;gap:7px;">
                      ${renderAccStatusBadge(a, false)}
                      <div>
                        <strong class="mono" style="font-size:13px;">${escHtml(a.label)}</strong>
                        <div class="muted-xs">${escHtml(a.group_name || "-")}</div>
                      </div>
                    </div>
                  </td>
                  <td class="mono" style="font-weight:700;color:${metric === "level" ? "#fde047" : "#f8fafc"};">
                    Lv.${fmtNum(lv)}
                    ${metric === "level" ? `<div class="ws-mini-bar"><div class="ws-mini-bar-fill" style="width:${pct}%;"></div></div>` : ""}
                  </td>
                  <td class="mono" style="font-weight:700;color:${metric === "power" ? "#fb923c" : "#e2e8f0"};" title="${fmtNum(pwr)}">
                    ⚔ ${fmtNum(pwr)}
                    ${metric === "power" ? `<div class="ws-mini-bar"><div class="ws-mini-bar-fill" style="width:${pct}%;background:linear-gradient(90deg,#f97316,#fde047);"></div></div>` : ""}
                  </td>
                  <td class="mono" style="font-weight:700;color:${gph > 0 ? "#38bdf8" : "var(--muted)"};" title="${fmtNum(gph)} Gems/hour">
                    ${gph > 0 ? `+${fmtCompact(gph)}/h` : "-"}
                    ${metric === "gph" ? `<div class="ws-mini-bar"><div class="ws-mini-bar-fill" style="width:${pct}%;background:linear-gradient(90deg,#38bdf8,#34d399);"></div></div>` : ""}
                  </td>
                  <td class="mono muted-xs">
                    Story ${fmtNum(story)} · W${fmtNum(bw)}
                    ${(metric === "story" || metric === "wave") ? `<div class="ws-mini-bar"><div class="ws-mini-bar-fill" style="width:${pct}%;background:linear-gradient(90deg,#38bdf8,#a855f7);"></div></div>` : ""}
                  </td>
                  <td class="muted-xs" style="max-width:220px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;" title="${escHtml(act)}">${escHtml(act)}</td>
                </tr>`;
            })
            .join("");
    patchHtmlKeepScroll(tbody, rowsHtml, "avgModalBody");
  }
}

function openEquippedUsageModal(kind, id) {
  eqUsageSelection = { kind, id };
  const modal = document.getElementById("equippedUsageModal");
  if (!modal) return;
  modal.classList.remove("hidden");
  renderEquippedUsageModal();
}

function closeEquippedUsageModal() {
  eqUsageSelection = null;
  document.getElementById("equippedUsageModal")?.classList.add("hidden");
}

function renderEquippedUsageModal() {
  const modal = document.getElementById("equippedUsageModal");
  if (!modal || modal.classList.contains("hidden") || !eqUsageSelection) return;
  const ts = lastScopedTrackStats || {};
  const isGear = eqUsageSelection.kind === "gear";
  const isUnopened = eqUsageSelection.kind === "unopened";
  const pool = isGear ? (ts.equipped_gear || []) : isUnopened ? (ts.unopened_units || []) : (ts.equipped_heroes || []);
  const item = pool.find((x) => x.id === eqUsageSelection.id);

  if (!item) {
    setTxt("eqUsageTitle", isUnopened ? "Unopened Unit Breakdown" : "Equipped Breakdown");
    setTxt("eqUsageSub", "Item ini tidak ditemukan di folder yang dipilih.");
    const body = document.getElementById("eqUsageBody");
    if (body) body.innerHTML = `<tr><td colspan="5" style="text-align:center;color:var(--muted);padding:20px;">Tidak ada akun yang memiliki item ini.</td></tr>`;
    return;
  }

  const icon = isGear ? "⚔" : isUnopened ? "📦" : "⭐";
  setTxt("eqUsageTitle", `${icon} ${item.name} (${item.rarity})${isUnopened ? " · Unopened" : ""}`);
  setTxt("eqUsageSub", isUnopened
    ? `Tersimpan di Bag oleh ${item.accounts} akun (${item.total}× unopened) · ${lastScopedFolderLabel}`
    : `Dipakai oleh ${item.accounts} akun (${item.total}× total) · ${lastScopedFolderLabel}`);

  const headRow = document.getElementById("eqUsageHeadRow");
  if (headRow) {
    headRow.innerHTML = isGear
      ? `<th style="width:42px;">#</th><th>Account</th><th>Enhance &amp; Hero</th><th>Account Lv &amp; Power</th><th>Activity</th>`
      : isUnopened
      ? `<th style="width:42px;">#</th><th>Account</th><th>Unopened Qty (In Bag)</th><th>Account Lv &amp; Power</th><th>Activity</th>`
      : `<th style="width:42px;">#</th><th>Account</th><th>Unit Level</th><th>Account Lv &amp; Power</th><th>Activity</th>`;
  }

  const sumEl = document.getElementById("eqUsageSummary");
  if (sumEl) {
    if (isGear) {
      sumEl.innerHTML = `
        <div class="ws-avg-pill"><div class="ws-avg-pill-label">Rarity</div><div class="ws-avg-pill-val"><span class="ws-rarity-tag ${rarClass(item.rarity)}">${escHtml(item.rarity)}</span></div></div>
        <div class="ws-avg-pill"><div class="ws-avg-pill-label">Highest Enhance</div><div class="ws-avg-pill-val mono" style="color:#fde047;">+${item.maxLv}</div></div>
        <div class="ws-avg-pill"><div class="ws-avg-pill-label">Total Worn</div><div class="ws-avg-pill-val mono" style="color:#fb923c;">×${item.total}</div></div>
        <div class="ws-avg-pill"><div class="ws-avg-pill-label">Accounts</div><div class="ws-avg-pill-val mono text-cyan">${item.accounts}</div></div>`;
    } else if (isUnopened) {
      sumEl.innerHTML = `
        <div class="ws-avg-pill"><div class="ws-avg-pill-label">Rarity</div><div class="ws-avg-pill-val"><span class="ws-rarity-tag ${rarClass(item.rarity)}">${escHtml(item.rarity)}</span></div></div>
        <div class="ws-avg-pill"><div class="ws-avg-pill-label">Status</div><div class="ws-avg-pill-val mono" style="color:#f0abfc;">In Bag (Unopened)</div></div>
        <div class="ws-avg-pill"><div class="ws-avg-pill-label">Total Unopened</div><div class="ws-avg-pill-val mono" style="color:#fde047;">×${item.total}</div></div>
        <div class="ws-avg-pill"><div class="ws-avg-pill-label">Accounts</div><div class="ws-avg-pill-val mono text-cyan">${item.accounts}</div></div>`;
    } else {
      sumEl.innerHTML = `
        <div class="ws-avg-pill"><div class="ws-avg-pill-label">Rarity</div><div class="ws-avg-pill-val"><span class="ws-rarity-tag ${rarClass(item.rarity)}">${escHtml(item.rarity)}</span></div></div>
        <div class="ws-avg-pill"><div class="ws-avg-pill-label">Avg Unit Lv</div><div class="ws-avg-pill-val mono" style="color:#fde047;">Lv.${item.avgLv || 1}</div></div>
        <div class="ws-avg-pill"><div class="ws-avg-pill-label">Highest Unit Lv</div><div class="ws-avg-pill-val mono" style="color:#fb923c;">Lv.${item.maxLv || 1}</div></div>
        <div class="ws-avg-pill"><div class="ws-avg-pill-label">Accounts</div><div class="ws-avg-pill-val mono text-cyan">${item.accounts}</div></div>`;
    }
  }

  const usages = [...(item.usages || [])].sort((a, b) => (b.lv - a.lv) || (b.accPower - a.accPower));
  const tbody = document.getElementById("eqUsageBody");
  if (tbody) {
    const eqRowsHtml = usages
      .map((u, idx) => {
        const fakeAcc = { status: u.status, last_error: "" };
        const detailHtml = isGear
          ? `<span class="ws-plus-badge mono">+${u.lv}</span>${u.grade ? ` <span class="ws-evo-badge mono">${escHtml(u.grade)}</span>` : ""} <span class="muted-xs" style="margin-left:6px;">on <strong style="color:#e2e8f0;">${escHtml(u.hero)}</strong></span>`
          : isUnopened
          ? `<span class="ws-plus-badge mono" style="background:linear-gradient(135deg,#c026d3,#7c3aed);">×${fmtNum(u.count || 1)}</span> <span class="muted-xs" style="margin-left:6px;color:#f0abfc;">Unopened in Bag</span>`
          : `<span class="mono" style="color:#fde047;font-weight:800;">Lv.${fmtNum(u.lv)}</span>${u.evo ? `<span class="ws-evo-badge">EVOLVED</span>` : ""}`;
        return `
          <tr style="cursor:pointer;" onclick="closeEquippedUsageModal(); openInvModal(${u.accId});">
            <td class="mono muted-xs">#${idx + 1}</td>
            <td>
              <div style="display:flex;align-items:center;gap:7px;">
                ${renderAccStatusBadge(fakeAcc, false)}
                <div>
                  <strong class="mono" style="font-size:13px;">${escHtml(u.label)}</strong>
                  <div class="muted-xs">${escHtml(u.group_name)}</div>
                </div>
              </div>
            </td>
            <td>${detailHtml}</td>
            <td class="mono">
              <span style="color:#fde047;font-weight:700;">Lv.${fmtNum(u.accLv)}</span>
              <span class="muted-xs"> · </span>
              <span style="color:#fb923c;font-weight:700;">⚔ ${fmtNum(u.accPower)}</span>
            </td>
            <td class="muted-xs" style="max-width:220px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;" title="${escHtml(u.activity)}">${escHtml(u.activity)}</td>
          </tr>`;
      })
      .join("");
    patchHtmlKeepScroll(tbody, eqRowsHtml, "eqUsageBody");
  }
}

function openInvModal(accountId) {
  const acc = state?.accounts?.find((a) => a.id === accountId);
  if (!acc) return;
  const ex = acc.extra || {};
  const accGame = (state?.games || []).find((g) => g.id === acc.game_id);
  const isAplAcc = !accGame || accGame.mode === "animepixel";
  const ramSuffix = isOwner && acc.ram_mb > 0 ? ` · RAM ${acc.ram_mb} MB` : "";

  if (!isAplAcc) {
    const h = extractAccountUniversalHoldings(acc);
    const chop = isChopTreeGame(accGame);
    document.getElementById("invModalTitle").textContent = `${acc.label} — ${accGame.name}`;
    document.getElementById("invModalSub").textContent = `${acc.primary_metric || "-"} · ${acc.secondary_metric || "-"} · ${acc.activity || acc.status}${ramSuffix}`;

    const renderUniSec = (title, arr) => {
      if (!arr || arr.length === 0) return "";
      return `
        <div>
          <div class="inv-cat-title">${title} <span class="tab-pill">${arr.length}</span></div>
          <div class="ws-hold-pills">
            ${arr
              .map(
                (it) =>
                  `<span class="ws-hold-pill"><span class="uni-pill-dot" style="background:${RARITY_COLOR[it.rarity] || "#38bdf8"};"></span>${escHtml(it.name)} <strong class="mono">× ${fmtCompact(it.count)}</strong></span>`
              )
              .join("")}
          </div>
        </div>`;
    };

    const metaCards = chop
      ? `
      <div class="uni-modal-meta">
        <div class="uni-meta-box uni-meta-pcoin"><span class="muted-xs">Playtime Coins (P)</span><strong class="mono pcoin-val">${PCOIN_SVG} ${fmtNum(h.playtimeCoins)} P</strong></div>
        <div class="uni-meta-box"><span class="muted-xs">Status</span><div>${renderAccStatusBadge(acc, true)}</div></div>
        <div class="uni-meta-box"><span class="muted-xs">Coins / Primary</span><strong class="mono text-emerald">${escHtml(acc.primary_metric || "-")}</strong></div>
        <div class="uni-meta-box"><span class="muted-xs">Secondary &amp; Uptime</span><strong class="mono">${escHtml(acc.secondary_metric || "-")}${acc.uptime_sec > 0 ? ` · ${fmtUptime(acc.uptime_sec)}` : ""}</strong></div>
      </div>`
      : `
      <div class="uni-modal-meta">
        <div class="uni-meta-box"><span class="muted-xs">Status</span><div>${renderAccStatusBadge(acc, true)}</div></div>
        <div class="uni-meta-box"><span class="muted-xs">Primary Stat</span><strong class="mono text-emerald">${escHtml(acc.primary_metric || "-")}</strong></div>
        <div class="uni-meta-box"><span class="muted-xs">Secondary Stat</span><strong class="mono">${escHtml(acc.secondary_metric || "-")}</strong></div>
        <div class="uni-meta-box"><span class="muted-xs">Uptime</span><strong class="mono">${acc.uptime_sec > 0 ? fmtUptime(acc.uptime_sec) : "-"}</strong></div>
      </div>`;

    const sectionsHtml =
      renderUniSec("Resources & Stats", h.resources) +
      renderUniSec(chop ? "Eggs & Pets" : "Units & Pets", h.eggs) +
      renderUniSec(chop ? "Fruits, Axes & Bag" : "Inventory & Items", h.items);

    document.getElementById("invModalBody").innerHTML =
      metaCards +
      (sectionsHtml ||
        `<div class="muted-xs" style="padding:8px 2px;">Belum ada item/resource detail yang dikirim script untuk akun ini.</div>`);
    document.getElementById("invModal").classList.remove("hidden");
    return;
  }

  document.getElementById("invModalTitle").textContent = `${acc.label} — Inventory Snapshot`;
  const gphVal = getAccountGph(acc);
  const gphSuffix = gphVal > 0 ? ` · ⚡ +${fmtCompact(gphVal)}/h` : "";
  document.getElementById("invModalSub").textContent = `💎 ${fmtNum(ex.gems || 0)} Gems${gphSuffix} · ⚔ ${fmtNum(ex.power || 0)} Power · Lv.${ex.level || 0} · Story ${ex.story || 0} · Best Wave ${ex.best_wave || ex.wave || 0}${ramSuffix}`;

  const eqHeroes = ex.equipped_heroes || [];
  const eqGear = ex.equipped_gear || [];
  const unopenedUnits = ex.unopened_units || [];
  const accListings = ex.auction_listings || [];
  const aucInvHtml = accListings.length > 0
    ? `<div>
        <div class="inv-cat-title">🔨 Active Auction Listings <span class="tab-pill">${accListings.length}</span></div>
        <div class="ws-hold-pills">
          ${accListings.map((al) => {
            const pNow = al.cur > 0 ? al.cur : al.start;
            return `<span class="ws-hold-pill" style="border-color:rgba(250,204,21,0.55);">${renderAplPillIcon(al.item_id, al.kind === "Item" ? "Gear" : al.kind, al.rarity)} ${escHtml(al.name)}${al.qty > 1 ? ` ×${al.qty}` : ""} <strong class="mono" style="color:#fde047;">💎 ${fmtCompact(pNow)}</strong>${al.bids > 0 ? ` <span class="ws-evo-badge">${al.bids} bid</span>` : ""}</span>`;
          }).join("")}
        </div>
      </div>`
    : "";
  const unopenedHtml = unopenedUnits.length > 0
    ? `<div>
        <div class="inv-cat-title">📦 Unopened Units (In Bag) <span class="tab-pill">${unopenedUnits.reduce((s, x) => s + Number(x.count || 1), 0)}</span></div>
        <div class="ws-hold-pills">
          ${unopenedUnits.map((u) => `<span class="ws-hold-pill" style="border-color:rgba(232,121,249,0.55);">${renderAplPillIcon(u.id, "Hero", u.rarity)} ${escHtml(u.name)} <span class="ws-evo-badge" style="background:rgba(192,38,211,0.35);color:#f5d0fe;">UNOPENED</span> <strong class="mono">× ${fmtNum(u.count || 1)}</strong></span>`).join("")}
        </div>
      </div>`
    : "";
  const eqHeroHtml = eqHeroes.length > 0
    ? `<div>
        <div class="inv-cat-title">Active Team (Equipped Units) <span class="tab-pill">${eqHeroes.length}</span></div>
        <div class="ws-hold-pills">
          ${eqHeroes.map((h) => `<span class="ws-hold-pill">${renderAplPillIcon(h.id, "Hero", h.rarity, h.evo)} ${escHtml(h.name)} <strong class="mono" style="color:#fde047;">Lv.${fmtNum(h.lv || 1)}</strong>${h.evo ? `<span class="ws-evo-badge">EVO</span>` : ""}</span>`).join("")}
        </div>
      </div>`
    : "";
  const eqGearHtml = eqGear.length > 0
    ? `<div>
        <div class="inv-cat-title">Equipped Gear <span class="tab-pill">${eqGear.length}</span></div>
        <div class="ws-hold-pills">
          ${eqGear.map((g) => `<span class="ws-hold-pill">${renderAplPillIcon(g.id, "Gear", g.rarity)} ${escHtml(g.name)} <span class="ws-plus-badge mono" style="padding:1px 5px;font-size:10.5px;">+${Number(g.lv || 0)}</span> <span class="muted-xs">(${escHtml(g.hero || "-")})</span></span>`).join("")}
        </div>
      </div>`
    : "";

  const renderSection = (title, list, kind = "Hero") => {
    if (!list || list.length === 0) return "";
    return `
      <div>
        <div class="inv-cat-title">${title} <span class="tab-pill">${list.length}</span></div>
        <div class="ws-hold-pills">
          ${list
            .map((it) =>
              kind === "Currency"
                ? `<span class="ws-hold-pill">${itemIcon(it.name)} ${escHtml(it.name)} <strong class="mono">× ${fmtNum(it.count)}</strong></span>`
                : `<span class="ws-hold-pill">${renderAplPillIcon(it.id, kind, it.rarity)} ${escHtml(it.name)} <strong class="mono">× ${fmtNum(it.count)}</strong></span>`
            )
            .join("")}
        </div>
      </div>`;
  };

  const currList = [];
  if (ex.gems > 0) currList.push({ name: "Gems", count: ex.gems });
  const itMap = ex.items || {};
  Object.entries(itMap)
    .filter(([, v]) => Number(v) > 0)
    .sort((a, b) => Number(b[1]) - Number(a[1]))
    .forEach(([k, v]) => currList.push({ name: k, count: v }));

  const sortByTier = (arr) =>
    [...(arr || [])].sort((a, b) => {
      const ra = ALL_TIERS.indexOf(a.rarity);
      const rb = ALL_TIERS.indexOf(b.rarity);
      if (ra !== rb) return (ra < 0 ? 99 : ra) - (rb < 0 ? 99 : rb);
      return Number(b.count || 1) - Number(a.count || 1);
    });

  const html =
    aucInvHtml +
    unopenedHtml +
    eqHeroHtml +
    eqGearHtml +
    renderSection("Hero", sortByTier(ex.heroes), "Hero") +
    renderSection("Pet", sortByTier(ex.pets), "Pet") +
    renderSection("Gear", sortByTier(ex.gear), "Gear") +
    renderSection("Currency & Resources", currList, "Currency");

  document.getElementById("invModalBody").innerHTML =
    html || `<div class="muted-xs">Belum ada inventory snapshot untuk akun ini.</div>`;
  document.getElementById("invModal").classList.remove("hidden");
}

function closeInvModal() {
  document.getElementById("invModal").classList.add("hidden");
}

// ---------- Helpers ----------

async function api(url, options = {}) {
  const res = await fetch(url, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(data.detail || `HTTP ${res.status}`);
  }
  return data;
}

function showToast(msg, isError = false) {
  const el = document.getElementById("toast");
  el.textContent = msg;
  el.classList.toggle("error", isError);
  el.classList.remove("hidden");
  clearTimeout(showToast._t);
  showToast._t = setTimeout(() => el.classList.add("hidden"), 3800);
}

function fmtUptime(sec) {
  if (!sec || sec <= 0) return "-";
  const h = Math.floor(sec / 3600);
  const m = Math.floor((sec % 3600) / 60);
  const s = sec % 60;
  if (h > 0) return `${h}j ${m}m`;
  if (m > 0) return `${m}m ${s}d`;
  return `${s}d`;
}

function escHtml(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

// ---------- Navigation ----------

document.querySelectorAll(".nav-tab").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".nav-tab").forEach((b) => b.classList.remove("active"));
    document.querySelectorAll(".view").forEach((v) => v.classList.remove("active"));
    btn.classList.add("active");
    document.getElementById(`view-${btn.dataset.view}`).classList.add("active");
    updateBreadcrumb(btn.dataset.view);
    if (btn.dataset.view === "admin-users" && isOwner) fetchAdminUsersAndKeys();
    if (btn.dataset.view === "admin-games" && isOwner) fetchAdminGames();
    renderAll();
  });
});

document.querySelectorAll("#statusFilterPills .pill").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll("#statusFilterPills .pill").forEach((b) => b.classList.remove("active"));
    btn.classList.add("active");
    statusFilter = btn.dataset.filter;
    renderOverview();
  });
});

document.getElementById("launchProfileSelect").addEventListener("change", renderProfilePills);

// ---------- WebSocket Live Feed ----------

function connectWS() {
  const proto = location.protocol === "https:" ? "wss:" : "ws:";
  ws = new WebSocket(`${proto}//${location.host}/ws`);
  const dot = document.getElementById("wsDot");
  const txt = document.getElementById("wsStatusText");

  ws.onopen = () => {
    dot.classList.add("online");
    if (txt) txt.textContent = "Live";
  };

  ws.onmessage = (ev) => {
    try {
      const next = JSON.parse(ev.data);
      const firstLoad = state === null;
      state = next;
      renderTopBar();
      if (firstLoad || document.getElementById("view-overview")?.classList.contains("active")) {
        renderOverview();
      }
      if (document.getElementById("view-trackstats")?.classList.contains("active")) {
        renderTrackStatsView();
      }
      if (firstLoad) {
        gsDraft = JSON.parse(JSON.stringify(state.game_settings || {}));
        syncDropdowns();
        renderTrackStatsView();
        renderVault();
        renderProxies();
        renderScriptsList();
        renderProfilesList();
        renderGameSettings();
      } else {
        syncDropdowns();
        if (document.getElementById("view-accounts").classList.contains("active")) {
          renderVault();
        }
        if (document.getElementById("view-proxies").classList.contains("active")) {
          renderProxies();
        }
        if (document.getElementById("view-trade")?.classList.contains("active")) {
          renderTradeView();
        }
      }
    } catch (e) {
      console.error(e);
    }
  };

  ws.onclose = (ev) => {
    dot.classList.remove("online");
    if (ev.code === 4401 || ev.code === 4403) {
      showAuthOverlay(false);
      return;
    }
    if (txt) txt.textContent = "Menyambung ulang...";
    if (currentUser) setTimeout(connectWS, 2000);
  };
}

function renderAll() {
  if (!state) return;
  if (!gsDraft && state.game_settings) {
    gsDraft = JSON.parse(JSON.stringify(state.game_settings));
  }
  renderTopBar();
  syncDropdowns();
  renderOverview();
  renderTrackStatsView();
  renderGameSettings();
  renderVault();
  renderProxies();
  renderTradeView();
  renderScriptsList();
  renderProfilesList();
  if (isOwner) renderAdminGames();
}

// ---------- Top Bar ----------

function renderTopBar() {
  const h = state.host || { cpu_pct: 0, ram_used_gb: 0, ram_total_gb: 0 };
  const s = state.summary;
  const nodes = state.remote_nodes || [];

  if (state.user) {
    currentUser = state.user;
    isOwner = !!state.user.is_owner;
    document.body.classList.toggle("is-owner", isOwner);
  }

  const setTxt = (id, val) => {
    const el = document.getElementById(id);
    if (el) el.textContent = val;
  };

  setTxt("topRunningCnt", s.running);
  setTxt("topIssuesCnt", s.issues);
  const topRes = document.getElementById("topResourcePill");
  if (topRes && isOwner) {
    topRes.innerHTML = `<span>${s.total_tab_ram_mb || 0} MB</span><span class="divider">·</span><span>CPU ${h.cpu_pct || 0}%</span>`;
  }

  // Sidebar pills, node dot, capacity meter, and folders list
  setTxt("navAccCount", s.total);
  setTxt("navTrackPill", s.running);
  setTxt("navProxyCount", (state.proxies || []).filter((p) => p.enabled).length);
  const trPill = document.getElementById("navTradePill");
  if (trPill) {
    const trActive = !!state?.trade?.active;
    trPill.classList.toggle("hidden", !trActive);
    if (trActive) {
      const done = state.trade.completed_count || 0;
      const tot = done + (state.trade.active_count || 0) + (state.trade.queued_count || 0);
      trPill.textContent = tot > 0 ? `${done}/${tot}` : "LIVE";
    }
  }

  const sbIss = document.getElementById("sbIssuesBadge");
  if (sbIss) {
    sbIss.textContent = s.issues;
    sbIss.classList.toggle("hidden", s.issues <= 0);
  }
  const sbDot = document.getElementById("sbNodeDot");
  if (sbDot) sbDot.classList.toggle("online", nodes.length > 0);

  const maxTabs = isOwner ? 1200 : Number(currentUser?.max_tabs || 0);
  setTxt("sbTabsMeter", isOwner ? `${s.running} / ∞` : `${s.running} / ${maxTabs}`);
  const fill = document.getElementById("sbTabsFill");
  if (fill) {
    const pct = maxTabs > 0 ? Math.min(100, Math.max(s.running > 0 ? 3 : 0, (s.running / maxTabs) * 100)) : 0;
    fill.style.width = `${pct}%`;
  }
  setTxt(
    "sbResMeta",
    isOwner
      ? `${s.total_tab_ram_mb || 0} MB RAM · CPU ${h.cpu_pct || 0}%`
      : `${s.total} accounts · ${fmtExpiry(currentUser?.expires_at)}`
  );

  // Sidebar Folders
  const vaults = state.vaults || [];
  setTxt("sbFolderCount", vaults.length);
  const fList = document.getElementById("sbFoldersList");
  if (fList) {
    const fHtml =
      vaults.length > 0
        ? vaults
            .map(
              (v) => `
            <button class="ws-sb-folder-btn ${selectedVaultId === v.id ? "active" : ""}" onclick="jumpToVault(${v.id})" title="${escHtml(v.game_name)}">
              ${folderIconSvg(v.color || "#10b981", 14)}
              <span style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">${escHtml(v.name)}</span>
              <span class="cnt mono">${v.running_accounts}/${v.total_accounts}</span>
            </button>`
            )
            .join("")
        : `<div class="muted-xs" style="padding:4px 11px;">No folders yet</div>`;
    patchHtmlKeepScroll(fList, fHtml, "sbFoldersList");
  }

  // Performance sub-view metrics (hide host CPU/RAM from members)
  const ts = state.trackstats || {};
  setTxt("perfRunning", s.running);
  setTxt("perfTotalSub", `of ${s.total} accounts`);
  if (isOwner) {
    setTxt("perfCard2Label", "Avg RAM / Tab");
    setTxt("perfAvgRam", `${s.avg_tab_ram_mb || 0} MB`);
    setTxt("perfTotalRamSub", `Total ${s.total_tab_ram_mb || 0} MB`);
    setTxt("perfCard3Label", "Host CPU & RAM");
    setTxt("perfHostCpu", `${h.cpu_pct || 0}%`);
    setTxt("perfHostRamSub", `${h.ram_used_gb || 0} / ${h.ram_total_gb || 0} GB used`);
  } else {
    setTxt("perfCard2Label", "Total Gems");
    setTxt("perfAvgRam", fmtCompact(ts.total_gems || 0));
    setTxt("perfTotalRamSub", `${fmtNum(ts.total_mythic_plus || 0)} Mythic+ units`);
    setTxt("perfCard3Label", "Avg Story / Wave");
    setTxt("perfHostCpu", `${ts.avg_story || 0} / ${Math.round(ts.avg_best_wave || 0)}`);
    setTxt("perfHostRamSub", `Best wave ${ts.max_best_wave || 0}`);
  }
  setTxt("perfBattles", fmtNum(ts.total_battles || 0));
  setTxt("perfGphSub", `${fmtCompact(ts.gems_per_hour || 0)} Gems/h`);
  const perfFeed = document.getElementById("perfEventFeed");
  if (perfFeed && resultsSubTab === "performance") {
    const pfHtml =
      (state.events || []).length === 0
        ? `<div class="muted-xs">No recent activity.</div>`
        : state.events
            .slice(0, 20)
            .map(
              (ev) => `
          <div class="event-item ${escHtml(ev.level)}">
            <span class="event-time mono">${escHtml(ev.time_str)}</span>
            <span>${escHtml(ev.message)}</span>
          </div>`
            )
            .join("");
    patchHtmlKeepScroll(perfFeed, pfHtml, "perfEventFeed");
  }
}

function renderTrackStatsView() {
  if (!state) return;
  const rawTs = state.trackstats || {};
  const allAccounts = state.accounts || [];
  const winLabel = tsGainWin === "1h" ? "1 h" : "24 h";

  const setTxt = (id, val) => {
    const el = document.getElementById(id);
    if (el) el.textContent = val;
  };

  // Multi-Game Switcher Pills (curated by Owner; regular users can only select)
  const games = state.games || [];
  if (selectedGameId === null || !games.some((g) => g.id === selectedGameId)) {
    selectedGameId = games.length > 0 ? games[0].id : null;
  }
  const activeGame = games.find((g) => g.id === selectedGameId) || games[0] || { id: 0, name: "Anime Pixel Legends", mode: "animepixel", place_id: 127888232241302 };
  const gameRail = document.getElementById("tsGameSwitcher");
  if (gameRail) {
    const railHtml = games
      .map(
        (g) => `
      <button class="ws-game-pill ${activeGame.id === g.id ? "active" : ""}" onclick="selectGameTrack(${g.id})">
        <span class="nf-vault-dot" style="background:${escHtml(g.accent || "#10b981")};width:7px;height:7px;"></span>
        <span>${escHtml(g.name)}</span>
        <span class="mono" style="opacity:0.7;font-size:11px;">${g.account_count || 0}</span>
      </button>`
      )
      .join("");
    patchHtmlKeepScroll(gameRail, railHtml, "tsGameSwitcher");
  }

  // Folder dropdown sync (uses unique vault.id so folders with identical names never collide!)
  const folderSel = document.getElementById("tsFolderFilter");
  if (folderSel) {
    const prev = folderSel.value || "ALL";
    const vaults = (state.vaults || []).filter((v) => !activeGame?.id || !v.game_id || v.game_id === activeGame.id);
    const opts =
      `<option value="ALL">All Folders (${vaults.length})</option>` +
      vaults
        .map((v) => {
          const cnt = allAccounts.filter((a) => String(a.vault_id || "") === String(v.id)).length;
          return `<option value="${escHtml(String(v.id))}">${escHtml(v.name)} (${cnt})</option>`;
        })
        .join("");
    if (folderSel.innerHTML !== opts) {
      folderSel.innerHTML = opts;
      if ([...folderSel.options].some((o) => o.value === prev)) folderSel.value = prev;
    }
  }
  const folderVal = folderSel?.value || "ALL";

  // Scope accounts by active game AND selected folder!
  const accounts = allAccounts.filter((a) => {
    if (activeGame && activeGame.id && a.game_id && a.game_id !== activeGame.id) return false;
    if (folderVal !== "ALL" && String(a.vault_id || "") !== String(folderVal)) return false;
    return true;
  });
  const isAllScope = folderVal === "ALL" && accounts.length === allAccounts.length;
  const ts = buildScopedTrackStats(accounts, rawTs, isAllScope);
  lastScopedTrackStats = ts;
  lastScopedAccounts = accounts;
  lastScopedFolderLabel = folderVal === "ALL" ? "All Folders" : (folderSel?.selectedOptions?.[0]?.textContent || "Selected Folder");
  const gains = (ts.gains && ts.gains[tsGainWin]) || { gems: 0, story: 0, wave: 0, mythic: 0 };

  // Toggle APL RPG Game Window vs Universal / Chop a Tree Panel based on active game mode
  const isApl = activeGame.mode === "animepixel";
  syncTsTableSchema(isApl, activeGame);
  document.getElementById("aplKpiGrid")?.classList.toggle("hidden", !isApl);
  document.getElementById("tsGainsWrap")?.classList.toggle("hidden", !isApl);
  document.getElementById("aplGameWindow")?.classList.toggle("hidden", !isApl);
  document.getElementById("uniKpiGrid")?.classList.toggle("hidden", isApl);
  document.getElementById("universalGamePanel")?.classList.toggle("hidden", isApl);

  let uni = null;
  if (!isApl) {
    uni = buildUniversalTrackStats(accounts, activeGame);
    lastUniversalStats = uni;
    const isChop = isChopTreeGame(activeGame);
    const gameVaults = (state.vaults || []).filter((v) => v.game_id === activeGame.id);
    const activeVaultRegions = [...new Set(
      gameVaults.map((v) => {
        if (v.proxy_mode === "countries" && (v.proxy_countries || []).length > 0) return v.proxy_countries.join("/");
        if (v.proxy_mode === "direct") return "Direct";
        if (v.proxy_mode === "custom") return v.proxy_group || "Custom";
        return `Smart (${state?.smartproxy?.gateway_default_country || "ID"})`;
      })
    )];

    // 5 Universal / Chop a Tree Summary KPI Cards
    setTxt("uniKpi1Label", "Accounts");
    setTxt("uniKpi1Val", fmtNum(uni.accounts));
    setTxt("uniKpi1Sub", `${uni.running} running · ${uni.issues > 0 ? `${uni.issues} issue · ` : ""}${uni.stopped} stopped`);

    const kpi2Card = document.getElementById("uniKpiCard2");
    const kpi2Lbl = document.getElementById("uniKpi2Label");
    const kpi2Val = document.getElementById("uniKpi2Val");
    if (isChop) {
      kpi2Card?.classList.add("uni-kpi-pcoin");
      if (kpi2Lbl) kpi2Lbl.innerHTML = `${PCOIN_SVG} Playtime Coins (P)`;
      if (kpi2Val) {
        kpi2Val.className = "ws-kpi-val mono pcoin-text";
        kpi2Val.textContent = `${fmtCompact(uni.playtimeTotal)} P`;
        kpi2Val.title = `Total ${fmtNum(uni.playtimeTotal)} Playtime Coins (P) · Avg ${fmtNum(uni.playtimeAvg)} P`;
      }
      setTxt(
        "uniKpi2Sub",
        uni.playtimeBest > 0
          ? `best ${fmtCompact(uni.playtimeBest)} P (${uni.playtimeBestAcc})${uni.playtimePerHour > 0 ? ` · +${fmtNum(uni.playtimePerHour)}/h` : ""}`
          : uni.playtimePerHour > 0
          ? `+${fmtNum(uni.playtimePerHour)} P/h (${uni.running}×60/h)`
          : "+1 P / menit online"
      );

      setTxt("uniKpi3Label", uni.primaryLabel);
      setTxt("uniKpi3Val", uni.primaryTotal > 0 ? fmtCompact(uni.primaryTotal) : "0");
      setTxt(
        "uniKpi3Sub",
        uni.primaryBest > 0 ? `best ${fmtCompact(uni.primaryBest)} (${uni.primaryBestAcc})` : "Waiting for live stats"
      );

      setTxt("uniKpi4Label", "Eggs & Fruits");
      setTxt("uniKpi4Val", fmtCompact(uni.eggsTotal + uni.itemsTotal));
      setTxt("uniKpi4Sub", `${uni.eggs.length} eggs/pets · ${uni.items.length} fruits/bag`);
    } else {
      kpi2Card?.classList.remove("uni-kpi-pcoin");
      setTxt("uniKpi2Label", uni.primaryLabel);
      if (kpi2Val) {
        kpi2Val.className = "ws-kpi-val mono text-emerald";
        kpi2Val.textContent = uni.primaryTotal > 0 ? fmtCompact(uni.primaryTotal) : "0";
      }
      setTxt(
        "uniKpi2Sub",
        uni.primaryBest > 0 ? `best ${fmtCompact(uni.primaryBest)} (${uni.primaryBestAcc})` : "Waiting for live TrackStats"
      );

      setTxt("uniKpi3Label", "Units & Pets");
      setTxt("uniKpi3Val", fmtCompact(uni.eggsTotal));
      setTxt("uniKpi3Sub", `${uni.eggs.length} unique tracked`);

      setTxt("uniKpi4Label", "Items & Resources");
      setTxt("uniKpi4Val", fmtCompact(uni.itemsTotal > 0 ? uni.itemsTotal : uni.resources.length));
      setTxt(
        "uniKpi4Sub",
        uni.items.length > 0 ? `${uni.items.length} item types held` : `${uni.resources.length} resource metrics`
      );
    }

    setTxt("uniKpi5Label", "Folders & Uptime");
    setTxt("uniKpi5Val", fmtNum(gameVaults.length));
    setTxt("uniKpi5Sub", uni.avgUptimeSec > 0 ? `avg uptime ${fmtUptime(uni.avgUptimeSec)}` : activeVaultRegions.join(" · ") || "No folder yet");

    // Panel Header & Tab Labels
    const dotEl = document.getElementById("uniGameDot");
    if (dotEl) dotEl.style.background = activeGame.accent || "#f59e0b";
    setTxt("uniGameTitle", activeGame.name);
    setTxt("uniGamePlacePill", activeGame.place_id ? `Place ${activeGame.place_id}` : "Any Place");
    setTxt(
      "uniGameSub",
      `${accounts.length} accounts · ${gameVaults.length} ${gameVaults.length === 1 ? "folder" : "folders"}${activeVaultRegions.length ? ` · Proxy: ${activeVaultRegions.join(", ")}` : ""}`
    );

    const startBtn = document.getElementById("btnUniStartFolder");
    if (startBtn) startBtn.style.display = gameVaults.length > 0 && accounts.length > 0 ? "" : "none";

    const eggsBtn = document.getElementById("uniTabBtnEggs");
    if (eggsBtn) {
      eggsBtn.innerHTML = `${isChop ? "Eggs &amp; Pets" : "Units &amp; Pets"} <span class="tab-pill" id="uniTabBadgeEggs">${uni.eggs.length}</span>`;
    }
    const itemsBtn = document.getElementById("uniTabBtnItems");
    if (itemsBtn) {
      itemsBtn.innerHTML = `${isChop ? "Fruits &amp; Bag" : "Inventory &amp; Bag"} <span class="tab-pill" id="uniTabBadgeItems">${uni.items.length}</span>`;
    }
    setTxt("uniTabBadgeOverview", accounts.length);
    setTxt("uniTabBadgeRes", uni.resources.length);
    setTxt("tsTabAccCount", accounts.length);
    setTxt("tsTabItemCount", uni.allItems.length);

    document.querySelectorAll("#uniTabBar .uni-tab-btn").forEach((b) => {
      b.classList.toggle("active", b.dataset.unitab === uniTab);
    });

    const uniQ = (document.getElementById("uniSearchInput")?.value || "").toLowerCase().trim();
    const uniBody = document.getElementById("uniPanelBody");
    if (uniBody) {
      let bodyHtml = "";
      const renderUniCards = (list, emptyTitle, emptyHint) => {
        const filtered = list.filter(
          (x) => !uniQ || x.name.toLowerCase().includes(uniQ) || x.kind.toLowerCase().includes(uniQ) || x.rarity.toLowerCase().includes(uniQ)
        );
        if (filtered.length === 0) {
          return `<div class="uni-empty"><strong>${escHtml(emptyTitle)}</strong><span>${escHtml(emptyHint)}</span></div>`;
        }
        return `
          <div class="uni-item-grid uni-scroll">
            ${filtered
              .map((it) => {
                const col = RARITY_COLOR[it.rarity] || "#38bdf8";
                const isActive = uniSelectedItem?.id === it.id && uniSelectedItem?.kind === it.kind;
                return `
                  <button type="button" class="uni-item-card ${isActive ? "selected" : ""}" onclick="filterAccountsByUniItem('${escHtml(it.id)}','${escHtml(it.kind)}')">
                    <div class="uni-item-top">
                      <span class="uni-kind-tag" style="color:${col};border-color:${col}55;">${escHtml(it.kind)}</span>
                      <span class="uni-item-qty mono">×${fmtCompact(it.total)}</span>
                    </div>
                    <div class="uni-item-name" title="${escHtml(it.name)}">${escHtml(it.name)}</div>
                    <div class="uni-item-foot">
                      <span class="muted-xs">${it.accounts} ${it.accounts === 1 ? "account" : "accounts"}</span>
                      <span class="uni-rar-dot" style="background:${col};" title="${escHtml(it.rarity)}"></span>
                    </div>
                  </button>`;
              })
              .join("")}
          </div>`;
      };

      if (uniTab === "overview") {
        const filteredAccs = accounts.filter(
          (a) => !uniQ || `${a.label} ${a.primary_metric} ${a.secondary_metric} ${a.activity} ${a.group_name}`.toLowerCase().includes(uniQ)
        );
        const topResHtml =
          uni.resources.length > 0
            ? `<div class="uni-res-strip">
                ${uni.resources
                  .slice(0, 6)
                  .map(
                    (r) => `
                  <button type="button" class="uni-res-chip ${r.id === "res_playtime_coins" ? "pcoin-chip" : ""}" onclick="filterAccountsByUniItem('${escHtml(r.id)}','${escHtml(r.kind)}')">
                    <span class="uni-res-lbl">${r.id === "res_playtime_coins" ? `${PCOIN_SVG} ` : ""}${escHtml(r.name)}</span>
                    <strong class="mono">${fmtCompact(r.total)}${r.id === "res_playtime_coins" ? " P" : ""}</strong>
                  </button>`
                  )
                  .join("")}
              </div>`
            : "";

        if (filteredAccs.length === 0) {
          const folderChips = gameVaults
            .map(
              (v) => `
                <button type="button" class="uni-folder-jump" onclick="jumpToVault(${v.id})">
                  <span class="nf-vault-dot" style="background:${escHtml(v.color || activeGame.accent || "#f59e0b")};"></span>
                  <strong>${escHtml(v.name)}</strong>
                  <span class="muted-xs mono">Open folder →</span>
                </button>`
            )
            .join("");
          bodyHtml = `
            <div class="uni-empty">
              <strong>${accounts.length === 0 ? `Belum ada akun di ${escHtml(activeGame.name)}` : "Tidak ada akun yang cocok dengan pencarian"}</strong>
              <span>${
                accounts.length === 0
                  ? isChop
                    ? "Tambahkan atau pindahkan akun ke folder CHOP TREE untuk memantau Playtime Coins (P), Coins, Chocolate, Eggs, Fruits, dan live status di sini."
                    : "Tambahkan atau pindahkan akun ke folder game ini untuk memantau live TrackStats di sini."
                  : "Coba ubah kata kunci pencarian."
              }</span>
              ${folderChips ? `<div class="uni-folder-jumps">${folderChips}</div>` : ""}
            </div>`;
        } else {
          bodyHtml = `
            ${topResHtml}
            <div class="uni-acc-grid uni-scroll">
              ${filteredAccs
                .map((a) => {
                  const h = extractAccountUniversalHoldings(a);
                  return `
                    <div class="uni-acc-card" onclick="openInvModal(${a.id})">
                      <div class="uni-acc-head">
                        <strong class="mono">${escHtml(a.label)}</strong>
                        ${renderAccStatusBadge(a, false)}
                      </div>
                      ${isChop ? `<div class="uni-acc-pcoin mono">${PCOIN_SVG} ${fmtNum(h.playtimeCoins)} P${a.status === "running" ? `<span class="pcoin-rate">+60/h</span>` : ""}</div>` : ""}
                      <div class="uni-acc-primary mono">${escHtml(a.primary_metric || "Waiting stats...")}</div>
                      <div class="uni-acc-secondary mono">${escHtml(a.secondary_metric || "-")}</div>
                      <div class="uni-acc-meta">
                        <span>${escHtml(a.activity || a.status)}</span>
                        <span class="mono">${h.totalHeld > 0 ? `${fmtCompact(h.totalHeld)} items` : a.uptime_sec > 0 ? fmtUptime(a.uptime_sec) : a.group_name}</span>
                      </div>
                    </div>`;
                })
                .join("")}
            </div>`;
        }
      } else if (uniTab === "eggs") {
        bodyHtml = renderUniCards(
          uni.eggs,
          isChop ? "Belum ada data Eggs & Pets" : "Belum ada data Units & Pets",
          isChop
            ? "Saat script mengirim data eggs / pets / mounts (mis. Yule Reindeer, Krampus, Egg), ringkasannya muncul otomatis di sini."
            : "Saat script mengirim data pets atau units di extra TrackStats, datanya muncul otomatis di sini."
        );
      } else if (uniTab === "items") {
        bodyHtml = renderUniCards(
          uni.items,
          isChop ? "Belum ada data Fruits, Axes & Bag" : "Belum ada data Inventory",
          isChop
            ? "Fruit, mutasi (Chocolate/Gold), Axe, dan item tas yang dikirim script akan dikelompokkan otomatis di sini."
            : "Item inventory yang dikirim script di extra.items akan muncul otomatis di sini."
        );
      } else if (uniTab === "resources") {
        bodyHtml = renderUniCards(
          uni.resources,
          "Belum ada data Resources",
          isChop
            ? "Coins, Chocolate, Trees Chopped, Zone, dan stat numerik lain yang dikirim TrackStats akan dijumlahkan otomatis di sini."
            : "Stat numerik & currency yang dikirim TrackStats akan dijumlahkan otomatis di sini."
        );
      }
      patchHtmlKeepScroll(uniBody, bodyHtml, "uniPanelBody", ".uni-scroll");
    }

    setTxt(
      "uniFooterLeft",
      `${accounts.length} accounts · ${uni.eggs.length + uni.items.length} unique items · ${uni.resources.length} tracked stats`
    );
    setTxt(
      "uniFooterRight",
      isChop ? "Chop a Tree & Grow an Egg · Live TrackStats" : `${activeGame.name} · Universal TrackStats`
    );
  }

  let visibleAllItems = [];
  if (isApl) {
  // 7 Summary KPI Cards (includes Average Level & Average Power with click-to-breakdown!)
  setTxt("wsKpiAccounts", fmtNum(ts.accounts ?? accounts.length));
  setTxt("wsKpiRunningSub", `${ts.running || 0} running now`);
  const gemsEl = document.getElementById("wsKpiGems");
  if (gemsEl) {
    gemsEl.textContent = fmtCompact(ts.total_gems || 0);
    gemsEl.title = `${fmtNum(ts.total_gems || 0)} over ${accounts.length} accounts`;
  }
  const setGain = (id, val, fmtFn) => {
    const el = document.getElementById(id);
    if (!el) return;
    el.textContent = `+${fmtFn(val)} in ${winLabel}`;
    el.classList.toggle("gain-pos", Number(val || 0) > 0);
  };
  setGain("wsKpiGemsGain", gains.gems, fmtCompact);
  setTxt("wsKpiAvgLevel", fmtNum(ts.avg_level || 0));
  setTxt("wsKpiAvgLevelSub", `best Lv.${fmtNum(ts.best_level || 0)} · click detail`);
  const avgPwrEl = document.getElementById("wsKpiAvgPower");
  if (avgPwrEl) {
    avgPwrEl.textContent = fmtCompact(ts.avg_power || 0);
    avgPwrEl.title = `Avg ${fmtNum(ts.avg_power || 0)} · Total ${fmtNum(ts.total_power || 0)} · Best ${fmtNum(ts.best_power || 0)}`;
  }
  setTxt("wsKpiAvgPowerSub", `total ${fmtCompact(ts.total_power || 0)} · click detail`);
  setTxt("wsKpiStory", fmtNum(ts.avg_story || 0));
  setGain("wsKpiStoryGain", gains.story, fmtNum);
  setTxt("wsKpiWave", fmtNum(Math.round(ts.avg_best_wave || 0)));
  setGain("wsKpiWaveGain", gains.wave, fmtNum);
  setTxt("wsKpiMythic", fmtNum(ts.total_mythic_plus || 0));
  setGain("wsKpiMythicGain", gains.mythic, fmtNum);

  // Game Windows Tab Badges (filtered by visibleTiers)
  const heroes = ts.heroes || [];
  const gear = ts.gear || [];
  const pets = ts.pets || [];
  const currencies = ts.currencies || [];
  const eqHeroes = ts.equipped_heroes || [];
  const eqGear = ts.equipped_gear || [];
  const unopenedUnits = ts.unopened_units || [];
  const auctionListings = ts.auction_listings || [];
  const allItems = ts.all_items || [];
  if (gwSelectedItem) {
    gwSelectedItem =
      allItems.find((x) => x.id === gwSelectedItem.id && x.kind === gwSelectedItem.kind) ||
      allItems.find((x) => x.id === gwSelectedItem.id) ||
      null;
  }

  const visibleHeroes = heroes.filter((x) => isTierVisible(x.rarity));
  const visibleGear = gear.filter((x) => isTierVisible(x.rarity));
  const visiblePets = pets.filter((x) => isTierVisible(x.rarity));
  const visibleEqHeroes = eqHeroes.filter((x) => isTierVisible(x.rarity));
  const visibleEqGear = eqGear.filter((x) => isTierVisible(x.rarity));
  const visibleUnopened = unopenedUnits.filter((x) => isTierVisible(x.rarity));
  visibleAllItems = allItems.filter((x) => isTierVisible(x.rarity));

  setTxt("gwBadgeHeroes", visibleHeroes.length);
  setTxt("gwBadgeGear", visibleGear.length);
  setTxt("gwBadgeBag", currencies.length + visibleUnopened.length);
  setTxt("gwBadgePets", visiblePets.length);
  setTxt("gwBadgeUnopened", visibleUnopened.reduce((s, x) => s + Number(x.total || 0), 0));
  setTxt("gwBadgeAuction", auctionListings.length);
  setTxt("gwBadgeEquipped", visibleEqHeroes.length + visibleEqGear.length);
  setTxt("tsTabAccCount", accounts.length);
  setTxt("tsTabItemCount", visibleAllItems.length);

  renderGwTierBar();

  const gwTitles = { heroes: "Heroes", gear: "Gear", bag: "Bag", pets: "Pets", unopened: "Unopened Units (In Bag)", auction: "Active Auction Listings", equipped: "Equipped Team & Gear", progress: "Progress" };
  setTxt("gwTitlePill", gwTitles[gwTab] || "Heroes");
  const footerRight = document.getElementById("gwFooterRight");
  if (footerRight) footerRight.innerHTML = `${GEM_SVG} ${fmtCompact(ts.total_gems || 0)}`;

  const gwQ = (document.getElementById("gwSearchInput")?.value || "").toLowerCase().trim();
  const gwBody = document.getElementById("gwBody");
  if (gwBody) {
    let nextGwHtml = "";
    if (gwTab === "heroes" || gwTab === "gear" || gwTab === "pets") {
      const rawPool = gwTab === "heroes" ? heroes : gwTab === "gear" ? gear : pets;
      const tierPool = gwTab === "heroes" ? visibleHeroes : gwTab === "gear" ? visibleGear : visiblePets;
      const hiddenCount = Math.max(0, rawPool.length - tierPool.length);
      const list = tierPool.filter(
        (x) => !gwQ || x.name.toLowerCase().includes(gwQ) || x.rarity.toLowerCase().includes(gwQ)
      );
      const totalHeld = list.reduce((acc, x) => acc + (x.total || 0), 0);
      setTxt(
        "gwFooterLeft",
        `${list.length} ${gwTab} · ${fmtNum(totalHeld)} held${hiddenCount > 0 ? ` · ${hiddenCount} lower-tier hidden` : ""}`
      );

      const byRar = {};
      for (const item of list) {
        (byRar[item.rarity] = byRar[item.rarity] || []).push(item);
      }
      const groupsHtml = ALL_TIERS
        .filter((r) => byRar[r] && byRar[r].length > 0)
        .map((r) => {
          const arr = byRar[r];
          const color = RARITY_COLOR[r] || "#94a3b8";
          return `
            <div class="ws-rarity-group">
              <div class="ws-rarity-hdr">
                <span class="ws-rarity-tag ${rarClass(r)}">${escHtml(r)}</span>
                <span class="ws-rarity-line"></span>
                <span class="ws-rarity-cnt mono">${arr.length}</span>
              </div>
              <div class="ws-sprite-grid">
                ${arr
                  .map(
                    (it) => `
                  <div class="ws-sprite-card card-${escHtml(r)} ${gwSelectedItem?.id === it.id && gwSelectedItem?.kind === it.kind ? "selected" : ""}" onclick="selectGwItem('${escHtml(it.id)}','${escHtml(it.kind)}')">
                    <span class="ws-sprite-qty mono">×${fmtCompact(it.total)}</span>
                    <div class="ws-sprite-avatar" style="background:radial-gradient(circle at 30% 25%, ${color}55, #140c2c 80%);border-color:${color}aa;">${renderAplSprite(it.id, it.name, it.kind, r)}</div>
                    <div class="ws-sprite-name" title="${escHtml(it.name)}">${escHtml(it.name)}</div>
                    <div class="ws-sprite-acc">${it.accounts} ${it.accounts === 1 ? "account" : "accounts"}</div>
                  </div>`
                  )
                  .join("")}
              </div>
            </div>`;
        })
        .join("");

      const emptySingular = gwTab === "heroes" ? "hero" : gwTab === "gear" ? "gear piece" : "pet";
      const inspHtml = gwSelectedItem
        ? `
          <div class="ws-gw-box">
            <div class="ws-insp-hero">
              <div class="ws-sprite-avatar" style="margin:0;flex-shrink:0;background:radial-gradient(circle at 30% 25%, ${(RARITY_COLOR[gwSelectedItem.rarity] || "#38bdf8")}55, #140c2c 80%);border-color:${RARITY_COLOR[gwSelectedItem.rarity] || "#38bdf8"};">${renderAplSprite(gwSelectedItem.id, gwSelectedItem.name, gwSelectedItem.kind, gwSelectedItem.rarity)}</div>
              <div>
                <div class="ws-gw-box-title" style="margin-bottom:4px;">${escHtml(gwSelectedItem.name)}</div>
                <span class="ws-rarity-tag ${rarClass(gwSelectedItem.rarity)}">${escHtml(gwSelectedItem.rarity)}</span>
              </div>
            </div>
            <div class="ws-insp-stats">
              <div class="ws-insp-stat"><span>Held</span><strong class="mono">${fmtNum(gwSelectedItem.total)}</strong></div>
              <div class="ws-insp-stat"><span>Accounts</span><strong class="mono">${gwSelectedItem.accounts}</strong></div>
            </div>
            <div class="btn-group">
              <button class="btn btn-cyan btn-sm" style="flex:1;" onclick="filterAccountsBySelectedItem()">See accounts →</button>
              <button class="btn btn-ghost btn-sm" onclick="clearTsFilters()">Clear</button>
            </div>
          </div>`
        : `
          <div class="ws-gw-box" style="text-align:center;padding:22px 16px;">
            <div class="ws-gw-box-title">Select a ${emptySingular}</div>
            <div class="ws-gw-box-sub" style="margin-bottom:0;">Click one to list accounts holding it</div>
          </div>`;

      // Compute rarity holder breakdown matching current tab (heroes / gear / pets)
      const totalAccDenom = Math.max(1, accounts.length);
      let rarDist;
      if (gwTab === "heroes") {
        rarDist = (ts.rarity_dist || []).filter((rd) => isTierVisible(rd.rarity));
      } else {
        const holderByRar = {};
        for (const it of rawPool) {
          if (!isTierVisible(it.rarity)) continue;
          const set = (holderByRar[it.rarity] = holderByRar[it.rarity] || new Set());
          for (const hid of it.holders || []) set.add(hid);
        }
        rarDist = ALL_TIERS.filter((r) => isTierVisible(r)).map((r) => {
          const cnt = holderByRar[r] ? holderByRar[r].size : 0;
          return { rarity: r, accounts: cnt, pct: Math.round((cnt / totalAccDenom) * 100) };
        });
      }
      const rarBarsHtml = `
        <div class="ws-gw-box">
          <div class="ws-gw-box-title">${gwTab === "gear" ? "Gear Rarity" : gwTab === "pets" ? "Pet Rarity" : "Rarity"}</div>
          <div class="ws-gw-box-sub">Accounts holding each · click to filter</div>
          ${rarDist
            .map((rd) => {
              const c = RARITY_COLOR[rd.rarity] || "#94a3b8";
              return `
                <div class="ws-bar-row" onclick="toggleRarityFilter('${escHtml(rd.rarity)}')">
                  <div class="ws-bar-top">
                    <span class="ws-bar-label" style="color:${c};font-weight:600;">${escHtml(rd.rarity)}</span>
                    <span class="mono" style="color:#e9d5ff;">${rd.accounts} · ${rd.pct}%</span>
                  </div>
                  <div class="ws-bar-track"><div class="ws-bar-fill" style="width:${rd.pct}%;background:${c};"></div></div>
                </div>`;
            })
            .join("")}
        </div>`;

      const emptyMsg =
        hiddenCount > 0
          ? `No ${gwTab} match the selected tiers (${hiddenCount} lower-tier hidden). Click <strong>All</strong> above to view them.`
          : `No ${gwTab} data yet.`;

      nextGwHtml = `
        <div class="ws-gw-split">
          <div class="ws-gw-list-scroll">${groupsHtml || `<div class="muted-xs" style="padding:20px;">${emptyMsg}</div>`}</div>
          <div class="ws-gw-side">${inspHtml}${rarBarsHtml}</div>
        </div>`;
    } else if (gwTab === "auction") {
      const fAuc = auctionListings.filter(
        (x) => !gwQ || `${x.name} ${x.rarity} ${x.accLabel} ${x.group_name}`.toLowerCase().includes(gwQ)
      );
      const sellerCnt = new Set(fAuc.map((x) => x.accId)).size;
      const totalBids = fAuc.reduce((s, x) => s + Number(x.bids || 0), 0);
      const totalVal = fAuc.reduce((s, x) => s + Math.max(Number(x.cur || 0), Number(x.start || 0)), 0);
      const nowSec = Math.floor(Date.now() / 1000);
      const fmtRem = (expTs) => {
        if (!expTs || expTs <= 0) return "-";
        const rem = expTs - nowSec;
        if (rem <= 0) return "Settling…";
        const h = Math.floor(rem / 3600);
        const m = Math.floor((rem % 3600) / 60);
        const s = rem % 60;
        if (h > 0) return `${h}h ${m}m`;
        if (m > 0) return `${m}m ${String(s).padStart(2, "0")}s`;
        return `${s}s`;
      };
      setTxt(
        "gwFooterLeft",
        `${fAuc.length} active listings · ${sellerCnt} seller accounts · ${fmtNum(totalBids)} bids · est. ${fmtCompact(totalVal)} Gems`
      );
      const aucRowsHtml = fAuc.length === 0
        ? `<div class="muted-xs" style="padding:20px;text-align:center;">Belum ada listing Auction yang sedang berjalan di folder ini. Nyalakan <strong>Auto List Items on Auction</strong> di Game Settings → Auction House (atau listing manual di game).</div>`
        : fAuc.map((al) => {
            const rem = al.exp > 0 ? al.exp - nowSec : 9999;
            const statusCls = rem <= 0 || rem <= 300 ? "ending" : al.bids > 0 ? "bidding" : "open";
            const statusLbl = rem <= 0 ? "SETTLING" : rem <= 300 ? "ENDING" : al.bids > 0 ? `${al.bids} BID${al.bids > 1 ? "S" : ""}` : "OPEN";
            const spriteKind = al.kind === "Item" ? "Currency" : al.kind;
            const spriteHtml = al.kind === "Item"
              ? rpgEmblemSvg(al.name, "Currency", al.rarity)
              : renderAplSprite(al.item_id, al.name, spriteKind, al.rarity);
            const priceNow = al.cur > 0 ? al.cur : al.start;
            return `
              <div class="ws-auc-row" onclick="openInvModal(${al.accId})">
                <div class="ws-auc-item-cell">
                  <div class="ws-auc-sprite">${spriteHtml}</div>
                  <div style="min-width:0;">
                    <div style="font-weight:700;font-size:13px;color:#f8fafc;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;" title="${escHtml(al.name)}">
                      ${escHtml(al.name)}${al.lv > 0 ? ` <span class="ws-plus-badge mono" style="padding:1px 5px;font-size:10px;">+${al.lv}</span>` : ""}${al.qty > 1 ? ` <span class="mono" style="color:#fde047;">×${al.qty}</span>` : ""}
                    </div>
                    <div style="display:flex;align-items:center;gap:6px;margin-top:2px;">
                      <span class="ws-rarity-tag ${rarClass(al.rarity)}" style="font-size:10px;padding:1px 6px;">${escHtml(al.rarity)}</span>
                      <span class="muted-xs">${escHtml(al.kind)}</span>
                    </div>
                  </div>
                </div>
                <div style="min-width:0;">
                  <div style="display:flex;align-items:center;gap:6px;">
                    ${renderAccStatusBadge({ status: al.accStatus, last_error: "" }, false)}
                    <strong class="mono" style="font-size:12.5px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">${escHtml(al.accLabel)}</strong>
                  </div>
                  <div class="muted-xs">${escHtml(al.group_name)}</div>
                </div>
                <div class="mono">
                  <div style="font-size:13px;font-weight:800;color:${al.bids > 0 ? "#fde047" : "#38bdf8"};" title="Start: ${fmtNum(al.start)} · Current: ${fmtNum(al.cur)}">
                    💎 ${fmtNum(priceNow)}
                  </div>
                  <div class="muted-xs" style="font-size:11px;">
                    ${al.bids > 0 ? `Start ${fmtCompact(al.start)}` : "No bids yet"}${al.buyout > 0 ? ` · BO ${fmtCompact(al.buyout)}` : ""}
                  </div>
                </div>
                <div class="mono" style="font-size:12.5px;font-weight:700;color:${rem <= 300 ? "#fca5a5" : rem <= 900 ? "#fdba74" : "#cbd5e1"};">
                  ⏱ ${fmtRem(al.exp)}
                </div>
                <div style="text-align:right;">
                  <span class="ws-auc-pill ${statusCls}">${statusLbl}</span>
                </div>
              </div>`;
          }).join("");

      nextGwHtml = `
        <div class="ws-gw-list-scroll">
          <div class="ws-auc-summary">
            <div class="ws-prog-card"><div class="ws-prog-label">Active Listings</div><div class="ws-prog-val mono" style="color:#fde047;">${fmtNum(fAuc.length)}</div><div class="ws-prog-sub mono">${sellerCnt} seller accounts</div></div>
            <div class="ws-prog-card"><div class="ws-prog-label">Total Bids</div><div class="ws-prog-val mono" style="color:#34d399;">${fmtNum(totalBids)}</div><div class="ws-prog-sub mono">${fAuc.filter((x) => x.bids > 0).length} items with bids</div></div>
            <div class="ws-prog-card"><div class="ws-prog-label">Total Value</div><div class="ws-prog-val mono" style="color:#38bdf8;">${fmtCompact(totalVal)}</div><div class="ws-prog-sub mono">est. Gems (current/start)</div></div>
          </div>
          <div class="ws-prog-act-list">${aucRowsHtml}</div>
        </div>`;
    } else if (gwTab === "unopened") {
      const fUnopened = visibleUnopened.filter(
        (x) => !gwQ || x.name.toLowerCase().includes(gwQ) || x.rarity.toLowerCase().includes(gwQ)
      );
      const totalUnopened = fUnopened.reduce((s, x) => s + Number(x.total || 0), 0);
      setTxt(
        "gwFooterLeft",
        `${fUnopened.length} unopened unit types · ${fmtNum(totalUnopened)} total in bag · click any card to see accounts`
      );
      const unopenedCards = fUnopened
        .map((it) => {
          const color = RARITY_COLOR[it.rarity] || "#f472b6";
          return `
            <div class="ws-sprite-card card-${escHtml(it.rarity)}" onclick="openEquippedUsageModal('unopened','${escHtml(it.id)}')">
              <span class="ws-sprite-plus mono" style="background:linear-gradient(135deg,#c026d3,#7c3aed);">BAG</span>
              <span class="ws-sprite-qty mono">×${fmtNum(it.total)}</span>
              <div class="ws-sprite-avatar" style="background:radial-gradient(circle at 30% 25%, ${color}55, #140c2c 80%);border-color:${color}bb;">${renderAplSprite(it.id, it.name, "Hero", it.rarity)}</div>
              <div class="ws-sprite-name" title="${escHtml(it.name)} (Unopened)">${escHtml(it.name)}</div>
              <div class="ws-sprite-acc">${it.accounts} ${it.accounts === 1 ? "account" : "accounts"}</div>
            </div>`;
        })
        .join("");
      nextGwHtml = `
        <div class="ws-gw-list-scroll">
          <div class="ws-rarity-group">
            <div class="ws-rarity-hdr"><span class="ws-rarity-tag rar-Secret">📦 Unopened Units (In Bag)</span><span class="ws-rarity-line"></span><span class="ws-rarity-cnt mono">${fmtNum(totalUnopened)}</span></div>
            <div class="ws-sprite-grid">${unopenedCards || `<div class="muted-xs" style="padding:18px;">Belum ada unit unopened (Secret/Divine/Limited di Bag) yang terdeteksi di folder ini.</div>`}</div>
          </div>
        </div>`;
    } else if (gwTab === "bag") {
      const fUnopened = visibleUnopened.filter(
        (x) => !gwQ || x.name.toLowerCase().includes(gwQ) || x.rarity.toLowerCase().includes(gwQ)
      );
      const fCurr = currencies.filter((x) => !gwQ || x.name.toLowerCase().includes(gwQ));
      setTxt("gwFooterLeft", `${fUnopened.length} unopened units · ${fCurr.length} resources & currencies`);

      const unopenedBagCards = fUnopened
        .map((it) => {
          const color = RARITY_COLOR[it.rarity] || "#f472b6";
          return `
            <div class="ws-sprite-card card-${escHtml(it.rarity)}" onclick="openEquippedUsageModal('unopened','${escHtml(it.id)}')">
              <span class="ws-sprite-plus mono" style="background:linear-gradient(135deg,#c026d3,#7c3aed);">BAG</span>
              <span class="ws-sprite-qty mono">×${fmtNum(it.total)}</span>
              <div class="ws-sprite-avatar" style="background:radial-gradient(circle at 30% 25%, ${color}55, #140c2c 80%);border-color:${color}bb;">${renderAplSprite(it.id, it.name, "Hero", it.rarity)}</div>
              <div class="ws-sprite-name" title="${escHtml(it.name)} (Unopened)">${escHtml(it.name)}</div>
              <div class="ws-sprite-acc">${it.accounts} ${it.accounts === 1 ? "account" : "accounts"}</div>
            </div>`;
        })
        .join("");

      const currCards = fCurr
        .map(
          (c) => `
          <div class="ws-sprite-card card-Rare" onclick="selectGwItem('${escHtml(c.id)}','Currency'); filterAccountsBySelectedItem();">
            <span class="ws-sprite-qty mono">${fmtCompact(c.total)}</span>
            <div class="ws-sprite-avatar" style="background:radial-gradient(circle at 30% 25%, rgba(56,189,248,0.38), #140c2c 80%);border-color:rgba(56,189,248,0.7);">${rpgEmblemSvg(c.name, "Currency", "Rare")}</div>
            <div class="ws-sprite-name" title="${escHtml(c.name)}">${escHtml(c.name)}</div>
            <div class="ws-sprite-acc">${c.accounts} ${c.accounts === 1 ? "account" : "accounts"}</div>
          </div>`
        )
        .join("");

      const unopenedSectionHtml = fUnopened.length > 0
        ? `<div class="ws-rarity-group">
            <div class="ws-rarity-hdr"><span class="ws-rarity-tag rar-Secret">📦 Unopened Units (In Bag)</span><span class="ws-rarity-line"></span><span class="ws-rarity-cnt mono">${fUnopened.reduce((s, x) => s + Number(x.total || 0), 0)}</span></div>
            <div class="ws-sprite-grid">${unopenedBagCards}</div>
          </div>`
        : "";

      nextGwHtml = `
        <div class="ws-gw-list-scroll">
          ${unopenedSectionHtml}
          <div class="ws-rarity-group">
            <div class="ws-rarity-hdr"><span class="ws-rarity-tag rar-Rare">Currencies &amp; Resources</span><span class="ws-rarity-line"></span><span class="ws-rarity-cnt mono">${fCurr.length}</span></div>
            <div class="ws-sprite-grid">${currCards || `<div class="muted-xs">No resources yet.</div>`}</div>
          </div>
        </div>`;
    } else if (gwTab === "equipped") {
      const fEqHeroes = visibleEqHeroes.filter(
        (x) => !gwQ || x.name.toLowerCase().includes(gwQ) || x.rarity.toLowerCase().includes(gwQ)
      );
      const fEqGear = visibleEqGear.filter(
        (x) => !gwQ || x.name.toLowerCase().includes(gwQ) || x.rarity.toLowerCase().includes(gwQ)
      );
      setTxt(
        "gwFooterLeft",
        `${fEqHeroes.length} equipped units · ${fEqGear.length} equipped gear types · click any card to see accounts`
      );

      const eqHeroCards = fEqHeroes
        .map((it) => {
          const color = RARITY_COLOR[it.rarity] || "#94a3b8";
          return `
            <div class="ws-sprite-card card-${escHtml(it.rarity)}" onclick="openEquippedUsageModal('hero','${escHtml(it.id)}')">
              <span class="ws-sprite-plus mono" style="background:linear-gradient(135deg,#4f46e5,#7c3aed);">Lv.${it.avgLv || 1}</span>
              <span class="ws-sprite-qty mono">×${it.total}</span>
              <div class="ws-sprite-avatar" style="background:radial-gradient(circle at 30% 25%, ${color}55, #140c2c 80%);border-color:${color}aa;">${renderAplSprite(it.id, it.name, "Hero", it.rarity, (it.usages || []).some((u) => u.evo))}</div>
              <div class="ws-sprite-name" title="${escHtml(it.name)}">${escHtml(it.name)}</div>
              <div class="ws-sprite-acc">${it.accounts} ${it.accounts === 1 ? "account" : "accounts"}</div>
            </div>`;
        })
        .join("");

      const eqGearCards = fEqGear
        .map((it) => {
          const color = RARITY_COLOR[it.rarity] || "#94a3b8";
          const plusTxt = it.minLv === it.maxLv ? `+${it.maxLv}` : `+${it.minLv}..+${it.maxLv}`;
          return `
            <div class="ws-sprite-card card-${escHtml(it.rarity)}" onclick="openEquippedUsageModal('gear','${escHtml(it.id)}')">
              <span class="ws-sprite-plus mono">${plusTxt}</span>
              <span class="ws-sprite-qty mono">×${it.total}</span>
              <div class="ws-sprite-avatar" style="background:radial-gradient(circle at 30% 25%, ${color}55, #140c2c 80%);border-color:${color}aa;">${renderAplSprite(it.id, it.name, "Gear", it.rarity)}</div>
              <div class="ws-sprite-name" title="${escHtml(it.name)} (${plusTxt})">${escHtml(it.name)}</div>
              <div class="ws-sprite-acc">${it.accounts} ${it.accounts === 1 ? "account" : "accounts"}</div>
            </div>`;
        })
        .join("");

      nextGwHtml = `
        <div class="ws-gw-list-scroll">
          <div class="ws-rarity-group">
            <div class="ws-rarity-hdr">
              <span class="ws-rarity-tag rar-Mythic">Equipped Units (Active Team)</span>
              <span class="ws-rarity-line"></span>
              <span class="ws-rarity-cnt mono">${fEqHeroes.length}</span>
            </div>
            <div class="ws-sprite-grid">
              ${eqHeroCards || `<div class="muted-xs" style="padding:10px 4px;">Belum ada data unit yang dipakai (restart tab akun agar kirim snapshot terbaru).</div>`}
            </div>
          </div>
          <div class="ws-rarity-group" style="margin-top:16px;">
            <div class="ws-rarity-hdr">
              <span class="ws-rarity-tag rar-Legendary">Equipped Gear (with +Enhance)</span>
              <span class="ws-rarity-line"></span>
              <span class="ws-rarity-cnt mono">${fEqGear.length}</span>
            </div>
            <div class="ws-sprite-grid">
              ${eqGearCards || `<div class="muted-xs" style="padding:10px 4px;">Belum ada data gear yang dipakai (restart tab akun agar kirim snapshot terbaru).</div>`}
            </div>
          </div>
        </div>`;
    } else if (gwTab === "progress") {
      setTxt(
        "gwFooterLeft",
        `${accounts.length} tracked accounts · Total Power ${fmtCompact(ts.total_power || 0)} · Avg Lv.${ts.avg_level || 0}`
      );
      const progAccs = [...accounts]
        .filter((a) => !gwQ || `${a.label} ${a.activity} ${a.group_name}`.toLowerCase().includes(gwQ))
        .sort((a, b) => Number(b.extra?.power || 0) - Number(a.extra?.power || 0));
      const progRowsHtml =
        progAccs.length === 0
          ? `<div class="muted-xs" style="padding:10px 4px;">No accounts in this folder.</div>`
          : progAccs
              .map((a) => {
                const ex = a.extra || {};
                const lv = Number(ex.level || 0);
                const pwr = Number(ex.power || 0);
                const gph = getAccountGph(a);
                const act = a.activity || a.status || "-";
                return `
                  <div class="ws-prog-act-row" onclick="openInvModal(${a.id})">
                    <div style="display:flex;align-items:center;gap:8px;min-width:0;">
                      ${renderAccStatusBadge(a, false)}
                      <strong class="mono" style="font-size:12.5px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">${escHtml(a.label)}</strong>
                    </div>
                    <div class="mono" style="color:#fde047;font-weight:700;font-size:12.5px;">Lv.${fmtNum(lv)}</div>
                    <div class="mono" style="color:#fb923c;font-weight:700;font-size:12.5px;" title="Power: ${fmtNum(pwr)}">⚔ ${fmtCompact(pwr)}</div>
                    <div class="mono" style="color:${gph > 0 ? "#38bdf8" : "var(--muted)"};font-weight:700;font-size:12px;" title="${fmtNum(gph)} Gems/hour">${gph > 0 ? `+${fmtCompact(gph)}/h` : "-"}</div>
                    <div class="ws-prog-act-activity" title="${escHtml(act)}">${escHtml(act)}</div>
                  </div>`;
              })
              .join("");

      nextGwHtml = `
        <div class="ws-prog-grid">
          <div class="ws-prog-card clickable" onclick="openAvgBreakdownModal('power')" title="Klik untuk detail Power semua akun">
            <div class="ws-prog-label">Total Power ↗</div>
            <div class="ws-prog-val mono" style="color:#fb923c;" title="${fmtNum(ts.total_power || 0)}">${fmtCompact(ts.total_power || 0)}</div>
            <div class="ws-prog-sub mono">avg ${fmtCompact(ts.avg_power || 0)} · best ${fmtCompact(ts.best_power || 0)}</div>
          </div>
          <div class="ws-prog-card clickable" onclick="openAvgBreakdownModal('level')" title="Klik untuk detail Level semua akun">
            <div class="ws-prog-label">Average Level ↗</div>
            <div class="ws-prog-val mono">${ts.avg_level || 0}</div>
            <div class="ws-prog-sub mono">best Lv.${ts.best_level || 0}</div>
          </div>
          <div class="ws-prog-card clickable" onclick="openAvgBreakdownModal('wave')" title="Klik untuk detail Best Wave semua akun">
            <div class="ws-prog-label">Best Wave ↗</div>
            <div class="ws-prog-val mono">${ts.avg_best_wave || 0}</div>
            <div class="ws-prog-sub mono">best ${ts.max_best_wave || 0}</div>
          </div>
          <div class="ws-prog-card clickable" onclick="openAvgBreakdownModal('story')" title="Klik untuk detail Story semua akun">
            <div class="ws-prog-label">Story ↗</div>
            <div class="ws-prog-val mono">${ts.avg_story || 0}</div>
            <div class="ws-prog-sub mono">best ${ts.best_story || 0}</div>
          </div>
          <div class="ws-prog-card clickable" onclick="openAvgBreakdownModal('gph')" title="Klik untuk detail Gems/h semua akun">
            <div class="ws-prog-label">Gems / h ↗</div>
            <div class="ws-prog-val mono" style="color:#38bdf8;">${fmtCompact(ts.gems_per_hour || 0)}/h</div>
            <div class="ws-prog-sub mono">avg ${fmtCompact(progAccs.length > 0 ? Math.round((ts.gems_per_hour || 0) / progAccs.length) : 0)} · best ${fmtCompact(ts.best_gems_per_hour || 0)}</div>
          </div>
        </div>
        <div class="ws-prog-act-box">
          <div class="ws-prog-act-head">
            <span class="ws-prog-label" style="color:#e9d5ff;">Account Power &amp; Live Activity (${progAccs.length})</span>
            <button class="btn btn-ghost btn-xs" onclick="openAvgBreakdownModal('power')">Full Breakdown ↗</button>
          </div>
          <div class="ws-prog-act-list">${progRowsHtml}</div>
        </div>`;
    }
    patchHtmlKeepScroll(gwBody, nextGwHtml, "gwBody", ".ws-gw-list-scroll, .ws-prog-act-list");
  }
  } // end if (isApl)

  // Active Filter Chip
  const chip = document.getElementById("tsActiveFilterChip");
  if (chip) {
    const activeSelItem = isApl ? gwSelectedItem : uniSelectedItem;
    if (tsHolderFilterIds && activeSelItem) {
      chip.classList.remove("hidden");
      chip.innerHTML = `Filter: ${escHtml(activeSelItem.name)} <button onclick="clearTsFilters()">×</button>`;
    } else if (isApl && tsRarityFilter) {
      chip.classList.remove("hidden");
      chip.innerHTML = `Rarity: ${escHtml(tsRarityFilter)} <button onclick="clearTsFilters()">×</button>`;
    } else {
      chip.classList.add("hidden");
    }
  }

  const q = (document.getElementById("tsSearchInput")?.value || "").toLowerCase().trim();
  const sortBy = document.getElementById("tsSortSelect")?.value || (isApl ? "gems" : "status");

  // Accounts Table (already scoped to activeGame + folderVal!)
  const tbody = document.getElementById("tsDetailBody");
  if (tbody && tsTableMode === "accounts") {
    let list = accounts.filter((a) => {
      if (tsHolderFilterIds && !tsHolderFilterIds.has(a.id)) return false;
      const ex = a.extra || {};
      if (isApl && tsRarityFilter) {
        const pool = gwTab === "gear" ? ex.gear || [] : gwTab === "pets" ? ex.pets || [] : ex.heroes || [];
        const hasR = pool.some((it) => it.rarity === tsRarityFilter);
        if (!hasR) return false;
      }
      if (q) {
        const hay = `${a.label} ${a.group_name} ${a.activity} ${a.primary_metric || ""} ${a.secondary_metric || ""}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });

    if (isApl) {
      list.sort((a, b) => {
        const ea = a.extra || {};
        const eb = b.extra || {};
        if (sortBy === "gph") return getAccountGph(b) - getAccountGph(a);
        if (sortBy === "power") return (eb.power || 0) - (ea.power || 0);
        if (sortBy === "level") return (eb.level || 0) - (ea.level || 0);
        if (sortBy === "story") return (eb.story || 0) - (ea.story || 0);
        if (sortBy === "wave") return (eb.best_wave || eb.wave || 0) - (ea.best_wave || ea.wave || 0);
        if (sortBy === "mythic") return (eb.mythic_plus || 0) - (ea.mythic_plus || 0);
        if (sortBy === "ram") return (a.ram_mb || 9999) - (b.ram_mb || 9999);
        return (eb.gems || 0) - (ea.gems || 0);
      });
    } else {
      const rankStatus = (s) => (s === "running" ? 0 : s === "joining" || s === "waiting" ? 1 : s === "issue" ? 3 : 2);
      list.sort((a, b) => {
        if (sortBy === "playtime") return getAccountPlaytimeCoins(b) - getAccountPlaytimeCoins(a) || rankStatus(a.status) - rankStatus(b.status);
        if (sortBy === "primary") return parseMetricNumber(b.primary_metric) - parseMetricNumber(a.primary_metric);
        if (sortBy === "items") return extractAccountUniversalHoldings(b).totalHeld - extractAccountUniversalHoldings(a).totalHeld;
        if (sortBy === "uptime") return (b.uptime_sec || 0) - (a.uptime_sec || 0);
        if (sortBy === "label") return String(a.label || "").localeCompare(String(b.label || ""));
        if (sortBy === "ram") return (a.ram_mb || 9999) - (b.ram_mb || 9999);
        return rankStatus(a.status) - rankStatus(b.status) || parseMetricNumber(b.primary_metric) - parseMetricNumber(a.primary_metric);
      });
    }

    visibleAccountIdsByView.results = list.map((a) => Number(a.id));
    let accRowsHtml = "";
    if (!isApl) {
      const isChopRow = isChopTreeGame(activeGame);
      accRowsHtml =
        list.length === 0
          ? `<tr><td colspan="8" style="text-align:center;color:var(--muted);padding:24px;">Belum ada akun di ${escHtml(activeGame.name)}${q ? " yang cocok dengan filter" : ""}.</td></tr>`
          : list
              .map((a) => {
                const isSel = selectedAccountIds.has(Number(a.id));
                const h = extractAccountUniversalHoldings(a);
                const holdList = [...h.eggs, ...h.items];
                const top3 = holdList.slice(0, 3);
                const extraCnt = Math.max(0, holdList.length - top3.length);
                const holdsHtml =
                  holdList.length > 0
                    ? `<div class="ws-hold-pills">
                        ${top3
                          .map(
                            (it) =>
                              `<span class="ws-hold-pill"><span class="uni-pill-dot" style="background:${RARITY_COLOR[it.rarity] || "#38bdf8"};"></span>${escHtml(it.name)}${it.count > 1 ? ` <strong class="mono">× ${fmtCompact(it.count)}</strong>` : ""}</span>`
                          )
                          .join("")}
                        ${extraCnt > 0 ? `<button class="ws-more-link" onclick="openInvModal(${a.id})">+${extraCnt} more</button>` : ""}
                      </div>`
                    : `<span class="muted-xs">-</span>`;
                const colsMid = isChopRow
                  ? `
              <td class="mono pcoin-cell">
                <div class="pcoin-val">${PCOIN_SVG} ${fmtNum(h.playtimeCoins)} P</div>
                <div style="font-size:11px;font-weight:600;color:${a.status === "running" ? "#34d399" : "var(--muted)"};margin-top:2px;">${a.status === "running" ? "+60 P/h" : "- /h"}</div>
              </td>
              <td class="mono">
                <div class="text-emerald" style="font-weight:700;">${escHtml(a.primary_metric || "-")}</div>
                <div class="muted-xs" style="margin-top:2px;">${escHtml(a.secondary_metric || "-")}</div>
              </td>`
                  : `
              <td class="mono text-emerald" style="font-weight:700;">${escHtml(a.primary_metric || "-")}</td>
              <td class="mono" style="font-weight:600;">${escHtml(a.secondary_metric || "-")}</td>`;
                return `
            <tr class="${isSel ? "nf-row-selected" : ""}">
              <td style="text-align:center;"><input type="checkbox" class="nf-sel-cb" ${isSel ? "checked" : ""} onclick="event.stopPropagation(); toggleAccountSelection('results', ${a.id}, this.checked, event)" /></td>
              <td>
                <div class="ws-acc-cell">
                  <div class="ws-acc-ava">${escHtml(initialsOf(a.label))}</div>
                  <div>
                    <button class="ws-acc-name-btn mono" onclick="openInvModal(${a.id})">${escHtml(a.label)}</button>
                    <div style="margin-top:3px;display:flex;align-items:center;gap:6px;flex-wrap:wrap;">
                      ${renderAccStatusBadge(a, true)}
                      <span class="muted-xs">${escHtml(a.group_name)}${isOwner && a.ram_mb > 0 ? ` · ${a.ram_mb.toFixed(1)} MB` : ""}</span>
                    </div>
                  </div>
                </div>
              </td>
              ${colsMid}
              <td class="muted-xs" style="max-width:220px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;" title="${escHtml(a.activity || "-")}">${escHtml(a.activity || "-")}</td>
              <td>${holdsHtml}</td>
              <td class="mono muted-xs">${a.uptime_sec > 0 ? fmtUptime(a.uptime_sec) : (a.status === "running" ? "just now" : "-")}</td>
              <td class="text-right">
                <button class="btn-xs btn-ghost" onclick="openConsoleModal(${a.id})">Log</button>
                ${["running", "joining", "waiting"].includes(a.status)
                  ? `<button class="btn-xs btn-danger-ghost" onclick="stopAccount(${a.id})">Stop</button>`
                  : `<button class="btn-xs btn-cyan-ghost" onclick="restartAccount(${a.id})">Start</button>`}
              </td>
            </tr>`;
              })
              .join("");
    } else {
      accRowsHtml =
        list.length === 0
          ? `<tr><td colspan="9" style="text-align:center;color:var(--muted);padding:24px;">No accounts match the current filter.</td></tr>`
          : list
              .map((a) => {
                const ex = a.extra || {};
                const isSel = selectedAccountIds.has(Number(a.id));
                const accUnopened = (ex.unopened_units || []).filter((u) => isTierVisible(u.rarity));
                const accHeroes = (ex.heroes || []).filter((h) => isTierVisible(h.rarity));
                const accGear = (ex.gear || []).filter((g) => isTierVisible(g.rarity));
                const accPets = (ex.pets || []).filter((p) => isTierVisible(p.rarity));
                const itMap = ex.items || {};
                const holdAll = [
                  ...accUnopened.map((u) => ({ id: u.id, kind: "Hero", name: `📦 ${u.name}`, rarity: u.rarity, count: u.count })),
                  ...accHeroes.map((h) => ({ id: h.id, kind: "Hero", name: h.name, rarity: h.rarity, count: h.count })),
                  ...accGear.map((g) => ({ id: g.id, kind: "Gear", name: g.name, rarity: g.rarity, count: g.count })),
                  ...accPets.map((p) => ({ id: p.id, kind: "Pet", name: p.name, rarity: p.rarity, count: p.count })),
                  ...Object.entries(itMap)
                    .filter(([k, v]) => {
                      if (Number(v) <= 0) return false;
                      const r = /egg|mythic|secret|divine|wb bag|world boss/i.test(k)
                        ? "Legendary"
                        : /token|key|scroll|ticket|potion|shard|crystal/i.test(k)
                        ? "Epic"
                        : "Common";
                      return isTierVisible(r);
                    })
                    .map(([k, v]) => ({ id: k, kind: "Currency", name: k, rarity: "No rarity", count: v })),
                ];
                const top3 = holdAll.slice(0, 3);
                const extraCnt = Math.max(0, holdAll.length - top3.length);
                const holdsHtml =
                  holdAll.length > 0
                    ? `<div class="ws-hold-pills">
                        ${top3
                          .map(
                            (h) =>
                              `<span class="ws-hold-pill">${renderAplPillIcon(h.id, h.kind, h.rarity)}${escHtml(h.name)}${h.count > 1 ? ` <strong class="mono">× ${fmtCompact(h.count)}</strong>` : ""}</span>`
                          )
                          .join("")}
                        ${extraCnt > 0 ? `<button class="ws-more-link" onclick="openInvModal(${a.id})">+${extraCnt} more</button>` : ""}
                      </div>`
                    : `<span class="muted-xs">-</span>`;
                return `
            <tr class="${isSel ? "nf-row-selected" : ""}">
              <td style="text-align:center;"><input type="checkbox" class="nf-sel-cb" ${isSel ? "checked" : ""} onclick="event.stopPropagation(); toggleAccountSelection('results', ${a.id}, this.checked, event)" /></td>
              <td>
                <div class="ws-acc-cell">
                  <div class="ws-acc-ava">${escHtml(initialsOf(a.label))}</div>
                  <div>
                    <button class="ws-acc-name-btn mono" onclick="openInvModal(${a.id})">${escHtml(a.label)}</button>
                    <div style="margin-top:3px;display:flex;align-items:center;gap:6px;flex-wrap:wrap;">
                      ${renderAccStatusBadge(a, true)}
                      <span class="mono" style="font-size:11px;color:#fde047;">Lv.${fmtNum(ex.level || 0)}</span>
                      <span class="mono" style="font-size:11px;color:#fb923c;">⚔ ${fmtCompact(ex.power || 0)}</span>
                      <span class="muted-xs">${escHtml(a.group_name)}${isOwner && a.ram_mb > 0 ? ` · ${a.ram_mb.toFixed(1)} MB` : ""}</span>
                    </div>
                    <div class="muted-xs" style="margin-top:2px;max-width:260px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;" title="${escHtml(a.activity || "-")}">${escHtml(a.activity || "-")}</div>
                  </div>
                </div>
              </td>
              <td class="mono text-cyan" style="font-weight:700;">
                <div>${GEM_SVG} ${fmtNum(ex.gems || 0)}</div>
                <div style="font-size:11px;font-weight:600;color:${getAccountGph(a) > 0 ? "#34d399" : "var(--muted)"};margin-top:2px;" title="${fmtNum(getAccountGph(a))} Gems/hour">${getAccountGph(a) > 0 ? `+${fmtCompact(getAccountGph(a))}/h` : "- /h"}</div>
              </td>
              <td class="mono" style="font-weight:600;">${fmtNum(ex.story || 0)}</td>
              <td class="mono" style="font-weight:600;">${fmtNum(ex.best_wave || ex.wave || 0)}</td>
              <td class="mono"><span class="ws-rarity-tag rar-Mythic">${fmtNum(ex.mythic_plus || 0)}</span></td>
              <td>${holdsHtml}</td>
              <td class="mono muted-xs">${a.uptime_sec > 0 ? fmtUptime(a.uptime_sec) : (a.status === "running" ? "just now" : "-")}</td>
              <td class="text-right">
                <button class="btn-xs btn-ghost" onclick="openConsoleModal(${a.id})">Log</button>
                ${["running", "joining", "waiting"].includes(a.status)
                  ? `<button class="btn-xs btn-danger-ghost" onclick="stopAccount(${a.id})">Stop</button>`
                  : `<button class="btn-xs btn-cyan-ghost" onclick="restartAccount(${a.id})">Start</button>`}
              </td>
            </tr>`;
              })
              .join("");
    }
    patchHtmlKeepScroll(tbody, accRowsHtml, "tsDetailBody");
    syncBulkSelectionUI();
  }

  // Items Table (APL filtered by visibleTiers; Universal from uni.allItems)
  const itBody = document.getElementById("tsItemsTableBody");
  if (itBody && tsTableMode === "items") {
    const sourceItems = isApl ? visibleAllItems : (uni?.allItems || []);
    const filteredItems = sourceItems.filter(
      (it) => !q || it.name.toLowerCase().includes(q) || it.kind.toLowerCase().includes(q) || it.rarity.toLowerCase().includes(q)
    );
    const itemsHtml =
      filteredItems.length === 0
        ? `<tr><td colspan="5" style="text-align:center;color:var(--muted);padding:24px;">${isApl ? "No items match the selected tiers." : `Belum ada item/resource yang terlacak untuk ${escHtml(activeGame.name)}.`}</td></tr>`
        : filteredItems
            .map(
              (it) => `
        <tr style="cursor:pointer;" onclick="${isApl ? `selectGwItem('${escHtml(it.id)}','${escHtml(it.kind)}'); filterAccountsBySelectedItem();` : `filterAccountsByUniItem('${escHtml(it.id)}','${escHtml(it.kind)}');`}">
          <td><div style="font-weight:600;">${escHtml(it.name)}</div><div class="muted-xs mono">${escHtml(it.id)}</div></td>
          <td><span class="ws-rarity-tag ${rarClass(it.rarity)}">${escHtml(it.rarity)}</span></td>
          <td class="muted-xs">${escHtml(it.kind)}</td>
          <td class="mono" style="font-weight:600;">${fmtNum(it.total)}</td>
          <td class="mono">${it.accounts}</td>
        </tr>`
            )
            .join("");
    patchHtmlKeepScroll(itBody, itemsHtml, "tsItemsTableBody");
  }

  // Keep open Average Breakdown & Equipped Usage modals synced live
  if (isApl) {
    renderAvgBreakdownModal();
    renderEquippedUsageModal();
  }
}

function syncDropdowns() {
  const profSelect = document.getElementById("launchProfileSelect");
  const prevProf = profSelect.value;
  const profOpts = state.profiles
    .map((p) => `<option value="${p.id}">${escHtml(p.name)} (Place ${p.place_id})</option>`)
    .join("");
  if (profSelect.innerHTML !== profOpts) {
    profSelect.innerHTML = profOpts;
    if (prevProf && state.profiles.some((p) => String(p.id) === prevProf)) {
      profSelect.value = prevProf;
    }
  }
  renderProfilePills();

  const grpSelect = document.getElementById("launchGroupSelect");
  const prevGrp = grpSelect.value || "ALL";
  const groups = [...new Set(state.accounts.map((a) => a.group_name))].sort();
  const grpOpts =
    `<option value="ALL">All Folders (${state.accounts.filter((a) => !a.is_spare).length})</option>` +
    groups.map((g) => `<option value="${escHtml(g)}">${escHtml(g)}</option>`).join("");
  if (grpSelect.innerHTML !== grpOpts) {
    grpSelect.innerHTML = grpOpts;
    if ([...grpSelect.options].some((o) => o.value === prevGrp)) {
      grpSelect.value = prevGrp;
    }
  }
  syncGsVaultDropdown();
}

function renderProfilePills() {
  if (!state) return;
  const pid = Number(document.getElementById("launchProfileSelect").value);
  const p = state.profiles.find((x) => x.id === pid);
  const el = document.getElementById("activeProfilePills");
  if (!p) {
    el.innerHTML = "";
    return;
  }
  const pills = [];
  if (p.afk) pills.push(`<span class="flag-pill active">--afk (${p.afk_fps} FPS)</span>`);
  if (p.no_physics) pills.push(`<span class="flag-pill active">--no-physics</span>`);
  if (p.no_game_scripts) pills.push(`<span class="flag-pill active">Ultra-Low RAM</span>`);
  pills.push(`<span class="flag-pill">Lua ${p.lua_memory_mib} MiB</span>`);
  pills.push(`<span class="flag-pill">Stagger ${p.stagger_seconds}s</span>`);
  el.innerHTML = pills.join("");
}

// ---------- Overview (KPIs, Dot-Matrix, Events, TrackStats) ----------

function renderOverview() {
  if (!state) return;
  updateLiveGphTracker(state.accounts);
  const s = state.summary;
  const h = state.host || { cpu_pct: 0 };
  const sp = state.smartproxy || {};

  document.getElementById("kpiRunning").textContent = s.running;
  document.getElementById("kpiTotalSub").textContent = `of ${s.total} accounts`;
  document.getElementById("kpiWaiting").textContent = s.waiting;
  document.getElementById("kpiIssues").textContent = s.issues;
  document.getElementById("kpiSparesSub").textContent = `${s.spares_ready} spares ready`;
  const kpi4Lbl = document.getElementById("kpi4Label");
  if (isOwner) {
    if (kpi4Lbl) kpi4Lbl.textContent = "Memory & CPU";
    document.getElementById("kpiRam").textContent = `${s.total_tab_ram_mb || 0} MB`;
    document.getElementById("kpiCpuSub").textContent = `Avg ${s.avg_tab_ram_mb || 0} MB/tab · CPU ${h.cpu_pct || 0}%`;
  } else {
    if (kpi4Lbl) kpi4Lbl.textContent = "Proxy Coverage";
    document.getElementById("kpiRam").textContent = `${sp.accounts_assigned || 0} / ${s.total}`;
    document.getElementById("kpiCpuSub").textContent = `${sp.healthy_count || 0} healthy proxies available`;
  }

  // Dot-Matrix Grid
  const matrix = document.getElementById("dotMatrix");
  const empty = document.getElementById("matrixEmpty");
  if (state.accounts.length === 0) {
    matrix.innerHTML = "";
    empty.classList.remove("hidden");
  } else {
    empty.classList.add("hidden");
    matrix.innerHTML = state.accounts
      .map(
        (a) =>
          `<div class="matrix-cell ${escHtml(a.status)}" data-id="${a.id}" onmouseenter="showMatrixTip(event, ${a.id})" onmouseleave="hideMatrixTip()" onclick="openConsoleModal(${a.id})"></div>`
      )
      .join("");
  }

  // Event Feed
  const feed = document.getElementById("eventFeed");
  if (state.events.length === 0) {
    feed.innerHTML = `<div class="muted-xs">Belum ada aktivitas.</div>`;
  } else {
    feed.innerHTML = state.events
      .slice(0, 25)
      .map(
        (ev) => `
      <div class="event-item ${escHtml(ev.level)}">
        <span class="event-time mono">${escHtml(ev.time_str)}</span>
        <span>${escHtml(ev.message)}</span>
      </div>`
      )
      .join("");
  }

  // TrackStats Table
  const query = (document.getElementById("tableSearch").value || "").toLowerCase().trim();
  const filtered = state.accounts.filter((a) => {
    if (statusFilter === "running" && a.status !== "running") return false;
    if (statusFilter === "waiting" && !["waiting", "joining"].includes(a.status)) return false;
    if (statusFilter === "issue" && a.status !== "issue") return false;
    if (statusFilter === "spare" && !a.is_spare) return false;
    if (query) {
      const hay = `${a.label} ${a.group_name} ${a.primary_metric} ${a.secondary_metric} ${a.activity} ${a.status}`.toLowerCase();
      if (!hay.includes(query)) return false;
    }
    return true;
  });

  visibleAccountIdsByView.overview = filtered.map((a) => Number(a.id));
  const tbody = document.getElementById("trackStatsBody");
  if (filtered.length === 0) {
    tbody.innerHTML = `<tr><td colspan="10" style="text-align:center;color:var(--muted);padding:24px;">Tidak ada akun yang cocok dengan filter.</td></tr>`;
    syncBulkSelectionUI();
    return;
  }

  tbody.innerHTML = filtered
    .map((a) => {
      const isSel = selectedAccountIds.has(Number(a.id));
      const spareTag = a.is_spare ? `<span class="spare-tag">SPARE</span>` : "";
      const demoTag = a.is_demo ? `<span class="demo-tag">DEMO</span>` : "";
      const dotClass =
        a.status === "running"
          ? "dot-running"
          : a.status === "issue"
          ? "dot-issue"
          : ["waiting", "joining"].includes(a.status)
          ? "dot-waiting"
          : "dot-idle";

      return `
      <tr class="${isSel ? "nf-row-selected" : ""}">
        <td style="text-align:center;"><input type="checkbox" class="nf-sel-cb" ${isSel ? "checked" : ""} onclick="event.stopPropagation(); toggleAccountSelection('overview', ${a.id}, this.checked, event)" /></td>
        <td class="mono" style="font-weight:600;">${escHtml(a.label)}${spareTag}${demoTag}</td>
        <td style="color:var(--muted);">${escHtml(a.group_name)}</td>
        <td class="mono">
          <div>${escHtml(a.primary_metric)}</div>
          ${getAccountGph(a) > 0 ? `<div style="font-size:11px;color:#34d399;font-weight:600;">⚡ +${fmtCompact(getAccountGph(a))}/h</div>` : ""}
        </td>
        <td class="mono" style="color:var(--muted);">${escHtml(a.secondary_metric)}</td>
        <td>${escHtml(a.activity)}</td>
        <td class="mono nf-owner-only">${a.ram_mb > 0 ? a.ram_mb.toFixed(1) + " MB" : "-"}</td>
        <td class="mono" style="color:var(--muted);">${fmtUptime(a.uptime_sec)}</td>
        <td>${renderAccStatusBadge(a, true)}</td>
        <td class="text-right">
          <button class="btn-xs btn-ghost" onclick="openConsoleModal(${a.id})">Log</button>
          <button class="btn-xs btn-ghost" onclick="restartAccount(${a.id})">Restart</button>
          <button class="btn-xs btn-danger-ghost" onclick="stopAccount(${a.id})">Stop</button>
        </td>
      </tr>`;
    })
    .join("");
  syncBulkSelectionUI();
}

function showMatrixTip(ev, accountId) {
  const a = state?.accounts.find((x) => x.id === accountId);
  if (!a) return;
  const tip = document.getElementById("matrixTooltip");
  tip.innerHTML = `
    <div class="mono" style="font-weight:600;margin-bottom:4px;">${escHtml(a.label)} <span style="color:var(--cyan);">(${escHtml(a.status)})</span></div>
    <div class="muted-xs">${escHtml(a.primary_metric)} · ${escHtml(a.secondary_metric)}</div>
    <div class="muted-xs">Activity: ${escHtml(a.activity)}${isOwner && a.ram_mb > 0 ? ` · RAM: ${a.ram_mb} MB` : ""}</div>
    ${a.last_error ? `<div style="color:var(--red);font-size:11px;margin-top:4px;">${escHtml(a.last_error)}</div>` : ""}
  `;
  tip.style.left = `${Math.min(window.innerWidth - 270, ev.clientX + 14)}px`;
  tip.style.top = `${Math.max(10, ev.clientY - 24)}px`;
  tip.classList.remove("hidden");
}

function hideMatrixTip() {
  document.getElementById("matrixTooltip").classList.add("hidden");
}

// ---------- Fleet Actions ----------

async function startFleet(dryRun = false) {
  const profileId = Number(document.getElementById("launchProfileSelect").value);
  const groupName = document.getElementById("launchGroupSelect").value;
  const target = document.getElementById("launchTargetSelect").value || "auto";
  if (!profileId) return showToast("Pilih Launch Profile dulu.", true);

  // If all accounts in target group are demo accounts, run in dry_run mode
  const targetAccounts = state.accounts.filter(
    (a) => !a.is_spare && (groupName === "ALL" || a.group_name === groupName)
  );
  const allDemo = targetAccounts.length > 0 && targetAccounts.every((a) => a.is_demo);

  try {
    const res = await api("/api/fleet/start", {
      method: "POST",
      body: JSON.stringify({
        profile_id: profileId,
        group_name: groupName,
        dry_run: dryRun || allDemo,
        target: target,
      }),
    });
    const dest =
      res.target === "naath-engine"
        ? "via Quick Auth Probe"
        : res.target === "remote"
        ? "ke Remote Cloud Node"
        : "di Local Farm";
    showToast(`Menjalankan ${res.queued} tab ${dest} (stagger ${res.stagger_seconds}s).`);
  } catch (err) {
    showToast(err.message, true);
  }
}

async function stopFleet() {
  try {
    await api("/api/fleet/stop", { method: "POST" });
    showToast("Semua tab dihentikan.");
  } catch (err) {
    showToast(err.message, true);
  }
}

async function spawnDemoFleet() {
  try {
    const res = await api("/api/fleet/demo", {
      method: "POST",
      body: JSON.stringify({ count: 60, group_name: "Demo Fleet", auto_start: true }),
    });
    showToast(`Simulasi ${res.started} tab aktif + ${res.spares} spare dimulai!`);
  } catch (err) {
    showToast(err.message, true);
  }
}

async function clearDemoFleet() {
  try {
    const res = await api("/api/fleet/demo", { method: "DELETE" });
    showToast(`Menghapus ${res.removed} akun demo.`);
  } catch (err) {
    showToast(err.message, true);
  }
}

// ---------- Multi-Select Accounts & Bulk Actions ----------
const selectedAccountIds = new Set();
const visibleAccountIdsByView = { overview: [], results: [], accounts: [] };
let lastClickedAccountByView = { overview: null, results: null, accounts: null };
let bulkActionRunning = false;

function pruneSelectedAccounts() {
  if (!state?.accounts) return;
  const live = new Set(state.accounts.map((a) => Number(a.id)));
  for (const id of [...selectedAccountIds]) {
    if (!live.has(id)) selectedAccountIds.delete(id);
  }
}

function toggleAccountSelection(viewName, id, checked, ev) {
  const numId = Number(id);
  const vis = visibleAccountIdsByView[viewName] || [];
  if (ev && ev.shiftKey && lastClickedAccountByView[viewName] !== null) {
    const aIdx = vis.indexOf(lastClickedAccountByView[viewName]);
    const bIdx = vis.indexOf(numId);
    if (aIdx >= 0 && bIdx >= 0) {
      const [lo, hi] = aIdx < bIdx ? [aIdx, bIdx] : [bIdx, aIdx];
      for (let i = lo; i <= hi; i++) {
        if (checked) selectedAccountIds.add(vis[i]);
        else selectedAccountIds.delete(vis[i]);
      }
    } else if (checked) {
      selectedAccountIds.add(numId);
    } else {
      selectedAccountIds.delete(numId);
    }
  } else {
    if (checked) selectedAccountIds.add(numId);
    else selectedAccountIds.delete(numId);
  }
  lastClickedAccountByView[viewName] = numId;
  syncBulkSelectionUI();
  renderAll();
}

function toggleSelectAllVisible(viewName, checked) {
  const vis = visibleAccountIdsByView[viewName] || [];
  for (const id of vis) {
    if (checked) selectedAccountIds.add(id);
    else selectedAccountIds.delete(id);
  }
  syncBulkSelectionUI();
  renderAll();
}

function clearAccountSelection() {
  selectedAccountIds.clear();
  syncBulkSelectionUI();
  renderAll();
}

function syncBulkSelectionUI() {
  pruneSelectedAccounts();
  const selArr = [...selectedAccountIds];
  const cnt = selArr.length;

  const cbMap = [
    ["overview", "ovSelectAllCb", "ovBulkBar"],
    ["results", "tsSelectAllCb", "tsBulkBar"],
    ["accounts", "accSelectAllCb", "accBulkBar"],
  ];

  for (const [viewName, cbId, barId] of cbMap) {
    const vis = visibleAccountIdsByView[viewName] || [];
    const visSelected = vis.filter((id) => selectedAccountIds.has(id)).length;
    const cb = document.getElementById(cbId);
    if (cb) {
      cb.checked = vis.length > 0 && visSelected === vis.length;
      cb.indeterminate = visSelected > 0 && visSelected < vis.length;
    }
    const bar = document.getElementById(barId);
    if (bar) {
      if (cnt === 0) {
        bar.classList.add("hidden");
        bar.innerHTML = "";
      } else {
        bar.classList.remove("hidden");
        const dis = bulkActionRunning ? "disabled" : "";
        bar.innerHTML = `
          <div class="nf-bulk-left">
            <span class="nf-bulk-count mono">${cnt}</span>
            <span>account${cnt > 1 ? "s" : ""} selected</span>
            ${vis.length > 0 && visSelected < vis.length ? `<button type="button" class="btn-xs btn-ghost" onclick="toggleSelectAllVisible('${viewName}', true)" ${dis}>Select all ${vis.length} visible</button>` : ""}
          </div>
          <div class="nf-bulk-actions">
            <button type="button" class="btn btn-cyan btn-sm" onclick="bulkActionSelected('start')" ${dis}>▶ Start (${cnt})</button>
            <button type="button" class="btn btn-ghost btn-sm" onclick="bulkActionSelected('restart')" ${dis}>↻ Restart (${cnt})</button>
            <button type="button" class="btn btn-danger-ghost btn-sm" onclick="bulkActionSelected('stop')" ${dis}>■ Stop (${cnt})</button>
            <button type="button" class="btn btn-ghost btn-sm" onclick="openCopyCookiesModal([...selectedAccountIds])" ${dis}>Copy Cookies</button>
            <button type="button" class="btn btn-ghost btn-sm" onclick="clearAccountSelection()" ${dis}>Clear</button>
          </div>`;
      }
    }
  }
}

async function bulkActionSelected(action) {
  pruneSelectedAccounts();
  const ids = [...selectedAccountIds];
  if (ids.length === 0 || bulkActionRunning) return;
  bulkActionRunning = true;
  syncBulkSelectionUI();
  try {
    if (action === "start") {
      const selProf = Number(document.getElementById("launchProfileSelect")?.value || state?.profiles?.[0]?.id || 1);
      const res = await api("/api/fleet/start", {
        method: "POST",
        body: JSON.stringify({ profile_id: selProf, account_ids: ids }),
      });
      showToast(`Started ${res.started ?? ids.length} selected account(s).`);
    } else if (action === "stop") {
      const results = await Promise.allSettled(
        ids.map((id) => api(`/api/accounts/${id}/stop`, { method: "POST" }))
      );
      const okCnt = results.filter((r) => r.status === "fulfilled").length;
      showToast(`Stopped ${okCnt}/${ids.length} selected account(s).`, okCnt === 0);
    } else if (action === "restart") {
      let okCnt = 0;
      for (let i = 0; i < ids.length; i++) {
        try {
          await api(`/api/accounts/${ids[i]}/restart`, { method: "POST" });
          okCnt++;
        } catch (_) {}
        if (i + 1 < ids.length) await new Promise((r) => setTimeout(r, 220));
      }
      showToast(`Restarted ${okCnt}/${ids.length} selected account(s).`, okCnt === 0);
    }
    await refreshOnce();
  } catch (err) {
    showToast(err.message || "Bulk action failed", true);
  } finally {
    bulkActionRunning = false;
    syncBulkSelectionUI();
  }
}

async function restartAccount(id) {
  try {
    await api(`/api/accounts/${id}/restart`, { method: "POST" });
    showToast("Tab di-restart.");
  } catch (err) {
    showToast(err.message, true);
  }
}

async function stopAccount(id) {
  try {
    await api(`/api/accounts/${id}/stop`, { method: "POST" });
    showToast("Tab dihentikan.");
  } catch (err) {
    showToast(err.message, true);
  }
}

async function runNaathBench() {
  const btn = document.getElementById("btnBenchNaath");
  if (btn) {
    btn.disabled = true;
    btn.textContent = "Benchmarking...";
  }
  try {
    const res = await api("/api/system/bench-naath", {
      method: "POST",
      body: JSON.stringify({ sessions: 1200, seconds: 4 }),
    });
    const st = res.stats || {};
    if (st.total_sessions) {
      showToast(
        `Rust 1-Proses: ${st.total_sessions} sesi · RSS ${st.rss_mb} MB (${st.kb_per_session} KB/tab) · CPU ${st.cpu_pct}%`
      );
    } else {
      showToast("Benchmark NaathEngine selesai! Cek Live Activity Feed.");
    }
  } catch (err) {
    showToast(err.message, true);
  } finally {
    if (btn) {
      btn.disabled = false;
      btn.textContent = "Bench 1200 Rust";
    }
  }
}

async function downloadRove() {
  const btn = document.getElementById("btnDownloadRove");
  if (btn) {
    btn.disabled = true;
    btn.textContent = "Mengunduh...";
  }
  try {
    await api("/api/system/download-rove", { method: "POST" });
    showToast("Engine worker berhasil diunduh!");
  } catch (err) {
    showToast(err.message, true);
  } finally {
    if (btn) {
      btn.disabled = false;
      btn.textContent = "Download Engine";
    }
  }
}

// ---------- Folders & Accounts Manager ----------

function selectVaultTab(vaultId) {
  selectedVaultId = vaultId;
  renderTopBar();
  renderVault();
}

function setAccFilter(f) {
  accStatusFilter = f;
  if (f !== "issue") accIssueCodeFilter = null;
  document.querySelectorAll("#accStatusFilterPills .pill").forEach((b) => {
    b.classList.toggle("active", b.dataset.accfilter === f);
  });
  renderVault();
}

function renderVault() {
  if (!state) return;
  const vaults = state.vaults || [];
  const allAccounts = state.accounts || [];

  // 1. Render Folder Cards Strip
  const vGrid = document.getElementById("vaultsGrid");
  if (vGrid) {
    const runningAll = allAccounts.filter((a) => a.status === "running").length;
    const allCard = `
      <div class="nf-folder-card ${selectedVaultId === null ? "active" : ""}" onclick="selectVaultTab(null)">
        <div class="nf-vault-top">
          <div class="nf-vault-title">
            <span class="nf-folder-icon" style="background:rgba(56,189,248,0.12);">${folderIconSvg("#38bdf8", 16)}</span>
            <span class="nf-folder-name">All Folders</span>
          </div>
          <strong class="mono text-emerald" style="font-size:12px;">${runningAll}/${allAccounts.length}</strong>
        </div>
        <div class="nf-folder-sub">
          <span>${vaults.length} ${vaults.length === 1 ? "folder" : "folders"}</span>
          <span class="mono">${allAccounts.filter((a) => a.status === "issue").length} issues</span>
        </div>
      </div>`;

    const folderCards = vaults
      .map((v) => {
        const col = v.color || "#10b981";
        const pm = v.proxy_mode || "smart";
        const pmLabel =
          pm === "direct"
            ? "Direct"
            : pm === "premium"
            ? "Premium"
            : pm === "custom"
            ? v.proxy_group || "My Proxies"
            : pm === "countries" && (v.proxy_countries || []).length > 0
            ? (v.proxy_countries || []).join(", ")
            : "Smart Proxy";
        return `
      <div class="nf-folder-card ${selectedVaultId === v.id ? "active" : ""}" onclick="selectVaultTab(${v.id})">
        <div class="nf-vault-top">
          <div class="nf-vault-title" style="min-width:0;">
            <span class="nf-folder-icon" style="background:${escHtml(col)}1c;">${folderIconSvg(col, 16)}</span>
            <span class="nf-folder-name">${escHtml(v.name)}</span>
          </div>
          <strong class="mono text-emerald" style="font-size:12px;flex-shrink:0;">${v.running_accounts}/${v.total_accounts}</strong>
        </div>
        <div class="nf-folder-sub">
          <span style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">${escHtml(v.game_name)}</span>
          ${v.issue_accounts > 0 ? `<span class="text-red mono">${v.issue_accounts} issue</span>` : `<span class="mono">${escHtml(pmLabel)}</span>`}
        </div>
        <div class="nf-folder-footer" onclick="event.stopPropagation()">
          <button class="btn-xs btn-cyan" onclick="startVaultFleet(${v.id})">Start</button>
          <div style="display:flex;gap:4px;">
            <button class="btn-xs btn-ghost" onclick="openVaultModal(${v.id})">Edit</button>
            ${vaults.length > 1 ? `<button class="btn-xs btn-danger-ghost" onclick="deleteVaultById(${v.id})">Delete</button>` : ""}
          </div>
        </div>
      </div>`;
      })
      .join("");

    vGrid.innerHTML = allCard + folderCards;
  }

  // 2. Sync Import Target Folder dropdown (inside modal)
  const impSel = document.getElementById("importVaultSelect");
  if (impSel) {
    const prev = impSel.value;
    const opts = vaults
      .map((v) => `<option value="${v.id}">${escHtml(v.name)} — ${escHtml(v.game_name)}</option>`)
      .join("");
    if (impSel.innerHTML !== opts) {
      impSel.innerHTML = opts;
    }
    if (selectedVaultId !== null && vaults.some((v) => v.id === selectedVaultId)) {
      impSel.value = String(selectedVaultId);
    } else if (prev && vaults.some((v) => String(v.id) === prev)) {
      impSel.value = prev;
    }
  }

  // 3. Filter Accounts Table by folder, status pill, and search
  const activeVault = selectedVaultId !== null ? vaults.find((v) => v.id === selectedVaultId) : null;
  const titleEl = document.getElementById("vaultListTitle");
  if (titleEl) {
    titleEl.innerHTML = activeVault
      ? `<span style="display:inline-flex;align-items:center;gap:8px;">${folderIconSvg(activeVault.color || "#10b981", 16)} ${escHtml(activeVault.name)}</span>`
      : "All Accounts";
  }

  // Issue breakdown strip (shows Captcha / Facelock / Cookie Expired / Proxy counts at a glance)
  const scopedAccounts = activeVault ? allAccounts.filter((a) => a.vault_id === activeVault.id) : allAccounts;
  const issueBar = document.getElementById("accIssueSummaryBar");
  if (issueBar) {
    const issueCounts = {};
    let totalIss = 0;
    for (const a of scopedAccounts) {
      const im = getIssueMeta(a);
      if (!im) continue;
      totalIss += 1;
      if (!issueCounts[im.code]) issueCounts[im.code] = { code: im.code, label: im.label, count: 0 };
      issueCounts[im.code].count += 1;
    }
    if (totalIss === 0) {
      issueBar.classList.add("hidden");
      accIssueCodeFilter = null;
    } else {
      issueBar.classList.remove("hidden");
      const chipsHtml = Object.values(issueCounts)
        .sort((x, y) => y.count - x.count)
        .map(
          (ic) =>
            `<button type="button" class="nf-issue-chip ${accIssueCodeFilter === ic.code ? "active" : ""}" onclick="setAccIssueFilter('${escHtml(ic.code)}')"><span class="status-badge issue-${escHtml(ic.code)}" style="padding:1px 6px;font-size:10px;">${escHtml(ic.label)}</span><span class="mono">${ic.count}</span></button>`
        )
        .join("");
      const clearBtn = accIssueCodeFilter
        ? `<button type="button" class="btn-xs btn-ghost" onclick="setAccIssueFilter(null)">Clear</button>`
        : "";
      issueBar.innerHTML = `<span class="nf-issue-bar-lbl">Issues (${totalIss}):</span>${chipsHtml}${clearBtn}`;
    }
  }

  const q = (document.getElementById("accSearchInput")?.value || "").toLowerCase().trim();
  const filtered = allAccounts.filter((a) => {
    if (activeVault && a.vault_id !== activeVault.id) return false;
    if (accStatusFilter === "running" && a.status !== "running") return false;
    if (accStatusFilter === "valid" && !(a.status === "running" || a.activity === "Cookie Valid")) return false;
    if (accStatusFilter === "issue" && a.status !== "issue") return false;
    if (accStatusFilter === "spare" && !a.is_spare) return false;
    if (accIssueCodeFilter) {
      const im = getIssueMeta(a);
      if (!im || im.code !== accIssueCodeFilter) return false;
    }
    if (q) {
      const hay = `${a.label} ${a.group_name} ${a.activity || ""} ${a.issue_label || ""} ${a.last_error || ""} ${a.proxy_country || ""}`.toLowerCase();
      if (!hay.includes(q)) return false;
    }
    return true;
  });

  const cntEl = document.getElementById("vaultShownCount");
  if (cntEl) cntEl.textContent = String(filtered.length);

  visibleAccountIdsByView.accounts = filtered.map((a) => Number(a.id));
  const tbody = document.getElementById("vaultTableBody");
  if (!tbody) return;
  if (filtered.length === 0) {
    const emptyMsg =
      allAccounts.length === 0
        ? `<strong>No accounts yet</strong><span>Import cookies into a folder to start farming.</span><button class="btn btn-cyan btn-sm" style="margin-top:4px;" onclick="openImportAccountsModal()">+ Import Accounts</button>`
        : `<strong>No matching accounts</strong><span>Try another folder or clear the search filter.</span>`;
    tbody.innerHTML = `<tr><td colspan="8"><div class="nf-empty-box">${emptyMsg}</div></td></tr>`;
    syncBulkSelectionUI();
    return;
  }

  tbody.innerHTML = filtered
    .map((a) => {
      const isSel = selectedAccountIds.has(Number(a.id));
      const im = getIssueMeta(a);
      const moveOpts = vaults
        .map((v) => `<option value="${v.id}" ${v.id === a.vault_id ? "selected" : ""}>${escHtml(v.name)}</option>`)
        .join("");

      let proxyHtml = `<span class="nf-proxy-badge direct">Direct</span>`;
      const smGw = state?.smartproxy?.gateway;
      if (a.vault_proxy_mode === "premium") {
        proxyHtml = `<span class="nf-proxy-badge premium">Premium</span>`;
      } else if (a.proxy_display) {
        const cc = a.proxy_country || (a.proxy_protocol || "PRX").toUpperCase();
        const ping = a.proxy_ping_ms > 0 ? ` · ${Math.round(a.proxy_ping_ms)}ms` : "";
        proxyHtml = `<span class="nf-proxy-badge" title="${escHtml(a.proxy_display)}">${escHtml(cc)}${ping}</span>`;
      } else if (a.vault_proxy_mode && a.vault_proxy_mode !== "direct") {
        const vObj = vaults.find((v) => v.id === a.vault_id);
        const vCcs = vObj?.proxy_countries || [];
        if (a.vault_proxy_mode === "countries" && vCcs.length > 0) {
          proxyHtml = `<span class="nf-proxy-badge" title="Smart Proxy (${escHtml(vCcs.join(", "))})">Smart · ${escHtml(vCcs.slice(0, 2).join(","))}</span>`;
        } else if (smGw && smGw.configured) {
          const ccLbl = smGw.default_country || "ID";
          proxyHtml = `<span class="nf-proxy-badge" title="Smart Residential Sticky (1 IP/account)">Smart · ${escHtml(ccLbl)}</span>`;
        } else {
          proxyHtml = `<span class="nf-proxy-badge direct">Smart Auto</span>`;
        }
      }

      const isRun = a.status === "running" || a.status === "joining";
      const ex = a.extra || {};
      const liveAct = im
        ? im.hint
        : a.activity && a.activity !== "-"
        ? a.activity
        : a.status === "running"
        ? "Farming"
        : a.status === "joining"
        ? "Joining server…"
        : "Idle";
      const progParts = [];
      if (ex.story) progParts.push(`Story ${ex.story}`);
      if (ex.best_wave || ex.wave) progParts.push(`Wave ${ex.best_wave || ex.wave}`);
      if (ex.level) progParts.push(`Lv.${ex.level}`);
      if (ex.gems) progParts.push(`${fmtCompact(ex.gems)} Gems`);
      if (progParts.length === 0 && a.secondary_metric && a.secondary_metric !== "-") {
        progParts.push(a.secondary_metric);
      }
      if (a.uptime_sec > 0) progParts.push(fmtUptime(a.uptime_sec));
      if (isOwner && a.ram_mb > 0) progParts.push(`${a.ram_mb.toFixed(0)} MB`);
      const progSub = progParts.join(" · ");
      const dotCls =
        a.status === "running" ? "live" : a.status === "joining" ? "joining" : a.status === "issue" ? "issue" : "";
      const errSubHtml =
        im && a.last_error
          ? `<div class="nf-acc-err-hint mono" title="${escHtml(a.last_error)}">${escHtml(a.last_error)}</div>`
          : progSub
          ? `<div class="nf-acc-prog-meta mono">${escHtml(progSub)}</div>`
          : "";

      return `
    <tr class="${isSel ? "nf-row-selected" : ""}">
      <td style="text-align:center;"><input type="checkbox" class="nf-sel-cb" ${isSel ? "checked" : ""} onclick="event.stopPropagation(); toggleAccountSelection('accounts', ${a.id}, this.checked, event)" /></td>
      <td>
        <div class="ws-acc-cell">
          <div class="ws-acc-ava">${escHtml(initialsOf(a.label))}</div>
          <div>
            <div class="mono" style="font-weight:600;color:var(--text);">${escHtml(a.label)}${a.is_spare ? '<span class="spare-tag">SPARE</span>' : ""}${a.is_demo ? '<span class="demo-tag">DEMO</span>' : ""}</div>
            ${a.primary_metric && a.primary_metric !== "-" ? `<div class="muted-xs mono">${escHtml(a.primary_metric)}</div>` : ""}
          </div>
        </div>
      </td>
      <td>
        <select class="nf-folder-select-inline" onchange="moveAccountVault(${a.id}, this.value)">
          ${moveOpts}
        </select>
      </td>
      <td>${proxyHtml}</td>
      <td>${renderAccStatusBadge(a, false)}</td>
      <td>
        <div class="nf-acc-prog-cell">
          <div class="nf-acc-act-line"><span class="nf-acc-act-dot ${dotCls}"></span><span>${escHtml(liveAct)}</span></div>
          ${errSubHtml}
        </div>
      </td>
      <td>
        <button class="btn-xs btn-ghost" onclick="toggleSpare(${a.id}, ${!a.is_spare})">
          ${a.is_spare ? "Spare" : "Active"}
        </button>
      </td>
      <td class="text-right">
        <button class="btn-xs btn-ghost" onclick="openCopyCookiesModal([${a.id}])" title="Copy cookie / usn:pw:cookie">Copy</button>
        <button class="btn-xs btn-ghost" onclick="openConsoleModal(${a.id})">Log</button>
        ${
          isRun
            ? `<button class="btn-xs btn-ghost" onclick="restartAccount(${a.id})">Restart</button>
               <button class="btn-xs btn-danger-ghost" onclick="stopAccount(${a.id})">Stop</button>`
            : `<button class="btn-xs btn-cyan" onclick="restartAccount(${a.id})">Start</button>
               <button class="btn-xs btn-danger-ghost" onclick="deleteAccount(${a.id})">Delete</button>`
        }
      </td>
    </tr>`;
    })
    .join("");
  syncBulkSelectionUI();
}

async function checkAllCookies() {
  const btn = document.getElementById("btnCheckCookies");
  if (btn) {
    btn.disabled = true;
    btn.textContent = "Checking...";
  }
  try {
    const res = await api("/api/accounts/check", {
      method: "POST",
      body: JSON.stringify({ vault_id: selectedVaultId }),
    });
    showToast(
      `Checked ${res.total}: ${res.valid} valid · ${res.moderated} moderated · ${res.expired} expired`,
      res.valid === 0 && res.total > 0
    );
    await refreshOnce();
  } catch (err) {
    showToast(err.message, true);
  } finally {
    if (btn) {
      btn.disabled = false;
      btn.textContent = "Check Cookies";
    }
  }
}

async function deleteIssueAccounts() {
  const pool = (state?.accounts || []).filter(
    (a) => a.status === "issue" && (selectedVaultId === null || a.vault_id === selectedVaultId)
  );
  if (pool.length === 0) return showToast("No issue accounts to remove.");
  if (!confirm(`Remove ${pool.length} issue accounts?`)) return;
  try {
    const q = selectedVaultId !== null ? `?vault_id=${selectedVaultId}` : "";
    const res = await api(`/api/accounts/issues${q}`, { method: "DELETE" });
    showToast(`Removed ${res.removed} accounts.`);
    await refreshOnce();
  } catch (err) {
    showToast(err.message, true);
  }
}

async function bulkImportAccounts() {
  const raw_lines = document.getElementById("bulkCookiesInput").value;
  const vault_id = Number(document.getElementById("importVaultSelect")?.value) || null;
  const vObj = (state?.vaults || []).find((v) => v.id === vault_id);
  const group_name = vObj ? vObj.name : "Main";
  const is_spare = document.getElementById("importIsSpare").checked;
  if (!raw_lines.trim()) return showToast("Paste at least one cookie first.", true);
  const btn = document.querySelector("#importAccountsModal .btn-cyan");
  const prevTxt = btn ? btn.textContent : "";
  if (btn) {
    btn.disabled = true;
    btn.textContent = "Resolving usernames…";
  }
  try {
    const res = await api("/api/accounts/bulk", {
      method: "POST",
      body: JSON.stringify({ raw_lines, group_name, vault_id, is_spare }),
    });
    clearImportTextarea();
    closeImportAccountsModal();
    const resInfo = res.resolved_usernames ? ` (${res.resolved_usernames} Roblox usernames resolved)` : "";
    const pwInfo = res.saved_passwords ? ` · ${res.saved_passwords} passwords saved` : "";
    showToast(`Imported ${res.added} accounts into '${group_name}'${resInfo}${pwInfo}.`);
    await refreshOnce();
  } catch (err) {
    showToast(err.message, true);
  } finally {
    if (btn) {
      btn.disabled = false;
      btn.textContent = prevTxt || "Import Accounts";
    }
  }
}

async function toggleSpare(id, is_spare) {
  try {
    await api(`/api/accounts/${id}`, { method: "PATCH", body: JSON.stringify({ is_spare }) });
    await refreshOnce();
  } catch (err) {
    showToast(err.message, true);
  }
}

async function deleteAccount(id) {
  try {
    await api(`/api/accounts/${id}`, { method: "DELETE" });
    showToast("Account deleted.");
    await refreshOnce();
  } catch (err) {
    showToast(err.message, true);
  }
}

// ---------- Scripts IDE (Owner Only) ----------

function renderScriptsList() {
  if (!state || !isOwner) return;
  const listEl = document.getElementById("scriptsList");
  const scripts = state.scripts || [];
  const cntEl = document.getElementById("scriptsCountPill");
  if (cntEl) cntEl.textContent = String(scripts.length);
  if (!listEl) return;

  const q = (document.getElementById("scriptSearchInput")?.value || "").toLowerCase().trim();
  const profiles = state.profiles || [];
  const filtered = scripts.filter(
    (s) => !q || `${s.name} ${s.description || ""}`.toLowerCase().includes(q)
  );

  if (filtered.length === 0) {
    listEl.innerHTML = `<div class="muted-xs" style="padding:14px 10px;text-align:center;">No scripts found.</div>`;
  } else {
    listEl.innerHTML = filtered
      .map((s) => {
        const lineCnt = (s.code || "").split("\n").length;
        const usedBy = profiles.filter((p) => p.script_id === s.id).length;
        return `
      <button type="button" class="nf-ide-item ${selectedScriptId === s.id ? "active" : ""}" onclick="selectScript(${s.id})">
        <div class="nf-ide-item-row">
          <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="${selectedScriptId === s.id ? "#34d399" : "#64748b"}" stroke-width="2.2"><polyline points="16 18 22 12 16 6"/><polyline points="8 6 2 12 8 18"/></svg>
          <span style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">${escHtml(s.name)}</span>
        </div>
        <div class="nf-ide-item-meta mono">
          <span>${lineCnt} lines</span>
          <span>${usedBy > 0 ? `${usedBy} ${usedBy === 1 ? "profile" : "profiles"}` : "unused"}</span>
        </div>
      </button>`;
      })
      .join("");
  }

  if (selectedScriptId === null && scripts.length > 0) {
    selectScript(scripts[0].id);
  }
}

function syncScriptEditorMeta() {
  const ta = document.getElementById("scriptCode");
  const gutter = document.getElementById("scriptLineGutter");
  if (!ta || !gutter) return;
  const code = ta.value || "";
  const lines = code.split("\n").length;
  let nums = "";
  for (let i = 1; i <= lines; i++) {
    nums += i === lines ? String(i) : `${i}\n`;
  }
  gutter.textContent = nums;
  syncScriptGutterScroll();
  syncScriptCursorMeta();
}

function syncScriptGutterScroll() {
  const ta = document.getElementById("scriptCode");
  const gutter = document.getElementById("scriptLineGutter");
  if (ta && gutter) gutter.scrollTop = ta.scrollTop;
}

function syncScriptCursorMeta() {
  const ta = document.getElementById("scriptCode");
  const st = document.getElementById("scriptEditorStatus");
  if (!ta || !st) return;
  const code = ta.value || "";
  const pos = ta.selectionStart || 0;
  const before = code.slice(0, pos);
  const ln = before.split("\n").length;
  const col = pos - before.lastIndexOf("\n");
  const totalLines = code.split("\n").length;
  const kb = (new Blob([code]).size / 1024).toFixed(1);
  st.textContent = `Ln ${ln}, Col ${col} · ${totalLines} lines · ${kb} KB · Ctrl+S to save`;
}

function handleScriptEditorKeydown(ev) {
  if ((ev.ctrlKey || ev.metaKey) && ev.key.toLowerCase() === "s") {
    ev.preventDefault();
    saveCurrentScript();
    return;
  }
  if (ev.key === "Tab") {
    ev.preventDefault();
    const ta = ev.target;
    const start = ta.selectionStart;
    const end = ta.selectionEnd;
    ta.value = ta.value.slice(0, start) + "  " + ta.value.slice(end);
    ta.selectionStart = ta.selectionEnd = start + 2;
    syncScriptEditorMeta();
  }
}

function copyCurrentScriptCode() {
  const code = document.getElementById("scriptCode")?.value || "";
  navigator.clipboard.writeText(code);
  showToast("Script copied.");
}

function selectScript(id) {
  const s = (state?.scripts || []).find((x) => x.id === id);
  if (!s) return;
  selectedScriptId = s.id;
  document.getElementById("scriptName").value = s.name;
  document.getElementById("scriptDesc").value = s.description || "";
  document.getElementById("scriptCode").value = s.code;
  document.getElementById("btnDeleteScript").classList.remove("hidden");
  syncScriptEditorMeta();
  renderScriptsList();
}

function newScriptForm() {
  selectedScriptId = 0;
  document.getElementById("scriptName").value = "";
  document.getElementById("scriptDesc").value = "";
  document.getElementById("scriptCode").value =
    "-- New Luau script\nwhile true do\n  task.wait(10)\nend\n";
  document.getElementById("btnDeleteScript").classList.add("hidden");
  syncScriptEditorMeta();
  renderScriptsList();
  document.getElementById("scriptName")?.focus();
}

function insertTrackStatsHelper() {
  const snippet = `local HttpService = game:GetService("HttpService")\nlocal function reportStats(primary, secondary, activity)\n  print("[TRACKSTATS] " .. HttpService:JSONEncode({\n    primary = tostring(primary),\n    secondary = tostring(secondary),\n    activity = tostring(activity),\n  }))\nend\n\n`;
  const ta = document.getElementById("scriptCode");
  ta.value = snippet + ta.value;
  syncScriptEditorMeta();
}

async function saveCurrentScript() {
  const payload = {
    name: document.getElementById("scriptName").value.trim(),
    description: document.getElementById("scriptDesc").value.trim(),
    code: document.getElementById("scriptCode").value,
  };
  if (!payload.name || !payload.code.trim()) return showToast("Script name and code are required.", true);
  try {
    if (selectedScriptId && selectedScriptId > 0) {
      await api(`/api/scripts/${selectedScriptId}`, { method: "PUT", body: JSON.stringify(payload) });
      showToast(`Saved '${payload.name}'.`);
    } else {
      const res = await api("/api/scripts", { method: "POST", body: JSON.stringify(payload) });
      selectedScriptId = res.id;
      showToast(`Created '${payload.name}'.`);
    }
    await refreshOnce();
    renderScriptsList();
  } catch (err) {
    showToast(err.message, true);
  }
}

async function deleteCurrentScript() {
  if (!selectedScriptId) return;
  const s = (state?.scripts || []).find((x) => x.id === selectedScriptId);
  if (!confirm(`Delete script '${s?.name || selectedScriptId}'?`)) return;
  try {
    await api(`/api/scripts/${selectedScriptId}`, { method: "DELETE" });
    selectedScriptId = null;
    showToast("Script deleted.");
    await refreshOnce();
    renderScriptsList();
  } catch (err) {
    showToast(err.message, true);
  }
}

// ---------- Launch Profiles ----------

function syncProfileScriptOptions() {
  if (!state) return;
  const scriptSelect = document.getElementById("profScriptId");
  if (!scriptSelect) return;
  const prevVal = scriptSelect.value;
  const nextOpts =
    `<option value="">-- Tanpa Skrip --</option>` +
    (state.scripts || []).map((s) => `<option value="${s.id}">${escHtml(s.name)}</option>`).join("");
  if (scriptSelect.innerHTML !== nextOpts) {
    scriptSelect.innerHTML = nextOpts;
    if ([...scriptSelect.options].some((o) => o.value === prevVal)) {
      scriptSelect.value = prevVal;
    }
  }
}

function renderProfilesList() {
  if (!state) return;
  syncProfileScriptOptions();

  const scriptsById = new Map((state.scripts || []).map((s) => [Number(s.id), s.name]));
  const list = document.getElementById("profilesList");
  list.innerHTML = state.profiles
    .map((p) => {
      const scName = p.script_id ? scriptsById.get(Number(p.script_id)) || `Script #${p.script_id}` : "";
      const scTag = scName
        ? `<span style="color:var(--emerald);">${escHtml(scName)}</span>`
        : `<span style="color:var(--amber);">Tanpa Skrip</span>`;
      return `
    <div class="list-item ${selectedProfileId === p.id ? "active" : ""}" onclick="selectProfile(${p.id})">
      <div class="list-item-title">${escHtml(p.name)}</div>
      <div class="list-item-sub mono">Place ${p.place_id} · ${p.afk ? "--afk " + p.afk_fps + "fps" : "std"} · Lua ${p.lua_memory_mib}MiB</div>
      <div class="list-item-sub" style="margin-top:2px;font-size:11px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">${scTag}</div>
    </div>`;
    })
    .join("");

  if (selectedProfileId === null && state.profiles.length > 0) {
    selectProfile(state.profiles[0].id);
  }
}

function selectProfile(id) {
  const p = state.profiles.find((x) => x.id === id);
  if (!p) return;
  selectedProfileId = p.id;
  syncProfileScriptOptions();
  document.getElementById("profileEditorTitle").textContent = `Edit Profile: ${p.name}`;
  document.getElementById("profName").value = p.name;
  document.getElementById("profPlaceId").value = p.place_id;
  document.getElementById("profJobId").value = p.job_id || "";
  document.getElementById("profScriptId").value = p.script_id ? String(p.script_id) : "";
  document.getElementById("profAfkFps").value = p.afk_fps;
  document.getElementById("profLuaMem").value = p.lua_memory_mib;
  document.getElementById("profSessionSec").value = p.session_seconds;
  document.getElementById("profStagger").value = p.stagger_seconds;
  document.getElementById("profAfk").checked = p.afk;
  document.getElementById("profNoPhysics").checked = p.no_physics;
  document.getElementById("profNoGameScripts").checked = !!p.no_game_scripts;
  document.getElementById("profAutoRestart").checked = p.auto_restart;
  document.getElementById("profAutoSwap").checked = p.auto_swap;
  document.getElementById("profTmpfs").checked = p.use_tmpfs;
  document.getElementById("btnDeleteProfile").classList.remove("hidden");
  renderProfilesList();
}

function newProfileForm() {
  selectedProfileId = 0;
  syncProfileScriptOptions();
  document.getElementById("profileEditorTitle").textContent = "Launch Profile Baru";
  document.getElementById("profName").value = "";
  document.getElementById("profPlaceId").value = "";
  document.getElementById("profJobId").value = "";
  document.getElementById("profScriptId").value = "";
  document.getElementById("profAfkFps").value = 2;
  document.getElementById("profLuaMem").value = 16;
  document.getElementById("profSessionSec").value = 3600;
  document.getElementById("profStagger").value = 2.5;
  document.getElementById("profAfk").checked = true;
  document.getElementById("profNoPhysics").checked = true;
  document.getElementById("profNoGameScripts").checked = false;
  document.getElementById("profAutoRestart").checked = true;
  document.getElementById("profAutoSwap").checked = true;
  document.getElementById("profTmpfs").checked = true;
  document.getElementById("btnDeleteProfile").classList.add("hidden");
  renderProfilesList();
}

async function saveCurrentProfile() {
  const scriptVal = document.getElementById("profScriptId").value;
  const payload = {
    name: document.getElementById("profName").value.trim(),
    place_id: Number(document.getElementById("profPlaceId").value),
    job_id: document.getElementById("profJobId").value.trim(),
    script_id: scriptVal ? Number(scriptVal) : null,
    afk_fps: Number(document.getElementById("profAfkFps").value) || 2,
    lua_memory_mib: Number(document.getElementById("profLuaMem").value) || 16,
    session_seconds: Number(document.getElementById("profSessionSec").value) || 3600,
    stagger_seconds: Number(document.getElementById("profStagger").value) || 2.5,
    afk: document.getElementById("profAfk").checked,
    no_physics: document.getElementById("profNoPhysics").checked,
    no_game_scripts: document.getElementById("profNoGameScripts").checked,
    auto_restart: document.getElementById("profAutoRestart").checked,
    auto_swap: document.getElementById("profAutoSwap").checked,
    use_tmpfs: document.getElementById("profTmpfs").checked,
  };
  if (!payload.name || !payload.place_id) return showToast("Nama profile dan Place ID wajib diisi.", true);

  try {
    if (selectedProfileId && selectedProfileId > 0) {
      await api(`/api/profiles/${selectedProfileId}`, { method: "PUT", body: JSON.stringify(payload) });
      showToast("Profile diperbarui.");
    } else {
      const res = await api("/api/profiles", { method: "POST", body: JSON.stringify(payload) });
      selectedProfileId = res.id;
      showToast("Profile baru disimpan.");
    }
    await refreshOnce();
    renderProfilesList();
  } catch (err) {
    showToast(err.message, true);
  }
}

async function deleteCurrentProfile() {
  if (!selectedProfileId) return;
  try {
    await api(`/api/profiles/${selectedProfileId}`, { method: "DELETE" });
    selectedProfileId = null;
    showToast("Profile dihapus.");
    await refreshOnce();
    renderProfilesList();
  } catch (err) {
    showToast(err.message, true);
  }
}

// ---------- Console Modal ----------

async function openConsoleModal(accountId) {
  activeConsoleAccountId = accountId;
  document.getElementById("consoleModal").classList.remove("hidden");
  document.getElementById("btnConsoleRestart").onclick = () => restartAccount(accountId);
  document.getElementById("btnConsoleStop").onclick = () => stopAccount(accountId);
  await pollConsoleLogs();
  clearInterval(consolePollTimer);
  consolePollTimer = setInterval(pollConsoleLogs, 1500);
}

async function pollConsoleLogs() {
  if (!activeConsoleAccountId) return;
  try {
    const data = await api(`/api/accounts/${activeConsoleAccountId}/logs`);
    document.getElementById("consoleTitle").textContent = `${data.label} (#${data.account_id})`;
    document.getElementById("consoleSub").textContent = `Status: ${data.status}`;
    const errEl = document.getElementById("consoleErrorBanner");
    if (data.last_error) {
      errEl.textContent = data.last_error;
      errEl.classList.remove("hidden");
    } else {
      errEl.classList.add("hidden");
    }
    const box = document.getElementById("consoleLogBox");
    box.textContent = data.logs.length ? data.logs.join("\n") : "(Belum ada output konsol dari tab ini)";
    box.scrollTop = box.scrollHeight;
  } catch (err) {
    console.error(err);
  }
}

function closeConsoleModal() {
  activeConsoleAccountId = null;
  clearInterval(consolePollTimer);
  document.getElementById("consoleModal").classList.add("hidden");
}

// ---------- VPS Cluster Modal (Owner Only) ----------

async function rotateNodeToken() {
  if (!confirm("Rotate Node Auth Token? Semua VPS Worker lama harus update NODE_TOKEN baru.")) return;
  try {
    await api("/api/remote/rotate-token", { method: "POST" });
    showToast("Node Token berhasil di-rotate!");
    await openColabBridge();
  } catch (err) {
    showToast(err.message, true);
  }
}

async function openColabBridge() {
  if (!isOwner) return showToast("Hanya Owner yang dapat menghubungkan VPS Worker.", true);
  document.getElementById("colabModal").classList.remove("hidden");
  try {
    const info = await api("/api/remote/info");
    document.getElementById("ingestTokenInput").value = info.ingest_token;

    const nodes = info.online_nodes || state?.remote_nodes || [];
    const pendFailover = Number(info.pending_failover_count || 0);
    const migCount = Number(info.failover_migrations || 0);
    const nBox = document.getElementById("onlineNodesList");
    if (nBox) {
      const failoverBanner = `
        <div class="nf-sticky-banner" style="grid-column:1/-1;border-color:rgba(16,185,129,0.35);background:rgba(16,185,129,0.08);margin-bottom:4px;">
          <strong>Auto-Failover Active (${info.failover_timeout_sec || 30}s):</strong> Jika VPS Worker mati/suspend, akun otomatis pindah ke VPS backup dengan <strong>IP proxy tetap sama</strong>.${
            pendFailover > 0
              ? ` <span style="color:#fbbf24;font-weight:700;">(${pendFailover} akun menunggu VPS backup!)</span>`
              : migCount > 0
              ? ` <span class="mono muted-xs">(${migCount} migrated)</span>`
              : ""
          }
        </div>`;
      if (nodes.length === 0) {
        nBox.innerHTML =
          failoverBanner +
          `<div class="muted-xs" style="grid-column:1/-1;padding:6px 0;">Belum ada VPS Worker online. Jalankan perintah di bawah pada VPS Linux/Windows kamu.</div>`;
      } else {
        nBox.innerHTML =
          failoverBanner +
          nodes
            .map(
              (n) => `
          <div class="nf-vault-card active" style="cursor:default;">
            <div class="nf-vault-top">
              <div class="nf-vault-title"><span class="nf-vault-dot" style="background:#10b981;box-shadow:0 0 8px #10b981;"></span>${escHtml(n.node_name)}</div>
              <strong class="mono text-emerald" style="font-size:12px;">${n.active_tabs || 0} tabs</strong>
            </div>
            <div class="nf-vault-meta mono">
              <span>${n.cpus || 0} vCPU</span>
              <span>${n.ram_used_gb || 0}/${n.ram_total_gb || 0} GB RAM</span>
            </div>
          </div>`
            )
            .join("");
      }
    }

    const panelOrigin =
      location.origin.startsWith("http://127.0.0.1") || location.origin.startsWith("http://localhost")
        ? "https://panel.domainmu.com"
        : location.origin;
    const snippet = `# === 1. LINUX VPS (Ubuntu / Debian · 24/7 systemd service) ===
git clone https://github.com/Faajar/naathfarm.git
cd naathfarm
PANEL_URL="${panelOrigin}" \\
NODE_TOKEN="${info.ingest_token}" \\
NODE_NAME="VPS-1" \\
bash deploy/install_linux_worker.sh

# (Atau jalankan langsung tanpa systemd):
PANEL_URL="${panelOrigin}" NODE_TOKEN="${info.ingest_token}" NODE_NAME="VPS-1" python3 vps_worker.py

# === 2. WINDOWS RDP (PowerShell) ===
git clone https://github.com/Faajar/naathfarm.git
cd naathfarm
python -m venv .venv; .\\.venv\\Scripts\\pip.exe install psutil
$env:PANEL_URL="${panelOrigin}"
$env:NODE_TOKEN="${info.ingest_token}"
$env:NODE_NAME="RDP-1"
.\\.venv\\Scripts\\python.exe vps_worker.py`;
    document.getElementById("colabSnippetBox").textContent = snippet;
  } catch (err) {
    showToast(err.message, true);
  }
}

function closeColabBridge() {
  document.getElementById("colabModal").classList.add("hidden");
}

function copyField(id) {
  const el = document.getElementById(id);
  navigator.clipboard.writeText(el.value);
  showToast("Berhasil disalin!");
}

function copyColabSnippet() {
  const txt = document.getElementById("colabSnippetBox").textContent;
  navigator.clipboard.writeText(txt);
  showToast("Snippet Google Colab berhasil disalin!");
}

// ---------- Game Settings PRO (8 Categorized Sections + Multi-Select Boss Chips) ----------

const GS_PRESETS = {
  none: {
    label: "No Preset / Script (AFK Only)",
    features: {
      autoStory: false, autoHardNightmare: false, autoSummon: false, autoFreeSummon: false, smartBannerSniper: false,
      autoBestTeam: false, autoLevelTeam: false, autoGear: false, autoUpgradeGear: false, autoLimitBreakGear: false,
      autoReforgeGear: false, autoUnequipAboveCap: false, autoAwaken: false, autoCrest: false, autoSalvage: false,
      smartSalvageLegend: false, autoPets: false, autoHatchEggs: false, autoFusePets: false, autoSellCommonPets: false,
      smartSellLegendPets: false, keepShinyPets: true, autoClaim: false, autoMissions: false, autoDaily: false,
      autoOfflineClaim: false, autoWorldBoss: false, autoOpenWbBags: false, autoRaid: false, raidAutoRepeat: false,
      autoBossRush: false, autoElementalRush: false, autoArena: false, autoGuild: false, autoGuildBoss: false,
      autoGuildDonate: false, autoTavern: false, tavernFreeReroll: false, autoRamen: false, autoBondFocus: false,
      auto2xSpeed: false, keepAutoUltsOn: false, autoWaveStallReset: false, autoRedeemBuiltinCodes: false,
      fightSecretBoss: false, useSecretDivine: false, keepSummonedSecretInBag: true, autoAuctionList: false,
      autoAuctionClaimMail: false, auctionSpamWhenFull: false, auctionSkipUpgradedGear: true, auctionSkipShinyPets: true,
    },
    options: {
      mode: "No Script (AFK Only)",
    },
    tuning: {},
  },
  kaitun: {
    label: "Kaitun v1 (Combo Sniper)",
    features: {
      autoStory: true, autoHardNightmare: true, autoSummon: true, autoFreeSummon: true, smartBannerSniper: true,
      autoBestTeam: true, autoLevelTeam: true, autoAwaken: true, autoBondFocus: true,
      autoGear: true, autoUnequipAboveCap: true, autoUpgradeGear: true, autoLimitBreakGear: true,
      autoReforgeGear: true, autoCrest: true, autoSalvage: true, smartSalvageLegend: true,
      autoPets: true, autoHatchEggs: false, autoFusePets: true, autoSellCommonPets: true, smartSellLegendPets: true, keepShinyPets: true,
      autoClaim: true, autoMissions: true, autoDaily: true, autoOfflineClaim: true,
      autoWorldBoss: true, autoOpenWbBags: false, autoRaid: true, raidAutoRepeat: true,
      autoBossRush: true, autoElementalRush: false, autoArena: true,
      autoGuild: true, autoGuildBoss: true, autoTavern: true, autoRamen: true,
      auto2xSpeed: true, keepAutoUltsOn: true, autoWaveStallReset: true,
      autoRedeemBuiltinCodes: true, useSecretDivine: false, fightSecretBoss: false,
    },
    options: {
      mode: "Kaitun v1 (Combo Sniper)",
      storyDifficulty: "Auto Highest",
      storyTargetMode: "Push Next Stage",
      raidBosses: "Siege Golem, Twin Devils, Skeleton Knight, Arsenal Horror",
      raidDifficulty: "Auto Highest",
      raidPartyMode: "Solo",
      arenaTarget: "Lowest Power",
      summonBanner: "standard",
      summonTier: "normal",
      summonSize: "x50",
      targetMythicCombo: "brothers_nazarick",
      heroMaxEquipRarity: "Max Mythic (Keep Secret/Divine Free)",
      gearMaxEquipRarity: "Max Legendary (Keep Mythic+ Free)",
      gearUpgradeMinRarity: "Epic+",
      salvageUpTo: "Epic",
      crestMinTier: "Legendary+",
      equipPet: "Max Mythic (Keep Divine Free)",
      sellPetsUpTo: "Epic",
      ramenPreferredMeal: "Auto Best",
    },
    tuning: {
      waveResetAt: 0,
      summonUntilPower: 95000,
      gemsToKeep: 0,
      maxGearLevel: 10,
      maxGearStars: 5,
      oreToKeep: 5000,
      crestTokensToKeep: 0,
    },
  },
  kaitun_v2: {
    label: "Kaitun v2 (Fast Power + Raid)",
    features: {
      autoStory: true, autoHardNightmare: false, autoSummon: true, autoFreeSummon: true, smartBannerSniper: false,
      autoBestTeam: true, autoLevelTeam: true, autoAwaken: true, autoBondFocus: true,
      autoGear: true, autoUnequipAboveCap: true, autoUpgradeGear: true, autoLimitBreakGear: true,
      autoReforgeGear: true, autoCrest: true, autoSalvage: true, smartSalvageLegend: true,
      autoPets: true, autoHatchEggs: true, autoFusePets: true, autoSellCommonPets: true, smartSellLegendPets: true, keepShinyPets: true,
      autoClaim: true, autoMissions: true, autoDaily: true, autoOfflineClaim: true,
      autoWorldBoss: true, autoOpenWbBags: true, autoRaid: true, raidAutoRepeat: true,
      autoBossRush: false, autoElementalRush: false, autoArena: false,
      autoGuild: true, autoGuildBoss: false, autoTavern: true, autoRamen: true,
      auto2xSpeed: true, keepAutoUltsOn: true, autoWaveStallReset: true,
      autoRedeemBuiltinCodes: true, useSecretDivine: false, keepSummonedSecretInBag: true, fightSecretBoss: false,
    },
    options: {
      mode: "Kaitun v2 (Fast Power)",
      storyDifficulty: "Normal",
      storyTargetMode: "Push Next Stage",
      raidBosses: "Siege Golem",
      raidDifficulty: "Auto Highest",
      raidPartyMode: "Solo",
      arenaTarget: "Lowest Power",
      summonBanner: "queenshounds",
      summonTier: "normal",
      summonSize: "x10",
      targetMythicCombo: "dark_light_any",
      heroMaxEquipRarity: "Max Mythic (Keep Secret/Divine Free)",
      gearMaxEquipRarity: "Max Legendary (Keep Mythic+ Free)",
      gearUpgradeMinRarity: "Epic+",
      reforgeTargetGrade: "A",
      salvageUpTo: "Epic",
      crestMinTier: "Legendary+",
      equipPet: "Max Mythic (Keep Divine Free)",
      hatchEggType: "Both",
      sellPetsUpTo: "Epic",
      ramenPreferredMeal: "Auto Best",
    },
    tuning: {
      waveResetAt: 0,
      summonUntilPower: 0,
      gemsToKeep: 0,
      maxGearLevel: 10,
      maxGearStars: 5,
      oreToKeep: 5000,
      crestTokensToKeep: 0,
    },
  },
  endgame_farm: {
    label: "Endgame Farm (Secret Team · Keep Summon Secret)",
    features: {
      autoStory: true, autoHardNightmare: false, autoSummon: false, autoFreeSummon: true, smartBannerSniper: true,
      autoBestTeam: true, autoLevelTeam: true, autoAwaken: true, autoBondFocus: true,
      autoGear: true, autoUnequipAboveCap: false, autoUpgradeGear: true, autoLimitBreakGear: true,
      autoReforgeGear: true, autoCrest: true, autoSalvage: true, smartSalvageLegend: true,
      autoPets: true, autoHatchEggs: true, autoFusePets: true, autoSellCommonPets: true, smartSellLegendPets: true, keepShinyPets: true,
      autoClaim: true, autoMissions: true, autoDaily: true, autoOfflineClaim: true,
      autoWorldBoss: true, autoOpenWbBags: true, autoRaid: true, raidAutoRepeat: true,
      autoBossRush: false, autoElementalRush: false, autoArena: false,
      autoGuild: true, autoGuildBoss: false, autoTavern: true, autoRamen: true,
      auto2xSpeed: true, keepAutoUltsOn: true, autoWaveStallReset: true,
      autoRedeemBuiltinCodes: true, useSecretDivine: true, keepSummonedSecretInBag: true, fightSecretBoss: false,
    },
    options: {
      mode: "Endgame Farm",
      storyDifficulty: "Normal",
      storyTargetMode: "Push Next Stage",
      raidBosses: "Siege Golem",
      raidDifficulty: "Auto Highest",
      raidPartyMode: "Solo",
      arenaTarget: "Lowest Power",
      summonBanner: "standard",
      summonTier: "normal",
      summonSize: "x50",
      targetMythicCombo: "dark_light_any",
      heroMaxEquipRarity: "Any (All Rarities)",
      gearMaxEquipRarity: "Max Mythic (Keep Secret/Divine Free)",
      gearUpgradeMinRarity: "Epic+",
      reforgeTargetGrade: "A",
      salvageUpTo: "Epic",
      crestMinTier: "Legendary+",
      equipPet: "Max Mythic (Keep Divine Free)",
      hatchEggType: "Both",
      sellPetsUpTo: "Epic",
      ramenPreferredMeal: "Auto Best",
    },
    tuning: {
      waveResetAt: 0,
      summonUntilPower: 0,
      gemsToKeep: 0,
      maxGearLevel: 10,
      maxGearStars: 5,
      oreToKeep: 5000,
      crestTokensToKeep: 0,
    },
  },
  fast_gems: {
    label: "Fast Gems (Raid + WB Meta)",
    features: {
      autoRaid: true, raidAutoRepeat: true, autoWorldBoss: true, autoOpenWbBags: true,
      autoBossRush: true, autoElementalRush: false, autoArena: true, autoStory: true,
      autoHardNightmare: true, autoGuild: true, autoGuildBoss: true, autoTavern: true,
      autoClaim: true, autoMissions: true, autoDaily: true, autoOfflineClaim: true,
      autoRamen: true, auto2xSpeed: true, keepAutoUltsOn: true, autoSummon: true,
      autoFreeSummon: true, autoWaveStallReset: true,
    },
    options: {
      mode: "Fast Gems", raidDifficulty: "Auto Highest", raidPartyMode: "Solo",
      storyDifficulty: "Auto Highest", storyTargetMode: "Push Next Stage",
      arenaTarget: "Lowest Power", ramenPreferredMeal: "Auto Best",
      summonBanner: "standard", summonTier: "normal", summonSize: "x50",
    },
    tuning: { waveResetAt: 0, summonUntilPower: 87500, gemsToKeep: 0, raidIntervalSec: 15 },
  },
  fast_level: {
    label: "Fast Level (Infinity)",
    features: {
      autoStory: false, autoRaid: false, autoWorldBoss: false, autoBossRush: false,
      autoElementalRush: false, autoArena: false, auto2xSpeed: true, keepAutoUltsOn: true,
      autoWaveStallReset: true, autoLevelTeam: true, autoBestTeam: true, autoRamen: true,
      autoClaim: true, autoMissions: true, autoDaily: true, autoOfflineClaim: true,
      autoTavern: true, autoGuild: true, autoGuildBoss: false,
    },
    options: {
      mode: "Fast Level (Infinity)", ramenPreferredMeal: "Auto Best",
    },
    tuning: { waveResetAt: 0 },
  },
  trade_farmer: {
    label: "Trade Farmer (Max Legend Gear)",
    features: {
      autoStory: true, autoHardNightmare: true, autoWorldBoss: true, autoOpenWbBags: false,
      autoRaid: true, raidAutoRepeat: true, autoBossRush: true, autoElementalRush: false,
      autoArena: true, autoClaim: true, autoMissions: true, autoDaily: true,
      autoOfflineClaim: true, autoGuild: true, autoGuildBoss: true, autoTavern: true,
      autoRamen: true, auto2xSpeed: true, keepAutoUltsOn: true, autoGear: true,
      autoUnequipAboveCap: true, autoUpgradeGear: true, autoSalvage: true, autoPets: true,
      autoHatchEggs: false, autoFusePets: true, autoSellCommonPets: true, smartSellLegendPets: true, keepShinyPets: true, useSecretDivine: false,
      autoSummon: true, autoFreeSummon: true,
    },
    options: {
      mode: "Fast Gems",
      raidDifficulty: "Auto Highest",
      summonBanner: "standard",
      summonTier: "normal",
      summonSize: "x50",
      heroMaxEquipRarity: "Max Mythic (Keep Secret/Divine Free)",
      gearMaxEquipRarity: "Max Legendary (Keep Mythic+ Free)",
      gearUpgradeMinRarity: "Legendary+",
      salvageUpTo: "Epic",
      equipPet: "Max Mythic (Keep Divine Free)",
      sellPetsUpTo: "Epic",
    },
    tuning: { waveResetAt: 0, maxGearLevel: 10, summonUntilPower: 87500 },
  },
  balanced: {
    label: "Balanced Full Farm",
    features: {
      autoStory: true, autoHardNightmare: true, autoSummon: true, autoFreeSummon: true, smartBannerSniper: true,
      autoBestTeam: true, autoLevelTeam: true, autoGear: true, autoUpgradeGear: true,
      autoUnequipAboveCap: true, autoAwaken: true, autoCrest: true, autoSalvage: true,
      autoPets: true, autoFusePets: true, autoSellCommonPets: true, keepShinyPets: true,
      autoClaim: true, autoMissions: true, autoDaily: true, autoOfflineClaim: true,
      autoWorldBoss: true, autoOpenWbBags: true, autoRaid: true, raidAutoRepeat: true,
      autoBossRush: true, autoElementalRush: true, autoArena: true, autoGuild: true,
      autoGuildBoss: true, autoTavern: true, autoRamen: true, autoBondFocus: true,
      auto2xSpeed: true, keepAutoUltsOn: true, autoWaveStallReset: true,
    },
    options: {
      mode: "Auto Balanced",
      summonBanner: "standard",
      summonTier: "normal",
      summonSize: "x50",
      heroMaxEquipRarity: "Any (All Rarities)",
      gearMaxEquipRarity: "Any (All Rarities)",
      gearUpgradeMinRarity: "Legendary+",
      equipPet: "Best",
    },
    tuning: { waveResetAt: 0 },
  },
};

function applyGsPreset(key) {
  const p = GS_PRESETS[key];
  if (!p) return;
  if (!gsDraft) gsDraft = JSON.parse(JSON.stringify(state?.game_settings || { features: {}, options: {}, tuning: {} }));
  gsDraft.features = { ...(gsDraft.features || {}), ...(p.features || {}) };
  gsDraft.options = { ...(gsDraft.options || {}), ...(p.options || {}) };
  gsDraft.tuning = { ...(gsDraft.tuning || {}), ...(p.tuning || {}) };
  renderGameSettings();
  showToast(`Loaded '${p.label}' preset — click Save to apply.`);
}

const GS_SCHEMA = {
  general: [
    { kind: "header", title: "Combat & Mode" },
    {
      sec: "options", key: "mode", type: "select", title: "Farm Mode",
      desc: "Primary loop priority for active accounts.",
      choices: ["No Script (AFK Only)", "Kaitun v1 (Combo Sniper)", "Kaitun v2 (Fast Power)", "Endgame Farm", "Fast Gems", "Fast Level (Infinity)", "Auto Balanced", "Story Push", "Infinite Wave", "Raid Focus", "Events & Rush", "Secret Hunt"],
    },
    { sec: "features", key: "auto2xSpeed", type: "toggle", title: "2x Battle Speed", desc: "Keep 2x combat speed enabled." },
    { sec: "features", key: "keepAutoUltsOn", type: "toggle", title: "Auto Ultimates", desc: "Trigger ultimates automatically in fights." },
    { sec: "features", key: "autoWaveStallReset", type: "toggle", title: "Wave Stall Reset", desc: "Reset wave if stuck over 90s on a boss." },
    { sec: "features", key: "fightSecretBoss", type: "toggle", title: "Fight Secret Boss", desc: "Accept and fight Secret Boss spawns." },
    { sec: "tuning", key: "waveResetAt", type: "number", title: "Wave Reset Cap", desc: "0 auto-tunes to ~65% of Best Wave.", min: 0, max: 99999, step: 5 },
    { kind: "header", title: "Codes & Pacing" },
    { sec: "features", key: "autoRedeemBuiltinCodes", type: "toggle", title: "Auto-Redeem Codes", desc: "Redeem active milestone codes at Lv 30–55." },
    { sec: "options", key: "redeemCodes", type: "text", title: "Custom Codes", desc: "Comma-separated, optional level gate (CODE:25)." },
    { sec: "tuning", key: "actionDelaySec", type: "number", title: "Action Delay (s)", desc: "Interval between background maintenance cycles.", min: 0.5, max: 30, step: 0.1 },
  ],
  story: [
    { kind: "header", title: "Story Progression" },
    { sec: "features", key: "autoStory", type: "toggle", title: "Auto Story", desc: "Run and advance through Story stages." },
    {
      sec: "options", key: "storyDifficulty", type: "select", title: "Difficulty",
      desc: "Lock a tier or auto-advance up to Abyss.",
      choices: ["Auto Highest", "Normal", "Hard", "Nightmare", "Abyss"],
    },
    {
      sec: "options", key: "storyTargetMode", type: "select", title: "Stage Target",
      desc: "Push new stages or repeat a cleared one.",
      choices: ["Push Next Stage", "Repeat Highest Cleared", "Repeat Specific Stage"],
    },
    { sec: "tuning", key: "storyTargetStage", type: "number", title: "Specific Stage (1–65)", desc: "Stage index when repeating a specific stage.", min: 1, max: 65, step: 1 },
    { sec: "features", key: "autoHardNightmare", type: "toggle", title: "Push Higher Tiers", desc: "Continue into Hard, Nightmare, and Abyss after Normal." },
  ],
  raid: [
    { kind: "header", title: "Raid Configuration" },
    { sec: "features", key: "autoRaid", type: "toggle", title: "Auto Raid", desc: "Enter and clear selected Raid bosses." },
    {
      sec: "options", key: "raidBosses", type: "multichip", title: "Target Bosses",
      desc: "Click bosses to include in the raid rotation.",
      chips: [
        { val: "Arsenal Horror", tag: "Gun Devil" },
        { val: "Siege Golem", tag: "Golem" },
        { val: "Twin Devils", tag: "Twin" },
        { val: "Flame Devil", tag: "Flame" },
        { val: "Frost Devil", tag: "Frost" },
        { val: "Skeleton Knight", tag: "Skull" },
        { val: "Void", tag: "Void" },
        { val: "Golden Sky Emperor", tag: "Limited" },
      ],
    },
    {
      sec: "options", key: "raidDifficulty", type: "select", title: "Difficulty",
      desc: "Auto Highest scales with team power and steps down on loss.",
      choices: ["Auto Highest", "Normal", "Nightmare", "Abyss"],
    },
    {
      sec: "options", key: "raidPartyMode", type: "select", title: "Party Mode",
      desc: "Solo lobbies or join matching open parties.",
      choices: ["Solo", "Join Open Party (Fallback Solo)", "Join Open Party Only"],
    },
    { sec: "features", key: "raidAutoRepeat", type: "toggle", title: "Auto Repeat", desc: "Keep in-game auto repeat enabled in raid lobbies." },
    { sec: "tuning", key: "raidIntervalSec", type: "number", title: "Check Interval (s)", desc: "Raid check cadence in Auto Balanced mode.", min: 15, max: 600, step: 5 },
  ],
  events: [
    { kind: "header", title: "World Boss & Rush" },
    { sec: "features", key: "autoWorldBoss", type: "toggle", title: "Auto World Boss", desc: "Join World Boss spawns immediately." },
    { sec: "features", key: "autoOpenWbBags", type: "toggle", title: "Open WB Bags", desc: "Open World Boss reward bags automatically." },
    { sec: "features", key: "autoBossRush", type: "toggle", title: "Auto Boss Rush", desc: "Run Tailed Beast Rush whenever cooldown is ready." },
    { sec: "tuning", key: "bossRushStopAt", type: "number", title: "Boss Rush Stop Floor", desc: "Cash out at this floor (0 = max).", min: 0, max: 50, step: 1 },
    { sec: "features", key: "autoElementalRush", type: "toggle", title: "Auto Elemental Rush", desc: "Spend Elemental Keys on selected bosses." },
    {
      sec: "options", key: "elemRushBosses", type: "multichip", title: "Elemental Rush Bosses",
      desc: "Bosses to rotate through when keys are available.",
      chips: [
        { val: "Puck", tag: "er_puck" },
        { val: "Guanyin", tag: "er_guanyin" },
        { val: "Ifrit", tag: "er_ifrit" },
        { val: "Adam", tag: "er_adam" },
        { val: "Statue of God", tag: "er_statue" },
      ],
    },
    { sec: "tuning", key: "elemKeysToKeep", type: "number", title: "Keys Reserve", desc: "Stop Elemental Rush at this key reserve.", min: 0, max: 999, step: 1 },
    { kind: "header", title: "Arena" },
    { sec: "features", key: "autoArena", type: "toggle", title: "Auto Arena", desc: "Use daily Arena attempts periodically." },
    {
      sec: "options", key: "arenaTarget", type: "select", title: "Opponent Selection",
      desc: "Strategy for picking Arena opponents.",
      choices: ["Lowest Power", "Highest Rating", "First Available"],
    },
  ],
  summon: [
    { kind: "header", title: "Summoning" },
    { sec: "features", key: "autoSummon", type: "toggle", title: "Auto Summon", desc: "Pull on target banner above your gem reserve." },
    { sec: "features", key: "autoFreeSummon", type: "toggle", title: "Auto Free Summon", desc: "Claim free x10 pulls when ready." },
    {
      sec: "options", key: "summonBanner", type: "select", title: "Banner",
      desc: "Standard or limited banner to pull from.",
      choices: [
        { value: "standard", label: "Standard Banner (100/pull)" },
        { value: "queenshounds", label: "The Queen's Hounds (Limited Secret · 1,000/pull)" },
        { value: "goldenage", label: "The Golden Age" },
        { value: "cloverrivals", label: "Clover Rivals" },
        { value: "tempest", label: "Tempest Flames" },
        { value: "magus", label: "Thorns and Magic" },
        { value: "greattomb", label: "The Great Tomb" },
        { value: "adolla", label: "Origin Flame" },
      ],
    },
    {
      sec: "options", key: "summonTier", type: "select", title: "Summon Tier (Luck)",
      desc: "Gold (15x pity / 7.5x rates) and Diamond (75x pity / 25x rates) cost more Gems per pull.",
      choices: [
        { value: "normal", label: "Normal (1x Cost · Pity 1x)" },
        { value: "gold", label: "Gold (15x Cost · Pity 15x · 7.5x Rates)" },
        { value: "diamond", label: "Diamond (75x Cost · Pity 75x · 25x Rates)" },
      ],
    },
    { sec: "options", key: "summonSize", type: "select", title: "Pull Size", desc: "Pull batch count (x50 uses a 2s server cooldown; x10 uses 1s).", choices: ["x50", "x10", "x1"] },
    { sec: "features", key: "smartBannerSniper", type: "toggle", title: "Banner Sniper", desc: "Hold Gems until the featured Mythic matches your combo (Standard banner only)." },
    {
      sec: "options", key: "targetMythicCombo", type: "select", title: "Target Combo",
      desc: "Mythic pool the sniper waits for before spending Gems.",
      choices: [
        { value: "dark_light_any", label: "Dark / Light Mythics Only (Fast Power + Raid)" },
        { value: "brothers_nazarick", label: "Brothers + Nazarick (Fire + Light + 2 Dark)" },
        { value: "mask_brothers", label: "Inherited Mask + Brothers (Water + 2 Fire + Light)" },
        { value: "mask_nazarick", label: "Inherited Mask + Nazarick (Water + Fire + 2 Dark)" },
        { value: "clover_brothers", label: "Clover Rivals + Brothers (Dark + Nature + Fire + Light)" },
        { value: "any_missing", label: "Any 4 Missing Standard Mythics" },
      ],
    },
    { sec: "tuning", key: "gemsToKeep", type: "number", title: "Gems Reserve", desc: "Minimum Gems kept unspent.", min: 0, max: 1000000000, step: 500 },
    { sec: "tuning", key: "summonUntilPower", type: "number", title: "Power Cap", desc: "Stop summoning at this Power (0 = no cap).", min: 0, max: 1000000000, step: 5000 },
    { sec: "tuning", key: "summonBudget", type: "number", title: "Session Budget", desc: "Max Gems per session (0 = unlimited).", min: 0, max: 1000000000, step: 1000 },
    { kind: "header", title: "Team Management" },
    { sec: "features", key: "autoBestTeam", type: "toggle", title: "Auto Best Team", desc: "Equip top 4 heroes within rarity cap." },
    {
      sec: "options", key: "heroMaxEquipRarity", type: "select", title: "Max Equipped Rarity",
      desc: "Cap equipped rarity to keep higher tiers tradeable.",
      choices: ["Any (All Rarities)", "Max Mythic (Keep Secret/Divine Free)", "Max Legendary"],
    },
    { sec: "features", key: "autoLevelTeam", type: "toggle", title: "Auto Level Team", desc: "Spend dupes and XP scrolls on active heroes." },
    { sec: "features", key: "autoAwaken", type: "toggle", title: "Auto Awaken", desc: "Awaken active team heroes when eligible." },
    { sec: "features", key: "useSecretDivine", type: "toggle", title: "Allow Secret / Divine Team", desc: "Permit equipping and leveling Secret/Divine units." },
    { sec: "features", key: "keepSummonedSecretInBag", type: "toggle", title: "Keep Pulled Secrets in Bag", desc: "Leave newly summoned Secret/Divine units unopened in bag." },
    { sec: "features", key: "autoBondFocus", type: "toggle", title: "Auto Bond Focus", desc: "Lock Bond Focus onto an active team hero." },
  ],
  gear: [
    { kind: "header", title: "Equipment & Upgrades" },
    { sec: "features", key: "autoGear", type: "toggle", title: "Auto Equip Gear", desc: "Equip best allowed gear across slots." },
    {
      sec: "options", key: "gearMaxEquipRarity", type: "select", title: "Max Equipped Rarity",
      desc: "Cap worn gear tier so higher drops stay tradeable.",
      choices: ["Any (All Rarities)", "Max Mythic (Keep Secret/Divine Free)", "Max Legendary (Keep Mythic+ Free)", "Max Epic", "None"],
    },
    { sec: "features", key: "autoUnequipAboveCap", type: "toggle", title: "Unequip Above Cap", desc: "Remove worn gear exceeding the rarity cap." },
    { sec: "features", key: "autoUpgradeGear", type: "toggle", title: "Auto Upgrade Gear", desc: "Level up worn gear using Ore." },
    {
      sec: "options", key: "gearUpgradeMinRarity", type: "select", title: "Min Upgrade Rarity",
      desc: "Lowest worn gear rarity to spend Ore on.",
      choices: ["Any", "Epic+", "Legendary+", "Mythic+"],
    },
    { sec: "tuning", key: "maxGearLevel", type: "number", title: "Max Upgrade Level", desc: "Stop upgrading pieces at this level.", min: 1, max: 30, step: 1 },
    { sec: "features", key: "autoLimitBreakGear", type: "toggle", title: "Auto Limit Break", desc: "Star-up worn gear once maxed." },
    { sec: "tuning", key: "maxGearStars", type: "number", title: "Max Gear Stars", desc: "Stop limit-breaking at this star count.", min: 1, max: 10, step: 1 },
    { sec: "features", key: "autoReforgeGear", type: "toggle", title: "Auto Reforge", desc: "Reforge worn gear while above Ore reserve." },
    { sec: "options", key: "reforgeTargetGrade", type: "select", title: "Reforge Target Grade", desc: "Stop reforging once piece hits this grade.", choices: ["S", "A", "B"] },
    { sec: "tuning", key: "oreToKeep", type: "number", title: "Ore Reserve", desc: "Minimum Ore kept before upgrading or reforging.", min: 0, max: 100000000, step: 5000 },
    { kind: "header", title: "Salvage & Crests" },
    { sec: "features", key: "autoSalvage", type: "toggle", title: "Auto Salvage", desc: "Salvage unequipped, unlocked low-tier gear." },
    { sec: "options", key: "salvageUpTo", type: "select", title: "Salvage Up To", desc: "Highest base rarity included in auto salvage.", choices: ["Common", "Rare", "Epic", "Legendary"] },
    { sec: "features", key: "smartSalvageLegend", type: "toggle", title: "Salvage Extra Legendary", desc: "Salvage spare Legendary pieces once team gear is set or bag is full." },
    { sec: "features", key: "autoCrest", type: "toggle", title: "Auto Roll Crests", desc: "Roll crests on active team heroes below target." },
    { sec: "options", key: "crestMinTier", type: "select", title: "Target Crest Tier", desc: "Stop rolling once hero holds this tier.", choices: ["Legendary+", "Mythic+", "Void / Celestial Only"] },
    { sec: "tuning", key: "crestTokensToKeep", type: "number", title: "Crest Token Reserve", desc: "Minimum Crest Tokens kept unspent.", min: 0, max: 1000000, step: 100 },
  ],
  pets: [
    { kind: "header", title: "Pets & Eggs" },
    { sec: "features", key: "autoPets", type: "toggle", title: "Auto Equip Pet", desc: "Equip the strongest allowed pet." },
    {
      sec: "options", key: "equipPet", type: "select", title: "Equip Cap",
      desc: "Highest rarity pet allowed on active slot.",
      choices: ["Best", "Max Mythic (Keep Divine Free)", "Max Epic (Keep Legendary+ Free)", "None"],
    },
    { sec: "features", key: "autoHatchEggs", type: "toggle", title: "Auto Hatch Eggs", desc: "Hatch available eggs in your bag." },
    { sec: "options", key: "hatchEggType", type: "select", title: "Egg Pool", desc: "Which egg types to hatch.", choices: ["Both", "Pet Eggs Only", "Beast Eggs Only"] },
    { sec: "features", key: "autoFusePets", type: "toggle", title: "Auto Fuse Pets", desc: "Merge duplicate pets to raise star rank." },
    { kind: "header", title: "Cleanup" },
    { sec: "features", key: "autoSellCommonPets", type: "toggle", title: "Auto Sell Low-Tier Pets", desc: "Sell extra unlocked pets to free bag space." },
    { sec: "options", key: "sellPetsUpTo", type: "select", title: "Sell Up To", desc: "Max rarity included in pet auto-sell.", choices: ["Common", "Rare", "Epic", "Legendary"] },
    { sec: "features", key: "smartSellLegendPets", type: "toggle", title: "Smart Sell Legendary", desc: "Sell extra Legendary pets once a Mythic pet is equipped." },
    { sec: "features", key: "keepShinyPets", type: "toggle", title: "Protect Shiny Pets", desc: "Never sell shiny pets of any rarity." },
  ],
  social: [
    { kind: "header", title: "Claims & Quests" },
    { sec: "features", key: "autoClaim", type: "toggle", title: "Auto Claim Rewards", desc: "Collect achievements, pass, and milestones." },
    { sec: "features", key: "autoMissions", type: "toggle", title: "Auto Missions", desc: "Claim daily and weekly quest rewards." },
    { sec: "features", key: "autoDaily", type: "toggle", title: "Daily Login", desc: "Claim daily login bonuses." },
    { sec: "features", key: "autoOfflineClaim", type: "toggle", title: "Offline Rewards", desc: "Collect accumulated AFK rewards." },
    { kind: "header", title: "Guild" },
    { sec: "features", key: "autoGuild", type: "toggle", title: "Guild Check-in & Chests", desc: "Daily check-in and guild chest claims." },
    { sec: "features", key: "autoGuildBoss", type: "toggle", title: "Guild Boss", desc: "Run daily Guild Boss attempts." },
    { sec: "features", key: "autoGuildDonate", type: "toggle", title: "Guild Donate", desc: "Contribute daily guild donations." },
    { sec: "options", key: "joinGuild", type: "text", title: "Auto Join Guild", desc: "Guild name to join if currently guildless." },
    { kind: "header", title: "Tavern & Ramen" },
    { sec: "features", key: "autoTavern", type: "toggle", title: "Tavern Quests", desc: "Collect finished runs and dispatch bench heroes." },
    { sec: "options", key: "tavernQuestHours", type: "select", title: "Quest Duration", desc: "Preferred Tavern quest length.", choices: ["Every quest", "1", "4", "8", "24 (VIP)"] },
    { sec: "features", key: "tavernFreeReroll", type: "toggle", title: "Free Daily Reroll", desc: "Use free board reroll when no quests match." },
    { sec: "features", key: "autoRamen", type: "toggle", title: "Auto Ramen Buff", desc: "Cook and eat meals to keep buff active." },
    {
      sec: "options", key: "ramenPreferredMeal", type: "select", title: "Preferred Meal",
      desc: "Auto Best cooks the highest-tier recipe available.",
      choices: [
        "Auto Best", "Cosmic Parfait", "Dragon Bun", "Celestial Shaved Ice",
        "Fire Curry", "Deluxe Sushi", "Meat on Bone", "Ramen", "Taiyaki", "Dango", "Onigiri",
      ],
    },
  ],
  auction: [
    { kind: "header", title: "Auto-Listing (Lv 50+)" },
    { sec: "features", key: "autoAuctionList", type: "toggle", title: "Auto List Items", desc: "List matching unequipped items when a slot is open." },
    { sec: "features", key: "auctionSpamWhenFull", type: "toggle", title: "Retry When Full", desc: "Retry listing every ~2.2s if the 2,000 cap is full." },
    { sec: "features", key: "autoAuctionClaimMail", type: "toggle", title: "Auto Claim Mail", desc: "Collect sold Gems and expired returns from Auction Mail." },
    {
      sec: "options", key: "auctionCategory", type: "select", title: "Listing Category",
      desc: "Item types eligible for auto-listing.",
      choices: [
        "All Matching",
        "Gear (Mythic Only — Keep Secret+)",
        "Gear (Mythic+)",
        "Pets",
        "Units / Fighters (Secret+)",
        "Items / Stacks (Eggs, Bags, Tokens)",
      ],
    },
    {
      sec: "options", key: "auctionGearMinRarity", type: "select", title: "Gear Rarity",
      desc: "Minimum gear tier to list on Auction.",
      choices: [
        "Mythic Only (Keep Secret/Divine Safe)",
        "Mythic+ (Mythic, Limited, Secret, Divine)",
        "Limited+",
        "Secret+",
        "Divine Only",
        "Off (No Gear)",
      ],
    },
    { sec: "features", key: "auctionSkipUpgradedGear", type: "toggle", title: "Skip Enhanced Gear", desc: "Only list fresh +0 drops; protect upgraded pieces." },
    {
      sec: "options", key: "auctionPetMinRarity", type: "select", title: "Pet Rarity",
      desc: "Allowed pet rarities for listing.",
      choices: [
        "Mythic Only (Keep Secret/Divine Safe)",
        "Legendary–Mythic Only (Keep Secret/Divine Safe)",
        "Epic–Mythic Only (Keep Secret/Divine Safe)",
        "Mythic+ (All incl. Divine)",
        "Divine Only",
        "Off (No Pets)",
      ],
    },
    { sec: "features", key: "auctionSkipShinyPets", type: "toggle", title: "Skip Shiny Pets", desc: "Keep shiny pets out of Auction listings." },
    {
      sec: "options", key: "auctionStackKinds", type: "multichip", title: "Allowed Stack Items",
      desc: "Bag stacks eligible when listing Items / Stacks.",
      chips: [
        { val: "mtoken", tag: "Mythic Token" },
        { val: "ekey", tag: "Elem Key" },
        { val: "beast", tag: "Beast Egg" },
        { val: "egg", tag: "Pet Egg" },
        { val: "lootbag", tag: "Loot Bag" },
        { val: "wbbag", tag: "WB Bag" },
        { val: "captoken", tag: "Cap Token" },
      ],
    },
    { sec: "tuning", key: "auctionStackQty", type: "number", title: "Stack Quantity", desc: "Items per listing (0 = all up to 100).", min: 0, max: 100, step: 1 },
    { sec: "options", key: "auctionItemFilter", type: "text", title: "Name Filter (Optional)", desc: "Comma-separated keywords; empty lists any match." },
    { kind: "header", title: "Pricing & Duration" },
    {
      sec: "options", key: "auctionDuration", type: "select", title: "Duration",
      desc: "Listing window length.",
      choices: ["15m", "30m", "1h", "2h"],
    },
    {
      sec: "options", key: "auctionPriceMode", type: "select", title: "Price Mode",
      desc: "Fixed custom start or scaled from game base price.",
      choices: ["Custom Fixed Price", "Auto Min Price", "Min Price x2", "Min Price x5", "Mid Range (25%)"],
    },
    { sec: "tuning", key: "auctionStartPrice", type: "number", title: "Starting Price (Gems)", desc: "Used with Custom Fixed Price (0 = item min).", min: 0, max: 1000000000000, step: 1000 },
    { sec: "tuning", key: "auctionBuyoutPrice", type: "number", title: "Buy Now Price (Gems)", desc: "Optional instant buyout (0 = disabled).", min: 0, max: 1000000000000, step: 5000 },
    { sec: "tuning", key: "auctionMinGemsForFee", type: "number", title: "Fee Gem Buffer", desc: "Minimum Gems kept above non-refundable listing fee.", min: 0, max: 100000000, step: 5000 },
  ],
};

let gsChangedOnly = false;
let gsSelectedVaultId = ""; // "" = Global Default, or stringified vault id

function getGsSourceForVault(vaultId) {
  if (!state) return { features: {}, options: {}, tuning: {} };
  if (vaultId && state.vault_game_settings && state.vault_game_settings[String(vaultId)]) {
    return state.vault_game_settings[String(vaultId)];
  }
  return state.game_settings || { features: {}, options: {}, tuning: {} };
}

function syncGsVaultDropdown() {
  const sel = document.getElementById("gsVaultSelect");
  if (!sel || !state) return;
  const vaults = state.vaults || [];
  const customMap = state.vault_game_settings || {};
  const accounts = state.accounts || [];
  const opts = [`<option value="">All Folders (Global Default)</option>`].concat(
    vaults.map((v) => {
      const cnt = accounts.filter((a) => String(a.vault_id || "") === String(v.id)).length;
      const hasCustom = Boolean(customMap[String(v.id)]);
      const lbl = `${v.name} (${cnt} acc)${hasCustom ? " • Custom" : ""}`;
      return `<option value="${escHtml(String(v.id))}">${escHtml(lbl)}</option>`;
    })
  );
  const html = opts.join("");
  if (sel.innerHTML !== html) {
    sel.innerHTML = html;
  }
  if (gsSelectedVaultId && !vaults.some((v) => String(v.id) === String(gsSelectedVaultId))) {
    gsSelectedVaultId = "";
    gsDraft = JSON.parse(JSON.stringify(getGsSourceForVault("")));
  }
  sel.value = gsSelectedVaultId;
  updateGsScopeSubtitle();
}

function updateGsScopeSubtitle() {
  const el = document.getElementById("gsScopeSub");
  if (!el || !state) return;
  if (!gsSelectedVaultId) {
    el.innerHTML = `Default configuration for folders without overrides. <span class="gs-scope-pill">Global</span>`;
    return;
  }
  const v = (state.vaults || []).find((x) => String(x.id) === String(gsSelectedVaultId));
  const vname = v ? v.name : `Folder #${gsSelectedVaultId}`;
  const hasCustom = Boolean((state.vault_game_settings || {})[String(gsSelectedVaultId)]);
  if (hasCustom) {
    el.innerHTML = `Custom override for <b>${escHtml(vname)}</b>. <span class="gs-scope-pill">Custom</span><button type="button" class="gs-scope-link" onclick="inheritGlobalGameSettings()">Revert to Global</button>`;
  } else {
    el.innerHTML = `Editing <b>${escHtml(vname)}</b> (inheriting Global). Save to create a custom override. <span class="gs-scope-pill inherit">Inherited</span>`;
  }
}

function selectGsVault(vaultId) {
  gsSelectedVaultId = String(vaultId || "");
  gsChangedOnly = false;
  gsDraft = JSON.parse(JSON.stringify(getGsSourceForVault(gsSelectedVaultId)));
  updateGsScopeSubtitle();
  renderGameSettings();
}

async function inheritGlobalGameSettings() {
  if (!gsSelectedVaultId) return;
  const v = (state?.vaults || []).find((x) => String(x.id) === String(gsSelectedVaultId));
  const vname = v ? v.name : `Folder #${gsSelectedVaultId}`;
  if (!confirm(`Hapus setting khusus folder "${vname}" dan ikuti Global Default lagi?`)) return;
  try {
    const saved = await api(`/api/game-settings/reset?vault_id=${encodeURIComponent(gsSelectedVaultId)}&inherit_global=true`, {
      method: "POST",
    });
    if (state?.vault_game_settings) delete state.vault_game_settings[String(gsSelectedVaultId)];
    gsDraft = JSON.parse(JSON.stringify(saved));
    gsChangedOnly = false;
    syncGsVaultDropdown();
    renderGameSettings();
    showToast(`Folder "${vname}" sekarang mengikuti Global Default.`);
  } catch (err) {
    showToast(err.message, true);
  }
}

const GS_CLIENT_FALLBACK_DEFAULTS = {
  features: {
    keepSummonedSecretInBag: true,
    autoAuctionList: false,
    autoAuctionClaimMail: true,
    auctionSpamWhenFull: true,
    auctionSkipUpgradedGear: true,
    auctionSkipShinyPets: true,
  },
  options: {
    summonTier: "normal",
    auctionCategory: "All Matching",
    auctionGearMinRarity: "Mythic Only (Keep Secret/Divine Safe)",
    auctionPetMinRarity: "Mythic Only (Keep Secret/Divine Safe)",
    auctionStackKinds: "mtoken, ekey, beast",
    auctionItemFilter: "",
    auctionDuration: "1h",
    auctionPriceMode: "Custom Fixed Price",
  },
  tuning: {
    auctionStartPrice: 0,
    auctionBuyoutPrice: 0,
    auctionStackQty: 1,
    auctionMinGemsForFee: 0,
  },
};

function getGsDefaults() {
  const srv = (state && state.game_settings_defaults) || { features: {}, options: {}, tuning: {} };
  return {
    features: { ...GS_CLIENT_FALLBACK_DEFAULTS.features, ...(srv.features || {}) },
    options: { ...GS_CLIENT_FALLBACK_DEFAULTS.options, ...(srv.options || {}) },
    tuning: { ...GS_CLIENT_FALLBACK_DEFAULTS.tuning, ...(srv.tuning || {}) },
  };
}

function normGsVal(item, v) {
  if (item.type === "toggle") return Boolean(v);
  if (item.type === "number") return Number(v ?? 0);
  if (item.type === "multichip") {
    return String(v ?? "")
      .split(",")
      .map((s) => s.trim().toLowerCase())
      .filter(Boolean)
      .sort()
      .join(",");
  }
  return String(v ?? "").trim();
}

function isGsItemChanged(item) {
  if (!gsDraft || !item || item.kind === "header") return false;
  const defs = getGsDefaults();
  const defVal = (defs[item.sec] || {})[item.key];
  const rawCur = (gsDraft[item.sec] || {})[item.key];
  const curVal = rawCur !== undefined ? rawCur : defVal;
  if (curVal === undefined && defVal === undefined) return false;
  return normGsVal(item, curVal) !== normGsVal(item, defVal);
}

function isGsDirty() {
  if (!gsDraft || !state) return false;
  const saved = getGsSourceForVault(gsSelectedVaultId);
  const defs = getGsDefaults();
  for (const list of Object.values(GS_SCHEMA)) {
    for (const item of list) {
      if (item.kind === "header") continue;
      const defVal = (defs[item.sec] || {})[item.key];
      const curRaw = (gsDraft[item.sec] || {})[item.key];
      const savRaw = (saved[item.sec] || {})[item.key];
      const curVal = curRaw !== undefined ? curRaw : defVal;
      const savVal = savRaw !== undefined ? savRaw : defVal;
      if (normGsVal(item, curVal) !== normGsVal(item, savVal)) return true;
    }
  }
  return false;
}

function discardGsChanges() {
  gsDraft = JSON.parse(JSON.stringify(getGsSourceForVault(gsSelectedVaultId)));
  renderGameSettings();
}

function detectActiveGsPreset() {
  if (!gsDraft) return null;
  const mode = String(gsDraft.options?.mode || "");
  if (mode === "No Script (AFK Only)") return "none";
  if (mode.includes("Kaitun v1")) return "kaitun";
  if (mode.includes("Kaitun v2")) return "kaitun_v2";
  if (mode === "Endgame Farm") return "endgame_farm";
  if (mode === "Fast Level (Infinity)") return "fast_level";
  if (mode === "Auto Balanced") return "balanced";
  if (mode === "Fast Gems") {
    if (String(gsDraft.options?.gearMaxEquipRarity || "").includes("Max Legendary")) return "trade_farmer";
    return "fast_gems";
  }
  return null;
}

function updateGsChangedIndicators() {
  let totalChanged = 0;
  const bySec = {};
  for (const [secName, list] of Object.entries(GS_SCHEMA)) {
    let cnt = 0;
    for (const item of list) {
      if (isGsItemChanged(item)) cnt++;
    }
    bySec[secName] = cnt;
    totalChanged += cnt;
  }

  const badge = document.getElementById("gsChangedBadge");
  if (badge) {
    if (totalChanged > 0) {
      badge.classList.remove("hidden");
      badge.classList.toggle("active", gsChangedOnly);
      badge.textContent = gsChangedOnly
        ? `${totalChanged} modified ✕`
        : `${totalChanged} modified`;
    } else {
      gsChangedOnly = false;
      badge.classList.add("hidden");
      badge.classList.remove("active");
    }
  }

  const resetBtn = document.getElementById("btnGsReset");
  if (resetBtn) {
    resetBtn.disabled = totalChanged === 0;
    resetBtn.style.opacity = totalChanged === 0 ? "0.45" : "1";
  }

  const dirty = isGsDirty();
  document.getElementById("gsSaveBar")?.classList.toggle("hidden", !dirty);
  const saveBtn = document.getElementById("btnGsSave");
  if (saveBtn) saveBtn.classList.toggle("gs-save-pulse", dirty);

  const activePreset = detectActiveGsPreset();
  document.querySelectorAll("#gsPresetsBar .gs-preset-pill").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.preset === activePreset);
  });

  document.querySelectorAll("#gsNav .gs-nav-btn").forEach((btn) => {
    const sec = btn.dataset.sec;
    const cnt = bySec[sec] || 0;
    let pill = btn.querySelector(".gs-nav-diff-pill");
    if (cnt > 0) {
      if (!pill) {
        pill = document.createElement("span");
        pill.className = "gs-nav-diff-pill";
        btn.appendChild(pill);
      }
      pill.textContent = String(cnt);
    } else if (pill) {
      pill.remove();
    }
  });
}

function toggleGsChangedOnly() {
  gsChangedOnly = !gsChangedOnly;
  renderGameSettings();
}

function resetGsField(sec, key) {
  if (!gsDraft) return;
  const defs = getGsDefaults();
  if (!gsDraft[sec]) gsDraft[sec] = {};
  if (defs[sec] && defs[sec][key] !== undefined) {
    gsDraft[sec][key] = defs[sec][key];
  } else {
    delete gsDraft[sec][key];
  }
  renderGameSettings();
}

function switchGsSection(sec) {
  if (sec === "scripts" && !isOwner) {
    return showToast("Hanya Owner yang dapat mengakses semua script.", true);
  }
  gsSection = sec;
  gsChangedOnly = false;
  document.querySelectorAll("#gsNav .gs-nav-btn").forEach((b) => {
    b.classList.toggle("active", b.dataset.sec === sec);
  });
  renderGameSettings();
}

let gsScriptEditorState = null; // null | { id: number|null, name: string, description: string, code: string }
let _lastGsQuickScriptKey = "";

function getGsActiveScriptMeta() {
  const vaults = state?.vaults || [];
  const profiles = state?.profiles || [];
  const scripts = state?.scripts || [];
  const v = gsSelectedVaultId
    ? vaults.find((x) => String(x.id) === String(gsSelectedVaultId))
    : null;

  let targetProfile = null;
  if (v && v.game_default_profile_id) {
    targetProfile = profiles.find((p) => Number(p.id) === Number(v.game_default_profile_id)) || null;
  }
  if (!targetProfile && v && v.place_id) {
    targetProfile = profiles.find((p) => Number(p.place_id) === Number(v.place_id)) || null;
  }
  if (!targetProfile) targetProfile = profiles[0] || null;

  const overrideScriptId = v && v.script_id != null ? Number(v.script_id) : null;
  const fallbackScriptId = targetProfile && targetProfile.script_id != null ? Number(targetProfile.script_id) : null;
  const effectiveScriptId = overrideScriptId !== null ? overrideScriptId : fallbackScriptId;
  const isNoScript = effectiveScriptId === 0;
  const effectiveScript = effectiveScriptId != null && effectiveScriptId > 0
    ? scripts.find((s) => Number(s.id) === effectiveScriptId) || null
    : null;
  const fallbackScript = fallbackScriptId != null && fallbackScriptId > 0
    ? scripts.find((s) => Number(s.id) === fallbackScriptId) || null
    : null;

  return {
    vault: v,
    profile: targetProfile,
    overrideScriptId,
    fallbackScriptId,
    effectiveScriptId,
    isNoScript,
    effectiveScript,
    fallbackScript,
    scopeLabel: v ? `Folder: ${v.name}` : (targetProfile ? `Default (${targetProfile.name})` : "Default Profile"),
    gameName: v?.game_name || "Anime Pixel Legends",
  };
}

function syncGsOwnerScriptBar() {
  const meta = getGsActiveScriptMeta();
  const gameTag = document.getElementById("gsGameTag");
  if (gameTag) gameTag.textContent = meta.gameName;

  const bar = document.getElementById("gsOwnerScriptBar");
  if (bar) bar.classList.toggle("hidden", !isOwner);
  document.getElementById("gsNavOwnerSep")?.classList.toggle("hidden", !isOwner);
  document.getElementById("gsNavScripts")?.classList.toggle("hidden", !isOwner);
  if (!isOwner || !state) return;

  setTxt("gsOwnerScriptScope", meta.scopeLabel);
  const ovBadge = document.getElementById("gsOwnerScriptOverrideBadge");
  if (ovBadge) {
    ovBadge.classList.toggle("hidden", !(meta.vault && meta.overrideScriptId != null));
  }

  const sel = document.getElementById("gsQuickScriptSelect");
  if (!sel) return;
  const scripts = state.scripts || [];
  const defaultLbl = meta.vault
    ? `Default (${meta.fallbackScript ? meta.fallbackScript.name : "Tanpa Script"})`
    : "-- No Script (Pure AFK) --";
  const currentVal = meta.vault
    ? (meta.overrideScriptId != null ? String(meta.overrideScriptId) : "")
    : (meta.fallbackScriptId != null ? String(meta.fallbackScriptId) : "");
  const syncKey = `${gsSelectedVaultId}|${currentVal}|${scripts.map((s) => `${s.id}:${s.name}`).join(",")}`;
  if (_lastGsQuickScriptKey !== syncKey) {
    _lastGsQuickScriptKey = syncKey;
    sel.innerHTML =
      `<option value="">${escHtml(defaultLbl)}</option>` +
      (meta.vault ? `<option value="0">-- No Script (Pure AFK) --</option>` : "") +
      scripts.map((s) => `<option value="${s.id}">#${s.id} · ${escHtml(s.name)}</option>`).join("");
    sel.value = currentVal;
  }
}

async function applyGsQuickScript(explicitScriptId = undefined) {
  if (!isOwner) return showToast("Hanya Owner yang dapat mengganti script.", true);
  const meta = getGsActiveScriptMeta();
  let rawVal = explicitScriptId;
  if (rawVal === undefined) {
    rawVal = document.getElementById("gsQuickScriptSelect")?.value ?? "";
  }
  const script_id = rawVal === "" || rawVal === null ? null : Number(rawVal);
  const payload = meta.vault
    ? { vault_id: Number(meta.vault.id), script_id }
    : { vault_id: null, profile_id: meta.profile ? Number(meta.profile.id) : null, script_id };
  try {
    await api("/api/admin/folder-script", {
      method: "PUT",
      body: JSON.stringify(payload),
    });
    _lastGsQuickScriptKey = "";
    await refreshOnce();
    syncGsOwnerScriptBar();
    renderGameSettings();
    const chosen = script_id != null && script_id > 0 ? (state?.scripts || []).find((s) => Number(s.id) === script_id) : null;
    const scLabel = script_id === 0 ? "No Script (Pure AFK)" : (chosen ? chosen.name : (meta.vault ? "Default Profile" : "No Script (Pure AFK)"));
    showToast(`Script ${meta.scopeLabel} → '${scLabel}' (hot-reload ~12s).`);
  } catch (err) {
    showToast(err.message, true);
  }
}

function openGsScriptEditor(scriptId = null, duplicate = false) {
  if (!isOwner) return;
  if (scriptId != null) {
    const sc = (state?.scripts || []).find((s) => Number(s.id) === Number(scriptId));
    if (!sc) return;
    gsScriptEditorState = {
      id: duplicate ? null : Number(sc.id),
      name: duplicate ? `${sc.name} (Copy)` : sc.name,
      description: sc.description || "",
      code: sc.code || "",
    };
  } else {
    gsScriptEditorState = {
      id: null,
      name: "",
      description: "",
      code: '-- Custom Luau Script\nprint("[LOG] Script started")\n',
    };
  }
  renderGameSettings();
}

function closeGsScriptEditor() {
  gsScriptEditorState = null;
  renderGameSettings();
}

async function saveGsInlineScript(applyAfterSave = false) {
  if (!isOwner || !gsScriptEditorState) return;
  const name = String(gsScriptEditorState.name || "").trim();
  const description = String(gsScriptEditorState.description || "").trim();
  const code = String(gsScriptEditorState.code || "");
  if (!name) return showToast("Nama script wajib diisi.", true);
  if (!code.trim()) return showToast("Kode Luau script tidak boleh kosong.", true);
  try {
    let savedId = gsScriptEditorState.id;
    if (savedId != null) {
      await api(`/api/scripts/${savedId}`, {
        method: "PUT",
        body: JSON.stringify({ name, description, code }),
      });
    } else {
      const res = await api("/api/scripts", {
        method: "POST",
        body: JSON.stringify({ name, description, code }),
      });
      savedId = Number(res.id);
    }
    gsScriptEditorState = null;
    _lastGsQuickScriptKey = "";
    await refreshOnce();
    if (applyAfterSave && savedId) {
      await applyGsQuickScript(savedId);
    } else {
      syncGsOwnerScriptBar();
      renderGameSettings();
      showToast(`Script '${name}' disimpan (hot-reload aktif).`);
    }
  } catch (err) {
    showToast(err.message, true);
  }
}

async function deleteGsScript(scriptId) {
  if (!isOwner) return;
  const sc = (state?.scripts || []).find((s) => Number(s.id) === Number(scriptId));
  if (!sc) return;
  if (!confirm(`Hapus script #${sc.id} "${sc.name}" permanen? Folder/profile yang memakai script ini akan kembali ke Default.`)) return;
  try {
    await api(`/api/scripts/${scriptId}`, { method: "DELETE" });
    if (gsScriptEditorState && Number(gsScriptEditorState.id) === Number(scriptId)) {
      gsScriptEditorState = null;
    }
    _lastGsQuickScriptKey = "";
    await refreshOnce();
    syncGsOwnerScriptBar();
    renderGameSettings();
    showToast(`Script '${sc.name}' dihapus.`);
  } catch (err) {
    showToast(err.message, true);
  }
}

function renderGsOwnerScriptsSection() {
  const meta = getGsActiveScriptMeta();
  const scripts = state?.scripts || [];
  const vaults = state?.vaults || [];
  const profiles = state?.profiles || [];
  const q = (document.getElementById("gsFilterInput")?.value || "").toLowerCase().trim();
  const filtered = scripts.filter(
    (s) => !q || `${s.id} ${s.name} ${s.description || ""}`.toLowerCase().includes(q)
  );

  const fmtSize = (code) => {
    const len = (code || "").length;
    return len >= 1024 ? `${(len / 1024).toFixed(1)} KB` : `${len} B`;
  };

  const defaultLbl = meta.vault
    ? `Default (${meta.fallbackScript ? `#${meta.fallbackScript.id} · ${meta.fallbackScript.name}` : "No Script"})`
    : "-- No Script (Pure AFK) --";
  const selVal = meta.vault
    ? (meta.overrideScriptId != null ? String(meta.overrideScriptId) : "")
    : (meta.fallbackScriptId != null ? String(meta.fallbackScriptId) : "");

  const assignCard = `
    <div class="gs-group">
      <div class="gs-section-hdr">Active Script Assignment (Owner Only)</div>
      <div class="gs-group-card">
        <div class="gs-row">
          <div class="gs-row-meta">
            <div class="gs-row-title">
              ${escHtml(meta.scopeLabel)}
              <span class="gs-scope-pill ${meta.vault && meta.overrideScriptId == null ? "inherit" : ""}">
                ${meta.vault ? (meta.overrideScriptId != null ? "Folder Override" : "Follows Default") : "Global Default"}
              </span>
            </div>
            <div class="gs-row-desc">
              Script aktif: <strong style="color:var(--text);">${escHtml(meta.isNoScript ? "No Script (Pure AFK)" : meta.effectiveScript ? `#${meta.effectiveScript.id} · ${meta.effectiveScript.name}` : "No Script (Pure AFK)")}</strong>
              · Perubahan otomatis hot-reload ke tab aktif (~12 detik) dan tidak terlihat oleh user biasa.
            </div>
          </div>
          <div class="gs-sc-assign-ctrls">
            <select id="gsSectionScriptSelect" class="gs-ctrl-select" style="min-width:240px;">
              <option value="">${escHtml(defaultLbl)}</option>
              ${meta.vault ? `<option value="0" ${selVal === "0" ? "selected" : ""}>-- No Script (Pure AFK) --</option>` : ""}
              ${scripts
                .map((s) => `<option value="${s.id}" ${selVal === String(s.id) ? "selected" : ""}>#${s.id} · ${escHtml(s.name)}</option>`)
                .join("")}
            </select>
            <button type="button" class="btn btn-cyan btn-sm" onclick="applyGsQuickScript(document.getElementById('gsSectionScriptSelect')?.value)">Apply</button>
            ${meta.vault && meta.overrideScriptId != null
              ? `<button type="button" class="btn btn-ghost btn-sm" onclick="applyGsQuickScript('')">Reset</button>`
              : ""}
          </div>
        </div>
      </div>
    </div>`;

  const editorCard = gsScriptEditorState
    ? `
    <div class="gs-group">
      <div class="gs-section-hdr">${gsScriptEditorState.id != null ? `Edit Script #${gsScriptEditorState.id}` : "New Luau Script"}</div>
      <div class="gs-group-card gs-sc-editor">
        <div class="gs-sc-editor-grid">
          <div class="field">
            <label>Script Name</label>
            <input type="text" class="gs-ctrl-text" style="width:100%;" value="${escHtml(gsScriptEditorState.name)}" placeholder="e.g. Chop a Tree Auto-Farm" oninput="if(gsScriptEditorState) gsScriptEditorState.name = this.value" />
          </div>
          <div class="field">
            <label>Description</label>
            <input type="text" class="gs-ctrl-text" style="width:100%;" value="${escHtml(gsScriptEditorState.description)}" placeholder="Ringkasan fitur script..." oninput="if(gsScriptEditorState) gsScriptEditorState.description = this.value" />
          </div>
        </div>
        <div class="field" style="margin-top:10px;">
          <label>Luau Source Code</label>
          <textarea class="gs-sc-textarea mono" rows="12" spellcheck="false" oninput="if(gsScriptEditorState) gsScriptEditorState.code = this.value">${escHtml(gsScriptEditorState.code)}</textarea>
        </div>
        <div class="gs-sc-editor-actions">
          <button type="button" class="btn btn-ghost btn-sm" onclick="closeGsScriptEditor()">Cancel</button>
          <div class="btn-group">
            <button type="button" class="btn btn-ghost btn-sm" onclick="saveGsInlineScript(false)">Save Script</button>
            <button type="button" class="btn btn-cyan btn-sm" onclick="saveGsInlineScript(true)">Save &amp; Use on ${escHtml(meta.vault ? meta.vault.name : "Default")}</button>
          </div>
        </div>
      </div>
    </div>`
    : "";

  const libRows =
    filtered.length === 0
      ? `<div class="empty-state" style="padding:20px;">Tidak ada script yang cocok dengan pencarian.</div>`
      : filtered
          .map((s) => {
            const isEff = meta.effectiveScriptId === Number(s.id);
            const isOv = meta.vault && meta.overrideScriptId === Number(s.id);
            const usedProfs = profiles.filter((p) => Number(p.script_id) === Number(s.id)).length;
            const usedFolders = vaults.filter((v) => Number(v.script_id) === Number(s.id)).length;
            const usageParts = [];
            if (usedProfs > 0) usageParts.push(`${usedProfs} profile`);
            if (usedFolders > 0) usageParts.push(`${usedFolders} folder`);
            const usageText = usageParts.length ? usageParts.join(" · ") : "standby";
            return `
              <div class="gs-sc-row ${isEff ? "active" : ""}">
                <div class="gs-sc-meta">
                  <div class="gs-sc-title-row">
                    <span class="mono gs-sc-id">#${s.id}</span>
                    <strong>${escHtml(s.name)}</strong>
                    ${isOv ? `<span class="gs-sc-active-pill">ACTIVE OVERRIDE</span>` : isEff ? `<span class="gs-sc-active-pill default">ACTIVE</span>` : ""}
                  </div>
                  <div class="gs-sc-desc">${escHtml(s.description || "Custom Luau script")} · <span class="mono">${fmtSize(s.code)}</span> · <span class="mono">${usageText}</span></div>
                </div>
                <div class="gs-sc-actions">
                  ${!isEff || (meta.vault && !isOv)
                    ? `<button type="button" class="btn-xs btn-cyan-ghost" onclick="applyGsQuickScript(${s.id})">Use Here</button>`
                    : `<span class="muted-xs mono" style="padding:0 6px;">In Use</span>`}
                  <button type="button" class="btn-xs btn-ghost" onclick="openGsScriptEditor(${s.id}, false)">Edit</button>
                  <button type="button" class="btn-xs btn-ghost" onclick="openGsScriptEditor(${s.id}, true)">Copy</button>
                  <button type="button" class="btn-xs btn-danger-ghost" onclick="deleteGsScript(${s.id})">Delete</button>
                </div>
              </div>`;
          })
          .join("");

  const libraryCard = `
    <div class="gs-group">
      <div class="gs-sc-lib-hdr">
        <div class="gs-section-hdr" style="margin:0;">All Available Scripts (${filtered.length})</div>
        <button type="button" class="btn btn-cyan btn-sm" onclick="openGsScriptEditor(null, false)">+ New Script</button>
      </div>
      <div class="gs-group-card gs-sc-list">${libRows}</div>
    </div>`;

  return assignCard + editorCard + libraryCard;
}

function toggleGsChip(sec, key, val) {
  if (!gsDraft) return;
  if (!gsDraft[sec]) gsDraft[sec] = {};
  const cur = String(gsDraft[sec][key] || "")
    .split(",")
    .map((s) => s.trim())
    .filter(Boolean);
  const idx = cur.findIndex((x) => x.toLowerCase() === val.toLowerCase());
  if (idx >= 0) cur.splice(idx, 1);
  else cur.push(val);
  gsDraft[sec][key] = cur.join(", ");
  renderGameSettings();
}

function renderGsItem(item) {
  if (item.kind === "header") return "";
  const defs = getGsDefaults();
  const bucket = (gsDraft && gsDraft[item.sec]) || {};
  const val = bucket[item.key] !== undefined ? bucket[item.key] : (defs[item.sec] || {})[item.key];
  const changed = isGsItemChanged(item);
  const rowCls = changed ? "gs-row gs-row-changed" : "gs-row";
  const rowAttr = `data-gs-sec="${escHtml(item.sec)}" data-gs-key="${escHtml(item.key)}"`;
  const resetHtml = changed
    ? `<button type="button" class="gs-row-reset" onclick="resetGsField('${item.sec}','${item.key}')" title="Reset to default">↺</button>`
    : "";

  if (item.type === "toggle") {
    return `
      <div class="${rowCls}" ${rowAttr}>
        <div class="gs-row-meta">
          <div class="gs-row-title">${escHtml(item.title)}${resetHtml}</div>
          <div class="gs-row-desc">${escHtml(item.desc)}</div>
        </div>
        <label class="switch">
          <input type="checkbox" ${val ? "checked" : ""} onchange="setGsField('${item.sec}','${item.key}',this.checked,true)" />
          <span class="slider"></span>
        </label>
      </div>`;
  }
  if (item.type === "multichip") {
    const selected = String(val || "")
      .split(",")
      .map((s) => s.trim().toLowerCase())
      .filter(Boolean);
    const chipsHtml = item.chips
      .map((ch) => {
        const isOn = selected.includes(ch.val.toLowerCase()) || (ch.tag && selected.includes(ch.tag.toLowerCase()));
        return `<button type="button" class="gs-chip ${isOn ? "active" : ""}" onclick="toggleGsChip('${item.sec}','${item.key}','${escHtml(ch.val)}')">
          <span>${escHtml(ch.val)}</span>
          ${ch.tag ? `<span class="gs-chip-tag">${escHtml(ch.tag)}</span>` : ""}
        </button>`;
      })
      .join("");
    return `
      <div class="${rowCls} gs-row-stack" ${rowAttr}>
        <div class="gs-row-meta">
          <div class="gs-row-title">${escHtml(item.title)}${resetHtml}</div>
          <div class="gs-row-desc">${escHtml(item.desc)}</div>
        </div>
        <div class="gs-chip-grid">${chipsHtml}</div>
      </div>`;
  }
  if (item.type === "select") {
    const optsHtml = item.choices
      .map((c) => {
        const v = typeof c === "object" ? c.value : c;
        const lbl = typeof c === "object" ? c.label : c;
        return `<option value="${escHtml(v)}" ${String(val ?? "") === String(v) ? "selected" : ""}>${escHtml(lbl)}</option>`;
      })
      .join("");
    return `
      <div class="${rowCls}" ${rowAttr}>
        <div class="gs-row-meta">
          <div class="gs-row-title">${escHtml(item.title)}${resetHtml}</div>
          <div class="gs-row-desc">${escHtml(item.desc)}</div>
        </div>
        <select class="gs-ctrl-select" onchange="setGsField('${item.sec}','${item.key}',this.value,true)">${optsHtml}</select>
      </div>`;
  }
  if (item.type === "number") {
    return `
      <div class="${rowCls}" ${rowAttr}>
        <div class="gs-row-meta">
          <div class="gs-row-title">${escHtml(item.title)}${resetHtml}</div>
          <div class="gs-row-desc">${escHtml(item.desc)}</div>
        </div>
        <input type="number" class="mono gs-ctrl-num" min="${item.min ?? 0}" max="${item.max ?? 999999999}" step="${item.step ?? 1}" value="${val ?? 0}" oninput="setGsField('${item.sec}','${item.key}',Number(this.value),false)" />
      </div>`;
  }
  return `
    <div class="${rowCls}" ${rowAttr}>
      <div class="gs-row-meta">
        <div class="gs-row-title">${escHtml(item.title)}${resetHtml}</div>
        <div class="gs-row-desc">${escHtml(item.desc)}</div>
      </div>
      <input type="text" class="gs-ctrl-text" value="${escHtml(val ?? "")}" oninput="setGsField('${item.sec}','${item.key}',this.value,false)" />
    </div>`;
}

function renderGsGrouped(items, fallbackTitle = "") {
  const groups = [];
  let cur = null;
  for (const it of items) {
    if (it.kind === "header") {
      cur = { title: it.title, rows: [] };
      groups.push(cur);
    } else {
      if (!cur) {
        cur = { title: fallbackTitle, rows: [] };
        groups.push(cur);
      }
      cur.rows.push(it);
    }
  }
  return groups
    .filter((g) => g.rows.length > 0)
    .map(
      (g) => `
      <div class="gs-group">
        ${g.title ? `<div class="gs-section-hdr">${escHtml(g.title)}</div>` : ""}
        <div class="gs-group-card">${g.rows.map(renderGsItem).join("")}</div>
      </div>`
    )
    .join("");
}

function renderGameSettings() {
  syncGsOwnerScriptBar();
  if (!gsDraft) return;
  const body = document.getElementById("gsBody");
  if (!body) return;
  const q = (document.getElementById("gsFilterInput")?.value || "").toLowerCase().trim();

  updateGsChangedIndicators();

  if (gsSection === "scripts") {
    if (!isOwner) {
      gsSection = "general";
      document.querySelectorAll("#gsNav .gs-nav-btn").forEach((b) => {
        b.classList.toggle("active", b.dataset.sec === "general");
      });
    } else {
      body.innerHTML = renderGsOwnerScriptsSection();
      return;
    }
  }

  if (gsChangedOnly) {
    const allItems = Object.values(GS_SCHEMA).flat().filter((it) => it.kind !== "header" && isGsItemChanged(it));
    const hits = q
      ? allItems.filter((it) => `${it.key} ${it.title} ${it.desc}`.toLowerCase().includes(q))
      : allItems;
    body.innerHTML = hits.length
      ? renderGsGrouped(hits, `Modified from default (${hits.length})`)
      : `<div class="empty-state">All settings match defaults.</div>`;
    return;
  }

  if (q) {
    const allItems = Object.values(GS_SCHEMA).flat().filter((it) => it.kind !== "header");
    const hits = allItems.filter((it) => `${it.key} ${it.title} ${it.desc}`.toLowerCase().includes(q));
    body.innerHTML = hits.length
      ? renderGsGrouped(hits, `Search results (${hits.length})`)
      : `<div class="empty-state">No matching settings.</div>`;
    return;
  }

  const list = GS_SCHEMA[gsSection] || GS_SCHEMA.general;
  body.innerHTML = renderGsGrouped(list);
}

function setGsField(section, key, value, rerender = false) {
  if (!gsDraft) return;
  if (!gsDraft[section]) gsDraft[section] = {};
  gsDraft[section][key] = value;
  if (rerender) {
    renderGameSettings();
  } else {
    updateGsChangedIndicators();
    const row = document.querySelector(`#gsBody .gs-row[data-gs-sec="${section}"][data-gs-key="${key}"]`);
    if (row) {
      const item = Object.values(GS_SCHEMA).flat().find((it) => it.sec === section && it.key === key);
      if (item) row.classList.toggle("gs-row-changed", isGsItemChanged(item));
    }
  }
}

async function resetGameSettings() {
  const v = gsSelectedVaultId
    ? (state?.vaults || []).find((x) => String(x.id) === String(gsSelectedVaultId))
    : null;
  const scopeLabel = v ? `folder "${v.name}"` : "Global Default";
  if (!confirm(`Reset semua Game Settings untuk ${scopeLabel} ke pengaturan default?`)) return;
  try {
    const q = gsSelectedVaultId ? `?vault_id=${encodeURIComponent(gsSelectedVaultId)}` : "";
    const saved = await api(`/api/game-settings/reset${q}`, { method: "POST" });
    gsDraft = JSON.parse(JSON.stringify(saved));
    if (state) {
      if (gsSelectedVaultId) {
        state.vault_game_settings = state.vault_game_settings || {};
        state.vault_game_settings[String(gsSelectedVaultId)] = saved;
      } else {
        state.game_settings = saved;
      }
    }
    gsChangedOnly = false;
    syncGsVaultDropdown();
    renderGameSettings();
    showToast(`Game Settings (${scopeLabel}) di-reset ke default.`);
  } catch (err) {
    showToast(err.message, true);
  }
}

async function saveGameSettings() {
  try {
    const q = gsSelectedVaultId ? `?vault_id=${encodeURIComponent(gsSelectedVaultId)}` : "";
    const saved = await api(`/api/game-settings${q}`, {
      method: "PUT",
      body: JSON.stringify(gsDraft),
    });
    gsDraft = JSON.parse(JSON.stringify(saved));
    if (state) {
      if (gsSelectedVaultId) {
        state.vault_game_settings = state.vault_game_settings || {};
        state.vault_game_settings[String(gsSelectedVaultId)] = saved;
      } else {
        state.game_settings = saved;
      }
    }
    syncGsVaultDropdown();
    renderGameSettings();
    const v = gsSelectedVaultId
      ? (state?.vaults || []).find((x) => String(x.id) === String(gsSelectedVaultId))
      : null;
    showToast(
      v
        ? `Settings saved for folder "${v.name}" — active tabs auto-apply within ~12s.`
        : "Global settings saved — active tabs auto-apply within ~12s."
    );
  } catch (err) {
    showToast(err.message, true);
  }
}

async function exportGameSettings() {
  const txt = JSON.stringify(gsDraft, null, 2);
  const ok = await copyTextToClipboard(txt);
  showToast(ok ? "Settings JSON copied." : "Gagal copy JSON ke clipboard.", !ok);
}

async function importGameSettings() {
  const raw = prompt("Paste Settings JSON:");
  if (!raw) return;
  try {
    const parsed = JSON.parse(raw);
    const q = gsSelectedVaultId ? `?vault_id=${encodeURIComponent(gsSelectedVaultId)}` : "";
    const saved = await api(`/api/game-settings${q}`, {
      method: "PUT",
      body: JSON.stringify(parsed),
    });
    gsDraft = JSON.parse(JSON.stringify(saved));
    if (state) {
      if (gsSelectedVaultId) {
        state.vault_game_settings = state.vault_game_settings || {};
        state.vault_game_settings[String(gsSelectedVaultId)] = saved;
      } else {
        state.game_settings = saved;
      }
    }
    syncGsVaultDropdown();
    renderGameSettings();
    showToast("Settings imported.");
  } catch (err) {
    showToast("Invalid JSON: " + err.message, true);
  }
}

// ---------- SmartProxy & My Proxies ----------

function fmtBytes(b) {
  const n = Number(b || 0);
  if (n >= 1_000_000_000) return `${(n / 1_000_000_000).toFixed(2)} GB`;
  if (n >= 1_000_000) return `${(n / 1_000_000).toFixed(1)} MB`;
  if (n >= 1_000) return `${(n / 1_000).toFixed(1)} KB`;
  return `${n} B`;
}

function switchProxySub(sub) {
  proxySubTab = sub;
  document.getElementById("btnProxySubSmart")?.classList.toggle("active", sub === "smart");
  document.getElementById("btnProxySubPremium")?.classList.toggle("active", sub === "premium");
  document.getElementById("btnProxySubCustom")?.classList.toggle("active", sub === "custom");
  document.getElementById("proxySubSmart")?.classList.toggle("hidden", sub !== "smart");
  document.getElementById("proxySubPremium")?.classList.toggle("hidden", sub !== "premium");
  document.getElementById("proxySubCustom")?.classList.toggle("hidden", sub !== "custom");
  renderProxies();
}

const PREMIUM_PRESETS = {
  dataimpulse: {
    name: "DataImpulse Residential",
    tpl: "http://USER__cr.{country_lower};sessid.{session};sesstime.{ttl}:PASS@gw.dataimpulse.com:823",
    cost: 1.0,
  },
  evomi: {
    name: "Evomi Residential",
    tpl: "http://USER:PASS_country-{country}_session-{session}_lifetime-{ttl}m@rp.evomi.com:1000",
    cost: 1.25,
  },
  iproyal: {
    name: "IPRoyal Residential",
    tpl: "http://USER:PASS_country-{country_lower}_session-{session}_lifetime-{ttl}m@geo.iproyal.com:12321",
    cost: 2.0,
  },
  decodo: {
    name: "Decodo / Smartproxy",
    tpl: "http://USER-country-{country_lower}-session-{session}-sessionduration-{ttl}:PASS@gate.decodo.com:7000",
    cost: 2.5,
  },
};

function applyPremiumPreset(key) {
  const p = PREMIUM_PRESETS[key];
  if (!p) return;
  const nEl = document.getElementById("premProviderNameInput");
  const tEl = document.getElementById("premTemplateInput");
  const cEl = document.getElementById("premCostInput");
  if (nEl) nEl.value = p.name;
  if (tEl) tEl.value = p.tpl;
  if (cEl) cEl.value = String(p.cost);
}

async function toggleSmartRegionCard(code) {
  const cc = String(code || "").toUpperCase();
  if (!cc) return;
  const rfSel = document.getElementById("spRegionFolderSelect");
  const selVal = rfSel?.value || "ALL";
  const vaults = state?.vaults || [];
  const targetVault = selVal === "ALL" ? vaults[0] || null : vaults.find((v) => String(v.id) === selVal) || null;
  const curList =
    targetVault && targetVault.proxy_mode === "countries"
      ? (targetVault.proxy_countries || []).map((x) => String(x).toUpperCase())
      : [];
  const set = new Set(curList);
  if (set.has(cc)) set.delete(cc);
  else set.add(cc);
  const next = [...set];
  try {
    await api("/api/smart-proxy/select-region", {
      method: "POST",
      body: JSON.stringify({
        vault_id: selVal === "ALL" ? null : Number(selVal),
        mode: next.length > 0 ? "countries" : "smart",
        countries: next,
      }),
    });
    showToast(next.length > 0 ? `Smart Proxy region: ${next.join(", ")}` : "Smart Proxy: Auto (Best)");
    await refreshOnce();
  } catch (err) {
    showToast(err.message, true);
  }
}

async function setSmartRegionAuto() {
  const rfSel = document.getElementById("spRegionFolderSelect");
  const selVal = rfSel?.value || "ALL";
  try {
    await api("/api/smart-proxy/select-region", {
      method: "POST",
      body: JSON.stringify({
        vault_id: selVal === "ALL" ? null : Number(selVal),
        mode: "smart",
        countries: [],
      }),
    });
    showToast("Smart Proxy set to Auto (Best).");
    await refreshOnce();
  } catch (err) {
    showToast(err.message, true);
  }
}

async function saveSmartGateway() {
  const payload = {
    provider_name: document.getElementById("smartGwNameInput")?.value.trim() || "FlameProxies Residential",
    template_url: document.getElementById("smartGwTemplateInput")?.value.trim() || "",
    default_country: (document.getElementById("smartGwCountryInput")?.value || "ID").trim().toUpperCase(),
    session_ttl_min: Number(document.getElementById("smartGwTtlInput")?.value) || 1440,
    quota_gb: Number(document.getElementById("smartGwQuotaInput")?.value) || 0,
    cost_per_gb: Number(document.getElementById("smartGwCostInput")?.value) || 0.5,
    depletion_mode: "pause",
  };
  try {
    const res = await api("/api/smart-proxy/config", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    const tEl = document.getElementById("smartGwTemplateInput");
    if (tEl) tEl.value = "";
    showToast(`Smart Proxy Gateway saved (${res.display_host || "OK"})!`);
    await refreshOnce();
  } catch (err) {
    showToast(err.message, true);
  }
}

async function testSmartGateway() {
  const btn = document.getElementById("btnTestSmartGw");
  if (btn) {
    btn.disabled = true;
    btn.textContent = "Testing...";
  }
  try {
    const res = await api("/api/smart-proxy/test", { method: "POST" });
    if (res.ok) {
      showToast(`Smart Proxy OK! ${res.country || "?"} · ${Math.round(res.ping_ms)} ms (${res.exit_ip || ""})`);
    } else {
      showToast(`Smart Proxy failed: ${res.error}`, true);
    }
    await refreshOnce();
  } catch (err) {
    showToast(err.message, true);
  } finally {
    if (btn) {
      btn.disabled = false;
      btn.textContent = "Test Gateway";
    }
  }
}

async function deleteSmartGateway() {
  if (!confirm("Reset Smart Proxy Gateway config?")) return;
  try {
    await api("/api/smart-proxy/config", { method: "DELETE" });
    showToast("Smart Proxy Gateway cleared.");
    await refreshOnce();
  } catch (err) {
    showToast(err.message, true);
  }
}

async function savePremiumGateway() {
  const payload = {
    provider_name: document.getElementById("premProviderNameInput")?.value.trim() || "Residential Gateway",
    template_url: document.getElementById("premTemplateInput")?.value.trim() || "",
    default_country: (document.getElementById("premCountryInput")?.value || "SG").trim().toUpperCase(),
    session_ttl_min: Number(document.getElementById("premTtlInput")?.value) || 60,
    quota_gb: Number(document.getElementById("premQuotaInput")?.value) || 0,
    cost_per_gb: Number(document.getElementById("premCostInput")?.value) || 1.0,
    depletion_mode: document.querySelector('input[name="premDepletion"]:checked')?.value || "fallback_standard",
  };
  try {
    const res = await api("/api/premium-proxy/config", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    document.getElementById("premTemplateInput").value = "";
    showToast(`Premium Gateway tersimpan (${res.display_host || "OK"})!`);
    await refreshOnce();
  } catch (err) {
    showToast(err.message, true);
  }
}

async function testPremiumGateway() {
  showToast("Mengetes koneksi Residential Gateway...");
  try {
    const res = await api("/api/premium-proxy/test", { method: "POST" });
    if (res.ok) {
      showToast(`Premium Gateway OK! ${res.country || "?"} · ${Math.round(res.ping_ms)} ms (${res.exit_ip || ""})`);
    } else {
      showToast(`Gateway gagal: ${res.error}`, true);
    }
    await refreshOnce();
  } catch (err) {
    showToast(err.message, true);
  }
}

async function topupPremiumQuota(addGb, resetUsed = false) {
  try {
    const res = await api("/api/premium-proxy/topup", {
      method: "POST",
      body: JSON.stringify({ add_gb: addGb, reset_used: resetUsed }),
    });
    showToast(`Quota Premium diperbarui: ${res.quota_gb} GB.`);
    await refreshOnce();
  } catch (err) {
    showToast(err.message, true);
  }
}

async function savePremiumFallback(mode) {
  try {
    await api("/api/premium-proxy/fallback", {
      method: "POST",
      body: JSON.stringify({ depletion_mode: mode }),
    });
    showToast(mode === "pause" ? "Saat kuota habis: Pause akun Premium." : "Saat kuota habis: Otomatis pindah ke Standard Proxy.");
    await refreshOnce();
  } catch (err) {
    showToast(err.message, true);
  }
}

async function deletePremiumGateway() {
  if (!confirm("Hapus konfigurasi Premium Proxy Gateway?")) return;
  try {
    await api("/api/premium-proxy/config", { method: "DELETE" });
    showToast("Premium Proxy Gateway dihapus.");
    await refreshOnce();
  } catch (err) {
    showToast(err.message, true);
  }
}

function updateProxyLineCount() {
  const txt = document.getElementById("bulkProxiesInput")?.value || "";
  const lines = txt
    .split("\n")
    .map((l) => l.trim())
    .filter((l) => l && !l.startsWith("#"));
  const el = document.getElementById("proxyValidCount");
  if (el) el.textContent = `${lines.length} baris`;
}

function renderProxies() {
  if (!state) return;
  const allList = state.proxies || [];
  const smartList = allList.filter((p) => p.pool_type === "smart");
  const customList = allList.filter((p) => p.pool_type !== "smart");
  const sp = state.smartproxy || {};

  const setTxt = (id, val) => {
    const el = document.getElementById(id);
    if (el) el.textContent = val;
  };

  const gw = sp.gateway || {};
  const gwOn = !!gw.configured;
  const vaults = state.vaults || [];

  // Sync Smart Proxy Region Folder selector
  const rfSel = document.getElementById("spRegionFolderSelect");
  if (rfSel) {
    const prevRf = rfSel.value;
    const rfOpts =
      `<option value="ALL">All Folders (${vaults.length})</option>` +
      vaults.map((v) => `<option value="${v.id}">${escHtml(v.name)}</option>`).join("");
    if (rfSel.innerHTML !== rfOpts) {
      rfSel.innerHTML = rfOpts;
      if (prevRf && [...rfSel.options].some((o) => o.value === prevRf)) rfSel.value = prevRf;
    }
  }
  const selFolderVal = rfSel?.value || "ALL";
  const targetVault = selFolderVal === "ALL" ? vaults[0] || null : vaults.find((v) => String(v.id) === selFolderVal) || null;
  const isCustomRegionMode = targetVault && targetVault.proxy_mode === "countries" && (targetVault.proxy_countries || []).length > 0;
  const activeRegionSet = new Set(isCustomRegionMode ? (targetVault.proxy_countries || []).map((c) => String(c).toUpperCase()) : []);

  const autoBtn = document.getElementById("btnSpAutoRegion");
  if (autoBtn) {
    autoBtn.classList.toggle("btn-cyan", !isCustomRegionMode);
    autoBtn.classList.toggle("btn-ghost", isCustomRegionMode);
  }

  setTxt("customProxyTabCnt", customList.length);
  setTxt("spKpiPool", gwOn ? (isOwner ? "Unlimited" : "Included") : (sp.smart_count || 0));
  setTxt(
    "spKpiPoolSub",
    gwOn
      ? isOwner
        ? `Residential Sticky · ${gw.default_country || "ID"}${gw.quota_gb > 0 ? ` · ${gw.left_gb.toFixed(2)}/${gw.quota_gb} GB` : ""}`
        : "Free · 1 IP per account"
      : isOwner
      ? `${sp.smart_enabled || 0} enabled · bridge :${sp.bridge_port || "-"}`
      : `${sp.smart_enabled || 0} nodes active`
  );
  setTxt("spKpiHealthy", gwOn ? "Active" : (sp.healthy_count || 0));
  setTxt(
    "spKpiUrStatus",
    gwOn
      ? isOwner
        ? `${gw.provider_name}${gw.last_ping_ms > 0 ? ` · ${Math.round(gw.last_ping_ms)}ms` : ""}`
        : "Smart Pool: Online"
      : isOwner
      ? sp.urnetwork_connected
        ? "URnetwork: Connected ✓"
        : "Gateway: Not configured"
      : (sp.healthy_count || 0) > 0
      ? "Smart Pool: Online"
      : "Smart Pool: Standby"
  );
  setTxt("spKpiAssigned", sp.accounts_assigned || 0);
  if (isOwner) {
    setTxt("spKpi4Label", "Quota & Traffic");
    setTxt("spKpiTraffic", fmtBytes(sp.total_bytes || 0));
    setTxt(
      "spKpi4Sub",
      gwOn && gw.quota_gb > 0
        ? `${gw.left_gb.toFixed(2)} of ${gw.quota_gb} GB left (Owner only)`
        : "sign-in & API only (game direct)"
    );
  } else {
    setTxt("spKpi4Label", "Selected Region");
    const regTxt = isCustomRegionMode ? [...activeRegionSet].join(", ") : `Auto (${gw.default_country || "ID"})`;
    setTxt("spKpiTraffic", regTxt);
    setTxt("spKpi4Sub", "Click any region or country below");
  }
  setTxt(
    "spBridgePill",
    isOwner
      ? gwOn
        ? `${gw.display_host || "Smart Gateway"} · ${gw.session_ttl_min || 1440}m sticky`
        : sp.bridge_port
        ? `Local Bridge :${sp.bridge_port}`
        : "Bridge: starting..."
      : ""
  );

  // Interactive Region & Country Picker Grid
  const cGrid = document.getElementById("spCountryGrid");
  if (cGrid) {
    const countries = sp.countries || [];
    const cHtml = countries
      .map((c) => {
        const cls = (c.status || "None").toLowerCase();
        const isSel = activeRegionSet.has(String(c.code).toUpperCase());
        const pingTxt = c.avg_ping_ms > 0 ? ` · ${c.avg_ping_ms}ms` : "";
        const subLbl = c.gateway ? "Residential" : `${c.count} node${pingTxt}`;
        return `
        <div class="nf-country-card clickable ${c.count > 0 ? "has-nodes" : ""} ${isSel ? "selected" : ""}" onclick="toggleSmartRegionCard('${escHtml(c.code)}')">
          <div class="nf-country-left">
            <span class="nf-cc-badge">${escHtml(c.code)}</span>
            <div style="min-width:0;">
              <div class="nf-country-name">${escHtml(c.name)}</div>
              <div class="muted-xs mono">${subLbl}</div>
            </div>
          </div>
          <span class="nf-load-pill ${isSel ? "quiet" : escHtml(cls)}">${isSel ? "Selected" : escHtml(c.status)}</span>
        </div>`;
      })
      .join("");
    patchHtmlKeepScroll(cGrid, cHtml, "spCountryGrid");
  }

  // Owner-only Smart Gateway & Smart Pool Table
  const urPanel = document.getElementById("urOwnerPanel");
  const spTableCard = document.getElementById("smartPoolTableCard");
  if (urPanel) urPanel.classList.toggle("hidden", !isOwner);
  if (spTableCard) spTableCard.classList.toggle("hidden", !isOwner || (gwOn && smartList.length === 0));
  if (isOwner && gwOn) {
    const syncInp = (id, val) => {
      const el = document.getElementById(id);
      if (el && document.activeElement !== el && !el.dataset.touched) el.value = String(val ?? "");
    };
    syncInp("smartGwNameInput", gw.provider_name || "FlameProxies Residential");
    syncInp("smartGwCountryInput", gw.default_country || "ID");
    syncInp("smartGwTtlInput", gw.session_ttl_min || 1440);
    syncInp("smartGwQuotaInput", gw.quota_gb || 0);
    syncInp("smartGwCostInput", gw.cost_per_gb || 0.5);
    const subEl = document.getElementById("smartGwSub");
    if (subEl) {
      subEl.innerHTML = `<strong>Active:</strong> ${escHtml(gw.display_host)} · Country: <strong>${escHtml(gw.default_country)}</strong> · Sticky ${gw.session_ttl_min}m${gw.last_exit_ip ? ` · Last Exit: <code>${escHtml(gw.last_exit_ip)}</code> (${Math.round(gw.last_ping_ms)}ms)` : ""}`;
    }
  }

  // Render Premium Proxy sub-view
  const prem = sp.premium || {};
  const premConfigured = !!prem.configured;
  // Hide Premium Proxy sub-tab & Vault option from regular users until Owner configures a Premium Gateway
  const showPrem = isOwner || premConfigured;
  document.getElementById("btnProxySubPremium")?.classList.toggle("hidden", !showPrem);
  const premVaultOpt = document.querySelector('#vaultProxyModeSelect option[value="premium"]');
  if (premVaultOpt) premVaultOpt.hidden = !showPrem;
  if (!showPrem && proxySubTab === "premium") {
    switchProxySub("smart");
  }
  setTxt("premProxyBadge", premConfigured ? "Active" : "Setup");
  const qGb = Number(prem.quota_gb || 0);
  const uGb = Number(prem.used_gb || 0);
  const lGb = Number(prem.left_gb || 0);
  setTxt("premLeftBig", qGb > 0 ? `${lGb.toFixed(2)} GB left` : (premConfigured ? "Unlimited Quota" : "0.00 GB left"));
  setTxt("premUsedSub", qGb > 0 ? `${uGb.toFixed(3)} of ${qGb.toFixed(2)} GB used` : `${fmtBytes(prem.bytes_used || 0)} used`);
  setTxt("premProviderTag", premConfigured ? `${prem.provider_name} · ${prem.display_host}` : "Gateway: Belum dikonfigurasi Owner");
  const pBar = document.getElementById("premQuotaBar");
  if (pBar) {
    const pct = qGb > 0 ? Math.min(100, Math.max(0, (lGb / qGb) * 100)) : (premConfigured ? 100 : 0);
    pBar.style.width = `${pct}%`;
  }
  setTxt("premKpiStatus", premConfigured ? "Active" : "Off");
  setTxt("premKpiPing", prem.last_ping_ms > 0 ? `${prem.last_country || "?"} · ${Math.round(prem.last_ping_ms)} ms` : "Belum dites");
  setTxt("premKpiUsed", fmtBytes(prem.bytes_used || 0));
  setTxt("premKpiCost", `Est. $${(uGb * Number(prem.cost_per_gb || 0.7)).toFixed(3)}`);
  setTxt("premKpiAccs", prem.accounts_total || 0);
  setTxt("premKpiRunning", `${prem.accounts_running || 0} running now`);
  setTxt("premKpiTtl", `${prem.session_ttl_min || 60} min`);
  setTxt("premKpiRate", `$${Number(prem.cost_per_gb || 0.7).toFixed(2)} / GB`);

  const depMode = prem.depletion_mode || "fallback_standard";
  document.getElementById("radPremFallback")?.classList.toggle("active", depMode !== "pause");
  document.getElementById("radPremPause")?.classList.toggle("active", depMode === "pause");
  const radEl = document.querySelector(`input[name="premDepletion"][value="${depMode}"]`);
  if (radEl) radEl.checked = true;

  document.getElementById("premOwnerPanel")?.classList.toggle("hidden", !isOwner);
  document.getElementById("btnTestPremGw")?.classList.toggle("hidden", !isOwner || !premConfigured);

  if (isOwner) {
    const urConn = !!sp.urnetwork_connected;
    document.getElementById("urConnectForm")?.classList.toggle("hidden", urConn);
    document.getElementById("urProvisionBox")?.classList.toggle("hidden", !urConn);
    document.getElementById("urConnectedBtns")?.classList.toggle("hidden", !urConn);

    const spBody = document.getElementById("smartProxyTableBody");
    if (spBody) {
      const shortEp = (disp) =>
        String(disp || "")
          .replace(/^(socks5h?|https?):\/\//i, "")
          .replace(/\.bringyour\.com/i, ".ur");
      const spHtml =
        smartList.length === 0
          ? `<tr><td colspan="8" style="text-align:center;color:var(--muted);padding:20px;">Smart Pool is empty. Connect URnetwork or paste proxy URLs above.</td></tr>`
          : smartList
              .map((p) => {
                const hCls = p.health === "healthy" ? "running" : p.health === "dead" ? "issue" : p.health === "unstable" || p.health === "busy" ? "waiting" : "idle";
                const epShort = shortEp(p.display);
                const tip = `${p.display}${p.exit_ip ? ` · Exit ${p.exit_ip}` : ""}`;
                return `
          <tr>
            <td title="${escHtml(tip)}">
              <div class="mono nf-proxy-ep">${escHtml(epShort)}</div>
              ${p.exit_ip ? `<div class="mono muted-xs">${escHtml(p.exit_ip)}</div>` : ""}
            </td>
            <td class="mono muted-xs">${escHtml((p.protocol || "http").toUpperCase())}</td>
            <td class="mono">${escHtml(p.country || "-")}</td>
            <td class="mono">${p.ping_ms > 0 ? Math.round(p.ping_ms) + " ms" : "-"}</td>
            <td><span class="status-badge ${hCls}">${escHtml(p.health || "untested")}</span></td>
            <td class="mono">${p.assigned_accounts || 0}</td>
            <td class="mono muted-xs">${fmtBytes(p.bytes_used || 0)}</td>
            <td class="text-right">
              <div class="nf-proxy-actions">
                <button class="btn-xs btn-ghost" onclick="testSingleProxy(${p.id})">Test</button>
                ${p.external_id ? `<button class="btn-xs btn-ghost" onclick="rotateProxy(${p.id})">Rotate</button>` : ""}
                <button class="btn-xs ${p.enabled ? "btn-cyan" : "btn-ghost"}" onclick="toggleProxy(${p.id}, ${!p.enabled})">${p.enabled ? "On" : "Off"}</button>
                <button class="btn-xs btn-danger-ghost" onclick="deleteProxy(${p.id})">Del</button>
              </div>
            </td>
          </tr>`;
              })
              .join("");
      patchHtmlKeepScroll(spBody, spHtml, "smartProxyTableBody");
    }
  }

  // Custom My Proxies Table
  const tbody = document.getElementById("proxyTableBody");
  if (!tbody) return;
  const shortEpCustom = (disp) => String(disp || "").replace(/^(socks5h?|https?):\/\//i, "");
  const customHtml =
    customList.length === 0
      ? `<tr><td colspan="6" style="text-align:center;color:var(--muted);padding:20px;">No custom proxies yet. Folders on Smart Proxy work automatically.</td></tr>`
      : customList
          .map((p) => {
            const hCls = p.health === "healthy" ? "running" : p.health === "dead" ? "issue" : p.health === "unstable" || p.health === "busy" ? "waiting" : "idle";
            const ccPing = `${p.country || "-"}${p.ping_ms > 0 ? ` · ${Math.round(p.ping_ms)}ms` : ""}`;
            const tip = `${p.display}${p.exit_ip ? ` · Exit ${p.exit_ip}` : ""}`;
            return `
    <tr>
      <td title="${escHtml(tip)}">
        <div class="mono nf-proxy-ep">${escHtml(shortEpCustom(p.display))}</div>
        ${p.exit_ip ? `<div class="mono muted-xs">${escHtml(p.exit_ip)}</div>` : ""}
      </td>
      <td style="color:var(--muted);">${escHtml(p.group_name)}</td>
      <td class="mono muted-xs">${escHtml(ccPing)}</td>
      <td><span class="status-badge ${hCls}">${escHtml(p.health || "untested")}</span></td>
      <td class="mono">${p.assigned_accounts || 0}</td>
      <td class="text-right">
        <div class="nf-proxy-actions">
          <button class="btn-xs btn-ghost" onclick="testSingleProxy(${p.id})">Test</button>
          <button class="btn-xs ${p.enabled ? "btn-cyan" : "btn-ghost"}" onclick="toggleProxy(${p.id}, ${!p.enabled})">${p.enabled ? "On" : "Off"}</button>
          <button class="btn-xs btn-danger-ghost" onclick="deleteProxy(${p.id})">Del</button>
        </div>
      </td>
    </tr>`;
          })
          .join("");
  patchHtmlKeepScroll(tbody, customHtml, "proxyTableBody");
}

async function bulkImportProxies(poolType = "custom") {
  const isSmart = poolType === "smart";
  const ta = document.getElementById(isSmart ? "smartPoolPasteInput" : "bulkProxiesInput");
  const raw_lines = ta?.value || "";
  const group_name = isSmart ? "SmartPool" : (document.getElementById("importProxyGroup")?.value.trim() || "Default");
  const country = (document.getElementById(isSmart ? "smartPoolCountry" : "importProxyCountry")?.value || "").trim().toUpperCase();
  if (!raw_lines.trim()) return showToast("Tempel minimal 1 proxy dulu.", true);
  try {
    const res = await api("/api/proxies/bulk", {
      method: "POST",
      body: JSON.stringify({ raw_lines, group_name, pool_type: poolType, country }),
    });
    if (ta) ta.value = "";
    updateProxyLineCount();
    showToast(`${res.added} proxy terenkripsi & tersimpan di ${isSmart ? "Smart Proxy Pool" : "My Proxies"}!`);
    await refreshOnce();
  } catch (err) {
    showToast(err.message, true);
  }
}

async function testProxiesNow(poolType = null) {
  const btn = document.getElementById(poolType === "smart" ? "btnTestSmartProxies" : "btnTestCustomProxies");
  const orig = btn?.textContent || "Test";
  if (btn) {
    btn.disabled = true;
    btn.textContent = "Testing...";
  }
  try {
    const res = await api("/api/proxies/test", {
      method: "POST",
      body: JSON.stringify({ pool_type: poolType }),
    });
    showToast(`Test selesai (${res.total}): ${res.healthy} Healthy · ${res.busy} Busy · ${res.dead} Dead`, res.healthy === 0 && res.total > 0);
    await refreshOnce();
  } catch (err) {
    showToast(err.message, true);
  } finally {
    if (btn) {
      btn.disabled = false;
      btn.textContent = orig;
    }
  }
}

async function testSingleProxy(id) {
  showToast(`Mengetes Proxy #${id}...`);
  try {
    const res = await api("/api/proxies/test", {
      method: "POST",
      body: JSON.stringify({ proxy_ids: [id] }),
    });
    const r = res.results?.[0];
    if (r?.ok) {
      showToast(`Proxy #${id} OK! ${r.country || "?"} · ${Math.round(r.ping_ms)} ms (${r.exit_ip || ""})`);
    } else {
      showToast(`Proxy #${id} gagal: ${r?.error || "timeout"}`, true);
    }
    await refreshOnce();
  } catch (err) {
    showToast(err.message, true);
  }
}

async function rotateProxy(id) {
  showToast(`Me-rotate exit IP Proxy #${id}...`);
  try {
    await api(`/api/proxies/${id}/rotate`, { method: "POST" });
    showToast(`Exit IP Proxy #${id} berhasil di-rotate!`);
    await refreshOnce();
  } catch (err) {
    showToast(err.message, true);
  }
}

async function spreadAccountsProxies() {
  try {
    const res = await api("/api/proxies/spread", {
      method: "POST",
      body: JSON.stringify({}),
    });
    showToast(`${res.total} akun disebar merata (${res.reassigned} diperbarui).`);
    await refreshOnce();
  } catch (err) {
    showToast(err.message, true);
  }
}

async function connectUrnetwork() {
  const raw = (document.getElementById("urCredentialInput")?.value || "").trim();
  if (!raw) return showToast("Masukkan URnetwork API Key (urn_...) atau Auth Code dulu.", true);
  const btn = document.getElementById("btnUrConnect");
  if (btn) {
    btn.disabled = true;
    btn.textContent = "Menghubungkan...";
  }
  const payload = raw.startsWith("urn_") ? { api_key: raw } : { auth_code: raw };
  try {
    const res = await api("/api/urnetwork/connect", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    const urEl = document.getElementById("urCredentialInput");
    if (urEl) urEl.value = "";
    showToast(`URnetwork terhubung! ${res.synced} proxy disinkronkan ke Smart Pool.`);
    await refreshOnce();
  } catch (err) {
    showToast(err.message, true);
  } finally {
    if (btn) {
      btn.disabled = false;
      btn.textContent = "Connect & Sync ur.io";
    }
  }
}

async function syncUrnetwork() {
  showToast("Sinkronisasi proxy dari ur.io...");
  try {
    const res = await api("/api/urnetwork/sync", { method: "POST" });
    showToast(`Sync ur.io selesai: ${res.synced} proxy di Smart Pool!`);
    await refreshOnce();
  } catch (err) {
    showToast(err.message, true);
  }
}

async function disconnectUrnetwork() {
  if (!confirm("Putuskan koneksi API URnetwork?")) return;
  try {
    await api("/api/urnetwork/disconnect", { method: "DELETE" });
    showToast("Koneksi URnetwork diputuskan.");
    await refreshOnce();
  } catch (err) {
    showToast(err.message, true);
  }
}

async function provisionUrnetwork() {
  const rawC = document.getElementById("urProvCountries")?.value || "AUTO";
  const countries = rawC.split(",").map((s) => s.trim().toUpperCase()).filter(Boolean);
  const protocol = document.getElementById("urProvProto")?.value || "socks5h";
  const count_per_country = Number(document.getElementById("urProvCount")?.value) || 1;
  const btn = document.getElementById("btnUrProvision");
  if (btn) {
    btn.disabled = true;
    btn.textContent = "Membuat proxy...";
  }
  try {
    const res = await api("/api/urnetwork/provision", {
      method: "POST",
      body: JSON.stringify({ countries, count_per_country, protocol, residential_only: true, unique_exit: true }),
    });
    showToast(`URnetwork: ${res.created} sticky proxy dibuat` + (res.errors?.length ? ` (${res.errors[0]})` : "!"), res.created === 0);
    await refreshOnce();
  } catch (err) {
    showToast(err.message, true);
  } finally {
    if (btn) {
      btn.disabled = false;
      btn.textContent = "+ Auto-Create Sticky Residential Proxies";
    }
  }
}

async function toggleProxy(id, enabled) {
  try {
    await api(`/api/proxies/${id}`, { method: "PATCH", body: JSON.stringify({ enabled }) });
    await refreshOnce();
  } catch (err) {
    showToast(err.message, true);
  }
}

async function deleteProxy(id) {
  try {
    await api(`/api/proxies/${id}`, { method: "DELETE" });
    await refreshOnce();
  } catch (err) {
    showToast(err.message, true);
  }
}

async function clearAllProxies(poolType = "custom") {
  if (!confirm(`Hapus semua proxy di ${poolType === "smart" ? "Smart Proxy Pool" : "My Proxies"}?`)) return;
  try {
    const res = await api(`/api/proxies?pool_type=${encodeURIComponent(poolType)}`, { method: "DELETE" });
    showToast(`Menghapus ${res.removed} proxy.`);
    await refreshOnce();
  } catch (err) {
    showToast(err.message, true);
  }
}

// ---------- Auto-Trade Hub ----------

const TRADE_FILTER_DEFS_BY_MODE = {
  animepixel: [
    { key: "secret_units", label: "Secret Units", def: true },
    { key: "mythic_units", label: "Mythic Units", def: false },
    { key: "secret_divine_gear", label: "Secret / Divine Gear", def: true },
    { key: "mythic_gear", label: "Mythic Gear", def: false },
    { key: "legendary_pets", label: "Legendary+ Pets", def: true },
    { key: "shiny_pets", label: "Shiny Pets", def: true },
    { key: "pet_eggs", label: "Pet Eggs", def: true },
    { key: "beast_eggs", label: "Beast Eggs", def: true },
    { key: "wb_bags", label: "WB Bags", def: true },
    { key: "mythic_tokens", label: "Mythic Tokens", def: true },
  ],
  choptree: [
    { key: "eggs", label: "Eggs", def: true },
    { key: "pets_mounts", label: "Pets & Mounts", def: true },
    { key: "mutated_fruits", label: "Mutated Fruits (Choco / Gold)", def: true },
    { key: "mythic_fruits", label: "Mythic+ Fruits", def: true },
    { key: "event_items", label: "Event / Christmas Items", def: true },
    { key: "cash", label: "Cash / Coins", def: false },
  ],
  universal: [
    { key: "pets", label: "Pets & Units", def: true },
    { key: "items", label: "Rare Items", def: true },
    { key: "currency", label: "Currency / Cash", def: false },
  ],
};

let tradeFiltersByMode = {
  animepixel: Object.fromEntries(TRADE_FILTER_DEFS_BY_MODE.animepixel.map((f) => [f.key, f.def])),
  choptree: Object.fromEntries(TRADE_FILTER_DEFS_BY_MODE.choptree.map((f) => [f.key, f.def])),
  universal: Object.fromEntries(TRADE_FILTER_DEFS_BY_MODE.universal.map((f) => [f.key, f.def])),
};
let tradeSelectedPlaceId = 127888232241302;
const tradeSelectedBankers = new Set();
let _tradeSelectSig = "";
let _tradeGameSig = "";
let _tradeScriptSig = "";
let _tradeBankerInitDone = false;

function getTradeGamesList() {
  const all = (state?.games || []).filter((g) => Number(g.place_id || 0) > 0);
  if (all.length > 0) return all;
  return [
    { id: 1, name: "Anime Pixel Legends", place_id: 127888232241302, mode: "animepixel" },
    { id: 3, name: "Chop a Tree and Grow an Egg", place_id: 86473586185495, mode: "universal" },
  ];
}

function getSelectedTradeGame() {
  const list = getTradeGamesList();
  return list.find((g) => Number(g.place_id) === Number(tradeSelectedPlaceId)) || list[0];
}

function getTradeModeKey(game) {
  if (!game) return "animepixel";
  if (game.mode === "animepixel" || Number(game.place_id) === 127888232241302) return "animepixel";
  if (isChopTreeGame(game)) return "choptree";
  return "universal";
}

function onTradeGameChange() {
  const sel = document.getElementById("tradeGameSelect");
  if (sel && sel.value) {
    tradeSelectedPlaceId = Number(sel.value) || 127888232241302;
  }
  _tradeSelectSig = "";
  _tradeBankerInitDone = false;
  tradeSelectedBankers.clear();
  const hint = document.getElementById("tradeQuietHint");
  if (hint) {
    hint.innerHTML = `Kosongkan untuk auto-assign 1 server sepi per Banker, atau tempel 1 / beberapa Private Server link atau Job ID (1 per baris).`;
  }
  const jidInp = document.getElementById("tradeJobIdInput");
  if (jidInp) jidInp.value = "";
  renderTradeView();
}

let tradeBankerMode = "panel"; // "panel" | "external"

function getExternalBankerList() {
  const raw = document.getElementById("tradeExternalBankerInput")?.value || "";
  const out = [];
  const seen = new Set();
  for (const part of raw.replace(/,/g, "\n").split(/\r?\n/)) {
    const tok = part.trim().replace(/^@+/, "");
    if (tok && !seen.has(tok.toLowerCase())) {
      seen.add(tok.toLowerCase());
      out.push(tok);
    }
  }
  return out;
}

function switchTradeBankerMode(mode) {
  tradeBankerMode = mode === "external" ? "external" : "panel";
  document.querySelectorAll("#tradeBankerModeToggle .ws-seg-btn").forEach((b) => {
    b.classList.toggle("active", b.dataset.bmode === tradeBankerMode);
  });
  document.getElementById("tradeBankerPanelWrap")?.classList.toggle("hidden", tradeBankerMode !== "panel");
  document.getElementById("tradeBankerExternalWrap")?.classList.toggle("hidden", tradeBankerMode !== "external");
  const srvLbl = document.getElementById("tradeTargetSrvLabel");
  if (srvLbl) {
    srvLbl.innerHTML =
      tradeBankerMode === "external"
        ? `Target Server(s) <span class="muted-xs" style="color:#fbbf24;">(wajib — link Private Server atau Job ID Banker)</span>`
        : `Target Server(s) <span class="muted-xs">(optional — 1 per line for multiple Bankers)</span>`;
  }
  renderTradeBankerChips();
  updateTradeSenderHint();
  renderTradeView();
}

function onExternalBankerInput() {
  const list = getExternalBankerList();
  const sum = document.getElementById("tradeBankerSummary");
  if (sum && tradeBankerMode === "external") {
    sum.textContent = `${list.length} external ${list.length === 1 ? "banker" : "bankers"}`;
  }
  updateTradeSenderHint();
}

async function verifyExternalBankers() {
  const list = getExternalBankerList();
  if (list.length === 0) return showToast("Masukkan username atau User ID Banker dulu.", true);
  const btn = document.getElementById("btnVerifyExtBanker");
  const st = document.getElementById("tradeExtBankerStatus");
  if (btn) {
    btn.disabled = true;
    btn.textContent = "Checking…";
  }
  try {
    const res = await api(`/api/trade/resolve-banker?q=${encodeURIComponent(list.join("\n"))}`);
    const found = res.bankers || [];
    if (st) {
      st.innerHTML = `<span style="color:#34d399;font-weight:600;">✓ Terverifikasi:</span> ${found
        .map((b) => `<code class="mono">@${escHtml(b.username)} (${b.user_id})</code>`)
        .join(" · ")}`;
    }
    showToast(`${found.length} Banker Roblox terverifikasi!`);
  } catch (err) {
    if (st) st.innerHTML = `<span style="color:#f87171;">✕ ${escHtml(err.message)}</span>`;
    showToast(err.message, true);
  } finally {
    if (btn) {
      btn.disabled = false;
      btn.textContent = "Check Username";
    }
  }
}

function getTradeBankerPool() {
  const accounts = state?.accounts || [];
  const activeTradeGame = getSelectedTradeGame();
  const gid = activeTradeGame?.id ? Number(activeTradeGame.id) : 0;
  // Always allow picking ANY account across ALL folders as a Banker (sort same-game accounts first)
  return [...accounts].sort((a, b) => {
    const am = gid && Number(a.game_id) === gid ? 0 : 1;
    const bm = gid && Number(b.game_id) === gid ? 0 : 1;
    if (am !== bm) return am - bm;
    return Number(a.id) - Number(b.id);
  });
}

function getFilteredTradeBankerPool() {
  const pool = getTradeBankerPool();
  const fv = document.getElementById("tradeBankerFolderFilter")?.value || "ALL";
  const q = (document.getElementById("tradeBankerSearch")?.value || "").toLowerCase().trim();
  return pool.filter((a) => {
    if (fv !== "ALL" && String(a.vault_id || "") !== String(fv)) return false;
    if (q && !`${a.label} ${a.group_name} ${a.vault_name || ""}`.toLowerCase().includes(q)) return false;
    return true;
  });
}

function toggleTradeBanker(aid, checked) {
  const id = Number(aid);
  if (checked) {
    if (tradeSelectedBankers.size >= 50) {
      showToast("Maksimal 50 Banker per sweep.", true);
      renderTradeBankerList();
      return;
    }
    tradeSelectedBankers.add(id);
  } else {
    tradeSelectedBankers.delete(id);
  }
  const cntInp = document.getElementById("tradeBankerCountInput");
  if (cntInp && tradeSelectedBankers.size > 0) cntInp.value = String(tradeSelectedBankers.size);
  renderTradeBankerChips();
  renderTradeBankerList();
  updateTradeSenderHint();
}

function autoPickTradeBankers() {
  const cntInp = document.getElementById("tradeBankerCountInput");
  const want = Math.max(1, Math.min(50, Number(cntInp?.value || 1)));
  if (cntInp) cntInp.value = String(want);
  const candidates = getFilteredTradeBankerPool();
  if (candidates.length === 0) return showToast("Tidak ada akun tersedia di filter Banker ini.", true);
  tradeSelectedBankers.clear();
  for (const a of candidates.slice(0, want)) {
    tradeSelectedBankers.add(Number(a.id));
  }
  renderTradeBankerChips();
  renderTradeBankerList();
  updateTradeSenderHint();
  showToast(`Dipilih ${tradeSelectedBankers.size} Banker otomatis.`);
}

function clearTradeBankers() {
  tradeSelectedBankers.clear();
  renderTradeBankerChips();
  renderTradeBankerList();
  updateTradeSenderHint();
}

function renderTradeBankerChips() {
  const box = document.getElementById("tradeBankerChips");
  const sum = document.getElementById("tradeBankerSummary");
  if (tradeBankerMode === "external") {
    const ext = getExternalBankerList();
    if (sum) sum.textContent = `${ext.length} external ${ext.length === 1 ? "banker" : "bankers"}`;
    return;
  }
  const pool = state?.accounts || [];
  const chosen = [...tradeSelectedBankers]
    .map((id) => pool.find((a) => Number(a.id) === Number(id)))
    .filter(Boolean);
  if (sum) sum.textContent = `${chosen.length} ${chosen.length === 1 ? "banker" : "bankers"}`;
  if (!box) return;
  if (chosen.length === 0) {
    box.classList.add("hidden");
    box.innerHTML = "";
    return;
  }
  box.classList.remove("hidden");
  const shown = chosen.slice(0, 12);
  const more = Math.max(0, chosen.length - shown.length);
  box.innerHTML =
    shown
      .map(
        (a) =>
          `<span class="nf-banker-chip mono">${escHtml(a.label)} <button type="button" onclick="toggleTradeBanker(${a.id}, false)" title="Remove banker">×</button></span>`
      )
      .join("") +
    (more > 0 ? `<span class="nf-banker-chip muted mono">+${more} more</span>` : "");
}

function renderTradeBankerList() {
  const box = document.getElementById("tradeBankerList");
  if (!box) return;
  const vaults = state?.vaults || [];
  const vis = getFilteredTradeBankerPool();
  if (vis.length === 0) {
    patchHtmlKeepScroll(box, `<div class="muted-xs" style="padding:12px;text-align:center;">Tidak ada akun yang cocok.</div>`, "tradeBankerList");
    return;
  }
  const html = vis
    .map((a) => {
      const checked = tradeSelectedBankers.has(Number(a.id));
      const vName = vaults.find((v) => v.id === a.vault_id)?.name || a.group_name || "Main";
      return `
        <label class="nf-banker-row ${checked ? "selected" : ""}">
          <input type="checkbox" class="nf-sel-cb" ${checked ? "checked" : ""} onchange="toggleTradeBanker(${a.id}, this.checked)" />
          <span class="mono nf-banker-name">${escHtml(a.label)}</span>
          <span class="muted-xs nf-banker-folder">${escHtml(vName)}</span>
          ${renderAccStatusBadge(a, false)}
        </label>`;
    })
    .join("");
  patchHtmlKeepScroll(box, html, "tradeBankerList");
}

function toggleTradeFilter(key) {
  const modeKey = getTradeModeKey(getSelectedTradeGame());
  if (!tradeFiltersByMode[modeKey]) tradeFiltersByMode[modeKey] = {};
  tradeFiltersByMode[modeKey][key] = !tradeFiltersByMode[modeKey][key];
  renderTradeFilterChips();
}

function renderTradeFilterChips() {
  const box = document.getElementById("tradeFilterChips");
  if (!box) return;
  const modeKey = getTradeModeKey(getSelectedTradeGame());
  const defs = TRADE_FILTER_DEFS_BY_MODE[modeKey] || TRADE_FILTER_DEFS_BY_MODE.universal;
  const draft = tradeFiltersByMode[modeKey] || {};
  const html = defs
    .map((f) => {
      const on = !!draft[f.key];
      return `<button type="button" class="gs-chip ${on ? "active" : ""}" onclick="toggleTradeFilter('${f.key}')">${escHtml(f.label)}</button>`;
    })
    .join("");
  patchHtmlKeepScroll(box, html, "tradeFilterChips");
}

function updateTradeSenderHint() {
  const folderVal = document.getElementById("tradeFolderSelect")?.value || "";
  const batchPerBanker = Number(document.getElementById("tradeBatchSelect")?.value || 3);
  const game = getSelectedTradeGame();
  const accounts = state?.accounts || [];
  const isExt = tradeBankerMode === "external";
  const eligible = accounts.filter((a) => {
    if (!isExt && tradeSelectedBankers.has(Number(a.id))) return false;
    if (folderVal) return String(a.vault_id) === folderVal;
    if (game && game.id && a.game_id) return Number(a.game_id) === Number(game.id);
    return true;
  });
  const nb = isExt ? getExternalBankerList().length : tradeSelectedBankers.size;
  const maxConc = nb > 0 ? nb * batchPerBanker : 0;
  const el = document.getElementById("tradeSenderCountHint");
  if (el) {
    el.textContent =
      nb > 0
        ? `${nb} ${isExt ? "ext " : ""}${nb === 1 ? "banker" : "bankers"} · ${eligible.length} senders · ${maxConc}x parallel`
        : `${eligible.length} senders (${isExt ? "isi username banker" : "pilih banker"})`;
  }
}

function renderTradeView() {
  if (!state) return;

  // Populate Game Selector
  const tradeGames = getTradeGamesList();
  const gameSel = document.getElementById("tradeGameSelect");
  const gSig = tradeGames.map((g) => `${g.id}:${g.place_id}:${g.name}`).join("|");
  if (gameSel && gSig !== _tradeGameSig) {
    _tradeGameSig = gSig;
    if (!tradeGames.some((g) => Number(g.place_id) === Number(tradeSelectedPlaceId))) {
      tradeSelectedPlaceId = Number(tradeGames[0]?.place_id || 127888232241302);
    }
    gameSel.innerHTML = tradeGames
      .map((g) => `<option value="${g.place_id}">${escHtml(g.name)}</option>`)
      .join("");
  }
  if (gameSel && String(gameSel.value) !== String(tradeSelectedPlaceId)) {
    gameSel.value = String(tradeSelectedPlaceId);
  }

  const activeTradeGame = getSelectedTradeGame();
  const modeKey = getTradeModeKey(activeTradeGame);
  renderTradeFilterChips();

  // Dynamic Protect label & subtitle per game
  setTxt(
    "tradeProtectTeamLabel",
    modeKey === "choptree"
      ? "Protect equipped axe, active mount & favorite pets"
      : modeKey === "animepixel"
      ? "Protect active team, equipped gear & equipped pet"
      : "Protect equipped / favorite items"
  );
  setTxt(
    "tradePageSub",
    modeKey === "choptree"
      ? "Transfer Eggs, Pets, Mounts, Mutated Fruits, and Event Items across 1 or multiple parallel Bankers."
      : "Consolidate units, gear, pets, and bags across 1 or multiple parallel Bankers on quiet servers."
  );

  const tr = state.trade || { status: "idle", active: false, logs: [], installed_places: [127888232241302] };
  const installedPlaces = Array.isArray(tr.installed_places) ? tr.installed_places.map(Number) : [127888232241302];
  const hasBuiltInScript = installedPlaces.includes(Number(activeTradeGame.place_id));

  // Owner custom Receiver/Sender script selector for games without built-in trade scripts
  const customRow = document.getElementById("tradeCustomScriptsRow");
  const noticeEl = document.getElementById("tradeScriptNotice");
  const showCustomScripts = isOwner && !hasBuiltInScript;
  customRow?.classList.toggle("hidden", !showCustomScripts);
  if (showCustomScripts) {
    const scripts = state.scripts || [];
    const sSig = scripts.map((s) => `${s.id}:${s.name}`).join("|");
    const recScSel = document.getElementById("tradeReceiverScriptSelect");
    const sndScSel = document.getElementById("tradeSenderScriptSelect");
    if (sSig !== _tradeScriptSig && recScSel && sndScSel) {
      _tradeScriptSig = sSig;
      const opts =
        `<option value="">-- Pilih Script --</option>` +
        scripts.map((s) => `<option value="${s.id}">#${s.id} ${escHtml(s.name)}</option>`).join("");
      const prevR = recScSel.value;
      const prevS = sndScSel.value;
      recScSel.innerHTML = opts;
      sndScSel.innerHTML = opts;
      if (prevR) recScSel.value = prevR;
      if (prevS) sndScSel.value = prevS;
    }
  }
  if (noticeEl) {
    if (!hasBuiltInScript) {
      noticeEl.classList.remove("hidden");
      const needLbl = tradeBankerMode === "external" ? "Sender script" : "Receiver &amp; Sender script";
      noticeEl.innerHTML = isOwner
        ? `<strong>${escHtml(activeTradeGame.name)}</strong> belum punya file <code>scripts/choptree_trade_*.luau</code>. Pilih ${needLbl} di atas (atau simpan di folder <code>scripts/</code>) sebelum klik Start.`
        : `Auto-Trade untuk <strong>${escHtml(activeTradeGame.name)}</strong> menunggu Owner memasang ${needLbl}.`;
    } else {
      noticeEl.classList.add("hidden");
    }
  }

  const accounts = state.accounts || [];
  const vaults = state.vaults || [];
  const gameVaults = vaults.filter((v) => !activeTradeGame?.id || !v.game_id || Number(v.game_id) === Number(activeTradeGame.id));
  const gameAccounts = accounts.filter((a) => !activeTradeGame?.id || !a.game_id || Number(a.game_id) === Number(activeTradeGame.id));
  const recPool = getTradeBankerPool();
  const sig = `${activeTradeGame.place_id}|${recPool.map((a) => `${a.id}:${a.label}:${a.vault_id}:${a.status}`).join(",")}|${gameVaults.map((v) => `${v.id}:${v.name}:${v.total_accounts}`).join(",")}`;

  const fldSel = document.getElementById("tradeFolderSelect");
  const bankerFldSel = document.getElementById("tradeBankerFolderFilter");
  if (sig !== _tradeSelectSig && fldSel) {
    _tradeSelectSig = sig;
    const prevFld = fldSel.value;
    const prevBankerFld = bankerFldSel?.value || "ALL";

    // Prune deleted banker IDs & default to 1st account on initial load
    const validIds = new Set(accounts.map((a) => Number(a.id)));
    for (const id of [...tradeSelectedBankers]) {
      if (!validIds.has(id)) tradeSelectedBankers.delete(id);
    }
    if (!_tradeBankerInitDone && tradeSelectedBankers.size === 0 && recPool.length > 0) {
      tradeSelectedBankers.add(Number(recPool[0].id));
      _tradeBankerInitDone = true;
    }

    const totalInGame = gameAccounts.length;
    fldSel.innerHTML =
      `<option value="">All ${escHtml(activeTradeGame.name)} Folders (${totalInGame})</option>` +
      gameVaults
        .map((v) => `<option value="${v.id}">${escHtml(v.name)} (${v.total_accounts || 0})</option>`)
        .join("");
    if (prevFld && gameVaults.some((v) => String(v.id) === prevFld)) {
      fldSel.value = prevFld;
    } else if (gameVaults.length === 1) {
      fldSel.value = String(gameVaults[0].id);
    }

    if (bankerFldSel) {
      bankerFldSel.innerHTML =
        `<option value="ALL">All Folders (${recPool.length})</option>` +
        vaults
          .map((v) => {
            const cnt = recPool.filter((a) => a.vault_id === v.id).length;
            return `<option value="${v.id}">${escHtml(v.name)} (${cnt})</option>`;
          })
          .join("");
      if (prevBankerFld !== "ALL" && vaults.some((v) => String(v.id) === prevBankerFld)) {
        bankerFldSel.value = prevBankerFld;
      }
    }
    renderTradeBankerChips();
    renderTradeBankerList();
  }
  updateTradeSenderHint();

  const isActive = !!tr.active;

  // Toggle Start / Stop buttons
  document.getElementById("btnStartTrade")?.classList.toggle("hidden", isActive);
  document.getElementById("btnStartTradeTop")?.classList.toggle("hidden", isActive);
  document.getElementById("btnStopTrade")?.classList.toggle("hidden", !isActive);
  document.getElementById("btnStopTradeTop")?.classList.toggle("hidden", !isActive);

  // Status badge
  const badge = document.getElementById("tradeStatusBadge");
  if (badge) {
    const map = {
      idle: ["Idle", "idle"],
      starting_receiver: ["Starting Receiver", "joining"],
      running: ["Sweeping", "running"],
      completed: ["Completed", "running"],
      stopped: ["Stopped", "idle"],
      error: ["Error", "issue"],
    };
    const [txt, cls] = map[tr.status] || ["Idle", "idle"];
    badge.textContent = txt;
    badge.className = `status-badge ${cls}`;
  }

  // Session meta + Multi-Banker Lanes
  const lanes = Array.isArray(tr.receivers) ? tr.receivers : [];
  const metaEl = document.getElementById("tradeSessionMeta");
  if (metaEl) {
    const gName = tradeGames.find((g) => Number(g.place_id) === Number(tr.place_id))?.name;
    if (lanes.length > 1) {
      const readyCnt = Number(tr.ready_receiver_count || 0);
      const maxConc = Number(tr.max_concurrent_senders || readyCnt * Number(tr.batch_size || 3));
      metaEl.textContent = `${gName ? `${gName} · ` : ""}${readyCnt}/${lanes.length} Bankers ready · up to ${maxConc} concurrent`;
    } else if (tr.receiver_label) {
      const rName = tr.receiver_username ? `@${tr.receiver_username}` : tr.receiver_label;
      const jShort = tr.job_id ? ` · Job ${tr.job_id.slice(0, 10)}…` : "";
      metaEl.textContent = `${gName ? `${gName} · ` : ""}Banker: ${rName}${jShort}`;
    } else {
      metaEl.textContent = "No active trade session";
    }
  }

  const lanesWrap = document.getElementById("tradeLanesWrap");
  const lanesGrid = document.getElementById("tradeLanesGrid");
  if (lanesWrap && lanesGrid) {
    if (lanes.length === 0) {
      lanesWrap.classList.add("hidden");
    } else {
      lanesWrap.classList.remove("hidden");
      const readyCnt = lanes.filter((l) => l.status === "ready").length;
      setTxt("tradeLanesSummary", `${readyCnt}/${lanes.length} ready`);
      const batchCap = Number(tr.batch_size || 3);
      const lanesHtml = lanes
        .map((ln) => {
          const stMap = {
            ready: ["Ready", "running"],
            starting: ["Booting", "joining"],
            error: ["Error", "issue"],
            stopped: ["Done", "idle"],
          };
          const [stLbl, stCls] = stMap[ln.status] || [ln.status || "Idle", "idle"];
          const title = ln.username ? `@${ln.username}` : ln.label;
          const srvTxt = `${ln.is_external ? "External · " : ""}${ln.is_private ? "Private Server" : ln.job_id ? `Job ${ln.job_id.slice(0, 8)}…` : "Allocating…"}`;
          return `
            <div class="nf-trade-lane-card lane-${escHtml(ln.status || "idle")}" title="${escHtml(ln.error || srvTxt)}">
              <div class="nf-trade-lane-top">
                <strong class="mono">${escHtml(title)}</strong>
                <span class="status-badge ${stCls}">${stLbl}</span>
              </div>
              <div class="nf-trade-lane-meta mono">
                <span>${escHtml(srvTxt)}</span>
                <span>${ln.active_count || 0}/${batchCap} in · ${ln.completed_count || 0} done · ${fmtNum(ln.items_received || 0)} items</span>
              </div>
              ${ln.error ? `<div class="nf-trade-lane-err mono">${escHtml(ln.error)}</div>` : ""}
            </div>`;
        })
        .join("");
      patchHtmlKeepScroll(lanesGrid, lanesHtml, "tradeLanesGrid");
    }
  }

  const queued = Number(tr.queued_count || 0);
  const activeCnt = Number(tr.active_count || 0);
  const doneCnt = Number(tr.completed_count || 0);
  const failCnt = Number(tr.failed_count || 0);
  const itemsCnt = Number(tr.total_items_sent || 0);

  setTxt("tradeKpiQueued", queued);
  setTxt("tradeKpiActive", activeCnt);
  setTxt("tradeKpiDone", doneCnt);
  setTxt("tradeKpiItems", fmtNum(itemsCnt));

  const totalSenders = queued + activeCnt + doneCnt + failCnt;
  const processed = doneCnt + failCnt;
  const pct = totalSenders > 0 ? Math.round((processed / totalSenders) * 100) : 0;
  const fill = document.getElementById("tradeProgressFill");
  if (fill) fill.style.width = `${pct}%`;
  setTxt("tradeProgressPct", `${pct}%`);
  setTxt(
    "tradeProgressText",
    totalSenders > 0
      ? `${processed} of ${totalSenders} senders processed`
      : isActive
      ? "Booting Receiver tab…"
      : "Ready to start"
  );
  setTxt("tradeFailedHint", failCnt > 0 ? `${failCnt} failed / timed out` : "");

  // Live logs
  const logBox = document.getElementById("tradeLogList");
  if (logBox) {
    const logs = tr.logs || [];
    const html =
      logs.length === 0
        ? `<div class="muted-xs" style="padding:18px;text-align:center;">Start a sweep to watch live receiver handshakes and item transfers.</div>`
        : logs
            .map(
              (l) => `
          <div class="nf-trade-log-row ${escHtml(l.level || "info")}">
            <span class="nf-trade-log-time mono">${escHtml(l.time || "")}</span>
            <span>${escHtml(l.message || "")}</span>
          </div>`
            )
            .join("");
    patchHtmlKeepScroll(logBox, html, "tradeLogList");
  }
}

async function findQuietTradeServer() {
  const btn = document.getElementById("btnFindQuietSrv");
  const hint = document.getElementById("tradeQuietHint");
  const game = getSelectedTradeGame();
  const placeId = Number(game?.place_id || 127888232241302);
  const want = Math.max(1, tradeSelectedBankers.size || Number(document.getElementById("tradeBankerCountInput")?.value || 1));
  if (btn) {
    btn.disabled = true;
    btn.textContent = "Searching…";
  }
  try {
    const srv = await api(`/api/trade/quiet-server?place_id=${placeId}&count=${want}`);
    const srvs = Array.isArray(srv.servers) && srv.servers.length > 0 ? srv.servers : [srv];
    const inp = document.getElementById("tradeJobIdInput");
    if (inp) inp.value = srvs.map((s) => s.job_id).filter(Boolean).join("\n");
    if (hint) {
      hint.textContent =
        srvs.length > 1
          ? `Ditemukan ${srvs.length} server sepi berbeda untuk ${want} Banker (${srvs.map((s) => `${s.playing}/${s.max_players}p`).slice(0, 5).join(", ")}${srvs.length > 5 ? "…" : ""}).`
          : `Quiet ${game?.name || ""} server found: ${srv.playing}/${srv.max_players} players online (${(srv.job_id || "").slice(0, 12)}…).`;
    }
    showToast(`Found ${srvs.length} quiet server${srvs.length > 1 ? "s" : ""}.`);
  } catch (err) {
    showToast(err.message, true);
  } finally {
    if (btn) {
      btn.disabled = false;
      btn.textContent = "Find Quiet Servers";
    }
  }
}

async function startTradeSweep() {
  const game = getSelectedTradeGame();
  const place_id = Number(game?.place_id || 127888232241302);
  const modeKey = getTradeModeKey(game);
  const isExt = tradeBankerMode === "external";
  const recIds = isExt ? [] : [...tradeSelectedBankers];
  const extBankers = isExt ? getExternalBankerList() : [];
  if (!isExt && recIds.length === 0) return showToast("Pilih minimal 1 akun Banker / Receiver dulu.", true);
  if (isExt && extBankers.length === 0) return showToast("Masukkan minimal 1 Username / User ID External Banker dulu.", true);
  const folderVal = document.getElementById("tradeFolderSelect")?.value || "";
  const vault_id = folderVal ? Number(folderVal) : null;
  const batch_size = Number(document.getElementById("tradeBatchSelect")?.value || 3);
  const manual_job_id = (document.getElementById("tradeJobIdInput")?.value || "").trim();
  if (isExt && !manual_job_id) {
    return showToast("External Banker wajib isi Target Server (Private Server link atau Job ID).", true);
  }
  const protect_team = !!document.getElementById("tradeProtectTeam")?.checked;
  const resume_farming = !!document.getElementById("tradeResumeFarm")?.checked;
  const recScriptVal = document.getElementById("tradeReceiverScriptSelect")?.value || "";
  const sndScriptVal = document.getElementById("tradeSenderScriptSelect")?.value || "";

  const filters = { ...(tradeFiltersByMode[modeKey] || {}), protect_team };
  try {
    await api("/api/trade/start", {
      method: "POST",
      body: JSON.stringify({
        receiver_account_id: recIds[0] || null,
        receiver_account_ids: recIds,
        external_bankers: extBankers,
        vault_id,
        place_id,
        filters,
        batch_size,
        manual_job_id,
        resume_farming,
        receiver_script_id: recScriptVal ? Number(recScriptVal) : null,
        sender_script_id: sndScriptVal ? Number(sndScriptVal) : null,
      }),
    });
    const bCount = isExt ? extBankers.length : recIds.length;
    showToast(`Auto-Trade started with ${bCount} ${isExt ? "External " : ""}Banker${bCount > 1 ? "s" : ""} (${game?.name || place_id})!`);
    await refreshOnce();
  } catch (err) {
    showToast(err.message, true);
  }
}

async function stopTradeSweep() {
  try {
    await api("/api/trade/stop", { method: "POST" });
    showToast("Auto-Trade sweep stopped.");
    await refreshOnce();
  } catch (err) {
    showToast(err.message, true);
  }
}

async function refreshOnce() {
  state = await api("/api/state");
  if (state.user) {
    currentUser = state.user;
    isOwner = !!state.user.is_owner;
  }
  renderOwnerUi();
  renderAll();
}

// Boot
bootstrapAuth();
