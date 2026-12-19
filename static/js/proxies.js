/**
 * SmartProxy, Premium Gateway, URnetwork integration, and custom proxy pool management.
 */

import { store, hooks } from "./state.js";
import { api, showToast } from "./api.js";
import { escHtml, fmtBytes } from "./format.js";
import { patchHtmlKeepScroll, setTxt } from "./components.js";

export function switchProxySub(sub) {
  store.proxySubTab = sub;
  document.getElementById("btnProxySubSmart")?.classList.toggle("active", sub === "smart");
  document.getElementById("btnProxySubPremium")?.classList.toggle("active", sub === "premium");
  document.getElementById("btnProxySubCustom")?.classList.toggle("active", sub === "custom");
  document.getElementById("proxySubSmart")?.classList.toggle("hidden", sub !== "smart");
  document.getElementById("proxySubPremium")?.classList.toggle("hidden", sub !== "premium");
  document.getElementById("proxySubCustom")?.classList.toggle("hidden", sub !== "custom");
  renderProxies();
}

export const PREMIUM_PRESETS = {
  dataimpulse: {
    name: "DataImpulse Residential",
    tpl: "http://USER__cr.{country_lower};sessid.{session};sesstime.{ttl}:PASS@gw.dataimpulse.com:823",
    cost: 1.0,
  },
  evomi: {
    name: "Evomi Residential",
    tpl: "http://USER:PASS_country-{country}_session-{session}_lifetime-{ttl}m@rp.evomi.com:1000",
    cost: 1.25,
  },
  iproyal: {
    name: "IPRoyal Residential",
    tpl: "http://USER:PASS_country-{country_lower}_session-{session}_lifetime-{ttl}m@geo.iproyal.com:12321",
    cost: 2.0,
  },
  decodo: {
    name: "Decodo / Smartproxy",
    tpl: "http://USER-country-{country_lower}-session-{session}-sessionduration-{ttl}:PASS@gate.decodo.com:7000",
    cost: 2.5,
  },
};

export function applyPremiumPreset(key) {
  const p = PREMIUM_PRESETS[key];
  if (!p) return;
  const nEl = document.getElementById("premProviderNameInput");
  const tEl = document.getElementById("premTemplateInput");
  const cEl = document.getElementById("premCostInput");
  if (nEl) nEl.value = p.name;
  if (tEl) tEl.value = p.tpl;
  if (cEl) cEl.value = String(p.cost);
}

export async function toggleSmartRegionCard(code) {
  const cc = String(code || "").toUpperCase();
  if (!cc) return;
  const rfSel = document.getElementById("spRegionFolderSelect");
  const selVal = rfSel?.value || "ALL";
  const vaults = store.state?.vaults || [];
  const targetVault = selVal === "ALL" ? vaults[0] || null : vaults.find((v) => String(v.id) === selVal) || null;
  const curList =
    targetVault && targetVault.proxy_mode === "countries"
      ? (targetVault.proxy_countries || []).map((x) => String(x).toUpperCase())
      : [];
  const set = new Set(curList);
  if (set.has(cc)) set.delete(cc);
  else set.add(cc);
  const next = [...set];
  try {
    await api("/api/smart-proxy/select-region", {
      method: "POST",
      body: JSON.stringify({
        vault_id: selVal === "ALL" ? null : Number(selVal),
        mode: next.length > 0 ? "countries" : "smart",
        countries: next,
      }),
    });
    showToast(next.length > 0 ? `Smart Proxy region: ${next.join(", ")}` : "Smart Proxy: Auto (Best)");
    await hooks.refreshOnce();
  } catch (err) {
    showToast(err.message, true);
  }
}

export async function setSmartRegionAuto() {
  const rfSel = document.getElementById("spRegionFolderSelect");
  const selVal = rfSel?.value || "ALL";
  try {
    await api("/api/smart-proxy/select-region", {
      method: "POST",
      body: JSON.stringify({
        vault_id: selVal === "ALL" ? null : Number(selVal),
        mode: "smart",
        countries: [],
      }),
    });
    showToast("Smart Proxy set to Auto (Best).");
    await hooks.refreshOnce();
  } catch (err) {
    showToast(err.message, true);
  }
}

export async function saveSmartGateway() {
  const payload = {
    provider_name: document.getElementById("smartGwNameInput")?.value.trim() || "FlameProxies Residential",
    template_url: document.getElementById("smartGwTemplateInput")?.value.trim() || "",
    default_country: (document.getElementById("smartGwCountryInput")?.value || "ID").trim().toUpperCase(),
    session_ttl_min: Number(document.getElementById("smartGwTtlInput")?.value) || 1440,
    quota_gb: Number(document.getElementById("smartGwQuotaInput")?.value) || 0,
    cost_per_gb: Number(document.getElementById("smartGwCostInput")?.value) || 0.5,
    depletion_mode: "pause",
  };
  try {
    const res = await api("/api/smart-proxy/config", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    const tEl = document.getElementById("smartGwTemplateInput");
    if (tEl) tEl.value = "";
    showToast(`Smart Proxy Gateway saved (${res.display_host || "OK"})!`);
    await hooks.refreshOnce();
  } catch (err) {
    showToast(err.message, true);
  }
}

export async function testSmartGateway() {
  const btn = document.getElementById("btnTestSmartGw");
  if (btn) {
    btn.disabled = true;
    btn.textContent = "Testing...";
  }
  try {
    const res = await api("/api/smart-proxy/test", { method: "POST" });
    if (res.ok) {
      showToast(`Smart Proxy OK! ${res.country || "?"} · ${Math.round(res.ping_ms)} ms (${res.exit_ip || ""})`);
    } else {
      showToast(`Smart Proxy failed: ${res.error}`, true);
    }
    await hooks.refreshOnce();
  } catch (err) {
    showToast(err.message, true);
  } finally {
    if (btn) {
      btn.disabled = false;
      btn.textContent = "Test Gateway";
    }
  }
}

export async function deleteSmartGateway() {
  if (!confirm("Reset Smart Proxy Gateway config?")) return;
  try {
    await api("/api/smart-proxy/config", { method: "DELETE" });
    showToast("Smart Proxy Gateway cleared.");
    await hooks.refreshOnce();
  } catch (err) {
    showToast(err.message, true);
  }
}

export async function loadCaptchaSolver() {
  try {
    const res = await api("/api/captcha-solver/config");
    const setInp = (id, val) => {
      const el = document.getElementById(id);
      if (el && document.activeElement !== el && !el.dataset.touched) el.value = val;
    };
    const en = document.getElementById("capEnabledInput");
    if (en) en.checked = !!(res.configured && res.meta && res.meta.enabled);
    setInp("capBackendInput", (res.meta && res.meta.backend) || "robloxsolver");
    setInp("capSolverUrlInput", (res.meta && res.meta.solver_url) || "https://api.robloxsolver.com");
    const st = document.getElementById("capKeyStatus");
    if (st) {
      st.textContent = res.configured
        ? res.has_key
          ? "API key tersimpan (AES-256-GCM)."
          : "Belum ada API key — isi dulu."
        : "Belum dikonfigurasi.";
    }
  } catch (err) {
    /* endpoint belum ada — biarkan */
  }
}

export async function saveCaptchaSolver() {
  const en = document.getElementById("capEnabledInput");
  const keyEl = document.getElementById("capApiKeyInput");
  const payload = {
    enabled: !!(en && en.checked),
    backend: (document.getElementById("capBackendInput")?.value || "robloxsolver").trim(),
    solver_url: (document.getElementById("capSolverUrlInput")?.value || "https://api.robloxsolver.com").trim(),
    api_key: (keyEl && keyEl.value.trim()) || "",
  };
  try {
    const res = await api("/api/captcha-solver/config", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    if (keyEl) {
      keyEl.value = "";
      delete keyEl.dataset.touched;
    }
    showToast(
      res && res.meta && res.meta.enabled
        ? "Captcha solver AKTIF — rove fleet auto-solve captchav2 pas join."
        : "Captcha solver disimpan (NONAKTIF).",
    );
    await loadCaptchaSolver();
    await hooks.refreshOnce();
  } catch (err) {
    showToast(err.message, true);
  }
}

export async function deleteCaptchaSolver() {
  if (!confirm("Reset konfigurasi Captcha Solver?")) return;
  try {
    await api("/api/captcha-solver/config", { method: "DELETE" });
    showToast("Captcha Solver cleared.");
    await loadCaptchaSolver();
    await hooks.refreshOnce();
  } catch (err) {
    showToast(err.message, true);
  }
}

export async function savePremiumGateway() {
  const payload = {
    provider_name: document.getElementById("premProviderNameInput")?.value.trim() || "Residential Gateway",
    template_url: document.getElementById("premTemplateInput")?.value.trim() || "",
    default_country: (document.getElementById("premCountryInput")?.value || "SG").trim().toUpperCase(),
    session_ttl_min: Number(document.getElementById("premTtlInput")?.value) || 60,
    quota_gb: Number(document.getElementById("premQuotaInput")?.value) || 0,
    cost_per_gb: Number(document.getElementById("premCostInput")?.value) || 1.0,
    depletion_mode: document.querySelector('input[name="premDepletion"]:checked')?.value || "fallback_standard",
  };
  try {
    const res = await api("/api/premium-proxy/config", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    document.getElementById("premTemplateInput").value = "";
    showToast(`Premium Gateway tersimpan (${res.display_host || "OK"})!`);
    await hooks.refreshOnce();
  } catch (err) {
    showToast(err.message, true);
  }
}

export async function testPremiumGateway() {
  showToast("Mengetes koneksi Residential Gateway...");
  try {
    const res = await api("/api/premium-proxy/test", { method: "POST" });
    if (res.ok) {
      showToast(`Premium Gateway OK! ${res.country || "?"} · ${Math.round(res.ping_ms)} ms (${res.exit_ip || ""})`);
    } else {
      showToast(`Gateway gagal: ${res.error}`, true);
    }
    await hooks.refreshOnce();
  } catch (err) {
    showToast(err.message, true);
  }
}

export async function topupPremiumQuota(addGb, resetUsed = false) {
  try {
    const res = await api("/api/premium-proxy/topup", {
      method: "POST",
      body: JSON.stringify({ add_gb: addGb, reset_used: resetUsed }),
    });
    showToast(`Quota Premium diperbarui: ${res.quota_gb} GB.`);
    await hooks.refreshOnce();
  } catch (err) {
    showToast(err.message, true);
  }
}

export async function savePremiumFallback(mode) {
  try {
    await api("/api/premium-proxy/fallback", {
      method: "POST",
      body: JSON.stringify({ depletion_mode: mode }),
    });
    showToast(mode === "pause" ? "Saat kuota habis: Pause akun Premium." : "Saat kuota habis: Otomatis pindah ke Standard Proxy.");
    await hooks.refreshOnce();
  } catch (err) {
    showToast(err.message, true);
  }
}

export async function deletePremiumGateway() {
  if (!confirm("Hapus konfigurasi Premium Proxy Gateway?")) return;
  try {
    await api("/api/premium-proxy/config", { method: "DELETE" });
    showToast("Premium Proxy Gateway dihapus.");
    await hooks.refreshOnce();
  } catch (err) {
    showToast(err.message, true);
  }
}

export function updateProxyLineCount() {
  const txt = document.getElementById("bulkProxiesInput")?.value || "";
  const lines = txt
    .split("\n")
    .map((l) => l.trim())
    .filter((l) => l && !l.startsWith("#"));
  const el = document.getElementById("proxyValidCount");
  if (el) el.textContent = `${lines.length} baris`;
}

export function renderProxies() {
  if (!store.state) return;
  const allList = store.state.proxies || [];
  const smartList = allList.filter((p) => p.pool_type === "smart");
  const customList = allList.filter((p) => p.pool_type !== "smart");
  const sp = store.state.smartproxy || {};

  const setTxt = (id, val) => {
    const el = document.getElementById(id);
    if (el) el.textContent = val;
  };

  const gw = sp.gateway || {};
  const gwOn = !!gw.configured;
  const vaults = store.state.vaults || [];

  // Sync Smart Proxy Region Folder selector
  const rfSel = document.getElementById("spRegionFolderSelect");
  if (rfSel) {
    const prevRf = rfSel.value;
    const rfOpts =
      `<option value="ALL">All Folders (${vaults.length})</option>` +
      vaults.map((v) => `<option value="${v.id}">${escHtml(v.name)}</option>`).join("");
    if (store._htmlCache["spRegionFolderSelect"] !== rfOpts) {
      store._htmlCache["spRegionFolderSelect"] = rfOpts;
      rfSel.innerHTML = rfOpts;
      if (prevRf && [...rfSel.options].some((o) => o.value === prevRf)) rfSel.value = prevRf;
    }
  }
  const selFolderVal = rfSel?.value || "ALL";
  const targetVault = selFolderVal === "ALL" ? vaults[0] || null : vaults.find((v) => String(v.id) === selFolderVal) || null;
  const isCustomRegionMode = targetVault && targetVault.proxy_mode === "countries" && (targetVault.proxy_countries || []).length > 0;
  const activeRegionSet = new Set(isCustomRegionMode ? (targetVault.proxy_countries || []).map((c) => String(c).toUpperCase()) : []);

  const autoBtn = document.getElementById("btnSpAutoRegion");
  if (autoBtn) {
    autoBtn.classList.toggle("btn-cyan", !isCustomRegionMode);
    autoBtn.classList.toggle("btn-ghost", isCustomRegionMode);
  }

  setTxt("customProxyTabCnt", customList.length);
  setTxt("spKpiPool", gwOn ? (store.isOwner ? "Unlimited" : "Included") : (sp.smart_count || 0));
  setTxt(
    "spKpiPoolSub",
    gwOn
      ? store.isOwner
        ? `Residential Sticky · ${gw.default_country || "ID"}${gw.quota_gb > 0 ? ` · ${gw.left_gb.toFixed(2)}/${gw.quota_gb} GB` : ""}`
        : "Free · 1 IP per account"
      : store.isOwner
      ? `${sp.smart_enabled || 0} enabled · bridge :${sp.bridge_port || "-"}`
      : `${sp.smart_enabled || 0} nodes active`
  );
  setTxt("spKpiHealthy", gwOn ? "Active" : (sp.healthy_count || 0));
  setTxt(
    "spKpiUrStatus",
    gwOn
      ? store.isOwner
        ? `${gw.provider_name}${gw.last_ping_ms > 0 ? ` · ${Math.round(gw.last_ping_ms)}ms` : ""}`
        : "Smart Pool: Online"
      : store.isOwner
      ? sp.urnetwork_connected
        ? "URnetwork: Connected ✓"
        : "Gateway: Not configured"
      : (sp.healthy_count || 0) > 0
      ? "Smart Pool: Online"
      : "Smart Pool: Standby"
  );
  setTxt("spKpiAssigned", sp.accounts_assigned || 0);
  if (store.isOwner) {
    setTxt("spKpi4Label", "Quota & Traffic");
    setTxt("spKpiTraffic", fmtBytes(sp.total_bytes || 0));
    setTxt(
      "spKpi4Sub",
      gwOn && gw.quota_gb > 0
        ? `${gw.left_gb.toFixed(2)} of ${gw.quota_gb} GB left (Owner only)`
        : "sign-in & API only (game direct)"
    );
  } else {
    setTxt("spKpi4Label", "Selected Region");
    const regTxt = isCustomRegionMode ? [...activeRegionSet].join(", ") : `Auto (${gw.default_country || "ID"})`;
    setTxt("spKpiTraffic", regTxt);
    setTxt("spKpi4Sub", "Click any region or country below");
  }
  setTxt(
    "spBridgePill",
    store.isOwner
      ? gwOn
        ? `${gw.display_host || "Smart Gateway"} · ${gw.session_ttl_min || 1440}m sticky`
        : sp.bridge_port
        ? `Local Bridge :${sp.bridge_port}`
        : "Bridge: starting..."
      : ""
  );

  // Interactive Region & Country Picker Grid
  const cGrid = document.getElementById("spCountryGrid");
  if (cGrid) {
    const countries = sp.countries || [];
    const cHtml = countries
      .map((c) => {
        const cls = (c.status || "None").toLowerCase();
        const isSel = activeRegionSet.has(String(c.code).toUpperCase());
        const pingTxt = c.avg_ping_ms > 0 ? ` · ${c.avg_ping_ms}ms` : "";
        const subLbl = c.gateway ? "Residential" : `${c.count} node${pingTxt}`;
        return `
        <div class="nf-country-card clickable ${c.count > 0 ? "has-nodes" : ""} ${isSel ? "selected" : ""}" onclick="toggleSmartRegionCard('${escHtml(c.code)}')">
          <div class="nf-country-left">
            <span class="nf-cc-badge">${escHtml(c.code)}</span>
            <div style="min-width:0;">
              <div class="nf-country-name">${escHtml(c.name)}</div>
              <div class="muted-xs mono">${subLbl}</div>
            </div>
          </div>
          <span class="nf-load-pill ${isSel ? "quiet" : escHtml(cls)}">${isSel ? "Selected" : escHtml(c.status)}</span>
        </div>`;
      })
      .join("");
    patchHtmlKeepScroll(cGrid, cHtml, "spCountryGrid");
  }

  // Owner-only Smart Gateway & Smart Pool Table
  const urPanel = document.getElementById("urOwnerPanel");
  const spTableCard = document.getElementById("smartPoolTableCard");
  if (urPanel) urPanel.classList.toggle("hidden", !store.isOwner);
  if (spTableCard) spTableCard.classList.toggle("hidden", !store.isOwner || (gwOn && smartList.length === 0));
  // Owner-only Captcha Solver panel (Roblox captchav2 auto-solve)
  const capPanel = document.getElementById("captchaSolverPanel");
  if (capPanel) capPanel.classList.toggle("hidden", !store.isOwner);
  if (store.isOwner) {
    const _capNow = Date.now();
    if (!window.__capSolverLoadAt || _capNow - window.__capSolverLoadAt > 30000) {
      window.__capSolverLoadAt = _capNow;
      loadCaptchaSolver();
    }
  }
  if (store.isOwner && gwOn) {
    const syncInp = (id, val) => {
      const el = document.getElementById(id);
      if (el && document.activeElement !== el && !el.dataset.touched) el.value = String(val ?? "");
    };
    syncInp("smartGwNameInput", gw.provider_name || "FlameProxies Residential");
    syncInp("smartGwCountryInput", gw.default_country || "ID");
    syncInp("smartGwTtlInput", gw.session_ttl_min || 1440);
    syncInp("smartGwQuotaInput", gw.quota_gb || 0);
    syncInp("smartGwCostInput", gw.cost_per_gb || 0.5);
    const subEl = document.getElementById("smartGwSub");
    if (subEl) {
      subEl.innerHTML = `<strong>Active:</strong> ${escHtml(gw.display_host)} · Country: <strong>${escHtml(gw.default_country)}</strong> · Sticky ${gw.session_ttl_min}m${gw.last_exit_ip ? ` · Last Exit: <code>${escHtml(gw.last_exit_ip)}</code> (${Math.round(gw.last_ping_ms)}ms)` : ""}`;
    }
  }

  // Render Premium Proxy sub-view
  const prem = sp.premium || {};
  const premConfigured = !!prem.configured;
  // Hide Premium Proxy sub-tab & Vault option from regular users until Owner configures a Premium Gateway
  const showPrem = store.isOwner || premConfigured;
  document.getElementById("btnProxySubPremium")?.classList.toggle("hidden", !showPrem);
  const premVaultOpt = document.querySelector('#vaultProxyModeSelect option[value="premium"]');
  if (premVaultOpt) premVaultOpt.hidden = !showPrem;
  if (!showPrem && store.proxySubTab === "premium") {
    switchProxySub("smart");
  }
  setTxt("premProxyBadge", premConfigured ? "Active" : "Setup");
  const qGb = Number(prem.quota_gb || 0);
  const uGb = Number(prem.used_gb || 0);
  const lGb = Number(prem.left_gb || 0);
  setTxt("premLeftBig", qGb > 0 ? `${lGb.toFixed(2)} GB left` : (premConfigured ? "Unlimited Quota" : "0.00 GB left"));
  setTxt("premUsedSub", qGb > 0 ? `${uGb.toFixed(3)} of ${qGb.toFixed(2)} GB used` : `${fmtBytes(prem.bytes_used || 0)} used`);
  setTxt("premProviderTag", premConfigured ? `${prem.provider_name} · ${prem.display_host}` : "Gateway: Belum dikonfigurasi Owner");
  const pBar = document.getElementById("premQuotaBar");
  if (pBar) {
    const pct = qGb > 0 ? Math.min(100, Math.max(0, (lGb / qGb) * 100)) : (premConfigured ? 100 : 0);
    pBar.style.width = `${pct}%`;
  }
  setTxt("premKpiStatus", premConfigured ? "Active" : "Off");
  setTxt("premKpiPing", prem.last_ping_ms > 0 ? `${prem.last_country || "?"} · ${Math.round(prem.last_ping_ms)} ms` : "Belum dites");
  setTxt("premKpiUsed", fmtBytes(prem.bytes_used || 0));
  setTxt("premKpiCost", `Est. $${(uGb * Number(prem.cost_per_gb || 0.7)).toFixed(3)}`);
  setTxt("premKpiAccs", prem.accounts_total || 0);
  setTxt("premKpiRunning", `${prem.accounts_running || 0} running now`);
  setTxt("premKpiTtl", `${prem.session_ttl_min || 60} min`);
  setTxt("premKpiRate", `$${Number(prem.cost_per_gb || 0.7).toFixed(2)} / GB`);

  const depMode = prem.depletion_mode || "fallback_standard";
  document.getElementById("radPremFallback")?.classList.toggle("active", depMode !== "pause");
  document.getElementById("radPremPause")?.classList.toggle("active", depMode === "pause");
  const radEl = document.querySelector(`input[name="premDepletion"][value="${depMode}"]`);
  if (radEl) radEl.checked = true;

  document.getElementById("premOwnerPanel")?.classList.toggle("hidden", !store.isOwner);
  document.getElementById("btnTestPremGw")?.classList.toggle("hidden", !store.isOwner || !premConfigured);

  if (store.isOwner) {
    const urConn = !!sp.urnetwork_connected;
    document.getElementById("urConnectForm")?.classList.toggle("hidden", urConn);
    document.getElementById("urProvisionBox")?.classList.toggle("hidden", !urConn);
    document.getElementById("urConnectedBtns")?.classList.toggle("hidden", !urConn);

    const spBody = document.getElementById("smartProxyTableBody");
    if (spBody) {
      const shortEp = (disp) =>
        String(disp || "")
          .replace(/^(socks5h?|https?):\/\//i, "")
          .replace(/\.bringyour\.com/i, ".ur");
      const spHtml =
        smartList.length === 0
          ? `<tr><td colspan="8" style="text-align:center;color:var(--muted);padding:20px;">Smart Pool is empty. Connect URnetwork or paste proxy URLs above.</td></tr>`
          : smartList
              .map((p) => {
                const hCls = p.health === "healthy" ? "running" : p.health === "dead" ? "issue" : p.health === "unstable" || p.health === "busy" ? "waiting" : "idle";
                const epShort = shortEp(p.display);
                const tip = `${p.display}${p.exit_ip ? ` · Exit ${p.exit_ip}` : ""}`;
                return `
          <tr>
            <td title="${escHtml(tip)}">
              <div class="mono nf-proxy-ep">${escHtml(epShort)}</div>
              ${p.exit_ip ? `<div class="mono muted-xs">${escHtml(p.exit_ip)}</div>` : ""}
            </td>
            <td class="mono muted-xs">${escHtml((p.protocol || "http").toUpperCase())}</td>
            <td class="mono">${escHtml(p.country || "-")}</td>
            <td class="mono">${p.ping_ms > 0 ? Math.round(p.ping_ms) + " ms" : "-"}</td>
            <td><span class="status-badge ${hCls}">${escHtml(p.health || "untested")}</span></td>
            <td class="mono">${p.assigned_accounts || 0}</td>
            <td class="mono muted-xs">${fmtBytes(p.bytes_used || 0)}</td>
            <td class="text-right">
              <div class="nf-proxy-actions">
                <button class="btn-xs btn-ghost" onclick="testSingleProxy(${p.id})">Test</button>
                ${p.external_id ? `<button class="btn-xs btn-ghost" onclick="rotateProxy(${p.id})">Rotate</button>` : ""}
                <button class="btn-xs ${p.enabled ? "btn-cyan" : "btn-ghost"}" onclick="toggleProxy(${p.id}, ${!p.enabled})">${p.enabled ? "On" : "Off"}</button>
                <button class="btn-xs btn-danger-ghost" onclick="deleteProxy(${p.id})">Del</button>
              </div>
            </td>
          </tr>`;
              })
              .join("");
      patchHtmlKeepScroll(spBody, spHtml, "smartProxyTableBody");
    }
  }

  // Custom My Proxies Table
  const tbody = document.getElementById("proxyTableBody");
  if (!tbody) return;
  const shortEpCustom = (disp) => String(disp || "").replace(/^(socks5h?|https?):\/\//i, "");
  const customHtml =
    customList.length === 0
      ? `<tr><td colspan="6" style="text-align:center;color:var(--muted);padding:20px;">No custom proxies yet. Folders on Smart Proxy work automatically.</td></tr>`
      : customList
          .map((p) => {
            const hCls = p.health === "healthy" ? "running" : p.health === "dead" ? "issue" : p.health === "unstable" || p.health === "busy" ? "waiting" : "idle";
            const ccPing = `${p.country || "-"}${p.ping_ms > 0 ? ` · ${Math.round(p.ping_ms)}ms` : ""}`;
            const tip = `${p.display}${p.exit_ip ? ` · Exit ${p.exit_ip}` : ""}`;
            return `
    <tr>
      <td title="${escHtml(tip)}">
        <div class="mono nf-proxy-ep">${escHtml(shortEpCustom(p.display))}</div>
        ${p.exit_ip ? `<div class="mono muted-xs">${escHtml(p.exit_ip)}</div>` : ""}
      </td>
      <td style="color:var(--muted);">${escHtml(p.group_name)}</td>
      <td class="mono muted-xs">${escHtml(ccPing)}</td>
      <td><span class="status-badge ${hCls}">${escHtml(p.health || "untested")}</span></td>
      <td class="mono">${p.assigned_accounts || 0}</td>
      <td class="text-right">
        <div class="nf-proxy-actions">
          <button class="btn-xs btn-ghost" onclick="testSingleProxy(${p.id})">Test</button>
          <button class="btn-xs ${p.enabled ? "btn-cyan" : "btn-ghost"}" onclick="toggleProxy(${p.id}, ${!p.enabled})">${p.enabled ? "On" : "Off"}</button>
          <button class="btn-xs btn-danger-ghost" onclick="deleteProxy(${p.id})">Del</button>
        </div>
      </td>
    </tr>`;
          })
          .join("");
  patchHtmlKeepScroll(tbody, customHtml, "proxyTableBody");
}

export async function bulkImportProxies(poolType = "custom") {
  const isSmart = poolType === "smart";
  const ta = document.getElementById(isSmart ? "smartPoolPasteInput" : "bulkProxiesInput");
  const raw_lines = ta?.value || "";
  const group_name = isSmart ? "SmartPool" : (document.getElementById("importProxyGroup")?.value.trim() || "Default");
  const country = (document.getElementById(isSmart ? "smartPoolCountry" : "importProxyCountry")?.value || "").trim().toUpperCase();
  if (!raw_lines.trim()) return showToast("Tempel minimal 1 proxy dulu.", true);
  try {
    const res = await api("/api/proxies/bulk", {
      method: "POST",
      body: JSON.stringify({ raw_lines, group_name, pool_type: poolType, country }),
    });
    if (ta) ta.value = "";
    updateProxyLineCount();
    showToast(`${res.added} proxy terenkripsi & tersimpan di ${isSmart ? "Smart Proxy Pool" : "My Proxies"}!`);
    await hooks.refreshOnce();
  } catch (err) {
    showToast(err.message, true);
  }
}

export async function testProxiesNow(poolType = null) {
  const btn = document.getElementById(poolType === "smart" ? "btnTestSmartProxies" : "btnTestCustomProxies");
  const orig = btn?.textContent || "Test";
  if (btn) {
    btn.disabled = true;
    btn.textContent = "Testing...";
  }
  try {
    const res = await api("/api/proxies/test", {
      method: "POST",
      body: JSON.stringify({ pool_type: poolType }),
    });
    showToast(`Test selesai (${res.total}): ${res.healthy} Healthy · ${res.busy} Busy · ${res.dead} Dead`, res.healthy === 0 && res.total > 0);
    await hooks.refreshOnce();
  } catch (err) {
    showToast(err.message, true);
  } finally {
    if (btn) {
      btn.disabled = false;
      btn.textContent = orig;
    }
  }
}

export async function testSingleProxy(id) {
  showToast(`Mengetes Proxy #${id}...`);
  try {
    const res = await api("/api/proxies/test", {
      method: "POST",
      body: JSON.stringify({ proxy_ids: [id] }),
    });
    const r = res.results?.[0];
    if (r?.ok) {
      showToast(`Proxy #${id} OK! ${r.country || "?"} · ${Math.round(r.ping_ms)} ms (${r.exit_ip || ""})`);
    } else {
      showToast(`Proxy #${id} gagal: ${r?.error || "timeout"}`, true);
    }
    await hooks.refreshOnce();
  } catch (err) {
    showToast(err.message, true);
  }
}

export async function rotateProxy(id) {
  showToast(`Me-rotate exit IP Proxy #${id}...`);
  try {
    await api(`/api/proxies/${id}/rotate`, { method: "POST" });
    showToast(`Exit IP Proxy #${id} berhasil di-rotate!`);
    await hooks.refreshOnce();
  } catch (err) {
    showToast(err.message, true);
  }
}

export async function spreadAccountsProxies() {
  try {
    const res = await api("/api/proxies/spread", {
      method: "POST",
      body: JSON.stringify({}),
    });
    showToast(`${res.total} akun disebar merata (${res.reassigned} diperbarui).`);
    await hooks.refreshOnce();
  } catch (err) {
    showToast(err.message, true);
  }
}

export async function connectUrnetwork() {
  const raw = (document.getElementById("urCredentialInput")?.value || "").trim();
  if (!raw) return showToast("Masukkan URnetwork API Key (urn_...) atau Auth Code dulu.", true);
  const btn = document.getElementById("btnUrConnect");
  if (btn) {
    btn.disabled = true;
    btn.textContent = "Menghubungkan...";
  }
  const payload = raw.startsWith("urn_") ? { api_key: raw } : { auth_code: raw };
  try {
    const res = await api("/api/urnetwork/connect", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    const urEl = document.getElementById("urCredentialInput");
    if (urEl) urEl.value = "";
    showToast(`URnetwork terhubung! ${res.synced} proxy disinkronkan ke Smart Pool.`);
    await hooks.refreshOnce();
  } catch (err) {
    showToast(err.message, true);
  } finally {
    if (btn) {
      btn.disabled = false;
      btn.textContent = "Connect & Sync ur.io";
    }
  }
}

export async function syncUrnetwork() {
  showToast("Sinkronisasi proxy dari ur.io...");
  try {
    const res = await api("/api/urnetwork/sync", { method: "POST" });
    showToast(`Sync ur.io selesai: ${res.synced} proxy di Smart Pool!`);
    await hooks.refreshOnce();
  } catch (err) {
    showToast(err.message, true);
  }
}

export async function disconnectUrnetwork() {
  if (!confirm("Putuskan koneksi API URnetwork?")) return;
  try {
    await api("/api/urnetwork/disconnect", { method: "DELETE" });
    showToast("Koneksi URnetwork diputuskan.");
    await hooks.refreshOnce();
  } catch (err) {
    showToast(err.message, true);
  }
}

export async function provisionUrnetwork() {
  const rawC = document.getElementById("urProvCountries")?.value || "AUTO";
  const countries = rawC.split(",").map((s) => s.trim().toUpperCase()).filter(Boolean);
  const protocol = document.getElementById("urProvProto")?.value || "socks5h";
  const count_per_country = Number(document.getElementById("urProvCount")?.value) || 1;
  const btn = document.getElementById("btnUrProvision");
  if (btn) {
    btn.disabled = true;
    btn.textContent = "Membuat proxy...";
  }
  try {
    const res = await api("/api/urnetwork/provision", {
      method: "POST",
      body: JSON.stringify({ countries, count_per_country, protocol, residential_only: true, unique_exit: true }),
    });
    showToast(`URnetwork: ${res.created} sticky proxy dibuat` + (res.errors?.length ? ` (${res.errors[0]})` : "!"), res.created === 0);
    await hooks.refreshOnce();
  } catch (err) {
    showToast(err.message, true);
  } finally {
    if (btn) {
      btn.disabled = false;
      btn.textContent = "+ Auto-Create Sticky Residential Proxies";
    }
  }
}

export async function toggleProxy(id, enabled) {
  try {
    await api(`/api/proxies/${id}`, { method: "PATCH", body: JSON.stringify({ enabled }) });
    await hooks.refreshOnce();
  } catch (err) {
    showToast(err.message, true);
  }
}

export async function deleteProxy(id) {
  try {
    await api(`/api/proxies/${id}`, { method: "DELETE" });
    await hooks.refreshOnce();
  } catch (err) {
    showToast(err.message, true);
  }
}

export async function clearAllProxies(poolType = "custom") {
  if (!confirm(`Hapus semua proxy di ${poolType === "smart" ? "Smart Proxy Pool" : "My Proxies"}?`)) return;
  try {
    const res = await api(`/api/proxies?pool_type=${encodeURIComponent(poolType)}`, { method: "DELETE" });
    showToast(`Menghapus ${res.removed} proxy.`);
    await hooks.refreshOnce();
  } catch (err) {
    showToast(err.message, true);
  }
}
