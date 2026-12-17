/**
 * TrackStats interactive modals: Average Breakdown, Equipped Usage, and Full Account Inventory.
 */

import { store } from "./state.js";
import { escHtml, fmtCompact, fmtNum, fmtUptime } from "./format.js";
import { ALL_TIERS, PCOIN_SVG, RARITY_COLOR, itemIcon, patchHtmlKeepScroll, rarClass, rarDot, renderAccStatusBadge, setTxt } from "./components.js";
import { getAccountGph, renderAplPillIcon, renderAplSprite, rpgEmblemSvg } from "./games/apl.js";
import { extractAccountUniversalHoldings, getAccountPlaytimeCoins, isChopTreeGame } from "./games/choptree.js";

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

