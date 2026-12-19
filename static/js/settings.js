/**
 * Game Settings schema, presets, per-folder overrides, live hot-reload, and Owner Scripts Studio.
 */

import { store, hooks } from "./state.js";
import { api, copyTextToClipboard, showToast } from "./api.js";
import { escHtml } from "./format.js";
import { patchHtmlKeepScroll, setTxt } from "./components.js";
import { isChopTreeGame } from "./games/choptree.js";

import {
  GS_CLIENT_FALLBACK_DEFAULTS,
  GS_NAV_SECTIONS,
  GS_PRESETS,
  GS_PRESETS_CHOPTREE,
  GS_PRESET_BAR_ITEMS,
  GS_SCHEMA,
  GS_SCHEMA_CHOPTREE,
} from "./settings_schema.js";
export {
  GS_CLIENT_FALLBACK_DEFAULTS,
  GS_NAV_SECTIONS,
  GS_PRESETS,
  GS_PRESETS_CHOPTREE,
  GS_PRESET_BAR_ITEMS,
  GS_SCHEMA,
  GS_SCHEMA_CHOPTREE,
};

export function getGsGameMode() {
  if (!store.isOwner) return "apl";
  const vaults = store.state?.vaults || [];
  const v = store.gsSelectedVaultId
    ? vaults.find((x) => String(x.id) === String(store.gsSelectedVaultId))
    : null;
  if (v) {
    const games = store.state?.games || [];
    const game =
      games.find((g) => Number(g.id) === Number(v.game_id)) ||
      { place_id: v.place_id, name: v.game_name, slug: v.game_slug };
    if (isChopTreeGame(game)) return "choptree";
  }
  return "apl";
}

export function getActiveGsSchema(gameMode = getGsGameMode()) {
  return gameMode === "choptree" ? GS_SCHEMA_CHOPTREE : GS_SCHEMA;
}

export function getActiveGsPresets(gameMode = getGsGameMode()) {
  return gameMode === "choptree" ? GS_PRESETS_CHOPTREE : GS_PRESETS;
}

export function getDefaultGsSection(gameMode = getGsGameMode()) {
  return gameMode === "choptree" ? "ct_general" : "general";
}

export function syncGsGameChrome(gameMode = getGsGameMode()) {
  const activeSchema = getActiveGsSchema(gameMode);
  if (store.gsSection !== "scripts" && !(store.gsSection in activeSchema)) {
    store.gsSection = getDefaultGsSection(gameMode);
  }

  const gameTag = document.getElementById("gsGameTag");
  if (gameTag) {
    gameTag.classList.toggle("choptree", gameMode === "choptree");
  }

  if (store._lastGsChromeMode !== gameMode) {
    store._lastGsChromeMode = gameMode;

    const presetsBar = document.getElementById("gsPresetsBar");
    if (presetsBar) {
      const items = GS_PRESET_BAR_ITEMS[gameMode] || GS_PRESET_BAR_ITEMS.apl;
      presetsBar.innerHTML =
        `<span class="gs-presets-lbl">Preset</span>` +
        items
          .map(
            (p) =>
              `<button type="button" class="gs-preset-pill" data-preset="${escHtml(p.key)}" onclick="applyGsPreset('${escHtml(p.key)}')" title="${escHtml(p.title)}">${escHtml(p.label)}</button>`
          )
          .join("");
    }

    const nav = document.getElementById("gsNav");
    if (nav) {
      const sections = GS_NAV_SECTIONS[gameMode] || GS_NAV_SECTIONS.apl;
      const ownerHiddenCls = store.isOwner ? "" : " hidden";
      const navBtns = sections
        .map(
          (s) =>
            `<button class="gs-nav-btn${store.gsSection === s.sec ? " active" : ""}" data-sec="${escHtml(s.sec)}" onclick="switchGsSection('${escHtml(s.sec)}')">` +
            `<span class="gs-nav-lbl">${s.icon}${escHtml(s.label)}</span>` +
            `</button>`
        )
        .join("");
      const ownerBlock =
        `<div class="gs-nav-sep nf-owner-nav${ownerHiddenCls}" id="gsNavOwnerSep"></div>` +
        `<button class="gs-nav-btn nf-owner-nav${ownerHiddenCls}${store.gsSection === "scripts" ? " active" : ""}" id="gsNavScripts" data-sec="scripts" onclick="switchGsSection('scripts')">` +
        `<span class="gs-nav-lbl"><svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9"><polyline points="16 18 22 12 16 6"/><polyline points="8 6 2 12 8 18"/></svg>Scripts</span>` +
        `<span class="nf-owner-tag">OWNER</span>` +
        `</button>`;
      nav.innerHTML = navBtns + ownerBlock;
    }
  }

  document.querySelectorAll("#gsNav .gs-nav-btn").forEach((b) => {
    b.classList.toggle("active", b.dataset.sec === store.gsSection);
  });
}

export function applyGsPreset(key) {
  const activePresets = getActiveGsPresets();
  const p = activePresets[key] || GS_PRESETS[key] || GS_PRESETS_CHOPTREE[key];
  if (!p) return;
  if (!store.gsDraft) store.gsDraft = JSON.parse(JSON.stringify(store.state?.game_settings || { features: {}, options: {}, tuning: {} }));
  store.gsDraft.features = { ...(store.gsDraft.features || {}), ...(p.features || {}) };
  store.gsDraft.options = { ...(store.gsDraft.options || {}), ...(p.options || {}) };
  store.gsDraft.tuning = { ...(store.gsDraft.tuning || {}), ...(p.tuning || {}) };
  renderGameSettings();
  showToast(`Loaded '${p.label}' preset — click Save to apply.`);
}

export function getGsSourceForVault(vaultId) {
  if (!store.state) return { features: {}, options: {}, tuning: {} };
  if (vaultId && store.state.vault_game_settings && store.state.vault_game_settings[String(vaultId)]) {
    return store.state.vault_game_settings[String(vaultId)];
  }
  return store.state.game_settings || { features: {}, options: {}, tuning: {} };
}

export function syncGsVaultDropdown() {
  const sel = document.getElementById("gsVaultSelect");
  if (!sel || !store.state) return;
  const vaults = store.state.vaults || [];
  const customMap = store.state.vault_game_settings || {};
  const accounts = store.state.accounts || [];
  const opts = [`<option value="">All Folders (Global Default)</option>`].concat(
    vaults.map((v) => {
      const cnt = accounts.filter((a) => String(a.vault_id || "") === String(v.id)).length;
      const hasCustom = Boolean(customMap[String(v.id)]);
      const lbl = `${v.name} (${cnt} acc)${hasCustom ? " • Custom" : ""}`;
      return `<option value="${escHtml(String(v.id))}">${escHtml(lbl)}</option>`;
    })
  );
  const html = opts.join("");
  if (store._htmlCache["gsVaultSelect"] !== html) {
    store._htmlCache["gsVaultSelect"] = html;
    sel.innerHTML = html;
  }
  if (store.gsSelectedVaultId && !vaults.some((v) => String(v.id) === String(store.gsSelectedVaultId))) {
    store.gsSelectedVaultId = "";
    store.gsDraft = JSON.parse(JSON.stringify(getGsSourceForVault("")));
  }
  if (sel.value !== store.gsSelectedVaultId) {
    sel.value = store.gsSelectedVaultId;
  }
  updateGsScopeSubtitle();
}

export function updateGsScopeSubtitle() {
  const el = document.getElementById("gsScopeSub");
  if (!el || !store.state) return;
  let html;
  if (!store.gsSelectedVaultId) {
    html = `Default configuration for folders without overrides. <span class="gs-scope-pill">Global</span>`;
  } else {
    const v = (store.state.vaults || []).find((x) => String(x.id) === String(store.gsSelectedVaultId));
    const vname = v ? v.name : `Folder #${store.gsSelectedVaultId}`;
    const hasCustom = Boolean((store.state.vault_game_settings || {})[String(store.gsSelectedVaultId)]);
    html = hasCustom
      ? `Custom override for <b>${escHtml(vname)}</b>. <span class="gs-scope-pill">Custom</span><button type="button" class="gs-scope-link" onclick="inheritGlobalGameSettings()">Revert to Global</button>`
      : `Editing <b>${escHtml(vname)}</b> (inheriting Global). Save to create a custom override. <span class="gs-scope-pill inherit">Inherited</span>`;
  }
  patchHtmlKeepScroll(el, html, "gsScopeSub");
}

export function selectGsVault(vaultId) {
  store.gsSelectedVaultId = String(vaultId || "");
  store.gsChangedOnly = false;
  store.gsDraft = JSON.parse(JSON.stringify(getGsSourceForVault(store.gsSelectedVaultId)));
  const gameMode = getGsGameMode();
  const activeSchema = getActiveGsSchema(gameMode);
  if (store.gsSection !== "scripts" && !(store.gsSection in activeSchema)) {
    store.gsSection = getDefaultGsSection(gameMode);
  }
  updateGsScopeSubtitle();
  renderGameSettings();
}

export async function inheritGlobalGameSettings() {
  if (!store.gsSelectedVaultId) return;
  const v = (store.state?.vaults || []).find((x) => String(x.id) === String(store.gsSelectedVaultId));
  const vname = v ? v.name : `Folder #${store.gsSelectedVaultId}`;
  if (!confirm(`Hapus setting khusus folder "${vname}" dan ikuti Global Default lagi?`)) return;
  try {
    const saved = await api(`/api/game-settings/reset?vault_id=${encodeURIComponent(store.gsSelectedVaultId)}&inherit_global=true`, {
      method: "POST",
    });
    if (store.state?.vault_game_settings) delete store.state.vault_game_settings[String(store.gsSelectedVaultId)];
    store.gsDraft = JSON.parse(JSON.stringify(saved));
    store.gsChangedOnly = false;
    syncGsVaultDropdown();
    renderGameSettings();
    showToast(`Folder "${vname}" sekarang mengikuti Global Default.`);
  } catch (err) {
    showToast(err.message, true);
  }
}

export function getGsDefaults() {
  const srv = (store.state && store.state.game_settings_defaults) || { features: {}, options: {}, tuning: {} };
  return {
    features: { ...GS_CLIENT_FALLBACK_DEFAULTS.features, ...(srv.features || {}) },
    options: { ...GS_CLIENT_FALLBACK_DEFAULTS.options, ...(srv.options || {}) },
    tuning: { ...GS_CLIENT_FALLBACK_DEFAULTS.tuning, ...(srv.tuning || {}) },
  };
}

export function normGsVal(item, v) {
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

export function isGsItemChanged(item) {
  if (!store.gsDraft || !item || item.kind === "header" || item.kind === "note") return false;
  const defs = getGsDefaults();
  const defVal = (defs[item.sec] || {})[item.key];
  const rawCur = (store.gsDraft[item.sec] || {})[item.key];
  const curVal = rawCur !== undefined ? rawCur : defVal;
  if (curVal === undefined && defVal === undefined) return false;
  return normGsVal(item, curVal) !== normGsVal(item, defVal);
}

export function isGsDirty() {
  if (!store.gsDraft || !store.state) return false;
  const saved = getGsSourceForVault(store.gsSelectedVaultId);
  const defs = getGsDefaults();
  const schema = getActiveGsSchema();
  for (const list of Object.values(schema)) {
    for (const item of list) {
      if (item.kind === "header" || item.kind === "note") continue;
      const defVal = (defs[item.sec] || {})[item.key];
      const curRaw = (store.gsDraft[item.sec] || {})[item.key];
      const savRaw = (saved[item.sec] || {})[item.key];
      const curVal = curRaw !== undefined ? curRaw : defVal;
      const savVal = savRaw !== undefined ? savRaw : defVal;
      if (normGsVal(item, curVal) !== normGsVal(item, savVal)) return true;
    }
  }
  return false;
}

export function discardGsChanges() {
  store.gsDraft = JSON.parse(JSON.stringify(getGsSourceForVault(store.gsSelectedVaultId)));
  renderGameSettings();
}

export function detectActiveGsPreset() {
  if (!store.gsDraft) return null;
  const mode = String(store.gsDraft.options?.mode || "");
  const gameMode = getGsGameMode();
  if (mode === "No Script (AFK Only)") return "none";
  if (gameMode === "choptree") {
    if (mode === "ChopTree AFK Light") return "ct_afk_light";
    if (mode === "ChopTree Full TrackStats") return "ct_full_track";
    if (mode === "ChopTree AFK + Claims") return "ct_afk_claims";
    if (mode === "ChopTree Tutorial + AFK") return "ct_tutorial_afk";
    if (mode === "ChopTree Auto-Farm") return "ct_autofarm";
    const defs = getGsDefaults();
    const feats = { ...(defs.features || {}), ...(store.gsDraft.features || {}) };
    if (mode === "Auto Balanced" && feats.ctTrackTimePoints && feats.ctTrackCashAndForce && feats.ctTrackEggsAndPets && feats.ctTrackBackpackTools) {
      return "ct_full_track";
    }
    return null;
  }
  if (mode.includes("Kaitun v1")) return "kaitun";
  if (mode.includes("Kaitun v2")) return "kaitun_v2";
  if (mode === "Endgame Farm") return "endgame_farm";
  if (mode === "Fast Level (Infinity)") return "fast_level";
  if (mode === "Auto Balanced") return "balanced";
  if (mode === "Fast Gems") {
    if (String(store.gsDraft.options?.gearMaxEquipRarity || "").includes("Max Legendary")) return "trade_farmer";
    return "fast_gems";
  }
  return null;
}

export function updateGsChangedIndicators() {
  let totalChanged = 0;
  const bySec = {};
  const schema = getActiveGsSchema();
  for (const [secName, list] of Object.entries(schema)) {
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
      badge.classList.toggle("active", store.gsChangedOnly);
      badge.textContent = store.gsChangedOnly
        ? `${totalChanged} modified ✕`
        : `${totalChanged} modified`;
    } else {
      store.gsChangedOnly = false;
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

export function toggleGsChangedOnly() {
  store.gsChangedOnly = !store.gsChangedOnly;
  renderGameSettings();
}

export function resetGsField(sec, key) {
  if (!store.gsDraft) return;
  const defs = getGsDefaults();
  if (!store.gsDraft[sec]) store.gsDraft[sec] = {};
  if (defs[sec] && defs[sec][key] !== undefined) {
    store.gsDraft[sec][key] = defs[sec][key];
  } else {
    delete store.gsDraft[sec][key];
  }
  renderGameSettings();
}

export function switchGsSection(sec) {
  if (sec === "scripts" && !store.isOwner) {
    return showToast("Hanya Owner yang dapat mengakses semua script.", true);
  }
  store.gsSection = sec;
  store.gsChangedOnly = false;
  document.querySelectorAll("#gsNav .gs-nav-btn").forEach((b) => {
    b.classList.toggle("active", b.dataset.sec === sec);
  });
  renderGameSettings();
}

export function getGsActiveScriptMeta() {
  const vaults = store.state?.vaults || [];
  const profiles = store.state?.profiles || [];
  const scripts = store.state?.scripts || [];
  const v = store.gsSelectedVaultId
    ? vaults.find((x) => String(x.id) === String(store.gsSelectedVaultId))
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

export function syncGsOwnerScriptBar() {
  const meta = getGsActiveScriptMeta();
  const gameTag = document.getElementById("gsGameTag");
  if (gameTag) gameTag.textContent = meta.gameName;

  const bar = document.getElementById("gsOwnerScriptBar");
  if (bar) bar.classList.toggle("hidden", !store.isOwner);
  document.getElementById("gsNavOwnerSep")?.classList.toggle("hidden", !store.isOwner);
  document.getElementById("gsNavScripts")?.classList.toggle("hidden", !store.isOwner);
  if (!store.isOwner || !store.state) return;

  setTxt("gsOwnerScriptScope", meta.scopeLabel);
  const ovBadge = document.getElementById("gsOwnerScriptOverrideBadge");
  if (ovBadge) {
    ovBadge.classList.toggle("hidden", !(meta.vault && meta.overrideScriptId != null));
  }

  const sel = document.getElementById("gsQuickScriptSelect");
  if (!sel) return;
  const scripts = store.state.scripts || [];
  const defaultLbl = meta.vault
    ? `Default (${meta.fallbackScript ? meta.fallbackScript.name : "Tanpa Script"})`
    : "-- No Script (Pure AFK) --";
  const currentVal = meta.vault
    ? (meta.overrideScriptId != null ? String(meta.overrideScriptId) : "")
    : (meta.fallbackScriptId != null ? String(meta.fallbackScriptId) : "");
  const syncKey = `${store.gsSelectedVaultId}|${currentVal}|${scripts.map((s) => `${s.id}:${s.name}`).join(",")}`;
  if (store._lastGsQuickScriptKey !== syncKey) {
    store._lastGsQuickScriptKey = syncKey;
    sel.innerHTML =
      `<option value="">${escHtml(defaultLbl)}</option>` +
      (meta.vault ? `<option value="0">-- No Script (Pure AFK) --</option>` : "") +
      scripts.map((s) => `<option value="${s.id}">#${s.id} · ${escHtml(s.name)}</option>`).join("");
    sel.value = currentVal;
  }
}

export async function applyGsQuickScript(explicitScriptId = undefined) {
  if (!store.isOwner) return showToast("Hanya Owner yang dapat mengganti script.", true);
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
    store._lastGsQuickScriptKey = "";
    await hooks.refreshOnce();
    syncGsOwnerScriptBar();
    renderGameSettings();
    const chosen = script_id != null && script_id > 0 ? (store.state?.scripts || []).find((s) => Number(s.id) === script_id) : null;
    const scLabel = script_id === 0 ? "No Script (Pure AFK)" : (chosen ? chosen.name : (meta.vault ? "Default Profile" : "No Script (Pure AFK)"));
    showToast(`Script ${meta.scopeLabel} → '${scLabel}' (hot-reload ~12s).`);
  } catch (err) {
    showToast(err.message, true);
  }
}

export function openGsScriptEditor(scriptId = null, duplicate = false) {
  if (!store.isOwner) return;
  if (scriptId != null) {
    const sc = (store.state?.scripts || []).find((s) => Number(s.id) === Number(scriptId));
    if (!sc) return;
    store.gsScriptEditorState = {
      id: duplicate ? null : Number(sc.id),
      name: duplicate ? `${sc.name} (Copy)` : sc.name,
      description: sc.description || "",
      code: sc.code || "",
    };
  } else {
    store.gsScriptEditorState = {
      id: null,
      name: "",
      description: "",
      code: '-- Custom Luau Script\nprint("[LOG] Script started")\n',
    };
  }
  renderGameSettings();
}

export function closeGsScriptEditor() {
  store.gsScriptEditorState = null;
  renderGameSettings();
}

export async function saveGsInlineScript(applyAfterSave = false) {
  if (!store.isOwner || !store.gsScriptEditorState) return;
  const name = String(store.gsScriptEditorState.name || "").trim();
  const description = String(store.gsScriptEditorState.description || "").trim();
  const code = String(store.gsScriptEditorState.code || "");
  if (!name) return showToast("Nama script wajib diisi.", true);
  if (!code.trim()) return showToast("Kode Luau script tidak boleh kosong.", true);
  try {
    let savedId = store.gsScriptEditorState.id;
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
    store.gsScriptEditorState = null;
    store._lastGsQuickScriptKey = "";
    await hooks.refreshOnce();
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

export async function deleteGsScript(scriptId) {
  if (!store.isOwner) return;
  const sc = (store.state?.scripts || []).find((s) => Number(s.id) === Number(scriptId));
  if (!sc) return;
  if (!confirm(`Hapus script #${sc.id} "${sc.name}" permanen? Folder/profile yang memakai script ini akan kembali ke Default.`)) return;
  try {
    await api(`/api/scripts/${scriptId}`, { method: "DELETE" });
    if (store.gsScriptEditorState && Number(store.gsScriptEditorState.id) === Number(scriptId)) {
      store.gsScriptEditorState = null;
    }
    store._lastGsQuickScriptKey = "";
    await hooks.refreshOnce();
    syncGsOwnerScriptBar();
    renderGameSettings();
    showToast(`Script '${sc.name}' dihapus.`);
  } catch (err) {
    showToast(err.message, true);
  }
}

export function renderGsOwnerScriptsSection() {
  const meta = getGsActiveScriptMeta();
  const scripts = store.state?.scripts || [];
  const vaults = store.state?.vaults || [];
  const profiles = store.state?.profiles || [];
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

  const editorCard = store.gsScriptEditorState
    ? `
    <div class="gs-group">
      <div class="gs-section-hdr">${store.gsScriptEditorState.id != null ? `Edit Script #${store.gsScriptEditorState.id}` : "New Luau Script"}</div>
      <div class="gs-group-card gs-sc-editor">
        <div class="gs-sc-editor-grid">
          <div class="field">
            <label>Script Name</label>
            <input type="text" class="gs-ctrl-text" style="width:100%;" value="${escHtml(store.gsScriptEditorState.name)}" placeholder="e.g. Chop a Tree Auto-Farm" oninput="updateGsScriptEditorField('name', this.value)" />
          </div>
          <div class="field">
            <label>Description</label>
            <input type="text" class="gs-ctrl-text" style="width:100%;" value="${escHtml(store.gsScriptEditorState.description)}" placeholder="Ringkasan fitur script..." oninput="updateGsScriptEditorField('description', this.value)" />
          </div>
        </div>
        <div class="field" style="margin-top:10px;">
          <label>Luau Source Code</label>
          <textarea class="gs-sc-textarea mono" rows="12" spellcheck="false" oninput="updateGsScriptEditorField('code', this.value)">${escHtml(store.gsScriptEditorState.code)}</textarea>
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

export function toggleGsChip(sec, key, val) {
  if (!store.gsDraft) return;
  if (!store.gsDraft[sec]) store.gsDraft[sec] = {};
  const cur = String(store.gsDraft[sec][key] || "")
    .split(",")
    .map((s) => s.trim())
    .filter(Boolean);
  const idx = cur.findIndex((x) => x.toLowerCase() === val.toLowerCase());
  if (idx >= 0) cur.splice(idx, 1);
  else cur.push(val);
  store.gsDraft[sec][key] = cur.join(", ");
  renderGameSettings();
}

export function renderGsItem(item) {
  if (item.kind === "header") return "";
  if (item.kind === "note") {
    return `
      <div class="gs-row gs-row-note">
        <div class="gs-row-meta">
          <div class="gs-row-title">${escHtml(item.title)}</div>
          <div class="gs-row-desc">${escHtml(item.desc)}</div>
        </div>
      </div>`;
  }
  const defs = getGsDefaults();
  const bucket = (store.gsDraft && store.gsDraft[item.sec]) || {};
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
    const hasMatch = item.choices.some((c) => String(typeof c === "object" ? c.value : c) === String(val ?? ""));
    const extraOpt = !hasMatch && val !== undefined && val !== ""
      ? `<option value="${escHtml(String(val))}" selected>Inherited (${escHtml(String(val))})</option>`
      : "";
    const optsHtml =
      extraOpt +
      item.choices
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

export function renderGsGrouped(items, fallbackTitle = "") {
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

export function renderGameSettings() {
  const gameMode = getGsGameMode();
  const activeSchema = getActiveGsSchema(gameMode);
  const defaultSec = getDefaultGsSection(gameMode);
  syncGsGameChrome(gameMode);
  syncGsOwnerScriptBar();
  if (!store.gsDraft) return;
  const body = document.getElementById("gsBody");
  if (!body) return;
  const q = (document.getElementById("gsFilterInput")?.value || "").toLowerCase().trim();

  updateGsChangedIndicators();

  let nextHtml = "";
  if (store.gsSection === "scripts") {
    if (!store.isOwner) {
      store.gsSection = defaultSec;
      document.querySelectorAll("#gsNav .gs-nav-btn").forEach((b) => {
        b.classList.toggle("active", b.dataset.sec === defaultSec);
      });
    } else {
      nextHtml = renderGsOwnerScriptsSection();
      patchHtmlKeepScroll(body, nextHtml, "gsBody");
      return;
    }
  }

  if (store.gsChangedOnly) {
    const allItems = Object.values(activeSchema)
      .flat()
      .filter((it) => it.kind !== "header" && it.kind !== "note" && isGsItemChanged(it));
    const hits = q
      ? allItems.filter((it) => `${it.key} ${it.title} ${it.desc}`.toLowerCase().includes(q))
      : allItems;
    nextHtml = hits.length
      ? renderGsGrouped(hits, `Modified from default (${hits.length})`)
      : `<div class="empty-state">All settings match defaults.</div>`;
    patchHtmlKeepScroll(body, nextHtml, "gsBody");
    return;
  }

  if (q) {
    const allItems = Object.values(activeSchema)
      .flat()
      .filter((it) => it.kind !== "header" && it.kind !== "note");
    const hits = allItems.filter((it) => `${it.key} ${it.title} ${it.desc}`.toLowerCase().includes(q));
    nextHtml = hits.length
      ? renderGsGrouped(hits, `Search results (${hits.length})`)
      : `<div class="empty-state">No matching settings.</div>`;
    patchHtmlKeepScroll(body, nextHtml, "gsBody");
    return;
  }

  const list = activeSchema[store.gsSection] || activeSchema[defaultSec];
  nextHtml = renderGsGrouped(list);
  patchHtmlKeepScroll(body, nextHtml, "gsBody");
}

export function setGsField(section, key, value, rerender = false) {
  if (!store.gsDraft) return;
  if (!store.gsDraft[section]) store.gsDraft[section] = {};
  store.gsDraft[section][key] = value;
  if (rerender) {
    renderGameSettings();
  } else {
    updateGsChangedIndicators();
    const row = document.querySelector(`#gsBody .gs-row[data-gs-sec="${section}"][data-gs-key="${key}"]`);
    if (row) {
      const item = Object.values(getActiveGsSchema()).flat().find((it) => it.sec === section && it.key === key);
      if (item) row.classList.toggle("gs-row-changed", isGsItemChanged(item));
    }
  }
}

export async function resetGameSettings() {
  const v = store.gsSelectedVaultId
    ? (store.state?.vaults || []).find((x) => String(x.id) === String(store.gsSelectedVaultId))
    : null;
  const scopeLabel = v ? `folder "${v.name}"` : "Global Default";
  if (!confirm(`Reset semua Game Settings untuk ${scopeLabel} ke pengaturan default?`)) return;
  try {
    const q = store.gsSelectedVaultId ? `?vault_id=${encodeURIComponent(store.gsSelectedVaultId)}` : "";
    const saved = await api(`/api/game-settings/reset${q}`, { method: "POST" });
    store.gsDraft = JSON.parse(JSON.stringify(saved));
    if (store.state) {
      if (store.gsSelectedVaultId) {
        store.state.vault_game_settings = store.state.vault_game_settings || {};
        store.state.vault_game_settings[String(store.gsSelectedVaultId)] = saved;
      } else {
        store.state.game_settings = saved;
      }
    }
    store.gsChangedOnly = false;
    syncGsVaultDropdown();
    renderGameSettings();
    showToast(`Game Settings (${scopeLabel}) di-reset ke default.`);
  } catch (err) {
    showToast(err.message, true);
  }
}

export async function saveGameSettings() {
  try {
    const q = store.gsSelectedVaultId ? `?vault_id=${encodeURIComponent(store.gsSelectedVaultId)}` : "";
    const saved = await api(`/api/game-settings${q}`, {
      method: "PUT",
      body: JSON.stringify(store.gsDraft),
    });
    store.gsDraft = JSON.parse(JSON.stringify(saved));
    if (store.state) {
      if (store.gsSelectedVaultId) {
        store.state.vault_game_settings = store.state.vault_game_settings || {};
        store.state.vault_game_settings[String(store.gsSelectedVaultId)] = saved;
      } else {
        store.state.game_settings = saved;
      }
    }
    syncGsVaultDropdown();
    renderGameSettings();
    const v = store.gsSelectedVaultId
      ? (store.state?.vaults || []).find((x) => String(x.id) === String(store.gsSelectedVaultId))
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

export async function exportGameSettings() {
  const txt = JSON.stringify(store.gsDraft, null, 2);
  const ok = await copyTextToClipboard(txt);
  showToast(ok ? "Settings JSON copied." : "Gagal copy JSON ke clipboard.", !ok);
}

export async function importGameSettings() {
  const raw = prompt("Paste Settings JSON:");
  if (!raw) return;
  try {
    const parsed = JSON.parse(raw);
    const q = store.gsSelectedVaultId ? `?vault_id=${encodeURIComponent(store.gsSelectedVaultId)}` : "";
    const saved = await api(`/api/game-settings${q}`, {
      method: "PUT",
      body: JSON.stringify(parsed),
    });
    store.gsDraft = JSON.parse(JSON.stringify(saved));
    if (store.state) {
      if (store.gsSelectedVaultId) {
        store.state.vault_game_settings = store.state.vault_game_settings || {};
        store.state.vault_game_settings[String(store.gsSelectedVaultId)] = saved;
      } else {
        store.state.game_settings = saved;
      }
    }
    syncGsVaultDropdown();
    renderGameSettings();
    showToast("Settings imported.");
  } catch (err) {
    showToast("Invalid JSON: " + err.message, true);
  }
}

export function updateGsScriptEditorField(field, value) {
  if (store.gsScriptEditorState && field) {
    store.gsScriptEditorState[field] = value;
  }
}
