/**
 * Owner Scripts IDE, Launch Profiles editor, Console Log viewer, and VPS/Colab cluster bridge.
 */

import { store, hooks } from "./state.js";
import { api, showToast } from "./api.js";
import { escHtml } from "./format.js";
import { patchHtmlKeepScroll } from "./components.js";

export function renderScriptsList() {
  if (!store.state || !store.isOwner) return;
  const listEl = document.getElementById("scriptsList");
  const scripts = store.state.scripts || [];
  const cntEl = document.getElementById("scriptsCountPill");
  if (cntEl) cntEl.textContent = String(scripts.length);
  if (!listEl) return;

  const q = (document.getElementById("scriptSearchInput")?.value || "").toLowerCase().trim();
  const profiles = store.state.profiles || [];
  const filtered = scripts.filter(
    (s) => !q || `${s.name} ${s.description || ""}`.toLowerCase().includes(q)
  );

  const listHtml =
    filtered.length === 0
      ? `<div class="muted-xs" style="padding:14px 10px;text-align:center;">No scripts found.</div>`
      : filtered
          .map((s) => {
            const lineCnt = (s.code || "").split("\n").length;
            const usedBy = profiles.filter((p) => p.script_id === s.id).length;
            return `
      <button type="button" class="nf-ide-item ${store.selectedScriptId === s.id ? "active" : ""}" onclick="selectScript(${s.id})">
        <div class="nf-ide-item-row">
          <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="${store.selectedScriptId === s.id ? "#34d399" : "#64748b"}" stroke-width="2.2"><polyline points="16 18 22 12 16 6"/><polyline points="8 6 2 12 8 18"/></svg>
          <span style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">${escHtml(s.name)}</span>
        </div>
        <div class="nf-ide-item-meta mono">
          <span>${lineCnt} lines</span>
          <span>${usedBy > 0 ? `${usedBy} ${usedBy === 1 ? "profile" : "profiles"}` : "unused"}</span>
        </div>
      </button>`;
          })
          .join("");
  patchHtmlKeepScroll(listEl, listHtml, "scriptsList");

  if (store.selectedScriptId === null && scripts.length > 0) {
    selectScript(scripts[0].id);
  }
}

export function syncScriptEditorMeta() {
  const ta = document.getElementById("scriptCode");
  const gutter = document.getElementById("scriptLineGutter");
  if (!ta || !gutter) return;
  const code = ta.value || "";
  const lines = code.split("\n").length;
  let nums = "";
  for (let i = 1; i <= lines; i++) {
    nums += i === lines ? String(i) : `${i}\n`;
  }
  gutter.textContent = nums;
  syncScriptGutterScroll();
  syncScriptCursorMeta();
}

export function syncScriptGutterScroll() {
  const ta = document.getElementById("scriptCode");
  const gutter = document.getElementById("scriptLineGutter");
  if (ta && gutter) gutter.scrollTop = ta.scrollTop;
}

export function syncScriptCursorMeta() {
  const ta = document.getElementById("scriptCode");
  const st = document.getElementById("scriptEditorStatus");
  if (!ta || !st) return;
  const code = ta.value || "";
  const pos = ta.selectionStart || 0;
  const before = code.slice(0, pos);
  const ln = before.split("\n").length;
  const col = pos - before.lastIndexOf("\n");
  const totalLines = code.split("\n").length;
  const kb = (new Blob([code]).size / 1024).toFixed(1);
  st.textContent = `Ln ${ln}, Col ${col} · ${totalLines} lines · ${kb} KB · Ctrl+S to save`;
}

export function handleScriptEditorKeydown(ev) {
  if ((ev.ctrlKey || ev.metaKey) && ev.key.toLowerCase() === "s") {
    ev.preventDefault();
    saveCurrentScript();
    return;
  }
  if (ev.key === "Tab") {
    ev.preventDefault();
    const ta = ev.target;
    const start = ta.selectionStart;
    const end = ta.selectionEnd;
    ta.value = ta.value.slice(0, start) + "  " + ta.value.slice(end);
    ta.selectionStart = ta.selectionEnd = start + 2;
    syncScriptEditorMeta();
  }
}

export function copyCurrentScriptCode() {
  const code = document.getElementById("scriptCode")?.value || "";
  navigator.clipboard.writeText(code);
  showToast("Script copied.");
}

export function selectScript(id) {
  const s = (store.state?.scripts || []).find((x) => x.id === id);
  if (!s) return;
  store.selectedScriptId = s.id;
  document.getElementById("scriptName").value = s.name;
  document.getElementById("scriptDesc").value = s.description || "";
  document.getElementById("scriptCode").value = s.code;
  document.getElementById("btnDeleteScript").classList.remove("hidden");
  syncScriptEditorMeta();
  renderScriptsList();
}

export function newScriptForm() {
  store.selectedScriptId = 0;
  document.getElementById("scriptName").value = "";
  document.getElementById("scriptDesc").value = "";
  document.getElementById("scriptCode").value =
    "-- New Luau script\nwhile true do\n  task.wait(10)\nend\n";
  document.getElementById("btnDeleteScript").classList.add("hidden");
  syncScriptEditorMeta();
  renderScriptsList();
  document.getElementById("scriptName")?.focus();
}

export function insertTrackStatsHelper() {
  const snippet = `local HttpService = game:GetService("HttpService")\nlocal function reportStats(primary, secondary, activity)\n  print("[TRACKSTATS] " .. HttpService:JSONEncode({\n    primary = tostring(primary),\n    secondary = tostring(secondary),\n    activity = tostring(activity),\n  }))\nend\n\n`;
  const ta = document.getElementById("scriptCode");
  ta.value = snippet + ta.value;
  syncScriptEditorMeta();
}

export async function saveCurrentScript() {
  const payload = {
    name: document.getElementById("scriptName").value.trim(),
    description: document.getElementById("scriptDesc").value.trim(),
    code: document.getElementById("scriptCode").value,
  };
  if (!payload.name || !payload.code.trim()) return showToast("Script name and code are required.", true);
  try {
    if (store.selectedScriptId && store.selectedScriptId > 0) {
      await api(`/api/scripts/${store.selectedScriptId}`, { method: "PUT", body: JSON.stringify(payload) });
      showToast(`Saved '${payload.name}'.`);
    } else {
      const res = await api("/api/scripts", { method: "POST", body: JSON.stringify(payload) });
      store.selectedScriptId = res.id;
      showToast(`Created '${payload.name}'.`);
    }
    await hooks.refreshOnce();
    renderScriptsList();
  } catch (err) {
    showToast(err.message, true);
  }
}

export async function deleteCurrentScript() {
  if (!store.selectedScriptId) return;
  const s = (store.state?.scripts || []).find((x) => x.id === store.selectedScriptId);
  if (!confirm(`Delete script '${s?.name || store.selectedScriptId}'?`)) return;
  try {
    await api(`/api/scripts/${store.selectedScriptId}`, { method: "DELETE" });
    store.selectedScriptId = null;
    showToast("Script deleted.");
    await hooks.refreshOnce();
    renderScriptsList();
  } catch (err) {
    showToast(err.message, true);
  }
}

export function syncProfileScriptOptions() {
  if (!store.state) return;
  const scriptSelect = document.getElementById("profScriptId");
  if (!scriptSelect) return;
  const prevVal = scriptSelect.value;
  const nextOpts =
    `<option value="">-- Tanpa Skrip --</option>` +
    (store.state.scripts || []).map((s) => `<option value="${s.id}">${escHtml(s.name)}</option>`).join("");
  if (scriptSelect.innerHTML !== nextOpts) {
    scriptSelect.innerHTML = nextOpts;
    if ([...scriptSelect.options].some((o) => o.value === prevVal)) {
      scriptSelect.value = prevVal;
    }
  }
}

export function renderProfilesList() {
  if (!store.state) return;
  syncProfileScriptOptions();

  const scriptsById = new Map((store.state.scripts || []).map((s) => [Number(s.id), s.name]));
  const list = document.getElementById("profilesList");
  list.innerHTML = store.state.profiles
    .map((p) => {
      const scName = p.script_id ? scriptsById.get(Number(p.script_id)) || `Script #${p.script_id}` : "";
      const scTag = scName
        ? `<span style="color:var(--emerald);">${escHtml(scName)}</span>`
        : `<span style="color:var(--amber);">Tanpa Skrip</span>`;
      return `
    <div class="list-item ${store.selectedProfileId === p.id ? "active" : ""}" onclick="selectProfile(${p.id})">
      <div class="list-item-title">${escHtml(p.name)}</div>
      <div class="list-item-sub mono">Place ${p.place_id} · ${p.afk ? "--afk " + p.afk_fps + "fps" : "std"} · Lua ${p.lua_memory_mib}MiB</div>
      <div class="list-item-sub" style="margin-top:2px;font-size:11px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">${scTag}</div>
    </div>`;
    })
    .join("");

  if (store.selectedProfileId === null && store.state.profiles.length > 0) {
    selectProfile(store.state.profiles[0].id);
  }
}

export function selectProfile(id) {
  const p = store.state.profiles.find((x) => x.id === id);
  if (!p) return;
  store.selectedProfileId = p.id;
  syncProfileScriptOptions();
  document.getElementById("profileEditorTitle").textContent = `Edit Profile: ${p.name}`;
  document.getElementById("profName").value = p.name;
  document.getElementById("profPlaceId").value = p.place_id;
  document.getElementById("profJobId").value = p.job_id || "";
  document.getElementById("profScriptId").value = p.script_id ? String(p.script_id) : "";
  document.getElementById("profAfkFps").value = p.afk_fps;
  document.getElementById("profLuaMem").value = p.lua_memory_mib;
  document.getElementById("profSessionSec").value = p.session_seconds;
  document.getElementById("profStagger").value = p.stagger_seconds;
  document.getElementById("profAfk").checked = p.afk;
  document.getElementById("profNoPhysics").checked = p.no_physics;
  document.getElementById("profNoGameScripts").checked = !!p.no_game_scripts;
  document.getElementById("profAutoRestart").checked = p.auto_restart;
  document.getElementById("profAutoSwap").checked = p.auto_swap;
  document.getElementById("profTmpfs").checked = p.use_tmpfs;
  document.getElementById("btnDeleteProfile").classList.remove("hidden");
  renderProfilesList();
}

export function newProfileForm() {
  store.selectedProfileId = 0;
  syncProfileScriptOptions();
  document.getElementById("profileEditorTitle").textContent = "Launch Profile Baru";
  document.getElementById("profName").value = "";
  document.getElementById("profPlaceId").value = "";
  document.getElementById("profJobId").value = "";
  document.getElementById("profScriptId").value = "";
  document.getElementById("profAfkFps").value = 2;
  document.getElementById("profLuaMem").value = 16;
  document.getElementById("profSessionSec").value = 3600;
  document.getElementById("profStagger").value = 2.5;
  document.getElementById("profAfk").checked = true;
  document.getElementById("profNoPhysics").checked = true;
  document.getElementById("profNoGameScripts").checked = false;
  document.getElementById("profAutoRestart").checked = true;
  document.getElementById("profAutoSwap").checked = true;
  document.getElementById("profTmpfs").checked = true;
  document.getElementById("btnDeleteProfile").classList.add("hidden");
  renderProfilesList();
}

export async function saveCurrentProfile() {
  const scriptVal = document.getElementById("profScriptId").value;
  const payload = {
    name: document.getElementById("profName").value.trim(),
    place_id: Number(document.getElementById("profPlaceId").value),
    job_id: document.getElementById("profJobId").value.trim(),
    script_id: scriptVal ? Number(scriptVal) : null,
    afk_fps: Number(document.getElementById("profAfkFps").value) || 2,
    lua_memory_mib: Number(document.getElementById("profLuaMem").value) || 16,
    session_seconds: Number(document.getElementById("profSessionSec").value) || 3600,
    stagger_seconds: Number(document.getElementById("profStagger").value) || 2.5,
    afk: document.getElementById("profAfk").checked,
    no_physics: document.getElementById("profNoPhysics").checked,
    no_game_scripts: document.getElementById("profNoGameScripts").checked,
    auto_restart: document.getElementById("profAutoRestart").checked,
    auto_swap: document.getElementById("profAutoSwap").checked,
    use_tmpfs: document.getElementById("profTmpfs").checked,
  };
  if (!payload.name || !payload.place_id) return showToast("Nama profile dan Place ID wajib diisi.", true);

  try {
    if (store.selectedProfileId && store.selectedProfileId > 0) {
      await api(`/api/profiles/${store.selectedProfileId}`, { method: "PUT", body: JSON.stringify(payload) });
      showToast("Profile diperbarui.");
    } else {
      const res = await api("/api/profiles", { method: "POST", body: JSON.stringify(payload) });
      store.selectedProfileId = res.id;
      showToast("Profile baru disimpan.");
    }
    await hooks.refreshOnce();
    renderProfilesList();
  } catch (err) {
    showToast(err.message, true);
  }
}

export async function deleteCurrentProfile() {
  if (!store.selectedProfileId) return;
  try {
    await api(`/api/profiles/${store.selectedProfileId}`, { method: "DELETE" });
    store.selectedProfileId = null;
    showToast("Profile dihapus.");
    await hooks.refreshOnce();
    renderProfilesList();
  } catch (err) {
    showToast(err.message, true);
  }
}

export async function openConsoleModal(accountId) {
  store.activeConsoleAccountId = accountId;
  document.getElementById("consoleModal").classList.remove("hidden");
  document.getElementById("btnConsoleRestart").onclick = () => hooks.restartAccount(accountId);
  document.getElementById("btnConsoleStop").onclick = () => hooks.stopAccount(accountId);
  await pollConsoleLogs();
  clearInterval(store.consolePollTimer);
  store.consolePollTimer = setInterval(pollConsoleLogs, 1500);
}

export async function pollConsoleLogs() {
  if (!store.activeConsoleAccountId) return;
  try {
    const data = await api(`/api/accounts/${store.activeConsoleAccountId}/logs`);
    document.getElementById("consoleTitle").textContent = `${data.label} (#${data.account_id})`;
    document.getElementById("consoleSub").textContent = `Status: ${data.status}`;
    const errEl = document.getElementById("consoleErrorBanner");
    if (data.last_error) {
      errEl.textContent = data.last_error;
      errEl.classList.remove("hidden");
    } else {
      errEl.classList.add("hidden");
    }
    const box = document.getElementById("consoleLogBox");
    box.textContent = data.logs.length ? data.logs.join("\n") : "(Belum ada output konsol dari tab ini)";
    box.scrollTop = box.scrollHeight;
  } catch (err) {
    console.error(err);
  }
}

export function closeConsoleModal() {
  store.activeConsoleAccountId = null;
  clearInterval(store.consolePollTimer);
  document.getElementById("consoleModal").classList.add("hidden");
}

export async function rotateNodeToken() {
  if (!confirm("Rotate Node Auth Token? Semua VPS Worker lama harus update NODE_TOKEN baru.")) return;
  try {
    await api("/api/remote/rotate-token", { method: "POST" });
    showToast("Node Token berhasil di-rotate!");
    await openColabBridge();
  } catch (err) {
    showToast(err.message, true);
  }
}

export async function openColabBridge() {
  if (!store.isOwner) return showToast("Hanya Owner yang dapat menghubungkan VPS Worker.", true);
  document.getElementById("colabModal").classList.remove("hidden");
  try {
    const info = await api("/api/remote/info");
    document.getElementById("ingestTokenInput").value = info.ingest_token;

    const nodes = info.online_nodes || store.state?.remote_nodes || [];
    const pendFailover = Number(info.pending_failover_count || 0);
    const migCount = Number(info.failover_migrations || 0);
    const nBox = document.getElementById("onlineNodesList");
    if (nBox) {
      const failoverBanner = `
        <div class="nf-sticky-banner" style="grid-column:1/-1;border-color:rgba(16,185,129,0.35);background:rgba(16,185,129,0.08);margin-bottom:4px;">
          <strong>Auto-Failover Active (${info.failover_timeout_sec || 30}s):</strong> Jika VPS Worker mati/suspend, akun otomatis pindah ke VPS backup dengan <strong>IP proxy tetap sama</strong>.${
            pendFailover > 0
              ? ` <span style="color:#fbbf24;font-weight:700;">(${pendFailover} akun menunggu VPS backup!)</span>`
              : migCount > 0
              ? ` <span class="mono muted-xs">(${migCount} migrated)</span>`
              : ""
          }
        </div>`;
      if (nodes.length === 0) {
        nBox.innerHTML =
          failoverBanner +
          `<div class="muted-xs" style="grid-column:1/-1;padding:6px 0;">Belum ada VPS Worker online. Jalankan perintah di bawah pada VPS Linux/Windows kamu.</div>`;
      } else {
        nBox.innerHTML =
          failoverBanner +
          nodes
            .map(
              (n) => `
          <div class="nf-vault-card active" style="cursor:default;">
            <div class="nf-vault-top">
              <div class="nf-vault-title"><span class="nf-vault-dot" style="background:#10b981;box-shadow:0 0 8px #10b981;"></span>${escHtml(n.node_name)}</div>
              <strong class="mono text-emerald" style="font-size:12px;">${n.active_tabs || 0} tabs</strong>
            </div>
            <div class="nf-vault-meta mono">
              <span>${n.cpus || 0} vCPU</span>
              <span>${n.ram_used_gb || 0}/${n.ram_total_gb || 0} GB RAM</span>
            </div>
          </div>`
            )
            .join("");
      }
    }

    const panelOrigin =
      location.origin.startsWith("http://127.0.0.1") || location.origin.startsWith("http://localhost")
        ? "https://panel.domainmu.com"
        : location.origin;
    const snippet = `# === 1. LINUX VPS (Ubuntu / Debian · 24/7 systemd service) ===
git clone https://github.com/Faajar/naathfarm.git
cd naathfarm
PANEL_URL="${panelOrigin}" \\
NODE_TOKEN="${info.ingest_token}" \\
NODE_NAME="VPS-1" \\
bash deploy/install_linux_worker.sh

# (Atau jalankan langsung tanpa systemd):
PANEL_URL="${panelOrigin}" NODE_TOKEN="${info.ingest_token}" NODE_NAME="VPS-1" python3 vps_worker.py

# === 2. WINDOWS RDP (PowerShell) ===
git clone https://github.com/Faajar/naathfarm.git
cd naathfarm
python -m venv .venv; .\\.venv\\Scripts\\pip.exe install psutil
$env:PANEL_URL="${panelOrigin}"
$env:NODE_TOKEN="${info.ingest_token}"
$env:NODE_NAME="RDP-1"
.\\.venv\\Scripts\\python.exe vps_worker.py`;
    document.getElementById("colabSnippetBox").textContent = snippet;
  } catch (err) {
    showToast(err.message, true);
  }
}

export function closeColabBridge() {
  document.getElementById("colabModal").classList.add("hidden");
}

export function copyColabSnippet() {
  const txt = document.getElementById("colabSnippetBox").textContent;
  navigator.clipboard.writeText(txt);
  showToast("Snippet Google Colab berhasil disalin!");
}
