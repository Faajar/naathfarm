/**
 * Top status bar, Overview / Home dashboard, fleet matrix, and fleet lifecycle actions.
 */

import { store, hooks } from "./state.js";
import { api, showToast } from "./api.js";
import { escHtml, fmtCompact, fmtExpiry, fmtNum, fmtUptime } from "./format.js";
import { folderIconSvg, patchHtmlKeepScroll, renderAccStatusBadge, setTxt } from "./components.js";
import { getAccountGph, updateLiveGphTracker } from "./games/apl.js";

export function renderTopBar() {
  const h = store.state.host || { cpu_pct: 0, ram_used_gb: 0, ram_total_gb: 0 };
  const s = store.state.summary;
  const nodes = store.state.remote_nodes || [];

  if (store.state.user) {
    store.currentUser = store.state.user;
    store.isOwner = !!store.state.user.is_owner;
    document.body.classList.toggle("is-owner", store.isOwner);
  }

  const setTxt = (id, val) => {
    const el = document.getElementById(id);
    if (el) el.textContent = val;
  };

  setTxt("topRunningCnt", s.running);
  setTxt("topIssuesCnt", s.issues);
  const balTxt = "Rp " + Math.round(Number(store.currentUser?.balance_idr || 0)).toLocaleString("id-ID");
  setTxt("topBalanceVal", balTxt);
  setTxt("sbBalanceVal", balTxt);
  const topRes = document.getElementById("topResourcePill");
  if (topRes && store.isOwner) {
    patchHtmlKeepScroll(
      topRes,
      `<span>${s.total_tab_ram_mb || 0} MB</span><span class="divider">·</span><span>CPU ${h.cpu_pct || 0}%</span>`,
      "topResourcePill"
    );
  }

  // Sidebar pills, node dot, capacity meter, and folders list
  setTxt("navAccCount", s.total);
  setTxt("navTrackPill", s.running);
  setTxt("navProxyCount", (store.state.proxies || []).filter((p) => p.enabled).length);
  const trPill = document.getElementById("navTradePill");
  if (trPill) {
    const trActive = !!store.state?.trade?.active;
    trPill.classList.toggle("hidden", !trActive);
    if (trActive) {
      const done = store.state.trade.completed_count || 0;
      const tot = done + (store.state.trade.active_count || 0) + (store.state.trade.queued_count || 0);
      trPill.textContent = tot > 0 ? `${done}/${tot}` : "LIVE";
    }
  }

  const sbIss = document.getElementById("sbIssuesBadge");
  if (sbIss) {
    sbIss.textContent = s.issues;
    sbIss.classList.toggle("hidden", s.issues <= 0);
  }
  const billBadge = document.getElementById("navBillingBadge");
  if (billBadge) {
    const pend = store.isOwner ? Number(s.billing_pending_count || 0) : 0;
    billBadge.textContent = String(pend);
    billBadge.classList.toggle("hidden", pend <= 0);
  }
  const sbDot = document.getElementById("sbNodeDot");
  if (sbDot) sbDot.classList.toggle("online", nodes.length > 0);

  const maxTabs = store.isOwner ? 1200 : Number(store.currentUser?.max_tabs || 0);
  setTxt("sbTabsMeter", store.isOwner ? `${s.running} / ∞` : `${s.running} / ${maxTabs}`);
  const fill = document.getElementById("sbTabsFill");
  if (fill) {
    const pct = maxTabs > 0 ? Math.min(100, Math.max(s.running > 0 ? 3 : 0, (s.running / maxTabs) * 100)) : 0;
    fill.style.width = `${pct}%`;
  }
  setTxt(
    "sbResMeta",
    store.isOwner
      ? `${s.total_tab_ram_mb || 0} MB RAM · CPU ${h.cpu_pct || 0}%`
      : `${s.total} accounts · ${fmtExpiry(store.currentUser?.expires_at)}`
  );

  // Sidebar Folders
  const vaults = store.state.vaults || [];
  setTxt("sbFolderCount", vaults.length);
  const fList = document.getElementById("sbFoldersList");
  if (fList) {
    const fHtml =
      vaults.length > 0
        ? vaults
            .map(
              (v) => `
            <button class="ws-sb-folder-btn ${store.selectedVaultId === v.id ? "active" : ""}" onclick="jumpToVault(${v.id})" title="${escHtml(v.game_name)}">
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
  const ts = store.state.trackstats || {};
  setTxt("perfRunning", s.running);
  setTxt("perfTotalSub", `of ${s.total} accounts`);
  if (store.isOwner) {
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
  if (perfFeed && store.resultsSubTab === "performance") {
    const pfHtml =
      (store.state.events || []).length === 0
        ? `<div class="muted-xs">No recent activity.</div>`
        : store.state.events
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

export function syncDropdowns() {
  const profSelect = document.getElementById("launchProfileSelect");
  const prevProf = profSelect.value;
  const profOpts = store.state.profiles
    .map((p) => `<option value="${p.id}">${escHtml(p.name)} (Place ${p.place_id})</option>`)
    .join("");
  if (store._htmlCache["launchProfileSelect"] !== profOpts) {
    store._htmlCache["launchProfileSelect"] = profOpts;
    profSelect.innerHTML = profOpts;
    if (prevProf && store.state.profiles.some((p) => String(p.id) === prevProf)) {
      profSelect.value = prevProf;
    }
  }
  renderProfilePills();

  const grpSelect = document.getElementById("launchGroupSelect");
  const prevGrp = grpSelect.value || "ALL";
  const groups = [...new Set(store.state.accounts.map((a) => a.group_name))].sort();
  const grpOpts =
    `<option value="ALL">All Folders (${store.state.accounts.filter((a) => !a.is_spare).length})</option>` +
    groups.map((g) => `<option value="${escHtml(g)}">${escHtml(g)}</option>`).join("");
  if (store._htmlCache["launchGroupSelect"] !== grpOpts) {
    store._htmlCache["launchGroupSelect"] = grpOpts;
    grpSelect.innerHTML = grpOpts;
    if ([...grpSelect.options].some((o) => o.value === prevGrp)) {
      grpSelect.value = prevGrp;
    }
  }
  hooks.syncGsVaultDropdown();
}

export function renderProfilePills() {
  if (!store.state) return;
  const pid = Number(document.getElementById("launchProfileSelect").value);
  const p = store.state.profiles.find((x) => x.id === pid);
  const el = document.getElementById("activeProfilePills");
  if (!p) {
    patchHtmlKeepScroll(el, "", "activeProfilePills");
    return;
  }
  const pills = [];
  if (p.afk) pills.push(`<span class="flag-pill active">--afk (${p.afk_fps} FPS)</span>`);
  if (p.no_physics) pills.push(`<span class="flag-pill active">--no-physics</span>`);
  if (p.no_game_scripts) pills.push(`<span class="flag-pill active">Ultra-Low RAM</span>`);
  pills.push(`<span class="flag-pill">Lua ${p.lua_memory_mib} MiB</span>`);
  pills.push(`<span class="flag-pill">Stagger ${p.stagger_seconds}s</span>`);
  patchHtmlKeepScroll(el, pills.join(""), "activeProfilePills");
}

export function renderOverview() {
  if (!store.state) return;
  updateLiveGphTracker(store.state.accounts);
  const s = store.state.summary;
  const h = store.state.host || { cpu_pct: 0 };
  const sp = store.state.smartproxy || {};

  document.getElementById("kpiRunning").textContent = s.running;
  document.getElementById("kpiTotalSub").textContent = `of ${s.total} accounts`;
  document.getElementById("kpiWaiting").textContent = s.waiting;
  document.getElementById("kpiIssues").textContent = s.issues;
  document.getElementById("kpiSparesSub").textContent = `${s.spares_ready} spares ready`;
  const kpi4Lbl = document.getElementById("kpi4Label");
  if (store.isOwner) {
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
  if (store.state.accounts.length === 0) {
    patchHtmlKeepScroll(matrix, "", "dotMatrix");
    empty.classList.remove("hidden");
  } else {
    empty.classList.add("hidden");
    const matrixHtml = store.state.accounts
      .map(
        (a) =>
          `<div class="matrix-cell ${escHtml(a.status)}" data-id="${a.id}" onmouseenter="showMatrixTip(event, ${a.id})" onmouseleave="hideMatrixTip()" onclick="openConsoleModal(${a.id})"></div>`
      )
      .join("");
    patchHtmlKeepScroll(matrix, matrixHtml, "dotMatrix");
  }

  // Event Feed
  const feed = document.getElementById("eventFeed");
  const feedHtml =
    store.state.events.length === 0
      ? `<div class="muted-xs">Belum ada aktivitas.</div>`
      : store.state.events
          .slice(0, 25)
          .map(
            (ev) => `
      <div class="event-item ${escHtml(ev.level)}">
        <span class="event-time mono">${escHtml(ev.time_str)}</span>
        <span>${escHtml(ev.message)}</span>
      </div>`
          )
          .join("");
  patchHtmlKeepScroll(feed, feedHtml, "eventFeed");

  // TrackStats Table
  const query = (document.getElementById("tableSearch").value || "").toLowerCase().trim();
  const filtered = store.state.accounts.filter((a) => {
    if (store.statusFilter === "running" && a.status !== "running") return false;
    if (store.statusFilter === "waiting" && !["waiting", "joining"].includes(a.status)) return false;
    if (store.statusFilter === "issue" && a.status !== "issue") return false;
    if (store.statusFilter === "spare" && !a.is_spare) return false;
    if (query) {
      const hay = `${a.label} ${a.group_name} ${a.primary_metric} ${a.secondary_metric} ${a.activity} ${a.status}`.toLowerCase();
      if (!hay.includes(query)) return false;
    }
    return true;
  });

  store.visibleAccountIdsByView.overview = filtered.map((a) => Number(a.id));
  const tbody = document.getElementById("trackStatsBody");
  if (filtered.length === 0) {
    patchHtmlKeepScroll(
      tbody,
      `<tr><td colspan="10" style="text-align:center;color:var(--muted);padding:24px;">Tidak ada akun yang cocok dengan filter.</td></tr>`,
      "trackStatsBody"
    );
    hooks.syncBulkSelectionUI();
    return;
  }

  const overviewRowsHtml = filtered
    .map((a) => {
      const isSel = store.selectedAccountIds.has(Number(a.id));
      const spareTag = a.is_spare ? `<span class="spare-tag">SPARE</span>` : "";
      const demoTag = a.is_demo ? `<span class="demo-tag">DEMO</span>` : "";
      const gph = getAccountGph(a);

      return `
      <tr class="${isSel ? "nf-row-selected" : ""}">
        <td style="text-align:center;"><input type="checkbox" class="nf-sel-cb" ${isSel ? "checked" : ""} onclick="event.stopPropagation(); toggleAccountSelection('overview', ${a.id}, this.checked, event)" /></td>
        <td class="mono" style="font-weight:600;">${escHtml(a.label)}${spareTag}${demoTag}</td>
        <td style="color:var(--muted);">${escHtml(a.group_name)}</td>
        <td class="mono">
          <div>${escHtml(a.primary_metric)}</div>
          ${gph > 0 ? `<div style="font-size:11px;color:#34d399;font-weight:600;">⚡ +${fmtCompact(gph)}/h</div>` : ""}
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
  patchHtmlKeepScroll(tbody, overviewRowsHtml, "trackStatsBody");
  hooks.syncBulkSelectionUI();
}

export function showMatrixTip(ev, accountId) {
  const a = store.state?.accounts.find((x) => x.id === accountId);
  if (!a) return;
  const tip = document.getElementById("matrixTooltip");
  tip.innerHTML = `
    <div class="mono" style="font-weight:600;margin-bottom:4px;">${escHtml(a.label)} <span style="color:var(--cyan);">(${escHtml(a.status)})</span></div>
    <div class="muted-xs">${escHtml(a.primary_metric)} · ${escHtml(a.secondary_metric)}</div>
    <div class="muted-xs">Activity: ${escHtml(a.activity)}${store.isOwner && a.ram_mb > 0 ? ` · RAM: ${a.ram_mb} MB` : ""}</div>
    ${a.last_error ? `<div style="color:var(--red);font-size:11px;margin-top:4px;">${escHtml(a.last_error)}</div>` : ""}
  `;
  tip.style.left = `${Math.min(window.innerWidth - 270, ev.clientX + 14)}px`;
  tip.style.top = `${Math.max(10, ev.clientY - 24)}px`;
  tip.classList.remove("hidden");
}

export function hideMatrixTip() {
  document.getElementById("matrixTooltip").classList.add("hidden");
}

export async function startFleet(dryRun = false) {
  const profileId = Number(document.getElementById("launchProfileSelect").value);
  const groupName = document.getElementById("launchGroupSelect").value;
  const target = document.getElementById("launchTargetSelect").value || "auto";
  if (!profileId) return showToast("Pilih Launch Profile dulu.", true);

  // If all accounts in target group are demo accounts, run in dry_run mode
  const targetAccounts = store.state.accounts.filter(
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
    const skipNote = res.skipped_flagged > 0 ? ` · ${res.skipped_flagged} flagged dilewati` : "";
    showToast(`Menjalankan ${res.queued} tab ${dest} (stagger ${res.stagger_seconds}s${skipNote}).`);
  } catch (err) {
    showToast(err.message, true);
  }
}

export async function stopFleet() {
  try {
    await api("/api/fleet/stop", { method: "POST" });
    showToast("Semua tab dihentikan.");
  } catch (err) {
    showToast(err.message, true);
  }
}

export async function spawnDemoFleet() {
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

export async function clearDemoFleet() {
  try {
    const res = await api("/api/fleet/demo", { method: "DELETE" });
    showToast(`Menghapus ${res.removed} akun demo.`);
  } catch (err) {
    showToast(err.message, true);
  }
}

export async function runNaathBench() {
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

export async function downloadRove() {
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
