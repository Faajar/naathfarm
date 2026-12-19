/**
 * Main view routing, breadcrumbs, folder/game selection, and sidebar quick-jump helpers.
 */

import { store, hooks } from "./state.js";
import { showToast } from "./api.js";
import { escHtml } from "./format.js";
import { isChopTreeGame } from "./games/choptree.js";

export const VIEW_BREADCRUMBS = {
  overview: ["Home", "Fleet"],
  trackstats: ["Results", "Track stats"],
  gamesettings: ["Settings", "Game Settings"],
  accounts: ["Workspace", "Accounts"],
  proxies: ["Network", "Proxies"],
  trade: ["Automation", "Auto-Trade"],
  billing: ["Account", "Top-Up & Plans"],
  scripts: ["Owner", "Scripts"],
  profiles: ["Owner", "Profiles"],
  "admin-games": ["Owner", "Game Catalog"],
  "admin-users": ["Owner", "Users"],
};

export function switchMainView(viewName) {
  const btn = document.querySelector(`.nav-tab[data-view="${viewName}"]`);
  if (btn) btn.click();
}

export function updateBreadcrumb(viewName) {
  const el = document.getElementById("topBreadcrumb");
  if (!el) return;
  let [root, cur] = VIEW_BREADCRUMBS[viewName] || ["NaathFarm", viewName];
  if (viewName === "trackstats" && store.resultsSubTab === "performance") {
    cur = "Performance";
  }
  el.innerHTML = `<span class="ws-bc-root">${escHtml(root)}</span><span class="ws-bc-sep">›</span><strong class="ws-bc-cur">${escHtml(cur)}</strong>`;
}

export function switchResultsSub(sub) {
  store.resultsSubTab = sub;
  document.getElementById("btnResPerf")?.classList.toggle("active", sub === "performance");
  document.getElementById("btnResTrack")?.classList.toggle("active", sub === "trackstats");
  document.getElementById("resSubPerf")?.classList.toggle("hidden", sub !== "performance");
  document.getElementById("resSubTrack")?.classList.toggle("hidden", sub !== "trackstats");
  updateBreadcrumb("trackstats");
  hooks.renderTrackStatsView();
}

export function jumpToVault(vaultId) {
  store.selectedVaultId = vaultId;
  switchMainView("accounts");
  hooks.renderVault();
}

export function selectGameTrack(gameId) {
  store.selectedGameId = gameId;
  store.tsHolderFilterIds = null;
  store.tsRarityFilter = null;
  store.gwSelectedItem = null;
  store.uniSelectedItem = null;
  delete store._htmlCache["gwBody"];
  delete store._htmlCache["uniPanelBody"];
  hooks.renderTrackStatsView();
}

export function onUniKpi2Click() {
  const games = store.state?.games || [];
  const activeGame = games.find((g) => g.id === store.selectedGameId) || games[0];
  hooks.setTsSort(isChopTreeGame(activeGame) ? "playtime" : "primary");
}

export function onUniKpi3Click() {
  const games = store.state?.games || [];
  const activeGame = games.find((g) => g.id === store.selectedGameId) || games[0];
  if (isChopTreeGame(activeGame)) hooks.setTsSort("primary");
  else switchUniTab("eggs");
}

export function switchUniTab(tab) {
  store.uniTab = tab;
  delete store._htmlCache["uniPanelBody"];
  document.querySelectorAll("#uniTabBar .uni-tab-btn").forEach((b) => {
    b.classList.toggle("active", b.dataset.unitab === tab);
  });
  hooks.renderTrackStatsView();
}

export function filterAccountsByUniItem(itemId, itemKind = null) {
  const pool = store.lastUniversalStats?.allItems || [];
  const found =
    (itemKind ? pool.find((x) => x.id === itemId && x.kind === itemKind) : null) ||
    pool.find((x) => x.id === itemId);
  if (!found) return;
  store.uniSelectedItem = found;
  store.gwSelectedItem = null;
  store.tsHolderFilterIds = new Set(found.holders || []);
  store.tsRarityFilter = null;
  hooks.switchTsTableMode("accounts");
  document.getElementById("tsTableSection")?.scrollIntoView({ behavior: "smooth" });
}

export function startSelectedGameFolder() {
  const folderVal = document.getElementById("tsFolderFilter")?.value || "ALL";
  const games = store.state?.games || [];
  const activeGame = games.find((g) => g.id === store.selectedGameId) || games[0];
  const gameVaults = (store.state?.vaults || []).filter((v) => activeGame && v.game_id === activeGame.id);
  const target =
    folderVal !== "ALL"
      ? gameVaults.find((v) => String(v.id) === String(folderVal))
      : gameVaults[0];
  if (!target) return showToast("Belum ada folder untuk game ini.", true);
  hooks.startVaultFleet(target.id);
}

export function handleSidebarPrimaryCta() {
  switchMainView("overview");
}

export function handleSidebarJump(raw) {
  const q = (raw || "").toLowerCase().trim();
  if (!q) return;
  if (q.includes("home") || q.includes("fleet")) switchMainView("overview");
  else if (q.includes("perf")) { switchMainView("trackstats"); switchResultsSub("performance"); }
  else if (q.includes("track") || q.includes("hero") || q.includes("bag") || q.includes("result")) { switchMainView("trackstats"); switchResultsSub("trackstats"); }
  else if (q.includes("set")) switchMainView("gamesettings");
  else if (q.includes("acc") || q.includes("fold") || q.includes("cook")) switchMainView("accounts");
  else if (q.includes("prox")) switchMainView("proxies");
  else if (q.includes("trad")) switchMainView("trade");
  else if (q.includes("bill") || q.includes("top") || q.includes("bayar") || q.includes("qris") || q.includes("plan")) switchMainView("billing");
  else if (store.isOwner && q.includes("scr")) switchMainView("scripts");
  else if (store.isOwner && q.includes("prof")) switchMainView("profiles");
}
