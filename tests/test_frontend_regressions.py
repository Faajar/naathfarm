"""TDD Regression Tests for QA-01 through QA-05 (from FUNCTIONAL_PARITY_REPORT.md).

Exercises actual frontend ES module rendering, modal handlers, Auto-Trade filter
defaults, keyboard shortcuts, and store initializers in Node v24 with a mock DOM
populated from real `static/index.html` IDs.
"""

from __future__ import annotations

from pathlib import Path
import subprocess
import unittest

ROOT_DIR = Path(__file__).resolve().parent.parent


def _run_node_esm(script: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["node", "--input-type=module", "-"],
        input=script,
        cwd=str(ROOT_DIR),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


MOCK_DOM_PREAMBLE = r"""
import fs from "node:fs";
import path from "node:path";
import assert from "node:assert/strict";
import { pathToFileURL } from "node:url";

const REPO = process.cwd();
const html = fs.readFileSync(path.join(REPO, "static/index.html"), "utf8");
const htmlIds = new Set([...html.matchAll(/\bid="([^"]+)"/g)].map((m) => m[1]));

class StubClassList {
  constructor(initial = []) { this._s = new Set(initial); }
  add(...c) { c.forEach((x) => this._s.add(x)); }
  remove(...c) { c.forEach((x) => this._s.delete(x)); }
  toggle(x, f) { if (f === undefined) { this._s.has(x) ? this._s.delete(x) : this._s.add(x); } else { f ? this._s.add(x) : this._s.delete(x); } }
  contains(x) { return this._s.has(x); }
}

class StubElement {
  constructor(id = "", initialClasses = []) {
    this.id = id;
    this.innerHTML = "";
    this.textContent = "";
    this.value = "";
    this.checked = false;
    this.disabled = false;
    this.style = {};
    this.dataset = {};
    this.classList = new StubClassList(initialClasses);
    this.scrollTop = 0;
    this.scrollLeft = 0;
    this.scrollHeight = 0;
    this.focused = false;
    this.selected = false;
    this.options = [];
    this.children = [];
  }
  addEventListener() {}
  removeEventListener() {}
  focus() { this.focused = true; }
  select() { this.selected = true; }
  click() {}
  querySelector() { return null; }
  querySelectorAll() { return []; }
  closest() { return null; }
  setAttribute() {}
  getAttribute() { return ""; }
  appendChild(c) { this.children.push(c); return c; }
}

const elMap = new Map();
for (const id of htmlIds) {
  const hiddenByDefault = id.endsWith("Modal") ? ["hidden"] : [];
  elMap.set(id, new StubElement(id, hiddenByDefault));
}

const docListeners = {};
globalThis.window = {
  addEventListener() {},
  scrollY: 0,
  scrollX: 0,
  scrollTo() {},
  isSecureContext: false,
  innerWidth: 1440,
};
globalThis.location = { protocol: "http:", host: "127.0.0.1:8080" };
globalThis.localStorage = {
  _m: new Map(),
  getItem(k) { return this._m.has(k) ? this._m.get(k) : null; },
  setItem(k, v) { this._m.set(k, String(v)); },
};
globalThis.document = {
  readyState: "complete",
  addEventListener(type, fn) { (docListeners[type] ||= []).push(fn); },
  getElementById(id) { return elMap.get(id) || null; },
  querySelector(sel) { return sel.startsWith("#") ? (elMap.get(sel.slice(1).split(" ")[0]) || null) : null; },
  querySelectorAll() { return []; },
  createElement(tag) { return new StubElement(tag); },
  body: new StubElement("body"),
};
globalThis.fetch = async () => ({
  ok: true,
  status: 200,
  json: async () => ({ authenticated: false, needs_setup: false }),
});
globalThis.WebSocket = class { constructor() {} close() {} };

const base = path.join(REPO, "static/js");
const imp = (rel) => import(pathToFileURL(path.join(base, rel)).href);

function seedSyntheticState(store) {
  store.isOwner = true;
  store.currentUser = { id: 1, username: "qa_owner", email: "qa@gmail.com", role: "owner", is_owner: true, max_tabs: 99999, expires_at: null, is_expired: false, is_banned: false };
  store.state = {
    user: store.currentUser,
    host: { cpu_pct: 12.5, ram_used_gb: 4.2, ram_total_gb: 16.0, ram_pct: 26.2, rove_installed: true, naath_installed: false },
    remote_nodes: [],
    summary: { total: 2, running: 2, waiting: 0, issues: 0, spares_ready: 0, total_tab_ram_mb: 110.0, avg_tab_ram_mb: 55.0 },
    trackstats: {
      accounts: 2, running: 2, total_gems: 50000, total_ore: 1000, total_kills: 200, total_battles: 50,
      total_power: 1200000, total_mythic_plus: 3, avg_story: 65, best_story: 65, avg_best_wave: 40,
      max_best_wave: 40, avg_level: 88, best_level: 88, gems_per_hour: 4500, best_gems_per_hour: 4500,
      gains: { "1h": { gems: 4500, story: 2, wave: 3, mythic: 1 }, "24h": { gems: 90000, story: 10, wave: 12, mythic: 3 } },
      heroes: [{ id: "hero:gojo", name: "Gojo", rarity: "Secret", kind: "Hero", total: 2, accounts: 1, holders: [1] }],
      heroes_held_total: 2,
      gear: [{ id: "gear:blade", name: "Shadow Blade", rarity: "Mythic", kind: "Gear", total: 1, accounts: 1, holders: [1] }],
      pets: [{ id: "pet:fox", name: "Nine Tails", rarity: "Legendary", kind: "Pet", total: 1, accounts: 1, holders: [1] }],
      currencies: [{ id: "currency:gems", name: "Gems", rarity: "No rarity", kind: "Currency", total: 50000, accounts: 1, holders: [1] }],
      rarity_dist: [{ rarity: "Secret", accounts: 1, pct: 50 }],
      all_items: [], items: [],
    },
    games: [
      { id: 1, slug: "animepixel", name: "Anime Pixel Legends", place_id: 127888232241302, accent: "#10b981", mode: "animepixel", enabled: true },
      { id: 2, slug: "chop-a-tree", name: "Chop a Tree and Grow an Egg", place_id: 86473586185495, accent: "#a855f7", mode: "universal", enabled: true },
    ],
    vaults: [
      { id: 1, name: "Main APL", game_id: 1, game_name: "Anime Pixel Legends", game_slug: "animepixel", game_mode: "animepixel", place_id: 127888232241302, color: "#10b981", proxy_mode: "smart", proxy_countries: [], script_id: 1, total_accounts: 1, running_accounts: 1, issue_accounts: 0 },
      { id: 2, name: "CHOP TREE", game_id: 2, game_name: "Chop a Tree and Grow an Egg", game_slug: "chop-a-tree", game_mode: "universal", place_id: 86473586185495, color: "#a855f7", proxy_mode: "countries", proxy_countries: ["SG"], script_id: null, total_accounts: 1, running_accounts: 1, issue_accounts: 0 },
    ],
    accounts: [
      {
        id: 1, label: "apl_bot_1", group_name: "Main APL", vault_id: 1, vault_name: "Main APL", game_id: 1, game_slug: "animepixel", game_name: "Anime Pixel Legends",
        status: "running", is_spare: false, is_demo: false, has_password: true, ram_mb: 55.0, cpu_pct: 1.2, uptime_sec: 1800, restarts: 0,
        primary_metric: "Gems: 50K", secondary_metric: "Wave 40", activity: "Story 65", last_error: "", issue_code: "", issue_label: "",
        extra: {
          gems: 50000, ore: 1000, power: 1200000, level: 88, story: 65, best_wave: 40, mythic_plus: 3, gems_per_hour: 4500,
          heroes: [{ id: "gojo", name: "Gojo", rarity: "Secret", count: 2, equipped: true }],
          gear: [{ id: "blade", name: "Shadow Blade", rarity: "Mythic", count: 1, equipped: true }],
          pets: [{ id: "fox", name: "Nine Tails", rarity: "Legendary", count: 1 }],
          equipped_heroes: [{ id: "gojo", name: "Gojo", rarity: "Secret" }],
          equipped_gear: [{ id: "blade", name: "Shadow Blade", rarity: "Mythic" }],
          items: { Gems: 50000 },
        },
      },
      {
        id: 2, label: "chop_bot_1", group_name: "CHOP TREE", vault_id: 2, vault_name: "CHOP TREE", game_id: 2, game_slug: "chop-a-tree", game_name: "Chop a Tree and Grow an Egg",
        status: "running", is_spare: false, is_demo: false, has_password: false, ram_mb: 55.0, cpu_pct: 0.8, uptime_sec: 3600, restarts: 0,
        primary_metric: "Playtime Coins: 12.5K", secondary_metric: "Eggs: 3", activity: "Chopping", last_error: "", issue_code: "", issue_label: "",
        extra: { playtime_coins: 12500, eggs: [{ name: "Dragon Egg", rarity: "Secret", count: 2 }], items: { Wood: 500 } },
      },
    ],
    scripts: [{ id: 1, name: "APL Kaitun", description: "Main", code: "print('hi')", updated_at: 1700000000 }],
    profiles: [{ id: 1, name: "Ultra-Light AFK", place_id: 127888232241302, script_id: 1, session_seconds: 86400, afk: true, afk_fps: 2, no_physics: true, no_game_scripts: false, lua_memory_mib: 64, stagger_seconds: 2.0, auto_restart: true, auto_swap: true, use_tmpfs: true }],
    proxies: [],
    smartproxy: {
      bridge_port: 10888, smart_count: 0, smart_enabled: 0, custom_count: 0, healthy_count: 1, accounts_assigned: 2, total_bytes: 0,
      urnetwork_connected: false, urnetwork_meta: {}, countries: [],
      gateway: { configured: true, provider_name: "Flame", display_host: "p:1080", default_country: "ID", session_ttl_min: 1440, quota_gb: 5, bytes_used: 0, used_gb: 0, left_gb: 5, cost_per_gb: 0.5, last_ping_ms: 40, last_exit_ip: "1.2.3.4", last_country: "ID" },
      premium: { configured: false, provider_name: "Not configured", display_host: "", default_country: "SG", session_ttl_min: 60, quota_gb: 0, bytes_used: 0, used_gb: 0, left_gb: 0, cost_per_gb: 0.7, depletion_mode: "fallback_standard", last_ping_ms: 0, last_exit_ip: "", last_country: "", accounts_total: 0, accounts_running: 0 },
    },
    game_settings: { features: { autoStory: true }, options: { mode: "Auto Balanced" }, tuning: { storyTargetStage: 65 } },
    vault_game_settings: {},
    game_settings_defaults: { features: { autoStory: true }, options: { mode: "Auto Balanced" }, tuning: { storyTargetStage: 65 } },
    trade: { active: false, status: "idle", logs: [], receivers: [], installed_places: [127888232241302, 86473586185495] },
    events: [{ ts: "12:00:00", level: "info", message: "Booted QA test" }],
  };
  store.gsDraft = JSON.parse(JSON.stringify(store.state.game_settings));
}
"""


class FrontendRegressionTests(unittest.TestCase):
    def test_qa01_p0_live_gph_tracker_map_and_core_renderers(self) -> None:
        """QA-01 (P0): store.liveGphTracker must be a Map and renderOverview/renderTrackStatsView/renderAll must succeed."""
        script = MOCK_DOM_PREAMBLE + r"""
await imp("main.js");
const { store } = await imp("state.js");
const dashboard = await imp("dashboard.js");
const trackstats = await imp("trackstats.js");
const ws = await imp("websocket.js");

assert.ok(store.liveGphTracker instanceof Map, "store.liveGphTracker must be a Map");
seedSyntheticState(store);

dashboard.renderOverview();
store.selectedGameId = 1;
trackstats.renderTrackStatsView();
store.selectedGameId = 2;
trackstats.renderTrackStatsView();
ws.renderAll();
"""
        proc = _run_node_esm(script)
        self.assertEqual(proc.returncode, 0, f"QA-01 failed:\n{proc.stderr}")

    def test_qa02_p1_trackstats_modals_render_without_reference_error(self) -> None:
        """QA-02 (P1): Average Breakdown, Equipped Usage, and Account Inventory modals must render cleanly."""
        script = MOCK_DOM_PREAMBLE + r"""
await imp("main.js");
const { store } = await imp("state.js");
const trackstats = await imp("trackstats.js");
const modals = await imp("trackstats_modals.js");

seedSyntheticState(store);
store.selectedGameId = 1;
trackstats.renderTrackStatsView();

// 1. Average Breakdown Modal (exercises patchHtmlKeepScroll)
modals.openAvgBreakdownModal("power");
assert.ok(elMap.get("avgModalBody").innerHTML.includes("apl_bot_1"), "avgBreakdownModal should render account row");

// 2. Equipped Usage Modal (exercises patchHtmlKeepScroll)
modals.openEquippedUsageModal("hero", "gojo");
assert.ok(elMap.get("eqUsageBody").innerHTML.includes("apl_bot_1"), "equippedUsageModal should render hero holder");

// 3. Account Inventory Modal for APL (exercises renderAplPillIcon & ALL_TIERS)
modals.openInvModal(1);
assert.ok(elMap.get("invModalBody").innerHTML.includes("Gojo"), "invModal should render APL hero");

// 4. Account Inventory Modal for Chop a Tree
modals.openInvModal(2);
assert.ok(elMap.get("invModalBody").innerHTML.includes("Dragon Egg"), "invModal should render ChopTree egg");
"""
        proc = _run_node_esm(script)
        self.assertEqual(proc.returncode, 0, f"QA-02 failed:\n{proc.stderr}")

    def test_qa03_p1_trade_filters_prepopulated_with_baseline_defaults(self) -> None:
        """QA-03 (P1): store.tradeFiltersByMode must default to TRADE_FILTER_DEFS_BY_MODE values."""
        script = MOCK_DOM_PREAMBLE + r"""
await imp("main.js");
const { store } = await imp("state.js");
const trade = await imp("trade.js");

assert.ok(store.tradeFiltersByMode.animepixel, "animepixel defaults must be initialized");
assert.ok(store.tradeFiltersByMode.choptree, "choptree defaults must be initialized");
assert.ok(store.tradeFiltersByMode.universal, "universal defaults must be initialized");
assert.equal(store.tradeFiltersByMode.animepixel.secret_units, true);
assert.equal(store.tradeFiltersByMode.animepixel.mythic_units, false);
assert.equal(store.tradeFiltersByMode.choptree.timepoints, true);
assert.equal(store.tradeFiltersByMode.choptree.chocolate, true);
assert.equal(store.tradeFiltersByMode.choptree.eggs, true);
assert.equal(store.tradeFiltersByMode.choptree.pets, true);
assert.equal(store.tradeFiltersByMode.choptree.all_fruits, false);
assert.equal(store.tradeFiltersByMode.universal.pets, true);

seedSyntheticState(store);
trade.renderTradeFilterChips();
assert.ok(elMap.get("tradeFilterChips").innerHTML.includes("gs-chip active"), "Default active filter chips must render active");

// Switch Auto-Trade view to Chop a Tree and verify built-in trade script ready & real filter chips
store.tradeSelectedPlaceId = 86473586185495;
trade.renderTradeView();
assert.ok(elMap.get("tradeFilterChips").innerHTML.includes("Playtime Coins (P)"), "ChopTree trade chips must include Playtime Coins (P)");
assert.ok(elMap.get("tradeFilterChips").innerHTML.includes("Chocolate"), "ChopTree trade chips must include Chocolate");
assert.equal(elMap.get("tradeScriptNotice").classList.contains("hidden"), true, "Built-in ChopTree trade scripts must hide missing-script warning");
"""
        proc = _run_node_esm(script)
        self.assertEqual(proc.returncode, 0, f"QA-03 failed:\n{proc.stderr}")

    def test_qa04_p2_ctrl_k_focuses_sidebar_jump_input(self) -> None:
        """QA-04 (P2): Ctrl+K shortcut must focus and select #sidebarJumpInput."""
        script = MOCK_DOM_PREAMBLE + r"""
await imp("main.js");
const jumpEl = elMap.get("sidebarJumpInput");
assert.ok(jumpEl, "#sidebarJumpInput must exist in static/index.html");
assert.equal(jumpEl.focused, false);

let prevented = false;
for (const fn of (docListeners.keydown || [])) {
  fn({ ctrlKey: true, metaKey: false, key: "k", preventDefault() { prevented = true; } });
}
assert.equal(prevented, true, "Ctrl+K must preventDefault()");
assert.equal(jumpEl.focused, true, "Ctrl+K must focus #sidebarJumpInput");
assert.equal(jumpEl.selected, true, "Ctrl+K must select #sidebarJumpInput");
"""
        proc = _run_node_esm(script)
        self.assertEqual(proc.returncode, 0, f"QA-04 failed:\n{proc.stderr}")

    def test_qa05_p3_store_defaults_match_main_baseline(self) -> None:
        """QA-05 (P3): Remaining store initializers must match main:static/app.js baseline defaults."""
        script = MOCK_DOM_PREAMBLE + r"""
await imp("main.js");
const { store } = await imp("state.js");

assert.equal(store.copyCookieFormat, "usn_pw_cookie");
assert.equal(store.tradeBankerMode, "panel");
assert.equal(store.tradeSelectedPlaceId, 127888232241302);
assert.ok(Array.isArray(store.visibleAccountIdsByView.results), "visibleAccountIdsByView.results must be array");
assert.equal(store.lastClickedAccountByView.results, null, "lastClickedAccountByView.results must start null");
"""
        proc = _run_node_esm(script)
        self.assertEqual(proc.returncode, 0, f"QA-05 failed:\n{proc.stderr}")

    def test_full_frontend_views_and_tabs_render_smoke(self) -> None:
        """Smoke-render every main view, sub-tab, modal, and game mode with synthetic Owner & Member states."""
        script = MOCK_DOM_PREAMBLE + r"""
await imp("main.js");
const { store } = await imp("state.js");
const auth = await imp("auth.js");
const dashboard = await imp("dashboard.js");
const trackstats = await imp("trackstats.js");
const modals = await imp("trackstats_modals.js");
const accounts = await imp("accounts.js");
const settings = await imp("settings.js");
const proxies = await imp("proxies.js");
const trade = await imp("trade.js");
const ownerTools = await imp("owner_tools.js");
const ws = await imp("websocket.js");

seedSyntheticState(store);
store.adminGames = store.state.games;
store.adminUsers = [{ id: 1, username: "qa_owner", email: "qa@gmail.com", role: "owner", is_owner: true, max_tabs: 99999, expires_at: null, is_expired: false, is_banned: false, vault_count: 2, total_accounts: 2, active_tabs: 2 }];
store.adminKeys = [{ id: 1, code: "NF-7D-50T-ABC123", tabs: 50, duration_days: 7, note: "qa", redeemed_by: null, redeemed_by_username: null }];

auth.renderOwnerUi();
auth.renderAdminUsers();
auth.renderAdminGames();
dashboard.renderTopBar();
dashboard.syncDropdowns();
dashboard.renderOverview();

for (const gwTab of ["heroes", "bag", "pets", "progress"]) {
  store.selectedGameId = 1;
  store.gwTab = gwTab;
  trackstats.renderTrackStatsView();
}
store.tsTableMode = "items";
trackstats.renderTrackStatsView();
store.tsTableMode = "accounts";

for (const uniTab of ["overview", "eggs", "items", "resources"]) {
  store.selectedGameId = 2;
  store.uniTab = uniTab;
  trackstats.renderTrackStatsView();
}

accounts.renderVault();
accounts.openCopyCookiesModal();
accounts.openVaultModal(1);
store.gsSection = "general";
settings.renderGameSettings();
store.gsSection = "owner_scripts";
settings.renderGameSettings();
settings.applyGsPreset("none");
settings.applyGsPreset("kaitun_v2");
store.proxySubTab = "smart";
proxies.renderProxies();
store.proxySubTab = "custom";
proxies.renderProxies();
trade.renderTradeView();
ownerTools.renderScriptsList();
ownerTools.renderProfilesList();
ws.renderAll();

store.selectedGameId = 1;
trackstats.renderTrackStatsView();
modals.openAvgBreakdownModal("power");
modals.openEquippedUsageModal("hero", "gojo");
modals.openInvModal(1);
modals.openInvModal(2);
"""
        proc = _run_node_esm(script)
        self.assertEqual(proc.returncode, 0, f"Full frontend render smoke failed:\n{proc.stderr}")

    def test_choptree_game_settings_switching_and_presets(self) -> None:
        """Selecting a Chop a Tree folder must switch Game Settings presets, nav sections, and schema cleanly."""
        script = MOCK_DOM_PREAMBLE + r"""
await imp("main.js");
const { store } = await imp("state.js");
const settings = await imp("settings.js");

seedSyntheticState(store);

// 1. Global / APL folder shows APL presets & sections
settings.selectGsVault("");
assert.equal(settings.getGsGameMode(), "apl");
assert.ok(elMap.get("gsPresetsBar").innerHTML.includes("kaitun_v2"), "APL presets bar should include kaitun_v2");
assert.ok(elMap.get("gsNav").innerHTML.includes("Story &amp; Wave"), "APL nav should include Story & Wave");
assert.ok(elMap.get("gsBody").innerHTML.includes("Wave Reset Cap"), "APL general body should render APL fields");

// 2. Switching to Chop a Tree folder (#2) switches presets, nav, game tag, and schema
settings.selectGsVault("2");
assert.equal(settings.getGsGameMode(), "choptree");
assert.equal(store.gsSection, "ct_general");
assert.equal(elMap.get("gsGameTag").textContent, "Chop a Tree and Grow an Egg");
assert.equal(elMap.get("gsGameTag").classList.contains("choptree"), true);
assert.ok(elMap.get("gsPresetsBar").innerHTML.includes("ct_afk_light"), "ChopTree presets should include ct_afk_light");
assert.ok(elMap.get("gsPresetsBar").innerHTML.includes("ct_full_track"), "ChopTree presets should include ct_full_track");
assert.ok(elMap.get("gsPresetsBar").innerHTML.includes("ct_afk_claims"), "ChopTree presets should include ct_afk_claims");
assert.ok(elMap.get("gsPresetsBar").innerHTML.includes("ct_autofarm"), "ChopTree presets should include ct_autofarm");
assert.ok(!elMap.get("gsPresetsBar").innerHTML.includes("kaitun_v2"), "ChopTree presets must not show APL kaitun_v2");
assert.ok(elMap.get("gsNav").innerHTML.includes("Auto-Farm &amp; Claims"), "ChopTree nav should include Auto-Farm & Claims");
assert.ok(elMap.get("gsNav").innerHTML.includes("Playtime &amp; Alerts"), "ChopTree nav should include Playtime & Alerts");
assert.ok(elMap.get("gsNav").innerHTML.includes("Eggs, Pets &amp; Tools"), "ChopTree nav should include Eggs, Pets & Tools");
assert.ok(elMap.get("gsNav").innerHTML.includes('id="gsNavScripts"'), "Owner Scripts nav entry must stay preserved");
assert.ok(!elMap.get("gsNav").innerHTML.includes("Story &amp; Wave"), "ChopTree nav must not show APL Story & Wave");
assert.equal(settings.isGsDirty(), false, "Clean ChopTree folder inheriting Global should not show unsaved dirty state");
assert.equal(settings.detectActiveGsPreset(), "ct_full_track", "Default ChopTree settings should detect ct_full_track");
assert.ok(elMap.get("gsBody").innerHTML.includes("Primary Metric Display"), "ChopTree general section must render Primary Metric Display");

// 3. Apply ChopTree presets & verify Auto-Farm, Playtime, and Inventory sections
settings.applyGsPreset("ct_afk_claims");
assert.equal(store.gsDraft.options.mode, "ChopTree AFK + Claims");
assert.equal(store.gsDraft.features.ctAutoDaily, true);
assert.equal(store.gsDraft.features.ctAutoFreeGift, true);
assert.equal(store.gsDraft.features.ctAutoChop, false);
assert.equal(store.gsDraft.features.ctAutoBuyAxe, false);
assert.equal(settings.detectActiveGsPreset(), "ct_afk_claims");

settings.applyGsPreset("ct_tutorial_afk");
assert.equal(store.gsDraft.options.mode, "ChopTree Tutorial + AFK");
assert.equal(store.gsDraft.features.ctAutoTutorial, true, "Tutorial + AFK preset must enable Walk-Only Auto-Tutorial");
assert.equal(store.gsDraft.features.ctAutoChop, false);
assert.equal(store.gsDraft.features.ctAutoDaily, true);
assert.equal(settings.detectActiveGsPreset(), "ct_tutorial_afk");

settings.applyGsPreset("ct_autofarm");
assert.equal(store.gsDraft.options.mode, "ChopTree Auto-Farm");
assert.equal(store.gsDraft.options.ctFruitPriority, "Mutated First -> Best Fruit");
assert.equal(store.gsDraft.features.ctAutoTutorial, false, "Auto-Tutorial stays off in Active Auto-Farm preset");
assert.equal(store.gsDraft.features.ctAutoChop, true, "Active Auto-Farm preset must enable Walk-Only Auto-Chop");
assert.equal(store.gsDraft.features.ctAutoCollectMutated, true, "Active Auto-Farm must enable Walk-Only Mutated Fruit pickup");
assert.equal(store.gsDraft.features.ctAutoCollectBestFruit, true, "Active Auto-Farm must enable Walk-Only Best Fruit pickup");
assert.equal(store.gsDraft.features.ctKeepMutatedFruits, true, "Active Auto-Farm must protect mutated fruits from Auto-Feed");
assert.equal(store.gsDraft.features.ctAutoFeedIncubator, true);
assert.equal(store.gsDraft.features.ctAutoHatchEggs, true);
assert.equal(store.gsDraft.features.ctAutoTrain, false);
assert.equal(store.gsDraft.features.ctAutoBuyMounts, true);
assert.equal(store.gsDraft.features.ctAutoBuyAxe, false, "Active Auto-Farm must keep TimePoints Axe spend opt-in");
assert.equal(settings.detectActiveGsPreset(), "ct_autofarm");

settings.switchGsSection("ct_automation");
assert.ok(elMap.get("gsBody").innerHTML.includes("Auto-Collect Mutated Fruits"), "ct_automation must render Walk-Only Auto-Collect Mutated Fruits toggle");
assert.ok(elMap.get("gsBody").innerHTML.includes("Auto-Collect Best Fruit"), "ct_automation must render Walk-Only Auto-Collect Best Fruit toggle");
assert.ok(elMap.get("gsBody").innerHTML.includes("Fruit &amp; Tree Priority"), "ct_automation must render Fruit & Tree Priority dropdown");
assert.ok(elMap.get("gsBody").innerHTML.includes("Protect Mutated Fruits from Auto-Feed"), "ct_automation must render Mutated Fruit feed guard");
assert.ok(elMap.get("gsBody").innerHTML.includes("Auto-Chop Trees"), "ct_automation must render Walk-Only Auto-Chop toggle");
assert.ok(elMap.get("gsBody").innerHTML.includes("Auto-Hatch Ready Pen Eggs"), "ct_automation must render Walk-Only Auto-Hatch Eggs toggle");
assert.ok(elMap.get("gsBody").innerHTML.includes("Auto-Train Force on Training Pad"), "ct_automation must render Walk-Only Auto-Train toggle");
assert.ok(elMap.get("gsBody").innerHTML.includes("Custom WalkSpeed"), "ct_automation must render Custom WalkSpeed tuning input");
assert.equal(store.gsDraft.tuning.ctWalkSpeed, 0, "Presets must keep experimental Custom WalkSpeed at 0 (Safe Game Default)");
assert.ok(elMap.get("gsBody").innerHTML.includes("Auto Upgrade Training Log"), "ct_automation must render Auto Upgrade Training Log toggle");
assert.ok(elMap.get("gsBody").innerHTML.includes("TimePoints Reserve (P)"), "ct_automation must render TimePoints Reserve");

settings.applyGsPreset("ct_afk_light");
assert.equal(store.gsDraft.options.mode, "ChopTree AFK Light");
assert.equal(store.gsDraft.options.ctPrimaryMetric, "Playtime Coins (P)");
assert.equal(store.gsDraft.features.ctTrackEggsAndPets, false);
assert.equal(store.gsDraft.features.ctAutoChop, false);
assert.equal(store.gsDraft.tuning.ctReportIntervalSec, 15);
assert.equal(settings.detectActiveGsPreset(), "ct_afk_light");
assert.equal(settings.isGsDirty(), true);

settings.switchGsSection("ct_playtime");
assert.ok(elMap.get("gsBody").innerHTML.includes("Target Milestone (P)"), "ct_playtime must render Target Milestone");
assert.ok(elMap.get("gsBody").innerHTML.includes("Stall Activity Alert"), "ct_playtime must render Stall Alert");

settings.switchGsSection("ct_inventory");
assert.ok(elMap.get("gsBody").innerHTML.includes("Track Pen Eggs, Pets &amp; Mounts"), "ct_inventory must render Pen Eggs/Pets toggle");

// 4. Apply No Preset / Script in ChopTree mode clears all ct* and APL farm toggles
settings.applyGsPreset("none");
assert.equal(store.gsDraft.options.mode, "No Script (AFK Only)");
assert.equal(store.gsDraft.features.ctTrackTimePoints, false);
assert.equal(store.gsDraft.features.ctTrackCashAndForce, false);
assert.equal(store.gsDraft.features.ctTrackEggsAndPets, false);
assert.equal(store.gsDraft.features.ctTrackBackpackTools, false);
assert.equal(store.gsDraft.features.ctStallAlert, false);
assert.equal(store.gsDraft.features.ctAutoDaily, false);
assert.equal(store.gsDraft.features.ctAutoChop, false);
assert.equal(store.gsDraft.features.ctAutoCollectMutated, false);
assert.equal(store.gsDraft.features.ctAutoCollectBestFruit, false);
assert.equal(store.gsDraft.features.ctAutoCollectFruits, false);
assert.equal(store.gsDraft.features.ctAutoFeedIncubator, false);
assert.equal(store.gsDraft.features.ctAutoHatchEggs, false);
assert.equal(store.gsDraft.features.ctAutoTrain, false);
assert.equal(store.gsDraft.features.ctAutoUpgradeTrain, false);
assert.equal(store.gsDraft.features.ctAutoBuyAxe, false);
assert.equal(store.gsDraft.features.autoStory, false);
assert.equal(settings.detectActiveGsPreset(), "none");

// 5. Owner Scripts section persists when switching folders across games
settings.switchGsSection("scripts");
assert.equal(store.gsSection, "scripts");
settings.selectGsVault("1");
assert.equal(settings.getGsGameMode(), "apl");
assert.equal(store.gsSection, "scripts", "Owner scripts section should stay active across folder switch");

// 6. Switching from ChopTree section back to APL folder resets section cleanly to APL general
settings.selectGsVault("2");
settings.switchGsSection("ct_playtime");
settings.selectGsVault("1");
assert.equal(store.gsSection, "general");
assert.ok(elMap.get("gsPresetsBar").innerHTML.includes("kaitun_v2"));
assert.ok(elMap.get("gsBody").innerHTML.includes("Wave Reset Cap"));

// 7. Live WebSocket ticks must NOT clobber #gsBody DOM (keeps open <select> dropdowns stable!)
const gsBodyEl = elMap.get("gsBody");
const prevHtml = gsBodyEl.innerHTML;
gsBodyEl._innerHtmlWrites = 0;
const origDesc = Object.getOwnPropertyDescriptor(gsBodyEl, "innerHTML");
let rawHtmlVal = prevHtml;
Object.defineProperty(gsBodyEl, "innerHTML", {
  configurable: true,
  get() { return rawHtmlVal; },
  set(v) { gsBodyEl._innerHtmlWrites += 1; rawHtmlVal = String(v); },
});
settings.renderGameSettings();
settings.renderGameSettings();
assert.equal(gsBodyEl._innerHtmlWrites, 0, "Repeated WS ticks with unchanged settings must not rewrite #gsBody.innerHTML");
settings.setGsField("options", "mode", "Endgame Farm", true);
assert.equal(gsBodyEl._innerHtmlWrites, 1, "Explicit field change must update #gsBody.innerHTML once");
if (origDesc) Object.defineProperty(gsBodyEl, "innerHTML", origDesc);
"""
        proc = _run_node_esm(script)
        self.assertEqual(proc.returncode, 0, f"ChopTree Game Settings test failed:\n{proc.stderr}")


if __name__ == "__main__":
    unittest.main()
