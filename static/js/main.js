/**
 * NaathFarm Frontend Application Entrypoint (Native ES Modules).
 */
import { registerHooks } from "./state.js";
import { loadAplSpriteManifest } from "./games/apl.js";
import { bootstrapAuth, fetchAdminUsersAndKeys } from "./auth.js";
import { initEventListeners } from "./events.js";
import { registerWindowBindings } from "./bindings.js";
import { renderVault, restartAccount, startVaultFleet, stopAccount, syncBulkSelectionUI } from "./accounts.js";
import { renderTopBar } from "./dashboard.js";
import { switchMainView } from "./navigation.js";
import { renderProxies } from "./proxies.js";
import { syncGsVaultDropdown } from "./settings.js";
import { renderTrackStatsView, setTsSort, switchTsTableMode } from "./trackstats.js";
import { connectWS, refreshOnce, renderAll } from "./websocket.js";

function bootstrapApp() {
  // Wire cross-feature hooks once before UI boot (preserves acyclic module graph)
  registerHooks({
    connectWS,
    fetchAdminUsersAndKeys,
    refreshOnce,
    renderAll,
    renderProxies,
    renderTopBar,
    renderTrackStatsView,
    renderVault,
    restartAccount,
    setTsSort,
    startVaultFleet,
    stopAccount,
    switchMainView,
    switchTsTableMode,
    syncBulkSelectionUI,
    syncGsVaultDropdown,
  });

  // Expose inline HTML handler functions on window
  registerWindowBindings();

  // Attach deduplicated global DOM event listeners
  initEventListeners();

  // Load optional APL sprite manifest in background & start auth bootstrap
  loadAplSpriteManifest();
  bootstrapAuth();
}

if (document.readyState === "loading") {
  document.addEventListener("DOMContentLoaded", bootstrapApp, { once: true });
} else {
  bootstrapApp();
}
