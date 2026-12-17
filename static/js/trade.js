/**
 * Multi-game Auto-Trade hub, multi-banker lanes, and sweep orchestration UI.
 */

import { store, hooks } from "./state.js";
import { api, showToast } from "./api.js";
import { escHtml, fmtNum } from "./format.js";
import { patchHtmlKeepScroll, renderAccStatusBadge, setTxt } from "./components.js";
import { isChopTreeGame } from "./games/choptree.js";

export const TRADE_FILTER_DEFS_BY_MODE = {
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
    { key: "timepoints", label: "Playtime Coins (P)", def: true },
    { key: "chocolate", label: "Chocolate", def: true },
    { key: "eggs", label: "Eggs (Backpack)", def: true },
    { key: "pets", label: "Pets (Backpack)", def: true },
    { key: "mutated_fruits", label: "Mutated / Giant Fruits", def: true },
    { key: "all_fruits", label: "All Normal Fruits", def: false },
  ],
  universal: [
    { key: "pets", label: "Pets & Units", def: true },
    { key: "items", label: "Rare Items", def: true },
    { key: "currency", label: "Currency / Cash", def: false },
  ],
};

// Initialize default Auto-Trade item filters on the shared store (matches baseline main:static/app.js)
for (const mode of Object.keys(TRADE_FILTER_DEFS_BY_MODE)) {
  if (!store.tradeFiltersByMode[mode]) {
    store.tradeFiltersByMode[mode] = Object.fromEntries(
      TRADE_FILTER_DEFS_BY_MODE[mode].map((f) => [f.key, f.def])
    );
  }
}

export function getTradeGamesList() {
  const all = (store.state?.games || []).filter(
    (g) => Number(g.place_id || 0) > 0 && (store.isOwner || !isChopTreeGame(g))
  );
  if (all.length > 0) return all;
  const fallback = [
    { id: 1, name: "Anime Pixel Legends", place_id: 127888232241302, mode: "animepixel" },
  ];
  if (store.isOwner) {
    fallback.push({ id: 3, name: "Chop a Tree and Grow an Egg", place_id: 86473586185495, mode: "universal" });
  }
  return fallback;
}

export function getSelectedTradeGame() {
  const list = getTradeGamesList();
  return list.find((g) => Number(g.place_id) === Number(store.tradeSelectedPlaceId)) || list[0];
}

export function getTradeModeKey(game) {
  if (!game) return "animepixel";
  if (game.mode === "animepixel" || Number(game.place_id) === 127888232241302) return "animepixel";
  if (isChopTreeGame(game)) return "choptree";
  return "universal";
}

export function onTradeGameChange() {
  const sel = document.getElementById("tradeGameSelect");
  if (sel && sel.value) {
    store.tradeSelectedPlaceId = Number(sel.value) || 127888232241302;
  }
  store._tradeSelectSig = "";
  store._tradeBankerInitDone = false;
  store.tradeSelectedBankers.clear();
  const hint = document.getElementById("tradeQuietHint");
  if (hint) {
    hint.innerHTML = `Kosongkan untuk auto-assign 1 server sepi per Banker, atau tempel 1 / beberapa Private Server link atau Job ID (1 per baris).`;
  }
  const jidInp = document.getElementById("tradeJobIdInput");
  if (jidInp) jidInp.value = "";
  renderTradeView();
}

export function getExternalBankerList() {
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

export function switchTradeBankerMode(mode) {
  store.tradeBankerMode = mode === "external" ? "external" : "panel";
  document.querySelectorAll("#tradeBankerModeToggle .ws-seg-btn").forEach((b) => {
    b.classList.toggle("active", b.dataset.bmode === store.tradeBankerMode);
  });
  document.getElementById("tradeBankerPanelWrap")?.classList.toggle("hidden", store.tradeBankerMode !== "panel");
  document.getElementById("tradeBankerExternalWrap")?.classList.toggle("hidden", store.tradeBankerMode !== "external");
  const srvLbl = document.getElementById("tradeTargetSrvLabel");
  if (srvLbl) {
    srvLbl.innerHTML =
      store.tradeBankerMode === "external"
        ? `Target Server(s) <span class="muted-xs" style="color:#fbbf24;">(wajib — link Private Server atau Job ID Banker)</span>`
        : `Target Server(s) <span class="muted-xs">(optional — 1 per line for multiple Bankers)</span>`;
  }
  renderTradeBankerChips();
  updateTradeSenderHint();
  renderTradeView();
}

export function onExternalBankerInput() {
  const list = getExternalBankerList();
  const sum = document.getElementById("tradeBankerSummary");
  if (sum && store.tradeBankerMode === "external") {
    sum.textContent = `${list.length} external ${list.length === 1 ? "banker" : "bankers"}`;
  }
  updateTradeSenderHint();
}

export async function verifyExternalBankers() {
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

export function getTradeBankerPool() {
  const accounts = store.state?.accounts || [];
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

export function getFilteredTradeBankerPool() {
  const pool = getTradeBankerPool();
  const fv = document.getElementById("tradeBankerFolderFilter")?.value || "ALL";
  const q = (document.getElementById("tradeBankerSearch")?.value || "").toLowerCase().trim();
  return pool.filter((a) => {
    if (fv !== "ALL" && String(a.vault_id || "") !== String(fv)) return false;
    if (q && !`${a.label} ${a.group_name} ${a.vault_name || ""}`.toLowerCase().includes(q)) return false;
    return true;
  });
}

export function toggleTradeBanker(aid, checked) {
  const id = Number(aid);
  if (checked) {
    if (store.tradeSelectedBankers.size >= 50) {
      showToast("Maksimal 50 Banker per sweep.", true);
      renderTradeBankerList();
      return;
    }
    store.tradeSelectedBankers.add(id);
  } else {
    store.tradeSelectedBankers.delete(id);
  }
  const cntInp = document.getElementById("tradeBankerCountInput");
  if (cntInp && store.tradeSelectedBankers.size > 0) cntInp.value = String(store.tradeSelectedBankers.size);
  renderTradeBankerChips();
  renderTradeBankerList();
  updateTradeSenderHint();
}

export function autoPickTradeBankers() {
  const cntInp = document.getElementById("tradeBankerCountInput");
  const want = Math.max(1, Math.min(50, Number(cntInp?.value || 1)));
  if (cntInp) cntInp.value = String(want);
  const candidates = getFilteredTradeBankerPool();
  if (candidates.length === 0) return showToast("Tidak ada akun tersedia di filter Banker ini.", true);
  store.tradeSelectedBankers.clear();
  for (const a of candidates.slice(0, want)) {
    store.tradeSelectedBankers.add(Number(a.id));
  }
  renderTradeBankerChips();
  renderTradeBankerList();
  updateTradeSenderHint();
  showToast(`Dipilih ${store.tradeSelectedBankers.size} Banker otomatis.`);
}

export function clearTradeBankers() {
  store.tradeSelectedBankers.clear();
  renderTradeBankerChips();
  renderTradeBankerList();
  updateTradeSenderHint();
}

export function renderTradeBankerChips() {
  const box = document.getElementById("tradeBankerChips");
  const sum = document.getElementById("tradeBankerSummary");
  if (store.tradeBankerMode === "external") {
    const ext = getExternalBankerList();
    if (sum) sum.textContent = `${ext.length} external ${ext.length === 1 ? "banker" : "bankers"}`;
    return;
  }
  const pool = store.state?.accounts || [];
  const chosen = [...store.tradeSelectedBankers]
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

export function renderTradeBankerList() {
  const box = document.getElementById("tradeBankerList");
  if (!box) return;
  const vaults = store.state?.vaults || [];
  const vis = getFilteredTradeBankerPool();
  if (vis.length === 0) {
    patchHtmlKeepScroll(box, `<div class="muted-xs" style="padding:12px;text-align:center;">Tidak ada akun yang cocok.</div>`, "tradeBankerList");
    return;
  }
  const html = vis
    .map((a) => {
      const checked = store.tradeSelectedBankers.has(Number(a.id));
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

export function toggleTradeFilter(key) {
  const modeKey = getTradeModeKey(getSelectedTradeGame());
  if (!store.tradeFiltersByMode[modeKey]) store.tradeFiltersByMode[modeKey] = {};
  store.tradeFiltersByMode[modeKey][key] = !store.tradeFiltersByMode[modeKey][key];
  renderTradeFilterChips();
}

export function renderTradeFilterChips() {
  const box = document.getElementById("tradeFilterChips");
  if (!box) return;
  const modeKey = getTradeModeKey(getSelectedTradeGame());
  const defs = TRADE_FILTER_DEFS_BY_MODE[modeKey] || TRADE_FILTER_DEFS_BY_MODE.universal;
  const draft = store.tradeFiltersByMode[modeKey] || {};
  const html = defs
    .map((f) => {
      const on = !!draft[f.key];
      return `<button type="button" class="gs-chip ${on ? "active" : ""}" onclick="toggleTradeFilter('${f.key}')">${escHtml(f.label)}</button>`;
    })
    .join("");
  patchHtmlKeepScroll(box, html, "tradeFilterChips");
}

export function updateTradeSenderHint() {
  const folderVal = document.getElementById("tradeFolderSelect")?.value || "";
  const batchPerBanker = Number(document.getElementById("tradeBatchSelect")?.value || 3);
  const game = getSelectedTradeGame();
  const accounts = store.state?.accounts || [];
  const isExt = store.tradeBankerMode === "external";
  const eligible = accounts.filter((a) => {
    if (!isExt && store.tradeSelectedBankers.has(Number(a.id))) return false;
    if (folderVal) return String(a.vault_id) === folderVal;
    if (game && game.id && a.game_id) return Number(a.game_id) === Number(game.id);
    return true;
  });
  const nb = isExt ? getExternalBankerList().length : store.tradeSelectedBankers.size;
  const maxConc = nb > 0 ? nb * batchPerBanker : 0;
  const el = document.getElementById("tradeSenderCountHint");
  if (el) {
    el.textContent =
      nb > 0
        ? `${nb} ${isExt ? "ext " : ""}${nb === 1 ? "banker" : "bankers"} · ${eligible.length} senders · ${maxConc}x parallel`
        : `${eligible.length} senders (${isExt ? "isi username banker" : "pilih banker"})`;
  }
}

export function renderTradeView() {
  if (!store.state) return;

  // Populate Game Selector
  const tradeGames = getTradeGamesList();
  const gameSel = document.getElementById("tradeGameSelect");
  const gSig = tradeGames.map((g) => `${g.id}:${g.place_id}:${g.name}`).join("|");
  if (gameSel && gSig !== store._tradeGameSig) {
    store._tradeGameSig = gSig;
    if (!tradeGames.some((g) => Number(g.place_id) === Number(store.tradeSelectedPlaceId))) {
      store.tradeSelectedPlaceId = Number(tradeGames[0]?.place_id || 127888232241302);
    }
    gameSel.innerHTML = tradeGames
      .map((g) => `<option value="${g.place_id}">${escHtml(g.name)}</option>`)
      .join("");
  }
  if (gameSel && String(gameSel.value) !== String(store.tradeSelectedPlaceId)) {
    gameSel.value = String(store.tradeSelectedPlaceId);
  }

  const activeTradeGame = getSelectedTradeGame();
  const modeKey = getTradeModeKey(activeTradeGame);
  renderTradeFilterChips();

  // Dynamic Protect label & subtitle per game
  setTxt(
    "tradeProtectTeamLabel",
    modeKey === "choptree"
      ? "Protect Secured / locked items & equipped tools"
      : modeKey === "animepixel"
      ? "Protect active team, equipped gear & equipped pet"
      : "Protect equipped / favorite items"
  );
  setTxt(
    "tradePageSub",
    modeKey === "choptree"
      ? "Transfer Playtime Coins (P), Chocolate, Eggs, Pets, and Mutated Fruits across 1 or multiple parallel Bankers."
      : "Consolidate units, gear, pets, and bags across 1 or multiple parallel Bankers on quiet servers."
  );

  const tr = store.state.trade || { status: "idle", active: false, logs: [], installed_places: [127888232241302] };
  const installedPlaces = Array.isArray(tr.installed_places) ? tr.installed_places.map(Number) : [127888232241302];
  const hasBuiltInScript = installedPlaces.includes(Number(activeTradeGame.place_id));

  // Owner custom Receiver/Sender script selector for games without built-in trade scripts
  const customRow = document.getElementById("tradeCustomScriptsRow");
  const noticeEl = document.getElementById("tradeScriptNotice");
  const showCustomScripts = store.isOwner && !hasBuiltInScript;
  customRow?.classList.toggle("hidden", !showCustomScripts);
  if (showCustomScripts) {
    const scripts = store.state.scripts || [];
    const sSig = scripts.map((s) => `${s.id}:${s.name}`).join("|");
    const recScSel = document.getElementById("tradeReceiverScriptSelect");
    const sndScSel = document.getElementById("tradeSenderScriptSelect");
    if (sSig !== store._tradeScriptSig && recScSel && sndScSel) {
      store._tradeScriptSig = sSig;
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
      const needLbl = store.tradeBankerMode === "external" ? "Sender script" : "Receiver &amp; Sender script";
      noticeEl.innerHTML = store.isOwner
        ? `<strong>${escHtml(activeTradeGame.name)}</strong> belum punya file <code>scripts/choptree_trade_*.luau</code>. Pilih ${needLbl} di atas (atau simpan di folder <code>scripts/</code>) sebelum klik Start.`
        : `Auto-Trade untuk <strong>${escHtml(activeTradeGame.name)}</strong> menunggu Owner memasang ${needLbl}.`;
    } else {
      noticeEl.classList.add("hidden");
    }
  }

  const accounts = store.state.accounts || [];
  const vaults = store.state.vaults || [];
  const gameVaults = vaults.filter((v) => !activeTradeGame?.id || !v.game_id || Number(v.game_id) === Number(activeTradeGame.id));
  const gameAccounts = accounts.filter((a) => !activeTradeGame?.id || !a.game_id || Number(a.game_id) === Number(activeTradeGame.id));
  const recPool = getTradeBankerPool();
  const sig = `${activeTradeGame.place_id}|${recPool.map((a) => `${a.id}:${a.label}:${a.vault_id}:${a.status}`).join(",")}|${gameVaults.map((v) => `${v.id}:${v.name}:${v.total_accounts}`).join(",")}`;

  const fldSel = document.getElementById("tradeFolderSelect");
  const bankerFldSel = document.getElementById("tradeBankerFolderFilter");
  if (sig !== store._tradeSelectSig && fldSel) {
    store._tradeSelectSig = sig;
    const prevFld = fldSel.value;
    const prevBankerFld = bankerFldSel?.value || "ALL";

    // Prune deleted banker IDs & default to 1st account on initial load
    const validIds = new Set(accounts.map((a) => Number(a.id)));
    for (const id of [...store.tradeSelectedBankers]) {
      if (!validIds.has(id)) store.tradeSelectedBankers.delete(id);
    }
    if (!store._tradeBankerInitDone && store.tradeSelectedBankers.size === 0 && recPool.length > 0) {
      store.tradeSelectedBankers.add(Number(recPool[0].id));
      store._tradeBankerInitDone = true;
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

export async function findQuietTradeServer() {
  const btn = document.getElementById("btnFindQuietSrv");
  const hint = document.getElementById("tradeQuietHint");
  const game = getSelectedTradeGame();
  const placeId = Number(game?.place_id || 127888232241302);
  const want = Math.max(1, store.tradeSelectedBankers.size || Number(document.getElementById("tradeBankerCountInput")?.value || 1));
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

export async function startTradeSweep() {
  const game = getSelectedTradeGame();
  const place_id = Number(game?.place_id || 127888232241302);
  const modeKey = getTradeModeKey(game);
  const isExt = store.tradeBankerMode === "external";
  const recIds = isExt ? [] : [...store.tradeSelectedBankers];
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

  const filters = { ...(store.tradeFiltersByMode[modeKey] || {}), protect_team };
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
    await hooks.refreshOnce();
  } catch (err) {
    showToast(err.message, true);
  }
}

export async function stopTradeSweep() {
  try {
    await api("/api/trade/stop", { method: "POST" });
    showToast("Auto-Trade sweep stopped.");
    await hooks.refreshOnce();
  } catch (err) {
    showToast(err.message, true);
  }
}
