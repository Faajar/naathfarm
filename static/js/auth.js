/**
 * Authentication overlay, Owner gate, Admin Users/License Keys, and Admin Game Catalog.
 */

import { store, hooks } from "./state.js";
import { api, showToast } from "./api.js";
import { escHtml, fmtExpiry } from "./format.js";
import { renderColorSwatches } from "./components.js";

export function showAuthOverlay(needsSetup) {
  document.body.classList.add("nf-auth-locked");
  document.getElementById("authOverlay")?.classList.remove("hidden");
  document.getElementById("authSetupBox")?.classList.toggle("hidden", !needsSetup);
  document.getElementById("authNormalBox")?.classList.toggle("hidden", needsSetup);
  const sub = document.getElementById("authBrandSub");
  if (sub) sub.textContent = needsSetup ? "Initial Owner Account Setup" : "Sign in to your NaathFarm workspace";
}

export function hideAuthOverlay() {
  document.body.classList.remove("nf-auth-locked");
  document.getElementById("authOverlay")?.classList.add("hidden");
}

export function switchAuthTab(tab) {
  store.authTab = tab;
  const isReg = tab === "register";
  document.getElementById("btnAuthTabLogin")?.classList.toggle("active", !isReg);
  document.getElementById("btnAuthTabRegister")?.classList.toggle("active", isReg);
  document.getElementById("authEmailFieldWrap")?.classList.toggle("hidden", !isReg);
  document.getElementById("authKeyFieldWrap")?.classList.toggle("hidden", !isReg);
  const lbl = document.getElementById("authUserLabel");
  if (lbl) lbl.textContent = isReg ? "Username" : "Username or Gmail";
  const uInp = document.getElementById("authUsername");
  if (uInp) uInp.placeholder = isReg ? "Choose a username" : "Enter username or Gmail";
  const pInp = document.getElementById("authPassword");
  if (pInp) pInp.autocomplete = isReg ? "new-password" : "current-password";
  const btn = document.getElementById("btnAuthSubmit");
  if (btn) btn.textContent = isReg ? "Create Account" : "Sign In";
  document.getElementById("authErrorBanner")?.classList.add("hidden");
}

export async function submitOwnerSetup() {
  const username = (document.getElementById("setupUsername")?.value || "").trim();
  const password = document.getElementById("setupPassword")?.value || "";
  const password2 = document.getElementById("setupPassword2")?.value || "";
  const errEl = document.getElementById("authSetupError");
  const showErr = (m) => {
    if (errEl) {
      errEl.textContent = m;
      errEl.classList.remove("hidden");
    }
  };
  if (username.length < 3) return showErr("Username minimal 3 karakter.");
  if (password.length < 6) return showErr("Password minimal 6 karakter.");
  if (password !== password2) return showErr("Konfirmasi password tidak cocok.");
  errEl?.classList.add("hidden");
  try {
    const res = await api("/api/auth/setup-owner", {
      method: "POST",
      body: JSON.stringify({ username, password }),
    });
    store.currentUser = res.user;
    store.isOwner = true;
    hideAuthOverlay();
    await onAuthenticatedBoot();
    showToast(`Selamat datang Owner ${username}!`);
  } catch (err) {
    showErr(err.message);
  }
}

export async function submitAuthForm() {
  const username = (document.getElementById("authUsername")?.value || "").trim();
  const email = (document.getElementById("authEmail")?.value || "").trim().toLowerCase();
  const password = document.getElementById("authPassword")?.value || "";
  const license_key = (document.getElementById("authLicenseKey")?.value || "").trim();
  const errEl = document.getElementById("authErrorBanner");
  const showErr = (m) => {
    if (errEl) {
      errEl.textContent = m;
      errEl.classList.remove("hidden");
    }
  };
  if (!username || !password) return showErr(store.authTab === "register" ? "Username & password wajib diisi." : "Username/Gmail & password wajib diisi.");
  if (store.authTab === "register") {
    if (!email || !/^[A-Za-z0-9._%+-]{1,64}@(?:gmail|googlemail)\.com$/i.test(email)) {
      return showErr("Masukkan alamat Gmail (@gmail.com) yang valid.");
    }
  }
  errEl?.classList.add("hidden");
  try {
    const endpoint = store.authTab === "register" ? "/api/auth/register" : "/api/auth/login";
    const body = store.authTab === "register" ? { username, email, password, license_key } : { username, password };
    const res = await api(endpoint, { method: "POST", body: JSON.stringify(body) });
    store.currentUser = res.user;
    store.isOwner = !!res.is_owner;
    hideAuthOverlay();
    await onAuthenticatedBoot();
    if (res.key_warning) {
      showToast(`Akun dibuat, tapi key gagal: ${res.key_warning}`, true);
    } else if (res.redeemed) {
      showToast(`Selamat datang ${store.currentUser.username}! +${res.redeemed.added_tabs} tabs aktif.`);
    } else {
      showToast(`Login berhasil sebagai ${store.currentUser.username}!`);
    }
  } catch (err) {
    showErr(err.message);
  }
}

export async function logoutCurrentUser() {
  try {
    await api("/api/auth/logout", { method: "POST" });
  } catch (_) {}
  if (store.ws) {
    try { store.ws.onclose = null; store.ws.close(); } catch (_) {}
    store.ws = null;
  }
  store.currentUser = null;
  store.isOwner = false;
  store.state = null;
  store.adminGames = [];
  store.adminUsers = [];
  store.adminKeys = [];
  closeOwnerAuthModal();
  showAuthOverlay(false);
}

export async function bootstrapAuth() {
  try {
    const res = await api("/api/auth/me");
    if (res.needs_setup) {
      showAuthOverlay(true);
      return;
    }
    if (!res.authenticated) {
      showAuthOverlay(false);
      return;
    }
    store.currentUser = res.user;
    store.isOwner = !!res.is_owner;
    hideAuthOverlay();
    await onAuthenticatedBoot();
  } catch (_) {
    showAuthOverlay(false);
  }
}

export async function onAuthenticatedBoot() {
  if (store.isOwner) {
    await Promise.all([fetchAdminGames(), fetchAdminUsersAndKeys()]);
  }
  renderOwnerUi();
  await hooks.refreshOnce();
  hooks.connectWS();
}

export async function fetchAdminGames() {
  if (!store.isOwner) return;
  try {
    const res = await api("/api/admin/games");
    store.adminGames = res.games || [];
    renderAdminGames();
  } catch (_) {
    store.adminGames = [];
  }
}

export async function fetchAdminUsersAndKeys() {
  if (!store.isOwner) return;
  try {
    const [uRes, kRes] = await Promise.all([api("/api/admin/users"), api("/api/admin/keys")]);
    store.adminUsers = uRes.users || [];
    store.adminKeys = kRes.keys || [];
    renderAdminUsers();
  } catch (_) {}
}

export function renderOwnerUi() {
  document.body.classList.toggle("is-owner", store.isOwner);
  document.getElementById("navAdminGames")?.classList.toggle("hidden", !store.isOwner);
  document.getElementById("navAdminUsers")?.classList.toggle("hidden", !store.isOwner);
  document.getElementById("navConnectNode")?.classList.toggle("hidden", !store.isOwner);
  // Hide Owner-only Scripts & Profiles editing tabs from non-owner members
  document.querySelector('.nav-tab[data-view="scripts"]')?.classList.toggle("hidden", !store.isOwner);
  document.querySelector('.nav-tab[data-view="profiles"]')?.classList.toggle("hidden", !store.isOwner);
  document.getElementById("gsOwnerScriptBar")?.classList.toggle("hidden", !store.isOwner);
  document.getElementById("gsNavOwnerSep")?.classList.toggle("hidden", !store.isOwner);
  document.getElementById("gsNavScripts")?.classList.toggle("hidden", !store.isOwner);
  if (!store.isOwner && store.gsSection === "scripts") {
    store.gsSection = "general";
    document.querySelectorAll("#gsNav .gs-nav-btn").forEach((b) => {
      b.classList.toggle("active", b.dataset.sec === "general");
    });
  }
  const ramOpt = document.getElementById("tsSortRamOpt");
  if (ramOpt) ramOpt.hidden = !store.isOwner;

  const card = document.getElementById("ownerProfileCard");
  if (card) card.classList.toggle("owner-active", store.isOwner);
  const ava = document.getElementById("ownerProfileAva");
  const nameEl = document.getElementById("ownerProfileName");
  const roleEl = document.getElementById("ownerProfileRole");
  const uname = store.currentUser?.username || (store.isOwner ? "Owner" : "Member");
  if (ava) ava.textContent = uname[0]?.toUpperCase() || "U";
  if (nameEl) nameEl.textContent = uname;
  if (roleEl) {
    if (store.isOwner) roleEl.textContent = "Workspace Owner";
    else roleEl.textContent = `${store.currentUser?.max_tabs || 0} tabs · ${fmtExpiry(store.currentUser?.expires_at)}`;
  }

  const ctaLabel = document.getElementById("sbPrimaryCtaLabel");
  if (ctaLabel) {
    ctaLabel.textContent = "Manage Fleet";
  }

  if (
    !store.isOwner &&
    (document.getElementById("view-admin-games")?.classList.contains("active") ||
      document.getElementById("view-admin-users")?.classList.contains("active") ||
      document.getElementById("view-scripts")?.classList.contains("active") ||
      document.getElementById("view-profiles")?.classList.contains("active"))
  ) {
    hooks.switchMainView("trackstats");
  }
  renderAdminGames();
  renderAdminUsers();
  hooks.renderProxies();
}

export function openOwnerAuthModal() {
  const title = document.getElementById("ownerAuthTitle");
  const sub = document.getElementById("ownerAuthSub");
  const sum = document.getElementById("acctModalSummary");
  const uname = store.currentUser?.username || "User";
  if (title) title.textContent = uname;
  if (sub) sub.textContent = store.currentUser?.email ? `${store.isOwner ? "Workspace Owner" : "Member"} · ${store.currentUser.email}` : (store.isOwner ? "Workspace Owner" : "Member Account");
  if (sum) {
    const balStr = "Rp " + Math.round(Number(store.currentUser?.balance_idr || 0)).toLocaleString("id-ID");
    sum.innerHTML = store.isOwner
      ? `<strong>Owner</strong> · Unlimited tabs · Full access to Scripts, Game Catalog, Users, Proxies, and VPS Cluster.`
      : `Saldo: <strong class="mono text-emerald">${escHtml(balStr)}</strong> · Tab limit: <strong>${store.currentUser?.max_tabs || 0} tabs</strong> · Expires: <strong>${fmtExpiry(store.currentUser?.expires_at)}</strong>.`;
  }
  document.getElementById("ownerAuthModal")?.classList.remove("hidden");
}

export function closeOwnerAuthModal() {
  document.getElementById("ownerAuthModal")?.classList.add("hidden");
}

export async function submitRedeemKey() {
  const code = (document.getElementById("redeemKeyInput")?.value || "").trim();
  if (!code) return showToast("Masukkan License Key dulu.", true);
  try {
    const res = await api("/api/auth/redeem", {
      method: "POST",
      body: JSON.stringify({ code }),
    });
    store.currentUser = res.user;
    const rkEl = document.getElementById("redeemKeyInput");
    if (rkEl) rkEl.value = "";
    renderOwnerUi();
    await hooks.refreshOnce();
    showToast(`Berhasil! +${res.added_tabs} tabs (${res.duration_days} hari) aktif.`);
    closeOwnerAuthModal();
  } catch (err) {
    showToast(err.message, true);
  }
}

export function renderAdminUsers() {
  const uBody = document.getElementById("adminUsersBody");
  const uCnt = document.getElementById("adminUsersCount");
  if (uCnt) uCnt.textContent = `${store.adminUsers.length} users`;
  if (uBody) {
    uBody.innerHTML =
      store.adminUsers.length === 0
        ? `<tr><td colspan="8" style="text-align:center;color:var(--muted);padding:18px;">Belum ada user.</td></tr>`
        : store.adminUsers
            .map((u) => {
              const expTxt = u.is_owner ? "Unlimited" : fmtExpiry(u.expires_at);
              const stCls = u.is_banned ? "issue" : u.is_expired ? "waiting" : "running";
              const stTxt = u.is_banned ? "Banned" : u.is_expired ? "Expired" : "Active";
              const balNum = Math.round(Number(u.balance_idr || 0));
              const balTxt = "Rp " + balNum.toLocaleString("id-ID");
              return `
            <tr>
              <td>
                <div class="mono" style="font-weight:700;">${escHtml(u.username)}</div>
                ${u.email ? `<div class="muted-xs mono">${escHtml(u.email)}</div>` : ""}
              </td>
              <td><span class="ws-rarity-tag ${u.is_owner ? "rar-Mythic" : "rar-Rare"}">${u.is_owner ? "OWNER" : "MEMBER"}</span></td>
              <td class="mono">${u.active_tabs || 0} / ${u.is_owner ? "∞" : u.max_tabs}</td>
              <td class="mono text-emerald">${u.is_owner ? "-" : escHtml(balTxt)}</td>
              <td class="mono muted-xs">${u.vault_count || 0} folders · ${u.total_accounts || 0} accounts</td>
              <td class="mono muted-xs">${escHtml(expTxt)}</td>
              <td><span class="status-badge ${stCls}">${stTxt}</span></td>
              <td class="text-right">
                ${
                  u.is_owner
                    ? `<span class="muted-xs">-</span>`
                    : `<button class="btn-xs btn-ghost" onclick="editUserQuota(${u.id}, ${u.max_tabs})">Set Tabs</button>
                       <button class="btn-xs btn-ghost" onclick="adjustMemberBalance(${u.id}, '${escHtml(u.username)}', ${balNum})">± Saldo</button>
                       <button class="btn-xs btn-cyan" onclick="extendUserDays(${u.id}, 7)">+7 Days</button>
                       <button class="btn-xs btn-danger-ghost" onclick="toggleUserBan(${u.id}, ${!u.is_banned})">${u.is_banned ? "Unban" : "Ban"}</button>`
                }
              </td>
            </tr>`;
            })
            .join("");
  }

  const kBody = document.getElementById("adminKeysBody");
  const kCnt = document.getElementById("adminKeysCount");
  if (kCnt) kCnt.textContent = `${store.adminKeys.length} keys`;
  if (kBody) {
    kBody.innerHTML =
      store.adminKeys.length === 0
        ? `<tr><td colspan="4" style="text-align:center;color:var(--muted);padding:18px;">Belum ada License Key. Generate di kiri untuk kirim ke buyer.</td></tr>`
        : store.adminKeys
            .map((k) => {
              const used = !!k.redeemed_by;
              return `
            <tr>
              <td>
                <div class="mono" style="font-weight:700;color:${used ? "var(--muted)" : "var(--emerald)"};">${escHtml(k.code)}</div>
                ${k.note ? `<div class="muted-xs">${escHtml(k.note)}</div>` : ""}
              </td>
              <td class="mono">${k.tabs} tabs · ${k.duration_days}d</td>
              <td><span class="status-badge ${used ? "idle" : "running"}">${used ? `Used (${escHtml(k.redeemed_by_username || "?")})` : "Available"}</span></td>
              <td class="text-right">
                ${
                  used
                    ? ""
                    : `<button class="btn-xs btn-cyan" onclick="copyText('${escHtml(k.code)}')">Copy</button>
                       <button class="btn-xs btn-danger-ghost" onclick="deleteLicenseKey(${k.id})">Hapus</button>`
                }
              </td>
            </tr>`;
            })
            .join("");
  }
}

export async function generateLicenseKeys() {
  const tabs = Number(document.getElementById("genKeyTabs")?.value) || 100;
  const duration_days = Number(document.getElementById("genKeyDays")?.value) || 7;
  const count = Number(document.getElementById("genKeyCount")?.value) || 1;
  const note = (document.getElementById("genKeyNote")?.value || "").trim();
  try {
    const res = await api("/api/admin/keys", {
      method: "POST",
      body: JSON.stringify({ tabs, duration_days, count, note }),
    });
    const gnEl = document.getElementById("genKeyNote");
    if (gnEl) gnEl.value = "";
    await fetchAdminUsersAndKeys();
    const first = res.keys?.[0]?.code || "";
    showToast(`${res.keys.length} License Key dibuat${first ? ` (${first})` : ""}!`);
  } catch (err) {
    showToast(err.message, true);
  }
}

export async function deleteLicenseKey(keyId) {
  try {
    await api(`/api/admin/keys/${keyId}`, { method: "DELETE" });
    await fetchAdminUsersAndKeys();
    showToast("License Key dihapus.");
  } catch (err) {
    showToast(err.message, true);
  }
}

export async function editUserQuota(uid, curTabs) {
  const raw = prompt("Masukkan kuota Max Tabs baru untuk user ini:", String(curTabs || 100));
  if (raw === null) return;
  const max_tabs = Number(raw);
  if (!Number.isFinite(max_tabs) || max_tabs < 0) return showToast("Angka tidak valid.", true);
  try {
    await api(`/api/admin/users/${uid}`, {
      method: "PATCH",
      body: JSON.stringify({ max_tabs }),
    });
    await fetchAdminUsersAndKeys();
    showToast(`Kuota user diperbarui ke ${max_tabs} tabs.`);
  } catch (err) {
    showToast(err.message, true);
  }
}

export async function extendUserDays(uid, days) {
  try {
    await api(`/api/admin/users/${uid}`, {
      method: "PATCH",
      body: JSON.stringify({ extend_days: days }),
    });
    await fetchAdminUsersAndKeys();
    showToast(`Masa aktif user ditambah +${days} hari!`);
  } catch (err) {
    showToast(err.message, true);
  }
}

export async function toggleUserBan(uid, is_banned) {
  try {
    await api(`/api/admin/users/${uid}`, {
      method: "PATCH",
      body: JSON.stringify({ is_banned }),
    });
    await fetchAdminUsersAndKeys();
    showToast(is_banned ? "User di-ban." : "User diaktifkan kembali.");
  } catch (err) {
    showToast(err.message, true);
  }
}

export function renderAdminGames() {
  const tbody = document.getElementById("adminGamesBody");
  const cntEl = document.getElementById("adminGamesCount");
  if (!tbody) return;
  const list = store.adminGames || [];
  if (cntEl) cntEl.textContent = `${list.length} ${list.length === 1 ? "game" : "games"}`;
  if (list.length === 0) {
    tbody.innerHTML = `<tr><td colspan="6" style="text-align:center;color:var(--muted);padding:20px;">Belum ada game di katalog.</td></tr>`;
    return;
  }
  tbody.innerHTML = list
    .map(
      (g) => `
    <tr>
      <td>
        <div style="display:flex;align-items:center;gap:8px;">
          <span class="nf-vault-dot" style="background:${escHtml(g.accent || "#10b981")};"></span>
          <div>
            <div style="font-weight:700;">${escHtml(g.name)}</div>
            <div class="muted-xs">${escHtml(g.notes || g.slug)}</div>
          </div>
        </div>
      </td>
      <td class="mono">${g.place_id ? g.place_id : "Any"}</td>
      <td><span class="ws-rarity-tag ${g.mode === "animepixel" ? "rar-Mythic" : "rar-Rare"}">${g.mode === "animepixel" ? "Anime Pixel RPG" : "Universal"}</span></td>
      <td class="mono">${g.vault_count || 0} folders · ${g.account_count || 0} accounts</td>
      <td>
        <span class="status-badge ${g.enabled ? "running" : "idle"}">${g.enabled ? "Published" : "Hidden"}</span>
      </td>
      <td class="text-right">
        <button class="btn-xs btn-ghost" onclick="toggleGameEnabled(${g.id}, ${!g.enabled})">${g.enabled ? "Hide" : "Publish"}</button>
        <button class="btn-xs btn-ghost" onclick="openGameModal(${g.id})">Edit</button>
        <button class="btn-xs btn-danger-ghost" onclick="deleteGameById(${g.id})">Delete</button>
      </td>
    </tr>`
    )
    .join("");
}

export function openGameModal(gameId = null) {
  if (!store.isOwner) return showToast("Owner access required.", true);
  const existing = gameId ? (store.adminGames || []).find((g) => g.id === gameId) : null;
  document.getElementById("gameEditId").value = existing ? String(existing.id) : "";
  document.getElementById("gameModalTitle").textContent = existing ? `Edit Game: ${existing.name}` : "Add Game";
  document.getElementById("btnSaveGame").textContent = existing ? "Save Changes" : "Add Game";
  document.getElementById("gameNameInput").value = existing ? existing.name : "";
  document.getElementById("gamePlaceInput").value = existing && existing.place_id ? String(existing.place_id) : "";
  document.getElementById("gameModeSelect").value = existing ? existing.mode || "universal" : "universal";
  renderColorSwatches("gameAccentSwatches", "gameAccentSelect", existing ? existing.accent || "#10b981" : "#06b6d4");
  document.getElementById("gameNotesInput").value = existing ? existing.notes || "" : "";
  document.getElementById("gameAutoProfile").checked = true;
  document.getElementById("gameAutoProfileWrap")?.classList.toggle("hidden", !!existing);
  document.getElementById("gameModal").classList.remove("hidden");
}

export function closeGameModal() {
  document.getElementById("gameModal").classList.add("hidden");
}

export async function saveGameForm() {
  if (!store.isOwner) return showToast("Hanya Owner yang dapat mengelola Game Catalog.", true);
  const editId = document.getElementById("gameEditId").value;
  const name = document.getElementById("gameNameInput").value.trim();
  const place_id = Number(document.getElementById("gamePlaceInput").value) || 0;
  const mode = document.getElementById("gameModeSelect").value || "universal";
  const accent = document.getElementById("gameAccentSelect").value || "#10b981";
  const notes = document.getElementById("gameNotesInput")?.value.trim() || "";
  const create_profile = document.getElementById("gameAutoProfile").checked;
  if (!name) return showToast("Nama game wajib diisi.", true);
  try {
    if (editId) {
      const prev = store.adminGames.find((g) => String(g.id) === editId);
      await api(`/api/games/${editId}`, {
        method: "PUT",
        body: JSON.stringify({
          name,
          place_id,
          mode,
          accent,
          notes,
          enabled: prev ? !!prev.enabled : true,
          create_profile: false,
        }),
      });
      showToast(`Game '${name}' diperbarui!`);
    } else {
      const res = await api("/api/games", {
        method: "POST",
        body: JSON.stringify({ name, place_id, mode, accent, notes, enabled: true, create_profile }),
      });
      store.selectedGameId = res.id;
      showToast(`Game '${name}' berhasil ditambahkan ke katalog!`);
    }
    closeGameModal();
    await fetchAdminGames();
    await hooks.refreshOnce();
  } catch (err) {
    showToast(err.message, true);
  }
}

export async function toggleGameEnabled(gameId, enabled) {
  if (!store.isOwner) return showToast("Hanya Owner yang dapat mengubah visibilitas game.", true);
  try {
    await api(`/api/games/${gameId}/toggle`, {
      method: "PATCH",
      body: JSON.stringify({ enabled }),
    });
    showToast(enabled ? "Game ditampilkan ke user." : "Game disembunyikan dari user.");
    await fetchAdminGames();
    await hooks.refreshOnce();
  } catch (err) {
    showToast(err.message, true);
  }
}

export async function deleteGameById(gameId) {
  if (!store.isOwner) return showToast("Hanya Owner yang dapat menghapus game.", true);
  const g = store.adminGames.find((x) => x.id === gameId);
  if (!confirm(`Hapus game '${g?.name || gameId}' dari katalog NaathFarm?`)) return;
  try {
    await api(`/api/games/${gameId}`, { method: "DELETE" });
    if (store.selectedGameId === gameId) store.selectedGameId = null;
    showToast(`Game '${g?.name || gameId}' dihapus.`);
    await fetchAdminGames();
    await hooks.refreshOnce();
  } catch (err) {
    showToast(err.message, true);
  }
}
