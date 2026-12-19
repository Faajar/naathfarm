/**
 * NaathFarm Centralized Frontend State Store & Acyclic Hook Registry.
 * Eliminates loose global variables while allowing lower-layer modules
 * to invoke cross-feature renderers without circular ES module imports.
 */

export const ALL_TIERS = ["Divine", "Secret", "Mythic", "Legendary", "Epic", "Rare", "Uncommon", "Common"];
export const DEFAULT_TIERS = ["Divine", "Secret", "Mythic", "Legendary"];

export function loadVisibleTiers() {
  try {
    const raw = typeof localStorage !== "undefined" ? localStorage.getItem("nf_visible_tiers") : null;
    if (raw) {
      const arr = JSON.parse(raw);
      if (Array.isArray(arr) && arr.length > 0) {
        const valid = arr.filter((t) => ALL_TIERS.includes(t));
        if (valid.length > 0) return new Set(valid);
      }
    }
  } catch {
    // ignore storage errors in private/headless contexts
  }
  return new Set(DEFAULT_TIERS);
}

export const store = {
  // Core live snapshot & WebSocket
  state: null,
  ws: null,

  // Auth & Owner / Admin state
  isOwner: false,
  currentUser: null,
  authTab: "login",
  adminGames: [],
  adminUsers: [],
  adminKeys: [],

  // Navigation & selection scopes
  statusFilter: "all",
  resultsSubTab: "trackstats",
  selectedVaultId: null,
  selectedGameId: null,
  selectedScriptId: null,
  selectedProfileId: null,
  proxySubTab: "smart",
  accStatusFilter: "all",
  accIssueCodeFilter: null,
  vaultSelectedCountries: new Set(),

  // Console viewer
  activeConsoleAccountId: null,
  consolePollTimer: null,

  // Results / TrackStats & Game Windows state
  tsGainWin: "24h",
  gwTab: "heroes",
  uniTab: "overview",
  tsTableMode: "accounts",
  gwSelectedItem: null,
  uniSelectedItem: null,
  lastUniversalStats: null,
  _lastTsSchemaMode: null,
  tsRarityFilter: null,
  tsHolderFilterIds: null,
  lastScopedAccounts: [],
  lastScopedFolderLabel: "All Folders",
  lastScopedTrackStats: null,
  avgBreakdownMetric: "power",
  eqUsageSelection: null,
  visibleTiers: loadVisibleTiers(),
  aplSpriteManifest: { heroes: new Set(), gears: new Set(), pets: new Set(), loaded: false },
  liveGphTracker: new Map(),

  // DOM patch cache
  _htmlCache: {},

  // Accounts bulk selection & copy cookies modal
  copyCookieFormat: "usn_pw_cookie",
  copySelectedIds: new Set(),
  selectedAccountIds: new Set(),
  visibleAccountIdsByView: { overview: [], results: [], accounts: [] },
  lastClickedAccountByView: { overview: null, results: null, accounts: null },
  bulkActionRunning: false,

  // Game Settings & Owner inline scripts studio
  gsSection: "general",
  gsDraft: null,
  gsChangedOnly: false,
  gsSelectedVaultId: "",
  gsScriptEditorState: null,
  _lastGsQuickScriptKey: "",
  _lastGsChromeMode: null,

  // Auto-Trade hub & multi-banker lanes
  tradeFiltersByMode: {},
  tradeSelectedPlaceId: 127888232241302,
  tradeSelectedBankers: new Set(),
  tradeBankerMode: "panel",
  _tradeSelectSig: "",
  _tradeGameSig: "",
  _tradeScriptSig: "",
  _tradeBankerInitDone: false,

  // Billing, QRIS checkout & Owner order console
  billingSubTab: "shop",
  billingApplyMode: "auto",
  billingOrderFilter: "all",
  billingCalcTabs: 10,
  billingCalcDays: 7,
  billingData: null,
  _billingFetchInFlight: false,
  activeBillingOrder: null,
  billingPollTimer: null,
  billingCountdownTimer: null,
};

/**
 * Runtime callback registry populated once at startup in main.js.
 * Prevents circular imports between sibling feature modules.
 */
export const hooks = {};

export function registerHooks(map) {
  Object.assign(hooks, map);
}
