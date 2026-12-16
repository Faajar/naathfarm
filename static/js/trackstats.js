/**
 * Results / TrackStats views, RPG & Universal game windows, and breakdown modals.
 */

import { store, hooks } from "./state.js";
import { escHtml, fmtCompact, fmtNum, fmtUptime, initialsOf, parseMetricNumber } from "./format.js";
import { ALL_TIERS, GEM_SVG, PCOIN_SVG, RARITY_COLOR, isTierVisible, itemIcon, patchHtmlKeepScroll, rarClass, renderAccStatusBadge, renderGwTierBar, setTxt } from "./components.js";
import { buildScopedTrackStats, getAccountGph, renderAplPillIcon, renderAplSprite, rpgEmblemSvg } from "./games/apl.js";
import { buildUniversalTrackStats, extractAccountUniversalHoldings, getAccountPlaytimeCoins, isChopTreeGame } from "./games/choptree.js";

export function setTsGainWindow(win) {
  store.tsGainWin = win;
  document.querySelectorAll("#tsGainsToggle .ws-seg-btn").forEach((b) => {
    b.classList.toggle("active", b.dataset.win === win);
  });
  renderTrackStatsView();
}

export function switchGwTab(tab) {
  store.gwTab = tab;
  store.gwSelectedItem = null;
  delete store._htmlCache["gwBody"];
  document.querySelectorAll(".ws-gw-tab").forEach((b) => {
    b.classList.toggle("active", b.dataset.gw === tab);
  });
  renderTrackStatsView();
  const sc = document.querySelector("#gwBody .ws-gw-list-scroll");
  if (sc) sc.scrollTop = 0;
}

export function switchTsTableMode(mode) {
  store.tsTableMode = mode;
  document.getElementById("btnTsModeAccounts")?.classList.toggle("active", mode === "accounts");
  document.getElementById("btnTsModeItems")?.classList.toggle("active", mode === "items");
  document.getElementById("tsAccountsTableWrap")?.classList.toggle("hidden", mode !== "accounts");
  document.getElementById("tsItemsTableWrap")?.classList.toggle("hidden", mode !== "items");
  renderTrackStatsView();
}

export function setTsSort(key) {
  const sel = document.getElementById("tsSortSelect");
  if (sel) sel.value = key;
  if (store.tsTableMode !== "accounts") {
    switchTsTableMode("accounts");
    return;
  }
  renderTrackStatsView();
}

export function selectGwItem(id, kind = null) {
  const ts = store.lastScopedTrackStats || store.state?.trackstats || {};
  const all = ts.all_items || [];
  const inferredKind = kind || (store.gwTab === "heroes" ? "Hero" : store.gwTab === "gear" ? "Gear" : store.gwTab === "pets" ? "Pet" : store.gwTab === "bag" ? "Currency" : null);
  store.gwSelectedItem =
    (inferredKind ? all.find((x) => x.id === id && x.kind === inferredKind) : null) ||
    all.find((x) => x.id === id) ||
    null;
  renderTrackStatsView();
}

export function onTsFolderChange() {
  store.gwSelectedItem = null;
  store.uniSelectedItem = null;
  store.tsHolderFilterIds = null;
  store.tsRarityFilter = null;
  delete store._htmlCache["gwBody"];
  delete store._htmlCache["uniPanelBody"];
  renderTrackStatsView();
}

export function syncTsTableSchema(isApl, activeGame) {
  const modeKey = isApl ? "apl" : isChopTreeGame(activeGame) ? "choptree" : "universal";
  if (store._lastTsSchemaMode === modeKey) return;
  store._lastTsSchemaMode = modeKey;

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
        ${store.isOwner ? `<option value="ram" id="tsSortRamOpt">Sort: RAM ↑</option>` : ""}`;
    } else if (modeKey === "choptree") {
      sortSel.innerHTML = `
        <option value="playtime">Sort: Playtime Coins (P) ↓</option>
        <option value="status">Sort: Status (Live)</option>
        <option value="primary">Sort: Coins / Stat ↓</option>
        <option value="items">Sort: Eggs &amp; Fruits ↓</option>
        <option value="uptime">Sort: Uptime ↓</option>
        <option value="label">Sort: Label (A-Z)</option>
        ${store.isOwner ? `<option value="ram" id="tsSortRamOpt">Sort: RAM ↑</option>` : ""}`;
    } else {
      sortSel.innerHTML = `
        <option value="status">Sort: Status (Live)</option>
        <option value="primary">Sort: Primary Stat ↓</option>
        <option value="items">Sort: Items Held ↓</option>
        <option value="uptime">Sort: Uptime ↓</option>
        <option value="label">Sort: Label (A-Z)</option>
        ${store.isOwner ? `<option value="ram" id="tsSortRamOpt">Sort: RAM ↑</option>` : ""}`;
    }
  }
}

export function filterAccountsBySelectedItem() {
  if (!store.gwSelectedItem) return;
  store.tsHolderFilterIds = new Set(store.gwSelectedItem.holders || []);
  store.tsRarityFilter = null;
  switchTsTableMode("accounts");
  document.getElementById("tsTableSection")?.scrollIntoView({ behavior: "smooth" });
}

export function toggleRarityFilter(rar) {
  store.tsRarityFilter = store.tsRarityFilter === rar ? null : rar;
  store.tsHolderFilterIds = null;
  switchTsTableMode("accounts");
  renderTrackStatsView();
}

export function clearTsFilters() {
  store.gwSelectedItem = null;
  store.uniSelectedItem = null;
  store.tsRarityFilter = null;
  store.tsHolderFilterIds = null;
  renderTrackStatsView();
}

export function openAvgBreakdownModal(metric = "power") {
  store.avgBreakdownMetric = metric || "power";
  const modal = document.getElementById("avgBreakdownModal");
  if (!modal) return;
  modal.classList.remove("hidden");
  renderAvgBreakdownModal();
}

export function switchAvgBreakdownMetric(metric) {
  store.avgBreakdownMetric = metric || "power";
  renderAvgBreakdownModal();
}

export function closeAvgBreakdownModal() {
  document.getElementById("avgBreakdownModal")?.classList.add("hidden");
}

export function renderAvgBreakdownModal() {
  const modal = document.getElementById("avgBreakdownModal");
  if (!modal || modal.classList.contains("hidden")) return;
  const accs = store.lastScopedAccounts || [];
  const ts = store.lastScopedTrackStats || {};
  const metric = store.avgBreakdownMetric || "power";
  const q = (document.getElementById("avgModalSearch")?.value || "").toLowerCase().trim();

  const metaMap = {
    level: { title: "Average Level Breakdown", valFn: (a) => Number(a.extra?.level || 0), fmt: (v) => `Lv.${fmtNum(v)}`, avg: ts.avg_level || 0, best: ts.best_level || 0, totalLabel: "Tracked Accounts", totalVal: fmtNum(accs.length) },
    power: { title: "Average Power Breakdown", valFn: (a) => Number(a.extra?.power || 0), fmt: (v) => fmtNum(v), avg: ts.avg_power || 0, best: ts.best_power || 0, totalLabel: "Total Power", totalVal: fmtCompact(ts.total_power || 0) },
    gph:   { title: "Gems / Hour Breakdown", valFn: (a) => getAccountGph(a), fmt: (v) => `${fmtCompact(v)}/h`, avg: accs.length > 0 ? Math.round((ts.gems_per_hour || 0) / accs.length) : 0, best: ts.best_gems_per_hour || 0, totalLabel: "Total Fleet Gems/h", totalVal: `${fmtCompact(ts.gems_per_hour || 0)}/h` },
    story: { title: "Average Story Breakdown", valFn: (a) => Number(a.extra?.story || 0), fmt: (v) => fmtNum(v), avg: ts.avg_story || 0, best: ts.best_story || 0, totalLabel: "Total Power", totalVal: fmtCompact(ts.total_power || 0) },
    wave:  { title: "Average Best Wave Breakdown", valFn: (a) => Number(a.extra?.best_wave || a.extra?.wave || 0), fmt: (v) => `W${fmtNum(v)}`, avg: ts.avg_best_wave || 0, best: ts.max_best_wave || 0, totalLabel: "Total Power", totalVal: fmtCompact(ts.total_power || 0) },
  };
  const cfg = metaMap[metric] || metaMap.power;

  setTxt("avgModalTitle", `${cfg.title} · ${store.lastScopedFolderLabel}`);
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

export function openEquippedUsageModal(kind, id) {
  store.eqUsageSelection = { kind, id };
  const modal = document.getElementById("equippedUsageModal");
  if (!modal) return;
  modal.classList.remove("hidden");
  renderEquippedUsageModal();
}

export function closeEquippedUsageModal() {
  store.eqUsageSelection = null;
  document.getElementById("equippedUsageModal")?.classList.add("hidden");
}

export function renderEquippedUsageModal() {
  const modal = document.getElementById("equippedUsageModal");
  if (!modal || modal.classList.contains("hidden") || !store.eqUsageSelection) return;
  const ts = store.lastScopedTrackStats || {};
  const isGear = store.eqUsageSelection.kind === "gear";
  const isUnopened = store.eqUsageSelection.kind === "unopened";
  const pool = isGear ? (ts.equipped_gear || []) : isUnopened ? (ts.unopened_units || []) : (ts.equipped_heroes || []);
  const item = pool.find((x) => x.id === store.eqUsageSelection.id);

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
    ? `Tersimpan di Bag oleh ${item.accounts} akun (${item.total}× unopened) · ${store.lastScopedFolderLabel}`
    : `Dipakai oleh ${item.accounts} akun (${item.total}× total) · ${store.lastScopedFolderLabel}`);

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

export function openInvModal(accountId) {
  const acc = store.state?.accounts?.find((a) => a.id === accountId);
  if (!acc) return;
  const ex = acc.extra || {};
  const accGame = (store.state?.games || []).find((g) => g.id === acc.game_id);
  const isAplAcc = !accGame || accGame.mode === "animepixel";
  const ramSuffix = store.isOwner && acc.ram_mb > 0 ? ` · RAM ${acc.ram_mb} MB` : "";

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

export function closeInvModal() {
  document.getElementById("invModal").classList.add("hidden");
}

export function renderTrackStatsView() {
  if (!store.state) return;
  const rawTs = store.state.trackstats || {};
  const allAccounts = store.state.accounts || [];
  const winLabel = store.tsGainWin === "1h" ? "1 h" : "24 h";

  const setTxt = (id, val) => {
    const el = document.getElementById(id);
    if (el) el.textContent = val;
  };

  // Multi-Game Switcher Pills (curated by Owner; regular users can only select)
  const games = store.state.games || [];
  if (store.selectedGameId === null || !games.some((g) => g.id === store.selectedGameId)) {
    store.selectedGameId = games.length > 0 ? games[0].id : null;
  }
  const activeGame = games.find((g) => g.id === store.selectedGameId) || games[0] || { id: 0, name: "Anime Pixel Legends", mode: "animepixel", place_id: 127888232241302 };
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
    const vaults = (store.state.vaults || []).filter((v) => !activeGame?.id || !v.game_id || v.game_id === activeGame.id);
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
  store.lastScopedTrackStats = ts;
  store.lastScopedAccounts = accounts;
  store.lastScopedFolderLabel = folderVal === "ALL" ? "All Folders" : (folderSel?.selectedOptions?.[0]?.textContent || "Selected Folder");
  const gains = (ts.gains && ts.gains[store.tsGainWin]) || { gems: 0, story: 0, wave: 0, mythic: 0 };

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
    store.lastUniversalStats = uni;
    const isChop = isChopTreeGame(activeGame);
    const gameVaults = (store.state.vaults || []).filter((v) => v.game_id === activeGame.id);
    const activeVaultRegions = [...new Set(
      gameVaults.map((v) => {
        if (v.proxy_mode === "countries" && (v.proxy_countries || []).length > 0) return v.proxy_countries.join("/");
        if (v.proxy_mode === "direct") return "Direct";
        if (v.proxy_mode === "custom") return v.proxy_group || "Custom";
        return `Smart (${store.state?.smartproxy?.gateway_default_country || "ID"})`;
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
      b.classList.toggle("active", b.dataset.unitab === store.uniTab);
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
                const isActive = store.uniSelectedItem?.id === it.id && store.uniSelectedItem?.kind === it.kind;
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

      if (store.uniTab === "overview") {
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
      } else if (store.uniTab === "eggs") {
        bodyHtml = renderUniCards(
          uni.eggs,
          isChop ? "Belum ada data Eggs & Pets" : "Belum ada data Units & Pets",
          isChop
            ? "Saat script mengirim data eggs / pets / mounts (mis. Yule Reindeer, Krampus, Egg), ringkasannya muncul otomatis di sini."
            : "Saat script mengirim data pets atau units di extra TrackStats, datanya muncul otomatis di sini."
        );
      } else if (store.uniTab === "items") {
        bodyHtml = renderUniCards(
          uni.items,
          isChop ? "Belum ada data Fruits, Axes & Bag" : "Belum ada data Inventory",
          isChop
            ? "Fruit, mutasi (Chocolate/Gold), Axe, dan item tas yang dikirim script akan dikelompokkan otomatis di sini."
            : "Item inventory yang dikirim script di extra.items akan muncul otomatis di sini."
        );
      } else if (store.uniTab === "resources") {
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
  if (store.gwSelectedItem) {
    store.gwSelectedItem =
      allItems.find((x) => x.id === store.gwSelectedItem.id && x.kind === store.gwSelectedItem.kind) ||
      allItems.find((x) => x.id === store.gwSelectedItem.id) ||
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
  setTxt("gwTitlePill", gwTitles[store.gwTab] || "Heroes");
  const footerRight = document.getElementById("gwFooterRight");
  if (footerRight) footerRight.innerHTML = `${GEM_SVG} ${fmtCompact(ts.total_gems || 0)}`;

  const gwQ = (document.getElementById("gwSearchInput")?.value || "").toLowerCase().trim();
  const gwBody = document.getElementById("gwBody");
  if (gwBody) {
    let nextGwHtml = "";
    if (store.gwTab === "heroes" || store.gwTab === "gear" || store.gwTab === "pets") {
      const rawPool = store.gwTab === "heroes" ? heroes : store.gwTab === "gear" ? gear : pets;
      const tierPool = store.gwTab === "heroes" ? visibleHeroes : store.gwTab === "gear" ? visibleGear : visiblePets;
      const hiddenCount = Math.max(0, rawPool.length - tierPool.length);
      const list = tierPool.filter(
        (x) => !gwQ || x.name.toLowerCase().includes(gwQ) || x.rarity.toLowerCase().includes(gwQ)
      );
      const totalHeld = list.reduce((acc, x) => acc + (x.total || 0), 0);
      setTxt(
        "gwFooterLeft",
        `${list.length} ${store.gwTab} · ${fmtNum(totalHeld)} held${hiddenCount > 0 ? ` · ${hiddenCount} lower-tier hidden` : ""}`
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
                  <div class="ws-sprite-card card-${escHtml(r)} ${store.gwSelectedItem?.id === it.id && store.gwSelectedItem?.kind === it.kind ? "selected" : ""}" onclick="selectGwItem('${escHtml(it.id)}','${escHtml(it.kind)}')">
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

      const emptySingular = store.gwTab === "heroes" ? "hero" : store.gwTab === "gear" ? "gear piece" : "pet";
      const inspHtml = store.gwSelectedItem
        ? `
          <div class="ws-gw-box">
            <div class="ws-insp-hero">
              <div class="ws-sprite-avatar" style="margin:0;flex-shrink:0;background:radial-gradient(circle at 30% 25%, ${(RARITY_COLOR[store.gwSelectedItem.rarity] || "#38bdf8")}55, #140c2c 80%);border-color:${RARITY_COLOR[store.gwSelectedItem.rarity] || "#38bdf8"};">${renderAplSprite(store.gwSelectedItem.id, store.gwSelectedItem.name, store.gwSelectedItem.kind, store.gwSelectedItem.rarity)}</div>
              <div>
                <div class="ws-gw-box-title" style="margin-bottom:4px;">${escHtml(store.gwSelectedItem.name)}</div>
                <span class="ws-rarity-tag ${rarClass(store.gwSelectedItem.rarity)}">${escHtml(store.gwSelectedItem.rarity)}</span>
              </div>
            </div>
            <div class="ws-insp-stats">
              <div class="ws-insp-stat"><span>Held</span><strong class="mono">${fmtNum(store.gwSelectedItem.total)}</strong></div>
              <div class="ws-insp-stat"><span>Accounts</span><strong class="mono">${store.gwSelectedItem.accounts}</strong></div>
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
      if (store.gwTab === "heroes") {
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
          <div class="ws-gw-box-title">${store.gwTab === "gear" ? "Gear Rarity" : store.gwTab === "pets" ? "Pet Rarity" : "Rarity"}</div>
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
          ? `No ${store.gwTab} match the selected tiers (${hiddenCount} lower-tier hidden). Click <strong>All</strong> above to view them.`
          : `No ${store.gwTab} data yet.`;

      nextGwHtml = `
        <div class="ws-gw-split">
          <div class="ws-gw-list-scroll">${groupsHtml || `<div class="muted-xs" style="padding:20px;">${emptyMsg}</div>`}</div>
          <div class="ws-gw-side">${inspHtml}${rarBarsHtml}</div>
        </div>`;
    } else if (store.gwTab === "auction") {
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
    } else if (store.gwTab === "unopened") {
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
    } else if (store.gwTab === "bag") {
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
    } else if (store.gwTab === "equipped") {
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
    } else if (store.gwTab === "progress") {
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
    const activeSelItem = isApl ? store.gwSelectedItem : store.uniSelectedItem;
    if (store.tsHolderFilterIds && activeSelItem) {
      chip.classList.remove("hidden");
      chip.innerHTML = `Filter: ${escHtml(activeSelItem.name)} <button onclick="clearTsFilters()">×</button>`;
    } else if (isApl && store.tsRarityFilter) {
      chip.classList.remove("hidden");
      chip.innerHTML = `Rarity: ${escHtml(store.tsRarityFilter)} <button onclick="clearTsFilters()">×</button>`;
    } else {
      chip.classList.add("hidden");
    }
  }

  const q = (document.getElementById("tsSearchInput")?.value || "").toLowerCase().trim();
  const sortBy = document.getElementById("tsSortSelect")?.value || (isApl ? "gems" : "status");

  // Accounts Table (already scoped to activeGame + folderVal!)
  const tbody = document.getElementById("tsDetailBody");
  if (tbody && store.tsTableMode === "accounts") {
    let list = accounts.filter((a) => {
      if (store.tsHolderFilterIds && !store.tsHolderFilterIds.has(a.id)) return false;
      const ex = a.extra || {};
      if (isApl && store.tsRarityFilter) {
        const pool = store.gwTab === "gear" ? ex.gear || [] : store.gwTab === "pets" ? ex.pets || [] : ex.heroes || [];
        const hasR = pool.some((it) => it.rarity === store.tsRarityFilter);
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

    store.visibleAccountIdsByView.results = list.map((a) => Number(a.id));
    let accRowsHtml = "";
    if (!isApl) {
      const isChopRow = isChopTreeGame(activeGame);
      accRowsHtml =
        list.length === 0
          ? `<tr><td colspan="8" style="text-align:center;color:var(--muted);padding:24px;">Belum ada akun di ${escHtml(activeGame.name)}${q ? " yang cocok dengan filter" : ""}.</td></tr>`
          : list
              .map((a) => {
                const isSel = store.selectedAccountIds.has(Number(a.id));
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
                      <span class="muted-xs">${escHtml(a.group_name)}${store.isOwner && a.ram_mb > 0 ? ` · ${a.ram_mb.toFixed(1)} MB` : ""}</span>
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
                const isSel = store.selectedAccountIds.has(Number(a.id));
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
                      <span class="muted-xs">${escHtml(a.group_name)}${store.isOwner && a.ram_mb > 0 ? ` · ${a.ram_mb.toFixed(1)} MB` : ""}</span>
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
    hooks.syncBulkSelectionUI();
  }

  // Items Table (APL filtered by visibleTiers; Universal from uni.allItems)
  const itBody = document.getElementById("tsItemsTableBody");
  if (itBody && store.tsTableMode === "items") {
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
