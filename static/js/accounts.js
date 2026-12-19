/**
 * Folders/Vaults, account list, bulk selection, .txt import, copy cookies modal, and cookie checker.
 */

import { store, hooks } from "./state.js";
import { api, copyTextToClipboard, showToast } from "./api.js";
import { escHtml, fmtCompact, fmtUptime, initialsOf } from "./format.js";
import { folderIconSvg, getIssueMeta, patchHtmlKeepScroll, renderAccStatusBadge, renderColorSwatches, setTxt } from "./components.js";

export function setAccIssueFilter(code) {
  store.accIssueCodeFilter = store.accIssueCodeFilter === code ? null : code;
  if (store.accIssueCodeFilter) {
    store.accStatusFilter = "issue";
    document.querySelectorAll("#accStatusFilterPills .pill").forEach((b) => {
      b.classList.toggle("active", b.dataset.accfilter === "issue");
    });
  }
  renderVault();
}

export function toggleVaultProxyFields() {
  const mode = document.getElementById("vaultProxyModeSelect")?.value || "smart";
  document.getElementById("vaultProxyGroupWrap")?.classList.toggle("hidden", mode !== "custom");
  document.getElementById("vaultProxyCountriesWrap")?.classList.toggle("hidden", mode !== "countries");
  if (mode === "countries") renderVaultCountryPicker();
}

export function toggleVaultCountry(code) {
  const cc = String(code || "").toUpperCase();
  if (store.vaultSelectedCountries.has(cc)) store.vaultSelectedCountries.delete(cc);
  else store.vaultSelectedCountries.add(cc);
  renderVaultCountryPicker();
}

export function renderVaultCountryPicker() {
  const box = document.getElementById("vaultCountryPicker");
  if (!box) return;
  const countries = store.state?.smartproxy?.countries || [];
  box.innerHTML = countries
    .map((c) => {
      const sel = store.vaultSelectedCountries.has(c.code);
      return `<button type="button" class="nf-cc-chip ${sel ? "selected" : ""}" onclick="toggleVaultCountry('${escHtml(c.code)}')">
        <span class="mono">${escHtml(c.code)}</span>
        <span>${escHtml(c.name)}</span>
        <span class="nf-load-pill ${escHtml(c.status.toLowerCase())}" style="padding:1px 5px;font-size:9.5px;">${escHtml(c.status)}</span>
      </button>`;
    })
    .join("");
}

export function openVaultModal(vaultId = null) {
  const games = store.state?.games || [];
  const gSel = document.getElementById("vaultGameSelect");
  if (gSel) {
    gSel.innerHTML = games
      .map((g) => `<option value="${g.id}">${escHtml(g.name)}${g.place_id ? ` (${g.place_id})` : ""}</option>`)
      .join("");
  }
  const existing = vaultId ? (store.state?.vaults || []).find((v) => v.id === vaultId) : null;
  document.getElementById("vaultModalTitle").textContent = existing ? `Edit Folder: ${existing.name}` : "New Folder";
  document.getElementById("vaultEditId").value = existing ? String(existing.id) : "";
  document.getElementById("vaultNameInput").value = existing ? existing.name : "";
  document.getElementById("vaultNotesInput").value = existing ? existing.notes || "" : "";
  if (existing && existing.game_id && gSel) gSel.value = String(existing.game_id);
  else if (store.selectedGameId && gSel) gSel.value = String(store.selectedGameId);
  renderColorSwatches("vaultColorSwatches", "vaultColorSelect", existing ? existing.color || "#10b981" : "#10b981");
  const pmSel = document.getElementById("vaultProxyModeSelect");
  if (pmSel) pmSel.value = existing ? existing.proxy_mode || "smart" : "smart";
  const pgInp = document.getElementById("vaultProxyGroupInput");
  if (pgInp) pgInp.value = existing ? existing.proxy_group || "Default" : "Default";
  store.vaultSelectedCountries = new Set((existing?.proxy_countries || []).map((x) => String(x).toUpperCase()));
  toggleVaultProxyFields();
  document.getElementById("vaultModal").classList.remove("hidden");
}

export function closeVaultModal() {
  document.getElementById("vaultModal").classList.add("hidden");
}

export function openImportAccountsModal() {
  const vaults = store.state?.vaults || [];
  const impSel = document.getElementById("importVaultSelect");
  if (impSel) {
    impSel.innerHTML = vaults
      .map((v) => `<option value="${v.id}">${escHtml(v.name)} — ${escHtml(v.game_name)}</option>`)
      .join("");
    if (store.selectedVaultId !== null && vaults.some((v) => v.id === store.selectedVaultId)) {
      impSel.value = String(store.selectedVaultId);
    }
  }
  updateImportLineCount();
  document.getElementById("importAccountsModal")?.classList.remove("hidden");
  setTimeout(() => document.getElementById("bulkCookiesInput")?.focus(), 40);
}

export function closeImportAccountsModal() {
  document.getElementById("importAccountsModal")?.classList.add("hidden");
}

export function clearImportTextarea() {
  const ta = document.getElementById("bulkCookiesInput");
  if (ta) ta.value = "";
  const fi = document.getElementById("importTxtInput");
  if (fi) fi.value = "";
  const badge = document.getElementById("importTxtBadge");
  if (badge) {
    badge.textContent = "";
    badge.classList.add("hidden");
  }
  updateImportLineCount();
}

export async function handleImportTxtFiles(fileList) {
  const files = Array.from(fileList || []).filter((f) => f && (f.name.toLowerCase().endsWith(".txt") || (f.type || "").startsWith("text/")));
  if (files.length === 0) {
    showToast("Pilih file .txt terlebih dahulu.", true);
    return;
  }
  const ta = document.getElementById("bulkCookiesInput");
  if (!ta) return;
  const chunks = [];
  let loadedLines = 0;
  for (const f of files) {
    try {
      const txt = await f.text();
      const cleaned = txt.replace(/\r\n/g, "\n").replace(/\r/g, "\n").trim();
      if (cleaned) {
        chunks.push(cleaned);
        loadedLines += cleaned.split("\n").map((l) => l.trim()).filter((l) => l && !l.startsWith("#")).length;
      }
    } catch (_) {}
  }
  if (chunks.length === 0) {
    showToast("File .txt kosong atau tidak ada baris valid.", true);
    return;
  }
  const existing = ta.value.trim();
  ta.value = existing ? `${existing}\n${chunks.join("\n")}` : chunks.join("\n");
  updateImportLineCount();
  const badge = document.getElementById("importTxtBadge");
  if (badge) {
    const label = files.length === 1 ? files[0].name : `${files.length} files`;
    badge.textContent = `${label} (+${loadedLines})`;
    badge.classList.remove("hidden");
  }
  const fi = document.getElementById("importTxtInput");
  if (fi) fi.value = "";
  showToast(`Loaded ${loadedLines} line(s) from ${files.length === 1 ? files[0].name : `${files.length} .txt files`}.`);
}

export function handleImportTxtDrop(event) {
  event.preventDefault();
  document.getElementById("importTxtDropzone")?.classList.remove("drag-over");
  if (event.dataTransfer?.files?.length) {
    handleImportTxtFiles(event.dataTransfer.files);
  }
}

export function openCopyCookiesModal(preselectIds = null) {
  const modal = document.getElementById("copyCookiesModal");
  if (!modal) return;
  const vaults = store.state?.vaults || [];
  const fSel = document.getElementById("copyFolderFilter");
  if (fSel) {
    fSel.innerHTML =
      `<option value="ALL">All Folders (${(store.state?.accounts || []).length})</option>` +
      vaults
        .map((v) => {
          const cnt = (store.state?.accounts || []).filter((a) => a.vault_id === v.id).length;
          return `<option value="${v.id}">${escHtml(v.name)} (${cnt})</option>`;
        })
        .join("");
    if (Array.isArray(preselectIds) && preselectIds.length > 0) {
      fSel.value = "ALL";
    } else if (store.selectedVaultId !== null && vaults.some((v) => v.id === store.selectedVaultId)) {
      fSel.value = String(store.selectedVaultId);
    } else {
      fSel.value = "ALL";
    }
  }
  const searchEl = document.getElementById("copySearchInput");
  if (searchEl) searchEl.value = "";

  store.copySelectedIds.clear();
  const allIdSet = new Set((store.state?.accounts || []).map((a) => Number(a.id)));
  if (Array.isArray(preselectIds) && preselectIds.length > 0) {
    for (const id of preselectIds) {
      if (allIdSet.has(Number(id))) store.copySelectedIds.add(Number(id));
    }
  } else if (store.selectedAccountIds.size > 0) {
    for (const id of store.selectedAccountIds) {
      if (allIdSet.has(Number(id))) store.copySelectedIds.add(Number(id));
    }
  }

  setCopyCookieFormat(store.copyCookieFormat);
  renderCopyCookiesList();
  modal.classList.remove("hidden");
}

export function closeCopyCookiesModal() {
  document.getElementById("copyCookiesModal")?.classList.add("hidden");
}

export function setCopyCookieFormat(fmt) {
  store.copyCookieFormat = fmt === "cookie" ? "cookie" : "usn_pw_cookie";
  document.querySelectorAll("#copyFormatPicker .nf-copy-fmt-card").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.fmt === store.copyCookieFormat);
  });
  updateCopyCookieSummary();
}

export function getVisibleCopyAccounts() {
  const all = store.state?.accounts || [];
  const fv = document.getElementById("copyFolderFilter")?.value || "ALL";
  const q = (document.getElementById("copySearchInput")?.value || "").toLowerCase().trim();
  return all.filter((a) => {
    if (fv !== "ALL" && String(a.vault_id || "") !== String(fv)) return false;
    if (q && !`${a.label} ${a.group_name} ${a.status}`.toLowerCase().includes(q)) return false;
    return true;
  });
}

export function updateCopyCookieSummary() {
  const all = store.state?.accounts || [];
  const chosen = all.filter((a) => store.copySelectedIds.has(Number(a.id)));
  const cnt = chosen.length;
  setTxt("copySelectedSummary", `${cnt} account${cnt === 1 ? "" : "s"} selected`);
  const copyBtn = document.getElementById("btnCopyCookiesRun");
  const dlBtn = document.getElementById("btnDownloadCookiesTxt");
  if (copyBtn) copyBtn.disabled = cnt === 0;
  if (dlBtn) dlBtn.disabled = cnt === 0;

  const notice = document.getElementById("copyPwNotice");
  if (notice) {
    if (store.copyCookieFormat === "usn_pw_cookie") {
      const noPw = chosen.filter((a) => !a.has_password).length;
      if (cnt > 0 && noPw > 0) {
        notice.textContent = `Catatan: ${noPw}/${cnt} akun terpilih di-import tanpa password (akan terformat usn::cookie). Import baru dengan usn:pw:cookie otomatis menyimpan password terenkripsi.`;
      } else {
        notice.textContent = "Format baris: username:password:cookie";
      }
    } else {
      notice.textContent = "Format baris: hanya .ROBLOSECURITY cookie";
    }
  }
}

export function toggleCopyAccountId(aid, checked) {
  const id = Number(aid);
  if (checked) store.copySelectedIds.add(id);
  else store.copySelectedIds.delete(id);
  const row = document.querySelector(`#copyCookiesList .nf-copy-row[data-aid="${id}"]`);
  if (row) row.classList.toggle("selected", checked);
  updateCopyCookieSummary();
}

export function copyCookiesSelectVisible(selectAll) {
  const vis = getVisibleCopyAccounts();
  for (const a of vis) {
    if (selectAll) store.copySelectedIds.add(Number(a.id));
    else store.copySelectedIds.delete(Number(a.id));
  }
  renderCopyCookiesList();
}

export function renderCopyCookiesList() {
  const box = document.getElementById("copyCookiesList");
  if (!box) return;
  const vis = getVisibleCopyAccounts();
  if (vis.length === 0) {
    box.innerHTML = `<div class="muted-xs" style="text-align:center;padding:24px 12px;">Tidak ada akun yang cocok.</div>`;
    updateCopyCookieSummary();
    return;
  }
  box.innerHTML = vis
    .map((a) => {
      const checked = store.copySelectedIds.has(Number(a.id));
      return `
        <label class="nf-copy-row ${checked ? "selected" : ""}" data-aid="${a.id}">
          <input type="checkbox" class="nf-sel-cb" ${checked ? "checked" : ""} onchange="toggleCopyAccountId(${a.id}, this.checked)" />
          <div class="nf-copy-row-main">
            <strong class="mono">${escHtml(a.label)}</strong>
            <span class="muted-xs">${escHtml(a.vault_name || a.group_name)}</span>
          </div>
          <div class="nf-copy-row-badges">
            ${a.has_password ? `<span class="nf-pw-pill mono" title="Password tersimpan terenkripsi">pw</span>` : ""}
            ${renderAccStatusBadge(a, false)}
          </div>
        </label>`;
    })
    .join("");
  updateCopyCookieSummary();
}

export async function executeCopyCookies(mode = "copy") {
  const ids = [...store.copySelectedIds];
  if (ids.length === 0) return showToast("Pilih minimal 1 akun dulu.", true);
  const copyBtn = document.getElementById("btnCopyCookiesRun");
  const dlBtn = document.getElementById("btnDownloadCookiesTxt");
  if (copyBtn) copyBtn.disabled = true;
  if (dlBtn) dlBtn.disabled = true;
  try {
    const res = await api("/api/accounts/export-cookies", {
      method: "POST",
      body: JSON.stringify({ account_ids: ids, format: store.copyCookieFormat }),
    });
    const fmtLabel = res.format === "usn_pw_cookie" ? "usn:pw:cookie" : "cookie";
    if (mode === "download") {
      const blob = new Blob([res.text + "\n"], { type: "text/plain;charset=utf-8" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `naathfarm_${res.format === "usn_pw_cookie" ? "usn_pw_cookie" : "cookies"}_${res.count}.txt`;
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      URL.revokeObjectURL(url);
      showToast(`Downloaded ${res.count} account(s) (${fmtLabel}).`);
      closeCopyCookiesModal();
    } else {
      const copied = await copyTextToClipboard(res.text);
      if (!copied) {
        showToast("Gagal akses clipboard browser — coba pakai Download .txt.", true);
        return;
      }
      const pwWarn =
        res.format === "usn_pw_cookie" && res.missing_password > 0
          ? ` (${res.missing_password} tanpa pw tersimpan)`
          : "";
      showToast(`Copied ${res.count} account(s) [${fmtLabel}]${pwWarn}.`);
      closeCopyCookiesModal();
    }
  } catch (err) {
    showToast(err.message || "Gagal export cookie.", true);
  } finally {
    updateCopyCookieSummary();
  }
}

export function updateImportLineCount() {
  const txt = document.getElementById("bulkCookiesInput")?.value || "";
  const lines = txt.split("\n").map((l) => l.trim()).filter((l) => l && !l.startsWith("#"));
  const el = document.getElementById("importLineCount");
  if (el) el.textContent = `${lines.length} ${lines.length === 1 ? "line" : "lines"}`;
}

export async function saveVaultForm() {
  const editId = document.getElementById("vaultEditId").value;
  const name = document.getElementById("vaultNameInput").value.trim();
  const game_id = Number(document.getElementById("vaultGameSelect").value) || null;
  const color = document.getElementById("vaultColorSelect").value || "#10b981";
  const proxy_mode = document.getElementById("vaultProxyModeSelect")?.value || "smart";
  const proxy_group = document.getElementById("vaultProxyGroupInput")?.value.trim() || "Default";
  const proxy_countries = [...store.vaultSelectedCountries];
  const notes = document.getElementById("vaultNotesInput").value.trim();
  if (!name) return showToast("Folder name is required.", true);
  try {
    if (editId) {
      await api(`/api/vaults/${editId}`, {
        method: "PUT",
        body: JSON.stringify({ name, game_id, color, proxy_mode, proxy_group, proxy_countries, notes }),
      });
      showToast(`Folder '${name}' updated.`);
    } else {
      const res = await api("/api/vaults", {
        method: "POST",
        body: JSON.stringify({ name, game_id, color, proxy_mode, proxy_group, proxy_countries, notes }),
      });
      store.selectedVaultId = res.id;
      showToast(`Folder '${name}' created.`);
    }
    closeVaultModal();
    await hooks.refreshOnce();
  } catch (err) {
    showToast(err.message, true);
  }
}

export async function deleteVaultById(vaultId) {
  const v = (store.state?.vaults || []).find((x) => x.id === vaultId);
  if (!v) return;
  if (!confirm(`Delete folder '${v.name}'? Its accounts will move to your main folder.`)) return;
  try {
    await api(`/api/vaults/${vaultId}`, { method: "DELETE" });
    if (store.selectedVaultId === vaultId) store.selectedVaultId = null;
    showToast(`Folder '${v.name}' deleted.`);
    await hooks.refreshOnce();
  } catch (err) {
    showToast(err.message, true);
  }
}

export async function startVaultFleet(vaultId) {
  const v = (store.state?.vaults || []).find((x) => x.id === vaultId);
  const g = v ? (store.state?.games || []).find((x) => x.id === v.game_id) : null;
  const profId =
    (g && g.default_profile_id) ||
    Number(document.getElementById("launchProfileSelect")?.value) ||
    store.state?.profiles?.[0]?.id;
  if (!profId) return showToast("No launch profile available.", true);
  try {
    const res = await api("/api/fleet/start", {
      method: "POST",
      body: JSON.stringify({ profile_id: profId, vault_id: vaultId, target: "local" }),
    });
    const skipNote = res.skipped_flagged > 0 ? ` (${res.skipped_flagged} flagged dilewati)` : "";
    showToast(`Started ${res.queued} accounts in '${v?.name || vaultId}'${skipNote}.`);
  } catch (err) {
    showToast(err.message, true);
  }
}

export async function moveAccountVault(accountId, newVaultId) {
  try {
    await api(`/api/accounts/${accountId}`, {
      method: "PATCH",
      body: JSON.stringify({ vault_id: Number(newVaultId) }),
    });
    showToast("Moved account to folder.");
    await hooks.refreshOnce();
  } catch (err) {
    showToast(err.message, true);
  }
}

export function pruneSelectedAccounts() {
  if (!store.state?.accounts) return;
  const live = new Set(store.state.accounts.map((a) => Number(a.id)));
  for (const id of [...store.selectedAccountIds]) {
    if (!live.has(id)) store.selectedAccountIds.delete(id);
  }
}

export function toggleAccountSelection(viewName, id, checked, ev) {
  const numId = Number(id);
  const vis = store.visibleAccountIdsByView[viewName] || [];
  if (ev && ev.shiftKey && store.lastClickedAccountByView[viewName] !== null) {
    const aIdx = vis.indexOf(store.lastClickedAccountByView[viewName]);
    const bIdx = vis.indexOf(numId);
    if (aIdx >= 0 && bIdx >= 0) {
      const [lo, hi] = aIdx < bIdx ? [aIdx, bIdx] : [bIdx, aIdx];
      for (let i = lo; i <= hi; i++) {
        if (checked) store.selectedAccountIds.add(vis[i]);
        else store.selectedAccountIds.delete(vis[i]);
      }
    } else if (checked) {
      store.selectedAccountIds.add(numId);
    } else {
      store.selectedAccountIds.delete(numId);
    }
  } else {
    if (checked) store.selectedAccountIds.add(numId);
    else store.selectedAccountIds.delete(numId);
  }
  store.lastClickedAccountByView[viewName] = numId;
  syncBulkSelectionUI();
  hooks.renderAll();
}

export function toggleSelectAllVisible(viewName, checked) {
  const vis = store.visibleAccountIdsByView[viewName] || [];
  for (const id of vis) {
    if (checked) store.selectedAccountIds.add(id);
    else store.selectedAccountIds.delete(id);
  }
  syncBulkSelectionUI();
  hooks.renderAll();
}

export function clearAccountSelection() {
  store.selectedAccountIds.clear();
  syncBulkSelectionUI();
  hooks.renderAll();
}

export function syncBulkSelectionUI() {
  pruneSelectedAccounts();
  const selArr = [...store.selectedAccountIds];
  const cnt = selArr.length;

  const cbMap = [
    ["overview", "ovSelectAllCb", "ovBulkBar"],
    ["results", "tsSelectAllCb", "tsBulkBar"],
    ["accounts", "accSelectAllCb", "accBulkBar"],
  ];

  for (const [viewName, cbId, barId] of cbMap) {
    const vis = store.visibleAccountIdsByView[viewName] || [];
    const visSelected = vis.filter((id) => store.selectedAccountIds.has(id)).length;
    const cb = document.getElementById(cbId);
    if (cb) {
      cb.checked = vis.length > 0 && visSelected === vis.length;
      cb.indeterminate = visSelected > 0 && visSelected < vis.length;
    }
    const bar = document.getElementById(barId);
    if (bar) {
      if (cnt === 0) {
        bar.classList.add("hidden");
        bar.innerHTML = "";
      } else {
        bar.classList.remove("hidden");
        const dis = store.bulkActionRunning ? "disabled" : "";
        bar.innerHTML = `
          <div class="nf-bulk-left">
            <span class="nf-bulk-count mono">${cnt}</span>
            <span>account${cnt > 1 ? "s" : ""} selected</span>
            ${vis.length > 0 && visSelected < vis.length ? `<button type="button" class="btn-xs btn-ghost" onclick="toggleSelectAllVisible('${viewName}', true)" ${dis}>Select all ${vis.length} visible</button>` : ""}
          </div>
          <div class="nf-bulk-actions">
            <button type="button" class="btn btn-cyan btn-sm" onclick="bulkActionSelected('start')" ${dis}>▶ Start (${cnt})</button>
            <button type="button" class="btn btn-ghost btn-sm" onclick="bulkActionSelected('restart')" ${dis}>↻ Restart (${cnt})</button>
            <button type="button" class="btn btn-danger-ghost btn-sm" onclick="bulkActionSelected('stop')" ${dis}>■ Stop (${cnt})</button>
            <button type="button" class="btn btn-ghost btn-sm" onclick="openCopyCookiesModal([...selectedAccountIds])" ${dis}>Copy Cookies</button>
            <button type="button" class="btn btn-ghost btn-sm" onclick="clearAccountSelection()" ${dis}>Clear</button>
          </div>`;
      }
    }
  }
}

export async function bulkActionSelected(action) {
  pruneSelectedAccounts();
  const ids = [...store.selectedAccountIds];
  if (ids.length === 0 || store.bulkActionRunning) return;
  store.bulkActionRunning = true;
  syncBulkSelectionUI();
  try {
    if (action === "start") {
      const selProf = Number(document.getElementById("launchProfileSelect")?.value || store.state?.profiles?.[0]?.id || 1);
      const res = await api("/api/fleet/start", {
        method: "POST",
        body: JSON.stringify({ profile_id: selProf, account_ids: ids }),
      });
      showToast(`Started ${res.started ?? ids.length} selected account(s).`);
    } else if (action === "stop") {
      const results = await Promise.allSettled(
        ids.map((id) => api(`/api/accounts/${id}/stop`, { method: "POST" }))
      );
      const okCnt = results.filter((r) => r.status === "fulfilled").length;
      showToast(`Stopped ${okCnt}/${ids.length} selected account(s).`, okCnt === 0);
    } else if (action === "restart") {
      let okCnt = 0;
      for (let i = 0; i < ids.length; i++) {
        try {
          await api(`/api/accounts/${ids[i]}/restart`, { method: "POST" });
          okCnt++;
        } catch (_) {}
        if (i + 1 < ids.length) await new Promise((r) => setTimeout(r, 220));
      }
      showToast(`Restarted ${okCnt}/${ids.length} selected account(s).`, okCnt === 0);
    }
    await hooks.refreshOnce();
  } catch (err) {
    showToast(err.message || "Bulk action failed", true);
  } finally {
    store.bulkActionRunning = false;
    syncBulkSelectionUI();
  }
}

export async function restartAccount(id) {
  try {
    await api(`/api/accounts/${id}/restart`, { method: "POST" });
    showToast("Tab di-restart.");
  } catch (err) {
    showToast(err.message, true);
  }
}

export async function stopAccount(id) {
  try {
    await api(`/api/accounts/${id}/stop`, { method: "POST" });
    showToast("Tab dihentikan.");
  } catch (err) {
    showToast(err.message, true);
  }
}

export function selectVaultTab(vaultId) {
  store.selectedVaultId = vaultId;
  hooks.renderTopBar();
  renderVault();
}

export function setAccFilter(f) {
  store.accStatusFilter = f;
  if (f !== "issue") store.accIssueCodeFilter = null;
  document.querySelectorAll("#accStatusFilterPills .pill").forEach((b) => {
    b.classList.toggle("active", b.dataset.accfilter === f);
  });
  renderVault();
}

export function renderVault() {
  if (!store.state) return;
  const vaults = store.state.vaults || [];
  const allAccounts = store.state.accounts || [];

  // 1. Render Folder Cards Strip
  const vGrid = document.getElementById("vaultsGrid");
  if (vGrid) {
    const runningAll = allAccounts.filter((a) => a.status === "running").length;
    const allCard = `
      <div class="nf-folder-card ${store.selectedVaultId === null ? "active" : ""}" onclick="selectVaultTab(null)">
        <div class="nf-vault-top">
          <div class="nf-vault-title">
            <span class="nf-folder-icon" style="background:rgba(56,189,248,0.12);">${folderIconSvg("#38bdf8", 16)}</span>
            <span class="nf-folder-name">All Folders</span>
          </div>
          <strong class="mono text-emerald" style="font-size:12px;">${runningAll}/${allAccounts.length}</strong>
        </div>
        <div class="nf-folder-sub">
          <span>${vaults.length} ${vaults.length === 1 ? "folder" : "folders"}</span>
          <span class="mono">${allAccounts.filter((a) => a.status === "issue").length} issues</span>
        </div>
      </div>`;

    const folderCards = vaults
      .map((v) => {
        const col = v.color || "#10b981";
        const pm = v.proxy_mode || "smart";
        const pmLabel =
          pm === "direct"
            ? "Direct"
            : pm === "premium"
            ? "Premium"
            : pm === "custom"
            ? v.proxy_group || "My Proxies"
            : pm === "countries" && (v.proxy_countries || []).length > 0
            ? (v.proxy_countries || []).join(", ")
            : "Smart Proxy";
        return `
      <div class="nf-folder-card ${store.selectedVaultId === v.id ? "active" : ""}" onclick="selectVaultTab(${v.id})">
        <div class="nf-vault-top">
          <div class="nf-vault-title" style="min-width:0;">
            <span class="nf-folder-icon" style="background:${escHtml(col)}1c;">${folderIconSvg(col, 16)}</span>
            <span class="nf-folder-name">${escHtml(v.name)}</span>
          </div>
          <strong class="mono text-emerald" style="font-size:12px;flex-shrink:0;">${v.running_accounts}/${v.total_accounts}</strong>
        </div>
        <div class="nf-folder-sub">
          <span style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">${escHtml(v.game_name)}</span>
          ${v.issue_accounts > 0 ? `<span class="text-red mono">${v.issue_accounts} issue</span>` : `<span class="mono">${escHtml(pmLabel)}</span>`}
        </div>
        <div class="nf-folder-footer" onclick="event.stopPropagation()">
          <button class="btn-xs btn-cyan" onclick="startVaultFleet(${v.id})">Start</button>
          <div style="display:flex;gap:4px;">
            <button class="btn-xs btn-ghost" onclick="openVaultModal(${v.id})">Edit</button>
            ${vaults.length > 1 ? `<button class="btn-xs btn-danger-ghost" onclick="deleteVaultById(${v.id})">Delete</button>` : ""}
          </div>
        </div>
      </div>`;
      })
      .join("");

    patchHtmlKeepScroll(vGrid, allCard + folderCards, "vaultsGrid");
  }

  // 2. Sync Import Target Folder dropdown (inside modal)
  const impSel = document.getElementById("importVaultSelect");
  if (impSel) {
    const prev = impSel.value;
    const opts = vaults
      .map((v) => `<option value="${v.id}">${escHtml(v.name)} — ${escHtml(v.game_name)}</option>`)
      .join("");
    if (store._htmlCache["importVaultSelect"] !== opts) {
      store._htmlCache["importVaultSelect"] = opts;
      impSel.innerHTML = opts;
    }
    if (store.selectedVaultId !== null && vaults.some((v) => v.id === store.selectedVaultId)) {
      impSel.value = String(store.selectedVaultId);
    } else if (prev && vaults.some((v) => String(v.id) === prev)) {
      impSel.value = prev;
    }
  }

  // 3. Filter Accounts Table by folder, status pill, and search
  const activeVault = store.selectedVaultId !== null ? vaults.find((v) => v.id === store.selectedVaultId) : null;
  const titleEl = document.getElementById("vaultListTitle");
  if (titleEl) {
    titleEl.innerHTML = activeVault
      ? `<span style="display:inline-flex;align-items:center;gap:8px;">${folderIconSvg(activeVault.color || "#10b981", 16)} ${escHtml(activeVault.name)}</span>`
      : "All Accounts";
  }

  // Issue breakdown strip (shows Captcha / Facelock / Cookie Expired / Proxy counts at a glance)
  const scopedAccounts = activeVault ? allAccounts.filter((a) => a.vault_id === activeVault.id) : allAccounts;
  const issueBar = document.getElementById("accIssueSummaryBar");
  if (issueBar) {
    const issueCounts = {};
    let totalIss = 0;
    for (const a of scopedAccounts) {
      const im = getIssueMeta(a);
      if (!im) continue;
      totalIss += 1;
      if (!issueCounts[im.code]) issueCounts[im.code] = { code: im.code, label: im.label, count: 0 };
      issueCounts[im.code].count += 1;
    }
    if (totalIss === 0) {
      issueBar.classList.add("hidden");
      store.accIssueCodeFilter = null;
    } else {
      issueBar.classList.remove("hidden");
      const chipsHtml = Object.values(issueCounts)
        .sort((x, y) => y.count - x.count)
        .map(
          (ic) =>
            `<button type="button" class="nf-issue-chip ${store.accIssueCodeFilter === ic.code ? "active" : ""}" onclick="setAccIssueFilter('${escHtml(ic.code)}')"><span class="status-badge issue-${escHtml(ic.code)}" style="padding:1px 6px;font-size:10px;">${escHtml(ic.label)}</span><span class="mono">${ic.count}</span></button>`
        )
        .join("");
      const clearBtn = store.accIssueCodeFilter
        ? `<button type="button" class="btn-xs btn-ghost" onclick="setAccIssueFilter(null)">Clear</button>`
        : "";
      patchHtmlKeepScroll(issueBar, `<span class="nf-issue-bar-lbl">Issues (${totalIss}):</span>${chipsHtml}${clearBtn}`, "accIssueSummaryBar");
    }
  }

  const q = (document.getElementById("accSearchInput")?.value || "").toLowerCase().trim();
  const filtered = allAccounts.filter((a) => {
    if (activeVault && a.vault_id !== activeVault.id) return false;
    if (store.accStatusFilter === "running" && a.status !== "running") return false;
    if (store.accStatusFilter === "valid" && !(a.status === "running" || a.activity === "Cookie Valid")) return false;
    if (store.accStatusFilter === "issue" && a.status !== "issue") return false;
    if (store.accStatusFilter === "spare" && !a.is_spare) return false;
    if (store.accIssueCodeFilter) {
      const im = getIssueMeta(a);
      if (!im || im.code !== store.accIssueCodeFilter) return false;
    }
    if (q) {
      const hay = `${a.label} ${a.group_name} ${a.activity || ""} ${a.issue_label || ""} ${a.last_error || ""} ${a.proxy_country || ""}`.toLowerCase();
      if (!hay.includes(q)) return false;
    }
    return true;
  });

  const cntEl = document.getElementById("vaultShownCount");
  if (cntEl) cntEl.textContent = String(filtered.length);

  store.visibleAccountIdsByView.accounts = filtered.map((a) => Number(a.id));
  const tbody = document.getElementById("vaultTableBody");
  if (!tbody) return;
  if (filtered.length === 0) {
    const emptyMsg =
      allAccounts.length === 0
        ? `<strong>No accounts yet</strong><span>Import cookies into a folder to start farming.</span><button class="btn btn-cyan btn-sm" style="margin-top:4px;" onclick="openImportAccountsModal()">+ Import Accounts</button>`
        : `<strong>No matching accounts</strong><span>Try another folder or clear the search filter.</span>`;
    patchHtmlKeepScroll(tbody, `<tr><td colspan="8"><div class="nf-empty-box">${emptyMsg}</div></td></tr>`, "vaultTableBody");
    syncBulkSelectionUI();
    return;
  }

  const vaultById = new Map(vaults.map((v) => [v.id, v]));
  const moveOptsByVaultId = new Map();
  const getMoveOpts = (vid) => {
    const key = vid ?? "__none__";
    let html = moveOptsByVaultId.get(key);
    if (html === undefined) {
      html = vaults
        .map((v) => `<option value="${v.id}" ${v.id === vid ? "selected" : ""}>${escHtml(v.name)}</option>`)
        .join("");
      moveOptsByVaultId.set(key, html);
    }
    return html;
  };
  const smGw = store.state?.smartproxy?.gateway;

  const rowsHtml = filtered
    .map((a) => {
      const isSel = store.selectedAccountIds.has(Number(a.id));
      const im = getIssueMeta(a);
      const moveOpts = getMoveOpts(a.vault_id);

      let proxyHtml = `<span class="nf-proxy-badge direct">Direct</span>`;
      if (a.vault_proxy_mode === "premium") {
        proxyHtml = `<span class="nf-proxy-badge premium">Premium</span>`;
      } else if (a.proxy_display) {
        const cc = a.proxy_country || (a.proxy_protocol || "PRX").toUpperCase();
        const ping = a.proxy_ping_ms > 0 ? ` · ${Math.round(a.proxy_ping_ms)}ms` : "";
        proxyHtml = `<span class="nf-proxy-badge" title="${escHtml(a.proxy_display)}">${escHtml(cc)}${ping}</span>`;
      } else if (a.vault_proxy_mode && a.vault_proxy_mode !== "direct") {
        const vObj = vaultById.get(a.vault_id);
        const vCcs = vObj?.proxy_countries || [];
        if (a.vault_proxy_mode === "countries" && vCcs.length > 0) {
          proxyHtml = `<span class="nf-proxy-badge" title="Smart Proxy (${escHtml(vCcs.join(", "))})">Smart · ${escHtml(vCcs.slice(0, 2).join(","))}</span>`;
        } else if (smGw && smGw.configured) {
          const ccLbl = smGw.default_country || "ID";
          proxyHtml = `<span class="nf-proxy-badge" title="Smart Residential Sticky (1 IP/account)">Smart · ${escHtml(ccLbl)}</span>`;
        } else {
          proxyHtml = `<span class="nf-proxy-badge direct">Smart Auto</span>`;
        }
      }

      const isRun = a.status === "running" || a.status === "joining";
      const ex = a.extra || {};
      const liveAct = im
        ? im.hint
        : a.activity && a.activity !== "-"
        ? a.activity
        : a.status === "running"
        ? "Farming"
        : a.status === "joining"
        ? "Joining server…"
        : "Idle";
      const progParts = [];
      if (ex.story) progParts.push(`Story ${ex.story}`);
      if (ex.best_wave || ex.wave) progParts.push(`Wave ${ex.best_wave || ex.wave}`);
      if (ex.level) progParts.push(`Lv.${ex.level}`);
      if (ex.gems) progParts.push(`${fmtCompact(ex.gems)} Gems`);
      if (progParts.length === 0 && a.secondary_metric && a.secondary_metric !== "-") {
        progParts.push(a.secondary_metric);
      }
      if (a.uptime_sec > 0) progParts.push(fmtUptime(a.uptime_sec));
      if (store.isOwner && a.ram_mb > 0) progParts.push(`${a.ram_mb.toFixed(0)} MB`);
      const progSub = progParts.join(" · ");
      const dotCls =
        a.status === "running" ? "live" : a.status === "joining" ? "joining" : a.status === "issue" ? "issue" : "";
      const errSubHtml =
        im && a.last_error
          ? `<div class="nf-acc-err-hint mono" title="${escHtml(a.last_error)}">${escHtml(a.last_error)}</div>`
          : progSub
          ? `<div class="nf-acc-prog-meta mono">${escHtml(progSub)}</div>`
          : "";

      return `
    <tr class="${isSel ? "nf-row-selected" : ""}">
      <td style="text-align:center;"><input type="checkbox" class="nf-sel-cb" ${isSel ? "checked" : ""} onclick="event.stopPropagation(); toggleAccountSelection('accounts', ${a.id}, this.checked, event)" /></td>
      <td>
        <div class="ws-acc-cell">
          <div class="ws-acc-ava">${escHtml(initialsOf(a.label))}</div>
          <div>
            <div class="mono" style="font-weight:600;color:var(--text);">${escHtml(a.label)}${a.is_spare ? '<span class="spare-tag">SPARE</span>' : ""}${a.is_demo ? '<span class="demo-tag">DEMO</span>' : ""}</div>
            ${a.primary_metric && a.primary_metric !== "-" ? `<div class="muted-xs mono">${escHtml(a.primary_metric)}</div>` : ""}
          </div>
        </div>
      </td>
      <td>
        <select class="nf-folder-select-inline" onchange="moveAccountVault(${a.id}, this.value)">
          ${moveOpts}
        </select>
      </td>
      <td>${proxyHtml}</td>
      <td>${renderAccStatusBadge(a, false)}</td>
      <td>
        <div class="nf-acc-prog-cell">
          <div class="nf-acc-act-line"><span class="nf-acc-act-dot ${dotCls}"></span><span>${escHtml(liveAct)}</span></div>
          ${errSubHtml}
        </div>
      </td>
      <td>
        <button class="btn-xs btn-ghost" onclick="toggleSpare(${a.id}, ${!a.is_spare})">
          ${a.is_spare ? "Spare" : "Active"}
        </button>
      </td>
      <td class="text-right">
        <button class="btn-xs btn-ghost" onclick="openCopyCookiesModal([${a.id}])" title="Copy cookie / usn:pw:cookie">Copy</button>
        <button class="btn-xs btn-ghost" onclick="openConsoleModal(${a.id})">Log</button>
        ${
          isRun
            ? `<button class="btn-xs btn-ghost" onclick="restartAccount(${a.id})">Restart</button>
               <button class="btn-xs btn-danger-ghost" onclick="stopAccount(${a.id})">Stop</button>`
            : `<button class="btn-xs btn-cyan" onclick="restartAccount(${a.id})">Start</button>
               <button class="btn-xs btn-danger-ghost" onclick="deleteAccount(${a.id})">Delete</button>`
        }
      </td>
    </tr>`;
    })
    .join("");
  patchHtmlKeepScroll(tbody, rowsHtml, "vaultTableBody");
  syncBulkSelectionUI();
}

export async function checkAllCookies() {
  const btn = document.getElementById("btnCheckCookies");
  if (btn) {
    btn.disabled = true;
    btn.textContent = "Checking...";
  }
  try {
    const res = await api("/api/accounts/check", {
      method: "POST",
      body: JSON.stringify({ vault_id: store.selectedVaultId }),
    });
    showToast(
      `Checked ${res.total}: ${res.valid} valid · ${res.moderated} moderated · ${res.expired} expired`,
      res.valid === 0 && res.total > 0
    );
    await hooks.refreshOnce();
  } catch (err) {
    showToast(err.message, true);
  } finally {
    if (btn) {
      btn.disabled = false;
      btn.textContent = "Check Cookies";
    }
  }
}

export async function deleteIssueAccounts() {
  const pool = (store.state?.accounts || []).filter(
    (a) => a.status === "issue" && (store.selectedVaultId === null || a.vault_id === store.selectedVaultId)
  );
  if (pool.length === 0) return showToast("No issue accounts to remove.");
  if (!confirm(`Remove ${pool.length} issue accounts?`)) return;
  try {
    const q = store.selectedVaultId !== null ? `?vault_id=${store.selectedVaultId}` : "";
    const res = await api(`/api/accounts/issues${q}`, { method: "DELETE" });
    showToast(`Removed ${res.removed} accounts.`);
    await hooks.refreshOnce();
  } catch (err) {
    showToast(err.message, true);
  }
}

export async function bulkImportAccounts() {
  const raw_lines = document.getElementById("bulkCookiesInput").value;
  const vault_id = Number(document.getElementById("importVaultSelect")?.value) || null;
  const vObj = (store.state?.vaults || []).find((v) => v.id === vault_id);
  const group_name = vObj ? vObj.name : "Main";
  const is_spare = document.getElementById("importIsSpare").checked;
  if (!raw_lines.trim()) return showToast("Paste at least one cookie first.", true);
  const btn = document.querySelector("#importAccountsModal .btn-cyan");
  const prevTxt = btn ? btn.textContent : "";
  if (btn) {
    btn.disabled = true;
    btn.textContent = "Resolving usernames…";
  }
  try {
    const res = await api("/api/accounts/bulk", {
      method: "POST",
      body: JSON.stringify({ raw_lines, group_name, vault_id, is_spare }),
    });
    clearImportTextarea();
    closeImportAccountsModal();
    const resInfo = res.resolved_usernames ? ` (${res.resolved_usernames} Roblox usernames resolved)` : "";
    const pwInfo = res.saved_passwords ? ` · ${res.saved_passwords} passwords saved` : "";
    const dupInfo = res.skipped_duplicates ? ` · ${res.skipped_duplicates} duplicate skipped` : "";
    showToast(`Imported ${res.added} accounts into '${group_name}'${resInfo}${pwInfo}${dupInfo}.`);
    await hooks.refreshOnce();
  } catch (err) {
    showToast(err.message, true);
  } finally {
    if (btn) {
      btn.disabled = false;
      btn.textContent = prevTxt || "Import Accounts";
    }
  }
}

export async function toggleSpare(id, is_spare) {
  try {
    await api(`/api/accounts/${id}`, { method: "PATCH", body: JSON.stringify({ is_spare }) });
    await hooks.refreshOnce();
  } catch (err) {
    showToast(err.message, true);
  }
}

export async function deleteAccount(id) {
  try {
    await api(`/api/accounts/${id}`, { method: "DELETE" });
    showToast("Account deleted.");
    await hooks.refreshOnce();
  } catch (err) {
    showToast(err.message, true);
  }
}
