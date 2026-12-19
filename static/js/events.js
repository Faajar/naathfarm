/**
 * Global DOM event listeners with idempotent guard to prevent duplicate bindings.
 */
import { store } from "./state.js";
import { updateBreadcrumb } from "./navigation.js";
import { fetchAdminGames, fetchAdminUsersAndKeys } from "./auth.js";
import { fetchBillingOverview } from "./billing.js";
import { renderOverview, renderProfilePills } from "./dashboard.js";
import { renderAll } from "./websocket.js";

let _eventsBound = false;

export function initEventListeners() {
  if (_eventsBound) return;
  _eventsBound = true;

  // Global keyboard shortcut: Ctrl/Cmd + K focuses sidebar quick-jump
  document.addEventListener("keydown", (ev) => {
    if ((ev.ctrlKey || ev.metaKey) && ev.key.toLowerCase() === "k") {
      ev.preventDefault();
      const inp = document.getElementById("sidebarJumpInput");
      if (inp) {
        inp.focus();
        inp.select();
      }
    }
  });

  // Main sidebar navigation tabs
  document.querySelectorAll(".nav-tab").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".nav-tab").forEach((b) => b.classList.remove("active"));
      document.querySelectorAll(".view").forEach((v) => v.classList.remove("active"));
      btn.classList.add("active");
      const targetView = document.getElementById(`view-${btn.dataset.view}`);
      if (targetView) targetView.classList.add("active");
      updateBreadcrumb(btn.dataset.view);
      if (btn.dataset.view === "admin-users" && store.isOwner) fetchAdminUsersAndKeys();
      if (btn.dataset.view === "admin-games" && store.isOwner) fetchAdminGames();
      if (btn.dataset.view === "billing") fetchBillingOverview(true);
      renderAll();
    });
  });

  // Overview status filter pills
  document.querySelectorAll("#statusFilterPills .pill").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll("#statusFilterPills .pill").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      store.statusFilter = btn.dataset.filter;
      renderOverview();
    });
  });

  // Launch profile selector
  const launchSel = document.getElementById("launchProfileSelect");
  if (launchSel) {
    launchSel.addEventListener("change", renderProfilePills);
  }
}
