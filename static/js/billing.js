/**
 * Billing storefront, flexible tab calculator, dynamic QRIS checkout modal,
 * Owner QRIS/plan configuration, manual 1-click approval, and mutasi webhook guide.
 */

import { store, hooks } from "./state.js";
import { api, copyTextToClipboard, showToast } from "./api.js";
import { escHtml, fmtExpiry } from "./format.js";
import { patchHtmlKeepScroll, setTxt } from "./components.js";

function fmtIdr(amount) {
  const n = Math.round(Number(amount || 0));
  return "Rp " + n.toLocaleString("id-ID");
}

function fmtDateShort(ts) {
  if (!ts) return "-";
  try {
    return new Date(Number(ts) * 1000).toLocaleString("id-ID", {
      day: "2-digit",
      month: "short",
      hour: "2-digit",
      minute: "2-digit",
    });
  } catch {
    return "-";
  }
}

function billingStatusBadge(status) {
  const s = String(status || "pending");
  if (s === "paid") return `<span class="status-badge running">Lunas</span>`;
  if (s === "awaiting_confirm") return `<span class="status-badge waiting">Perlu Cek</span>`;
  if (s === "pending") return `<span class="status-badge idle">Menunggu Bayar</span>`;
  if (s === "expired") return `<span class="status-badge stopped">Expired</span>`;
  if (s === "rejected") return `<span class="status-badge issue">Ditolak</span>`;
  return `<span class="status-badge stopped">Batal</span>`;
}

export function switchBillingSub(sub) {
  store.billingSubTab = sub;
  document.getElementById("btnBillingSubShop")?.classList.toggle("active", sub === "shop");
  document.getElementById("btnBillingSubOrders")?.classList.toggle("active", sub === "orders");
  document.getElementById("btnBillingSubConfig")?.classList.toggle("active", sub === "config");
  document.getElementById("billingSubShop")?.classList.toggle("hidden", sub !== "shop");
  document.getElementById("billingSubOrders")?.classList.toggle("hidden", sub !== "orders");
  document.getElementById("billingSubConfig")?.classList.toggle("hidden", sub !== "config");
  renderBillingView();
}

export function setBillingApplyMode(mode) {
  store.billingApplyMode = mode === "extend" || mode === "add_tabs" ? mode : "auto";
  renderBillingView();
}

export function setBillingOrderFilter(status) {
  store.billingOrderFilter = status || "all";
  document.querySelectorAll("#billingOrderFilterPills .pill").forEach((b) => {
    b.classList.toggle("active", b.dataset.billfilter === store.billingOrderFilter);
  });
  renderBillingOrdersTable();
}

export function updateCustomCalcUI(tabsOverride = null, daysOverride = null) {
  const cfg = store.billingData?.config || {};
  const minT = Number(cfg.custom_min_tabs || 10);
  const maxT = Number(cfg.custom_max_tabs || 500);
  const stepT = Number(cfg.custom_step_tabs || 10);

  if (tabsOverride !== null) {
    store.billingCalcTabs = Math.min(maxT, Math.max(minT, Number(tabsOverride)));
  } else {
    const sl = document.getElementById("billingCalcTabsRange");
    if (sl) store.billingCalcTabs = Math.min(maxT, Math.max(minT, Number(sl.value || minT)));
  }
  if (daysOverride !== null) {
    store.billingCalcDays = [7, 14, 30].includes(Number(daysOverride)) ? Number(daysOverride) : 7;
  }

  const tabs = store.billingCalcTabs || minT;
  const days = store.billingCalcDays || 7;
  const sl = document.getElementById("billingCalcTabsRange");
  if (sl) {
    sl.min = String(minT);
    sl.max = String(maxT);
    sl.step = String(stepT);
    sl.value = String(tabs);
  }

  const rate10 = Number(cfg.custom_rate_per_10_tabs_7d || 20000);
  const norm10 = Math.max(rate10, Number(cfg.custom_normal_per_10_tabs_7d || 25000));
  const disc30 = Number(cfg.custom_30d_discount_pct || 10);
  const units = tabs / 10;
  const mult = days === 7 ? 1 : days === 14 ? 2 : 4 * (1 - disc30 / 100);
  const roundK = (v) => Math.max(1000, Math.round(v / 1000) * 1000);
  const price = roundK(units * rate10 * mult);
  const normal = roundK(units * norm10 * (days === 30 ? 4 : mult));

  setTxt("billingCalcTabsVal", `${tabs} Tabs`);
  setTxt("billingCalcPriceVal", fmtIdr(price));
  const strikeEl = document.getElementById("billingCalcStrikeVal");
  if (strikeEl) {
    strikeEl.textContent = price < normal ? fmtIdr(normal) : "";
    strikeEl.classList.toggle("hidden", !(price < normal));
  }
  const perTab = Math.round(price / Math.max(1, tabs));
  setTxt("billingCalcBreakdown", `${tabs} tabs · ${days} hari · ~${fmtIdr(perTab)} / tab`);

  document.querySelectorAll("#billingCalcDaysPills .pill").forEach((b) => {
    b.classList.toggle("active", Number(b.dataset.calcdays) === days);
  });
  document.querySelectorAll("#billingCalcPresetPills .pill").forEach((b) => {
    b.classList.toggle("active", Number(b.dataset.calctabs) === tabs);
  });
}

export async function fetchBillingOverview(silent = false) {
  try {
    const res = await api("/api/billing/overview");
    store.billingData = res;
    if (res.user) {
      store.currentUser = res.user;
      store.isOwner = !!res.user.is_owner;
    }
    renderBillingView();
  } catch (err) {
    if (!silent) showToast(err.message, true);
  }
}

export function renderBillingView() {
  const data = store.billingData;
  const subBar = document.getElementById("billingOwnerSubTabs");
  if (subBar) subBar.classList.toggle("hidden", !store.isOwner);

  if (!store.isOwner && store.billingSubTab !== "shop") {
    store.billingSubTab = "shop";
    document.getElementById("billingSubShop")?.classList.remove("hidden");
    document.getElementById("billingSubOrders")?.classList.add("hidden");
    document.getElementById("billingSubConfig")?.classList.add("hidden");
  }

  if (!data) {
    if (!store._billingFetchInFlight) {
      store._billingFetchInFlight = true;
      fetchBillingOverview(true).finally(() => {
        store._billingFetchInFlight = false;
      });
    }
    return;
  }

  const cfg = data.config || {};
  const plans = data.plans || [];
  const u = store.currentUser || data.user || {};
  const curBalance = Number(u.balance_idr || 0);
  const minTopup = Math.max(20000, Number(cfg.min_topup_idr || 20000));

  setTxt("billingBalanceBig", fmtIdr(curBalance));
  const topupHint = document.getElementById("billingTopupMinHint");
  if (topupHint) {
    topupHint.innerHTML = `Minimal top-up <strong>${fmtIdr(minTopup)}</strong> via QRIS. Saldo bisa langsung dipakai beli / perpanjang paket secara instan.`;
  }
  const topupInp = document.getElementById("billingTopupAmountInput");
  if (topupInp) topupInp.min = String(minTopup);
  const topupBtn = document.getElementById("btnCheckoutTopup");
  if (topupBtn) topupBtn.disabled = !cfg.enabled || !cfg.qris_ready;

  // Quota banner
  const quotaEl = document.getElementById("billingQuotaBannerText");
  if (quotaEl) {
    if (store.isOwner) {
      quotaEl.innerHTML = `Mode <strong>Owner</strong> — ini adalah tampilan storefront yang dilihat buyer. QRIS status: <strong>${cfg.qris_ready ? (cfg.has_qris_string ? "QRIS Dinamis Aktif" : "Gambar QRIS Statis Aktif") : "Belum diatur"}</strong>.`;
    } else {
      const expStr = fmtExpiry(u.expires_at);
      const isAct = Number(u.max_tabs || 0) > 0 && u.expires_at && Number(u.expires_at) * 1000 > Date.now();
      quotaEl.innerHTML = isAct
        ? `Paket aktif saat ini: <strong>${u.max_tabs} Tabs</strong> · Berlaku sampai <strong>${escHtml(expStr)}</strong>.`
        : `Kuota saat ini: <strong>${u.max_tabs || 0} Tabs</strong> (${escHtml(expStr)}). Pilih paket di bawah untuk langsung aktif via QRIS!`;
    }
  }

  // Apply mode pills (only meaningful when user already has an active subscription)
  const modeWrap = document.getElementById("billingApplyModeWrap");
  if (modeWrap) {
    const hasActive = !store.isOwner && Number(u.max_tabs || 0) > 0 && u.expires_at && Number(u.expires_at) * 1000 > Date.now();
    modeWrap.classList.toggle("hidden", !hasActive);
    document.querySelectorAll("#billingApplyModePills .pill").forEach((b) => {
      b.classList.toggle("active", b.dataset.applymode === (store.billingApplyMode || "auto"));
    });
  }

  // Setup warning if owner hasn't configured QRIS yet
  const notReadyEl = document.getElementById("billingNotReadyBanner");
  if (notReadyEl) {
    const notReady = !cfg.enabled || !cfg.qris_ready;
    notReadyEl.classList.toggle("hidden", !notReady);
    if (notReady) {
      notReadyEl.innerHTML = store.isOwner
        ? `<strong>QRIS belum aktif!</strong> Buka tab <strong>QRIS &amp; Paket Settings</strong> lalu tempel string QRIS statis (atau upload gambar QRIS) supaya buyer bisa checkout.`
        : `Pembayaran QRIS sedang disiapkan oleh Admin.${cfg.contact_note ? ` Hubungi: <strong>${escHtml(cfg.contact_note)}</strong>` : ""}`;
    }
  }

  // Plans grid
  const pGrid = document.getElementById("billingPlansGrid");
  if (pGrid) {
    const activePlans = plans.filter((p) => p.enabled);
    const pHtml =
      activePlans.length === 0
        ? `<div class="muted-xs" style="padding:18px;">Belum ada paket aktif.</div>`
        : activePlans
            .map((p, idx) => {
              const perTab = Math.round(p.effective_price_idr / Math.max(1, p.tabs));
              const feat = idx === 0 || (p.badge || "").toUpperCase().includes("PROMO") || (p.badge || "").toUpperCase().includes("POPULER");
              return `
          <div class="nf-plan-card ${feat ? "featured" : ""}">
            <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;">
              <strong style="font-size:15px;">${escHtml(p.name)}</strong>
              ${p.badge ? `<span class="nf-plan-badge">${escHtml(p.badge)}</span>` : ""}
            </div>
            <div class="mono muted-xs">${p.tabs} Tabs · ${p.duration_days} Hari · ~${fmtIdr(perTab)}/tab</div>
            <div class="nf-plan-price-row">
              <span class="nf-plan-price mono">${fmtIdr(p.effective_price_idr)}</span>
              ${p.has_promo ? `<span class="nf-plan-strike mono">${fmtIdr(p.price_idr)}</span>` : ""}
            </div>
            <div class="muted-xs" style="flex:1;line-height:1.45;">${escHtml(p.description || "Aktif otomatis setelah pembayaran QRIS terverifikasi.")}</div>
            <div style="display:flex;gap:6px;">
              <button class="btn ${feat ? "btn-cyan" : "btn-ghost"} btn-sm" style="flex:1;justify-content:center;" onclick="checkoutBillingPlan(${p.id})" ${!cfg.enabled || !cfg.qris_ready ? "disabled" : ""}>
                QRIS
              </button>
              <button class="btn ${curBalance >= p.effective_price_idr ? "btn-cyan" : "btn-ghost"} btn-sm" style="flex:1;justify-content:center;" onclick="payPlanWithBalance(${p.id})" title="Bayar instan potong saldo (${fmtIdr(curBalance)})">
                Pakai Saldo
              </button>
            </div>
          </div>`;
            })
            .join("");
    patchHtmlKeepScroll(pGrid, pHtml, "billingPlansGrid");
  }

  // Custom tab calculator visibility & live preview
  const calcCard = document.getElementById("billingCustomCalcCard");
  if (calcCard) {
    calcCard.classList.toggle("hidden", !cfg.custom_calc_enabled);
    if (cfg.custom_calc_enabled) {
      updateCustomCalcUI(store.billingCalcTabs || Number(cfg.custom_min_tabs || 10), store.billingCalcDays || 7);
    }
  }

  // My recent orders (member view or own orders in storefront)
  const myBody = document.getElementById("billingMyOrdersBody");
  if (myBody) {
    const myUid = Number(u.id || 0);
    const myOrders = (data.orders || []).filter((o) => !store.isOwner || Number(o.user_id) === myUid);
    const mHtml =
      myOrders.length === 0
        ? `<tr><td colspan="6" style="text-align:center;color:var(--muted);padding:18px;">Belum ada transaksi. Pilih paket di atas untuk mulai top-up via QRIS.</td></tr>`
        : myOrders
            .map((o) => {
              const isOpen = o.status === "pending" || o.status === "awaiting_confirm";
              return `
          <tr>
            <td class="mono">${escHtml(o.order_code)}</td>
            <td><strong>${escHtml(o.plan_name)}</strong><div class="muted-xs mono">${o.order_kind === "topup" ? `Top-Up Saldo +${fmtIdr(o.base_amount)}` : `${o.tabs} tabs · ${o.duration_days} hari`}</div></td>
            <td class="mono"><strong>${fmtIdr(o.total_amount)}</strong>${o.unique_code ? `<div class="muted-xs">kode unik +${o.unique_code}</div>` : ""}</td>
            <td>${billingStatusBadge(o.status)}</td>
            <td class="mono muted-xs">${fmtDateShort(o.paid_at || o.created_at)}</td>
            <td class="text-right">
              ${
                isOpen
                  ? `<button class="btn-xs btn-cyan" onclick="openBillingOrderModal(${o.id})">Lihat QRIS</button>
                     <button class="btn-xs btn-danger-ghost" onclick="cancelBillingOrder(${o.id})">Batal</button>`
                  : `<span class="muted-xs mono">${escHtml(o.paid_via === "webhook_mutasi" ? "Auto-Mutasi" : o.paid_via === "balance" ? "Saldo" : o.paid_via === "owner_manual" ? "Approved" : "-")}</span>`
              }
            </td>
          </tr>`;
            })
            .join("");
    patchHtmlKeepScroll(myBody, mHtml, "billingMyOrdersBody");
  }

  // My Balance Ledger
  const ledBody = document.getElementById("billingLedgerBody");
  if (ledBody) {
    const myUid = Number(u.id || 0);
    const ledger = (data.ledger || []).filter((l) => !store.isOwner || Number(l.user_id) === myUid);
    const lHtml =
      ledger.length === 0
        ? `<tr><td colspan="5" style="text-align:center;color:var(--muted);padding:16px;">Belum ada mutasi saldo.</td></tr>`
        : ledger
            .map((l) => {
              const pos = Number(l.delta_idr) >= 0;
              return `
          <tr>
            <td class="mono muted-xs">${fmtDateShort(l.created_at)}</td>
            <td class="mono">${escHtml(l.ref_code || "-")}</td>
            <td>${escHtml(l.note || l.kind)}</td>
            <td class="mono ${pos ? "text-emerald" : ""}" style="font-weight:700;${pos ? "" : "color:#fb7185;"}">${pos ? "+" : ""}${fmtIdr(l.delta_idr)}</td>
            <td class="mono text-right"><strong>${fmtIdr(l.balance_after)}</strong></td>
          </tr>`;
            })
            .join("");
    patchHtmlKeepScroll(ledBody, lHtml, "billingLedgerBody");
  }

  if (store.isOwner) {
    renderBillingOrdersTable();
    renderBillingOwnerConfig();
  }
}

export function renderBillingOrdersTable() {
  const data = store.billingData;
  if (!data || !store.isOwner) return;
  const s = data.summary || {};
  setTxt("billKpiRev24", fmtIdr(s.revenue_24h_idr || 0));
  setTxt("billKpiRev7d", fmtIdr(s.revenue_7d_idr || 0));
  setTxt("billKpiRevTotal", fmtIdr(s.total_revenue_idr || 0));
  setTxt("billKpiPaidCnt", `${s.paid_count || 0} QRIS lunas · Saldo member ${fmtIdr(s.total_user_balance_idr || 0)}`);
  setTxt("billKpiPending", String(s.pending_count || 0));
  setTxt("billKpiAwaiting", `${s.awaiting_confirm_count || 0} klik sudah bayar`);

  const tbody = document.getElementById("billingAdminOrdersBody");
  if (!tbody) return;
  const flt = store.billingOrderFilter || "all";
  const list = (data.orders || []).filter((o) => flt === "all" || o.status === flt);
  const html =
    list.length === 0
      ? `<tr><td colspan="7" style="text-align:center;color:var(--muted);padding:20px;">Belum ada order pada filter ini.</td></tr>`
      : list
          .map((o) => {
            const canApprove = o.status === "pending" || o.status === "awaiting_confirm" || o.status === "expired";
            const canReject = o.status === "pending" || o.status === "awaiting_confirm";
            const noteTxt = [o.payer_name ? `Dari: ${o.payer_name}` : "", o.payer_note || "", o.verified_note || ""]
              .filter(Boolean)
              .join(" · ");
            return `
        <tr>
          <td class="mono"><strong>${escHtml(o.order_code)}</strong><div class="muted-xs">${fmtDateShort(o.created_at)}</div></td>
          <td><strong>${escHtml(o.username || `#${o.user_id}`)}</strong><div class="muted-xs mono">${escHtml(o.user_email || "")}</div></td>
          <td><strong>${escHtml(o.plan_name)}</strong><div class="muted-xs mono">${o.order_kind === "topup" ? `Top-Up Saldo +${fmtIdr(o.base_amount)}` : `${o.tabs} tabs · ${o.duration_days}d · ${escHtml(o.apply_mode)}`}</div></td>
          <td class="mono"><strong>${fmtIdr(o.total_amount)}</strong>${o.unique_code ? `<div class="muted-xs">base ${fmtIdr(o.base_amount)} + ${o.unique_code}</div>` : ""}</td>
          <td>${billingStatusBadge(o.status)}${o.paid_via ? `<div class="muted-xs mono">${escHtml(o.paid_via)}</div>` : ""}</td>
          <td class="muted-xs" style="max-width:200px;word-break:break-word;">${escHtml(noteTxt || "-")}</td>
          <td class="text-right">
            <div class="nf-proxy-actions">
              ${
                canApprove
                  ? `<button class="btn-xs btn-cyan" onclick="approveBillingOrder(${o.id}, ${o.status === "expired"})">Approve</button>`
                  : ""
              }
              ${canReject ? `<button class="btn-xs btn-danger-ghost" onclick="rejectBillingOrder(${o.id})">Tolak</button>` : ""}
            </div>
          </td>
        </tr>`;
          })
          .join("");
  patchHtmlKeepScroll(tbody, html, "billingAdminOrdersBody");
}

function renderBillingOwnerConfig() {
  const data = store.billingData;
  if (!data || !store.isOwner) return;
  const cfg = data.config || {};
  const syncVal = (id, val) => {
    const el = document.getElementById(id);
    if (el && document.activeElement !== el && !el.dataset.touched) el.value = String(val ?? "");
  };
  const syncChk = (id, val) => {
    const el = document.getElementById(id);
    if (el && document.activeElement !== el && !el.dataset.touched) el.checked = !!val;
  };

  syncChk("billCfgEnabled", cfg.enabled);
  syncVal("billCfgMerchant", cfg.merchant_name || "NaathFarm");
  syncChk("billCfgUniqueCode", cfg.use_unique_code);
  syncVal("billCfgExpiry", cfg.order_expiry_minutes || 30);
  syncVal("billCfgInstructions", cfg.instructions || "");
  syncVal("billCfgContact", cfg.contact_note || "");
  syncChk("billCfgCalcEnabled", cfg.custom_calc_enabled);
  syncVal("billCfgCalcRate", cfg.custom_rate_per_10_tabs_7d || 20000);
  syncVal("billCfgCalcNormal", cfg.custom_normal_per_10_tabs_7d || 25000);
  syncVal("billCfgCalcMin", cfg.custom_min_tabs || 10);
  syncVal("billCfgCalcMax", cfg.custom_max_tabs || 500);
  syncVal("billCfgCalcStep", cfg.custom_step_tabs || 10);
  syncVal("billCfgCalcDisc30", cfg.custom_30d_discount_pct || 10);
  syncVal("billCfgMinTopup", cfg.min_topup_idr || 20000);

  setTxt(
    "billQrisStringStatus",
    cfg.has_qris_string
      ? `Aktif (terenkripsi AES-256-GCM · ${cfg.qris_preview_mask || "QRIS OK"}) — QRIS Dinamis otomatis aktif!`
      : "Belum diisi — tempel string QRIS statis untuk aktifkan QRIS Dinamis nominal pas."
  );

  const imgPrev = document.getElementById("billQrisImgPreviewWrap");
  if (imgPrev) {
    imgPrev.innerHTML = cfg.has_qris_image
      ? `<div style="display:flex;align-items:center;gap:12px;">
           <img src="${escHtml(cfg.qris_image_url)}" alt="QRIS" class="nf-qris-thumb" />
           <div>
             <div class="muted-xs" style="margin-bottom:6px;">Gambar QRIS statis tersimpan (fallback jika string QRIS kosong).</div>
             <button type="button" class="btn btn-danger-ghost btn-sm" onclick="deleteBillingQrisImage()">Hapus Gambar</button>
           </div>
         </div>`
      : `<span class="muted-xs">Belum ada gambar QRIS statis diupload.</span>`;
  }

  // Webhook URL & token
  const whUrl = `${window.location.origin}/api/billing/webhook/mutasi`;
  const whUrlEl = document.getElementById("billWebhookUrlInput");
  if (whUrlEl) whUrlEl.value = whUrl;
  const whTokEl = document.getElementById("billWebhookTokenInput");
  if (whTokEl) whTokEl.value = cfg.webhook_token || "";
  const macroEl = document.getElementById("billMacroDroidSnippet");
  if (macroEl) {
    macroEl.textContent = JSON.stringify(
      {
        title: "{not_title}",
        text: "{not_text}",
        app_name: "{not_app_name}",
      },
      null,
      2
    );
  }

  // Admin plans table
  const ptBody = document.getElementById("billingAdminPlansBody");
  if (ptBody) {
    const plans = data.plans || [];
    const html =
      plans.length === 0
        ? `<tr><td colspan="6" style="text-align:center;color:var(--muted);padding:16px;">Belum ada paket.</td></tr>`
        : plans
            .map(
              (p) => `
          <tr>
            <td><strong>${escHtml(p.name)}</strong>${p.badge ? ` <span class="nf-plan-badge">${escHtml(p.badge)}</span>` : ""}</td>
            <td class="mono">${p.tabs} tabs · ${p.duration_days}d</td>
            <td class="mono">${fmtIdr(p.price_idr)}</td>
            <td class="mono text-emerald">${p.has_promo ? fmtIdr(p.promo_price_idr) : "-"}</td>
            <td><span class="status-badge ${p.enabled ? "running" : "stopped"}">${p.enabled ? "Aktif" : "Nonaktif"}</span></td>
            <td class="text-right">
              <div class="nf-proxy-actions">
                <button class="btn-xs btn-ghost" onclick="editBillingPlanForm(${p.id})">Edit</button>
                <button class="btn-xs btn-danger-ghost" onclick="deleteBillingPlan(${p.id})">Hapus</button>
              </div>
            </td>
          </tr>`
            )
            .join("");
    patchHtmlKeepScroll(ptBody, html, "billingAdminPlansBody");
  }
}

export function setTopupAmount(amount) {
  const inp = document.getElementById("billingTopupAmountInput");
  if (inp) inp.value = String(amount);
  document.querySelectorAll("#billingTopupPresetPills .pill").forEach((b) => {
    b.classList.toggle("active", Number(b.dataset.topupamt) === Number(amount));
  });
}

export async function checkoutBillingTopup() {
  const cfg = store.billingData?.config || {};
  const minTopup = Math.max(20000, Number(cfg.min_topup_idr || 20000));
  const raw = Number(document.getElementById("billingTopupAmountInput")?.value || 0);
  if (!Number.isFinite(raw) || raw < minTopup) {
    return showToast(`Minimal top-up saldo adalah ${fmtIdr(minTopup)}.`, true);
  }
  try {
    const res = await api("/api/billing/topup", {
      method: "POST",
      body: JSON.stringify({ amount_idr: Math.round(raw) }),
    });
    await fetchBillingOverview(true);
    showBillingOrderModal(res.order);
  } catch (err) {
    showToast(err.message, true);
  }
}

export async function payPlanWithBalance(planId) {
  const plan = (store.billingData?.plans || []).find((p) => p.id === planId);
  const label = plan ? `${plan.name} (${fmtIdr(plan.effective_price_idr)})` : `Paket #${planId}`;
  if (!confirm(`Bayar instan ${label} langsung potong Saldo akun kamu?`)) return;
  try {
    const res = await api("/api/billing/orders/pay-balance", {
      method: "POST",
      body: JSON.stringify({
        plan_id: Number(planId),
        apply_mode: store.billingApplyMode || "auto",
      }),
    });
    showToast(`Berhasil! ${res.order.plan_name} aktif (${res.quota.max_tabs} tabs · sisa saldo ${fmtIdr(res.quota.balance_idr)}).`);
    await hooks.refreshOnce();
    await fetchBillingOverview(true);
  } catch (err) {
    showToast(err.message, true);
  }
}

export async function payCustomWithBalance() {
  const tabs = Number(store.billingCalcTabs || 10);
  const days = Number(store.billingCalcDays || 7);
  if (!confirm(`Bayar instan Custom ${tabs} Tab (${days} Hari) langsung potong Saldo akun kamu?`)) return;
  try {
    const res = await api("/api/billing/orders/pay-balance", {
      method: "POST",
      body: JSON.stringify({
        custom_tabs: tabs,
        custom_days: days,
        apply_mode: store.billingApplyMode || "auto",
      }),
    });
    showToast(`Berhasil! ${res.order.plan_name} aktif (${res.quota.max_tabs} tabs · sisa saldo ${fmtIdr(res.quota.balance_idr)}).`);
    await hooks.refreshOnce();
    await fetchBillingOverview(true);
  } catch (err) {
    showToast(err.message, true);
  }
}

export async function adjustMemberBalance(userId, username, currentBalance) {
  const raw = prompt(
    `Sesuaikan Saldo untuk ${username} (saat ini ${fmtIdr(currentBalance)}).\nMasukkan angka positif (+50000) untuk tambah, atau negatif (-20000) untuk potong:`,
    "20000"
  );
  if (raw === null) return;
  const delta = Math.round(Number(raw));
  if (!Number.isFinite(delta) || delta === 0) return showToast("Nominal tidak valid.", true);
  const note = prompt("Catatan mutasi (opsional):", delta > 0 ? "Top-up manual / Bonus Owner" : "Penyesuaian Owner");
  if (note === null) return;
  try {
    const res = await api(`/api/billing/users/${userId}/balance`, {
      method: "POST",
      body: JSON.stringify({ delta_idr: delta, note }),
    });
    showToast(`Saldo ${res.username} diperbarui jadi ${fmtIdr(res.balance_idr)}.`);
    if (hooks.fetchAdminUsersAndKeys) await hooks.fetchAdminUsersAndKeys();
    await fetchBillingOverview(true);
    await hooks.refreshOnce();
  } catch (err) {
    showToast(err.message, true);
  }
}

export async function checkoutBillingPlan(planId) {
  try {
    const res = await api("/api/billing/orders", {
      method: "POST",
      body: JSON.stringify({
        plan_id: Number(planId),
        apply_mode: store.billingApplyMode || "auto",
      }),
    });
    await fetchBillingOverview(true);
    showBillingOrderModal(res.order);
  } catch (err) {
    showToast(err.message, true);
  }
}

export async function checkoutBillingCustom() {
  try {
    const res = await api("/api/billing/orders", {
      method: "POST",
      body: JSON.stringify({
        custom_tabs: Number(store.billingCalcTabs || 10),
        custom_days: Number(store.billingCalcDays || 7),
        apply_mode: store.billingApplyMode || "auto",
      }),
    });
    await fetchBillingOverview(true);
    showBillingOrderModal(res.order);
  } catch (err) {
    showToast(err.message, true);
  }
}

export async function openBillingOrderModal(orderId) {
  try {
    const res = await api(`/api/billing/orders/${orderId}`);
    showBillingOrderModal(res.order);
  } catch (err) {
    showToast(err.message, true);
  }
}

function stopBillingPoll() {
  if (store.billingPollTimer) {
    clearInterval(store.billingPollTimer);
    store.billingPollTimer = null;
  }
  if (store.billingCountdownTimer) {
    clearInterval(store.billingCountdownTimer);
    store.billingCountdownTimer = null;
  }
}

function showBillingOrderModal(order) {
  if (!order) return;
  store.activeBillingOrder = order;
  const modal = document.getElementById("billingCheckoutModal");
  if (!modal) return;
  modal.classList.remove("hidden");
  renderBillingCheckoutModal();

  stopBillingPoll();
  if (order.status === "pending" || order.status === "awaiting_confirm") {
    store.billingCountdownTimer = setInterval(updateBillingCountdown, 1000);
    store.billingPollTimer = setInterval(async () => {
      const cur = store.activeBillingOrder;
      if (!cur) return stopBillingPoll();
      try {
        const res = await api(`/api/billing/orders/${cur.id}`);
        if (res.order) {
          const wasOpen = cur.status === "pending" || cur.status === "awaiting_confirm";
          store.activeBillingOrder = res.order;
          renderBillingCheckoutModal();
          if (wasOpen && res.order.status === "paid") {
            stopBillingPoll();
            showToast(`Pembayaran ${res.order.order_code} LUNAS! Kuota akun otomatis aktif!`);
            await hooks.refreshOnce();
            await fetchBillingOverview(true);
          } else if (res.order.status !== "pending" && res.order.status !== "awaiting_confirm") {
            stopBillingPoll();
            await fetchBillingOverview(true);
          }
        }
      } catch {
        /* ignore transient poll error */
      }
    }, 4000);
  }
}

function updateBillingCountdown() {
  const o = store.activeBillingOrder;
  const el = document.getElementById("billModalCountdown");
  if (!o || !el) return;
  if (o.status !== "pending" && o.status !== "awaiting_confirm") {
    el.textContent = o.status.toUpperCase();
    return;
  }
  const rem = Math.max(0, Math.floor(Number(o.expires_at) - Date.now() / 1000));
  const mm = String(Math.floor(rem / 60)).padStart(2, "0");
  const ss = String(rem % 60).padStart(2, "0");
  el.textContent = rem > 0 ? `${mm}:${ss}` : "EXPIRED";
}

function renderBillingCheckoutModal() {
  const o = store.activeBillingOrder;
  if (!o) return;
  const cfg = store.billingData?.config || {};
  const isTopup = o.order_kind === "topup";
  setTxt("billModalTitle", isTopup ? `Top-Up Saldo ${o.order_code}` : `Pembayaran ${o.order_code}`);
  setTxt("billModalSub", isTopup ? `Saldo masuk: ${fmtIdr(o.base_amount)}` : `${o.plan_name} · ${o.tabs} Tabs · ${o.duration_days} Hari`);
  updateBillingCountdown();

  const body = document.getElementById("billModalBody");
  if (!body) return;

  if (o.status === "paid") {
    body.innerHTML = `
      <div class="nf-qris-paid-banner">
        <div style="font-size:26px;font-weight:900;margin-bottom:4px;">${isTopup ? "TOP-UP SALDO BERHASIL" : "PEMBAYARAN LUNAS"}</div>
        <div class="mono" style="margin-bottom:8px;">${escHtml(o.order_code)} · ${fmtIdr(o.total_amount)}</div>
        <div style="font-size:13px;">${isTopup ? `Saldo <strong>+${fmtIdr(o.base_amount)}</strong> sudah otomatis masuk ke Balance akun kamu!` : `Kuota <strong>${o.tabs} Tabs (${o.duration_days} Hari)</strong> sudah otomatis aktif di akun kamu!`}</div>
      </div>
      <div class="form-actions" style="justify-content:flex-end;margin-top:12px;">
        <button class="btn btn-cyan btn-sm" onclick="closeBillingCheckoutModal()">Selesai</button>
      </div>`;
    return;
  }

  const isOpen = o.status === "pending" || o.status === "awaiting_confirm";
  if (!isOpen) {
    body.innerHTML = `
      <div class="nf-sticky-banner" style="text-align:center;">
        Order <strong>${escHtml(o.order_code)}</strong> berstatus <strong>${escHtml(o.status.toUpperCase())}</strong>.
      </div>
      <div class="form-actions" style="justify-content:flex-end;margin-top:12px;">
        <button class="btn btn-ghost btn-sm" onclick="closeBillingCheckoutModal()">Tutup</button>
      </div>`;
    return;
  }

  const qrSrc = o.qr_svg_data_uri || cfg.qris_image_url || "";
  const isDynamic = !!o.qr_svg_data_uri;

  body.innerHTML = `
    ${
      qrSrc
        ? `<div class="nf-qris-box">
             <div style="font-weight:800;font-size:13px;letter-spacing:0.03em;">QRIS · ${escHtml(cfg.merchant_name || "NaathFarm")}</div>
             <img src="${escHtml(qrSrc)}" alt="QRIS Payment" />
             <div style="font-size:11px;font-weight:700;color:${isDynamic ? "#059669" : "#d97706"};">
               ${isDynamic ? "QRIS Dinamis · Nominal terisi otomatis" : "QRIS Statis · Ketik nominal persis di bawah"}
             </div>
           </div>`
        : `<div class="nf-sticky-banner">QRIS belum tersedia. Hubungi Owner.</div>`
    }

    <div class="nf-qris-amount-box" style="margin-top:12px;">
      <div>
        <div class="muted-xs">Total Bayar (persis sampai 3 digit terakhir)</div>
        <div class="nf-qris-amount-val mono">${fmtIdr(o.total_amount)}</div>
        ${o.unique_code ? `<div class="muted-xs mono">${isTopup ? `Saldo masuk ${fmtIdr(o.base_amount)}` : `Paket ${fmtIdr(o.base_amount)}`} + Kode Unik ${o.unique_code}</div>` : ""}
      </div>
      <button type="button" class="btn btn-cyan btn-sm" onclick="copyBillingAmount(${o.total_amount})">Copy Nominal</button>
    </div>

    <div class="muted-xs" style="line-height:1.5;margin-top:8px;">
      ${escHtml(cfg.instructions || "")}
      ${cfg.contact_note ? `<br/>Bantuan: <strong>${escHtml(cfg.contact_note)}</strong>` : ""}
    </div>

    <div class="card" style="margin-top:10px;padding:12px;background:rgba(255,255,255,0.02);">
      <div style="font-size:12px;font-weight:700;margin-bottom:6px;">
        ${o.status === "awaiting_confirm" ? "Konfirmasi terkirim — menunggu cek otomatis/Owner..." : "Sudah transfer? Konfirmasi cepat (opsional):"}
      </div>
      <div class="form-row-2">
        <input type="text" id="billPayerNameInput" placeholder="Nama pengirim (opsional)" value="${escHtml(o.payer_name || "")}" />
        <input type="text" id="billPayerNoteInput" placeholder="E-wallet / Bank (mis. Dana / BCA)" value="${escHtml(o.payer_note || "")}" />
      </div>
      <div class="form-actions" style="justify-content:space-between;margin-top:10px;">
        <button type="button" class="btn btn-danger-ghost btn-sm" onclick="cancelBillingOrder(${o.id})">Batalkan Order</button>
        <button type="button" class="btn btn-cyan btn-sm" onclick="confirmBillingOrderPaid(${o.id})">
          ${o.status === "awaiting_confirm" ? "Update Konfirmasi" : "Saya Sudah Bayar"}
        </button>
      </div>
    </div>`;
}

export function closeBillingCheckoutModal() {
  stopBillingPoll();
  store.activeBillingOrder = null;
  document.getElementById("billingCheckoutModal")?.classList.add("hidden");
}

export async function copyBillingAmount(amount) {
  await copyTextToClipboard(String(amount), `Nominal ${amount} disalin!`);
}

export async function confirmBillingOrderPaid(orderId) {
  const payer_name = document.getElementById("billPayerNameInput")?.value.trim() || "";
  const payer_note = document.getElementById("billPayerNoteInput")?.value.trim() || "";
  try {
    const res = await api(`/api/billing/orders/${orderId}/confirm`, {
      method: "POST",
      body: JSON.stringify({ payer_name, payer_note }),
    });
    store.activeBillingOrder = res.order;
    renderBillingCheckoutModal();
    showToast("Konfirmasi terkirim! Halaman ini otomatis update begitu lunas.");
    await fetchBillingOverview(true);
  } catch (err) {
    showToast(err.message, true);
  }
}

export async function cancelBillingOrder(orderId) {
  if (!confirm("Batalkan order ini?")) return;
  try {
    await api(`/api/billing/orders/${orderId}/cancel`, { method: "POST" });
    showToast("Order dibatalkan.");
    if (store.activeBillingOrder && store.activeBillingOrder.id === orderId) {
      closeBillingCheckoutModal();
    }
    await fetchBillingOverview(true);
  } catch (err) {
    showToast(err.message, true);
  }
}

export async function approveBillingOrder(orderId, allowExpired = false) {
  if (!confirm("Setujui pembayaran dan aktifkan kuota akun buyer sekarang?")) return;
  try {
    const res = await api(`/api/billing/orders/${orderId}/approve`, {
      method: "POST",
      body: JSON.stringify({ note: "Disetujui via panel Owner", allow_expired: !!allowExpired }),
    });
    const msg =
      res.order.order_kind === "topup"
        ? `Top-Up ${res.order.order_code} LUNAS! +${fmtIdr(res.quota.added_balance_idr || res.order.base_amount)} masuk ke saldo buyer (${fmtIdr(res.quota.balance_idr)}).`
        : `Order ${res.order.order_code} LUNAS! Kuota buyer aktif (${res.quota.max_tabs} tabs).`;
    showToast(msg);
    await fetchBillingOverview(true);
    await hooks.refreshOnce();
  } catch (err) {
    showToast(err.message, true);
  }
}

export async function rejectBillingOrder(orderId) {
  const note = prompt("Alasan penolakan (opsional):", "Dana belum ditemukan di mutasi");
  if (note === null) return;
  try {
    await api(`/api/billing/orders/${orderId}/reject`, {
      method: "POST",
      body: JSON.stringify({ note }),
    });
    showToast("Order ditolak.");
    await fetchBillingOverview(true);
  } catch (err) {
    showToast(err.message, true);
  }
}

export async function saveBillingConfigForm(clearQrisPayload = false) {
  const payload = {
    enabled: !!document.getElementById("billCfgEnabled")?.checked,
    merchant_name: document.getElementById("billCfgMerchant")?.value.trim() || "NaathFarm",
    qris_static_payload: clearQrisPayload ? "" : document.getElementById("billCfgQrisString")?.value.trim() || "",
    clear_qris_payload: !!clearQrisPayload,
    instructions: document.getElementById("billCfgInstructions")?.value.trim() || "",
    contact_note: document.getElementById("billCfgContact")?.value.trim() || "",
    use_unique_code: !!document.getElementById("billCfgUniqueCode")?.checked,
    order_expiry_minutes: Number(document.getElementById("billCfgExpiry")?.value) || 30,
    custom_calc_enabled: !!document.getElementById("billCfgCalcEnabled")?.checked,
    custom_rate_per_10_tabs_7d: Number(document.getElementById("billCfgCalcRate")?.value) || 20000,
    custom_normal_per_10_tabs_7d: Number(document.getElementById("billCfgCalcNormal")?.value) || 25000,
    custom_min_tabs: Number(document.getElementById("billCfgCalcMin")?.value) || 10,
    custom_max_tabs: Number(document.getElementById("billCfgCalcMax")?.value) || 500,
    custom_step_tabs: Number(document.getElementById("billCfgCalcStep")?.value) || 10,
    custom_30d_discount_pct: Number(document.getElementById("billCfgCalcDisc30")?.value) || 10,
    min_topup_idr: Math.max(20000, Number(document.getElementById("billCfgMinTopup")?.value) || 20000),
  };
  try {
    await api("/api/billing/config", { method: "PUT", body: JSON.stringify(payload) });
    const qInp = document.getElementById("billCfgQrisString");
    if (qInp) qInp.value = "";
    showToast("Pengaturan QRIS & Billing tersimpan!");
    await fetchBillingOverview(true);
  } catch (err) {
    showToast(err.message, true);
  }
}

export function uploadBillingQrisImageFile(inputEl) {
  const file = inputEl?.files?.[0];
  if (!file) return;
  if (file.size > 2 * 1024 * 1024) {
    showToast("Ukuran gambar maksimal 2 MB.", true);
    inputEl.value = "";
    return;
  }
  const reader = new FileReader();
  reader.onload = async () => {
    try {
      await api("/api/billing/qris-image", {
        method: "POST",
        body: JSON.stringify({ data_url: String(reader.result || "") }),
      });
      showToast("Gambar QRIS berhasil diupload!");
      inputEl.value = "";
      await fetchBillingOverview(true);
    } catch (err) {
      showToast(err.message, true);
    }
  };
  reader.readAsDataURL(file);
}

export async function deleteBillingQrisImage() {
  if (!confirm("Hapus gambar QRIS statis?")) return;
  try {
    await api("/api/billing/qris-image", { method: "DELETE" });
    showToast("Gambar QRIS dihapus.");
    await fetchBillingOverview(true);
  } catch (err) {
    showToast(err.message, true);
  }
}

export async function rotateBillingWebhookToken() {
  if (!confirm("Rotate token webhook? MacroDroid di HP perlu diupdate dengan token baru.")) return;
  try {
    await api("/api/billing/webhook/rotate", { method: "POST" });
    showToast("Webhook token dirotasi!");
    await fetchBillingOverview(true);
  } catch (err) {
    showToast(err.message, true);
  }
}

export async function testBillingMutasiWebhook() {
  const tok = store.billingData?.config?.webhook_token || "";
  if (!tok) return showToast("Token webhook belum tersedia.", true);
  const sample = prompt(
    "Masukkan teks notifikasi mutasi atau nominal exact dari order pending untuk test auto-approve:",
    "Anda menerima pembayaran QRIS sebesar Rp 20.147"
  );
  if (!sample) return;
  try {
    const res = await fetch("/api/billing/webhook/mutasi", {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-Billing-Webhook-Token": tok },
      body: JSON.stringify({ text: sample, app_name: "OwnerTest" }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Webhook error");
    if (data.matched) {
      showToast(`MATCH! Order ${data.order.order_code} LUNAS otomatis!`);
      await fetchBillingOverview(true);
      await hooks.refreshOnce();
    } else {
      showToast(`Webhook OK tapi belum ada order cocok (${data.reason || "no match"}).`);
    }
  } catch (err) {
    showToast(err.message, true);
  }
}

export function resetBillingPlanForm() {
  const setV = (id, v) => {
    const el = document.getElementById(id);
    if (el) el.value = String(v);
  };
  setV("billPlanEditId", "");
  setV("billPlanName", "");
  setV("billPlanTabs", "10");
  setV("billPlanDays", "7");
  setV("billPlanPrice", "25000");
  setV("billPlanPromo", "20000");
  setV("billPlanBadge", "");
  setV("billPlanSort", "50");
  setV("billPlanDesc", "");
  const en = document.getElementById("billPlanEnabled");
  if (en) en.checked = true;
  setTxt("btnSaveBillingPlan", "+ Tambah Paket");
}

export function editBillingPlanForm(planId) {
  const p = (store.billingData?.plans || []).find((x) => x.id === planId);
  if (!p) return;
  const setV = (id, v) => {
    const el = document.getElementById(id);
    if (el) el.value = String(v ?? "");
  };
  setV("billPlanEditId", p.id);
  setV("billPlanName", p.name);
  setV("billPlanTabs", p.tabs);
  setV("billPlanDays", p.duration_days);
  setV("billPlanPrice", p.price_idr);
  setV("billPlanPromo", p.promo_price_idr || 0);
  setV("billPlanBadge", p.badge || "");
  setV("billPlanSort", p.sort_order || 10);
  setV("billPlanDesc", p.description || "");
  const en = document.getElementById("billPlanEnabled");
  if (en) en.checked = !!p.enabled;
  setTxt("btnSaveBillingPlan", "Simpan Perubahan");
}

export async function saveBillingPlanForm() {
  const editId = document.getElementById("billPlanEditId")?.value.trim() || "";
  const payload = {
    name: document.getElementById("billPlanName")?.value.trim() || "",
    tabs: Number(document.getElementById("billPlanTabs")?.value) || 10,
    duration_days: Number(document.getElementById("billPlanDays")?.value) || 7,
    price_idr: Number(document.getElementById("billPlanPrice")?.value) || 25000,
    promo_price_idr: Number(document.getElementById("billPlanPromo")?.value) || 0,
    badge: document.getElementById("billPlanBadge")?.value.trim() || "",
    sort_order: Number(document.getElementById("billPlanSort")?.value) || 10,
    description: document.getElementById("billPlanDesc")?.value.trim() || "",
    enabled: !!document.getElementById("billPlanEnabled")?.checked,
  };
  if (!payload.name) return showToast("Nama paket wajib diisi.", true);
  try {
    if (editId) {
      await api(`/api/billing/plans/${editId}`, { method: "PUT", body: JSON.stringify(payload) });
      showToast(`Paket '${payload.name}' diperbarui!`);
    } else {
      await api("/api/billing/plans", { method: "POST", body: JSON.stringify(payload) });
      showToast(`Paket '${payload.name}' ditambahkan!`);
    }
    resetBillingPlanForm();
    await fetchBillingOverview(true);
  } catch (err) {
    showToast(err.message, true);
  }
}

export async function deleteBillingPlan(planId) {
  if (!confirm("Hapus paket ini dari katalog?")) return;
  try {
    await api(`/api/billing/plans/${planId}`, { method: "DELETE" });
    showToast("Paket dihapus.");
    await fetchBillingOverview(true);
  } catch (err) {
    showToast(err.message, true);
  }
}
