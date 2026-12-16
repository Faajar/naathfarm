/**
 * Live WebSocket state feed, full view render dispatcher, and manual state refresh.
 */

import { store } from "./state.js";
import { api } from "./api.js";
import { renderVault } from "./accounts.js";
import { renderAdminGames, renderOwnerUi, showAuthOverlay } from "./auth.js";
import { renderOverview, renderTopBar, syncDropdowns } from "./dashboard.js";
import { renderProfilesList, renderScriptsList } from "./owner_tools.js";
import { renderProxies } from "./proxies.js";
import { renderGameSettings } from "./settings.js";
import { renderTrackStatsView } from "./trackstats.js";
import { renderTradeView } from "./trade.js";

export function connectWS() {
  const proto = location.protocol === "https:" ? "wss:" : "ws:";
  store.ws = new WebSocket(`${proto}//${location.host}/ws`);
  const dot = document.getElementById("wsDot");
  const txt = document.getElementById("wsStatusText");

  store.ws.onopen = () => {
    dot.classList.add("online");
    if (txt) txt.textContent = "Live";
  };

  store.ws.onmessage = (ev) => {
    try {
      const next = JSON.parse(ev.data);
      const firstLoad = store.state === null;
      store.state = next;
      renderTopBar();
      if (firstLoad || document.getElementById("view-overview")?.classList.contains("active")) {
        renderOverview();
      }
      if (document.getElementById("view-trackstats")?.classList.contains("active")) {
        renderTrackStatsView();
      }
      if (firstLoad) {
        store.gsDraft = JSON.parse(JSON.stringify(store.state.game_settings || {}));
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

  store.ws.onclose = (ev) => {
    dot.classList.remove("online");
    if (ev.code === 4401 || ev.code === 4403) {
      showAuthOverlay(false);
      return;
    }
    if (txt) txt.textContent = "Menyambung ulang...";
    if (store.currentUser) setTimeout(connectWS, 2000);
  };
}

export function renderAll() {
  if (!store.state) return;
  if (!store.gsDraft && store.state.game_settings) {
    store.gsDraft = JSON.parse(JSON.stringify(store.state.game_settings));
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
  if (store.isOwner) renderAdminGames();
}

export async function refreshOnce() {
  store.state = await api("/api/state");
  if (store.state.user) {
    store.currentUser = store.state.user;
    store.isOwner = !!store.state.user.is_owner;
  }
  renderOwnerUi();
  renderAll();
}
