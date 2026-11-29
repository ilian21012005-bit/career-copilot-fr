/** Main Career Copilot standalone UI orchestrator (tabs, URL hash, auth token, theme, state). */

import { ApiError, careerApi, getStoredToken, setStoredToken } from "./api.js";
import { applyTheme, initTheme } from "./components.js";
import { createDrawerController, el, showToast, stateBox } from "./dom.js";
import { renderOffersView } from "./views_offers.js";
import {
  renderApplicationsView,
  renderKitsView,
  renderOverviewView,
  renderRunsView,
} from "./views_ops.js";
import { renderSetupView } from "./views_setup.js";

const VIEW_RENDERERS = {
  overview: renderOverviewView,
  offers: renderOffersView,
  applications: renderApplicationsView,
  kits: renderKitsView,
  runs: renderRunsView,
  setup: renderSetupView,
};

const state = {
  activeView: "overview",
  token: getStoredToken(),
  zones: [],
  offerFilters: { track: "", status: "", zone: "", company: "", q: "", min_score: "", eligible: false, offset: 0, limit: 25 },
  appSinceDays: 30,
  kitsReadyOnly: false,
};

let drawer = null;

function viewFromHash() {
  const raw = String(window.location.hash || "").replace(/^#/, "").trim().toLowerCase();
  return VIEW_RENDERERS[raw] ? raw : "overview";
}

function setAuthBarOpen(open, hintText = "") {
  const bar = document.getElementById("auth-bar");
  const toggleBtn = document.getElementById("btn-token-toggle");
  const hint = document.getElementById("auth-hint");
  const input = document.getElementById("token-input");
  if (bar) bar.hidden = !open;
  if (toggleBtn) toggleBtn.setAttribute("aria-expanded", String(open));
  if (hint && hintText) hint.textContent = hintText;
  if (!open && input) input.value = "";
  if (open) input?.focus();
}

function updateText(id, value) {
  const node = document.getElementById(id);
  if (node) node.textContent = String(value);
}

function updateHealthPill(health) {
  const pill = document.getElementById("health-pill");
  if (!pill) return;
  const walStatus = health?.checks?.sqlite_wal?.status || "unknown";
  const schemaVer = health?.checks?.migrations?.user_version ?? "?";
  const isOk = health?.status === "ok" && walStatus === "ok";
  pill.className = `badge ${isOk ? "badge-success" : "badge-warning"}`;
  pill.textContent = isOk ? `WAL OK · v${schemaVer}` : `Santé : ${health?.status || "dégradée"}`;
}

function updateSummaryStrip(status) {
  const counts = status?.counts || {};
  state.zones = Object.keys(counts.offers_by_zone || {});
  updateText("metric-offers", status?.offers_active ?? 0);
  updateText("metric-offers-sub", `Total suivi : ${counts.offers_total ?? 0}`);
  updateText("metric-kits", counts.kits_total ?? 0);
  updateText("metric-profile-sub", status?.profile_configured ? `Preset : ${status.preset_id}` : "Profil à configurer");
  updateText("metric-sent", counts.applications_sent ?? 0);
  updateText("metric-reconcile-sub", counts.unreconciled_submissions ? "À réconcilier" : "Réconciliation OK");
  updateText("metric-today", counts.applied_today ?? 0);
  updateText("metric-planned-sub", `Planifiées : ${counts.planned_today ?? 0}`);
}

function handleError(err, prefix = "Erreur API") {
  if (err instanceof ApiError && err.status === 401) {
    setAuthBarOpen(true, "Jeton API requis ou invalide (HTTP 401). Collez le jeton Bearer local.");
    showToast("Authentification requise (HTTP 401).", "warning");
    return;
  }
  const detail = err?.detail || err?.message || "Erreur inattendue";
  showToast(`${prefix} : ${detail}`, "danger");
}

function renderUnauthenticatedPanel(panel, message) {
  panel.replaceChildren(
    el("div", { className: "section-head" }, el("h1", { text: "Console de candidatures" })),
    stateBox("empty", message, el("button", { type: "button", className: "btn btn-primary", text: "Saisir le jeton", on: { click: () => setAuthBarOpen(true) } })),
  );
}

async function refreshChrome() {
  try {
    updateHealthPill(await careerApi.healthz());
  } catch {
    const pill = document.getElementById("health-pill");
    if (pill) { pill.className = "badge badge-danger"; pill.textContent = "API hors ligne"; }
  }
  try {
    updateSummaryStrip(await careerApi.status(state.token));
    return true;
  } catch (err) {
    if (err instanceof ApiError && err.status === 401) {
      setAuthBarOpen(true, "Authentification requise pour charger les données protégées.");
      return false;
    }
    throw err;
  }
}

async function renderActiveView() {
  const panel = document.getElementById("panel-content");
  if (!panel) return;
  const renderer = VIEW_RENDERERS[state.activeView] || renderOverviewView;
  try {
    await renderer(panel, buildContext());
  } catch (err) {
    if (err instanceof ApiError && err.status === 401) {
      setAuthBarOpen(true, "Saisissez le jeton API Bearer pour accéder à cet onglet.");
      renderUnauthenticatedPanel(panel, "Authentification requise (HTTP 401).");
      return;
    }
    const retryBtn = el("button", { type: "button", className: "btn btn-secondary", text: "Réessayer", on: { click: () => refreshAll() } });
    panel.replaceChildren(
      el("div", { className: "section-head" }, el("h1", { text: "Erreur de chargement" })),
      stateBox("error", `Chargement impossible : ${err?.detail || err?.message || err}`, retryBtn),
    );
  }
}

async function refreshAll() {
  try {
    const ok = await refreshChrome();
    if (ok) await renderActiveView();
    else {
      const panel = document.getElementById("panel-content");
      if (panel) renderUnauthenticatedPanel(panel, "Connectez un jeton Bearer local dans le bandeau ci-dessus pour ouvrir la console.");
    }
  } catch (err) {
    handleError(err, "Actualisation impossible");
  }
}

function buildContext() {
  return { state, drawer, getToken: () => state.token, refreshChrome, renderActiveView, refreshAll, handleError };
}

function syncTabChrome(viewName) {
  const panel = document.getElementById("panel-content");
  for (const btn of document.querySelectorAll(".nav-btn[data-view]")) {
    const active = btn.dataset.view === viewName;
    btn.classList.toggle("is-active", active);
    btn.setAttribute("aria-selected", String(active));
    btn.setAttribute("tabindex", active ? "0" : "-1");
    if (active && panel && btn.id) panel.setAttribute("aria-labelledby", btn.id);
  }
}

function setActiveTab(viewName, { updateHash = true, render = true } = {}) {
  if (!VIEW_RENDERERS[viewName]) return;
  state.activeView = viewName;
  syncTabChrome(viewName);
  if (updateHash && window.location.hash !== `#${viewName}`) window.history.replaceState(null, "", `#${viewName}`);
  if (render) renderActiveView();
}

function bindEvents() {
  const tabs = [...document.querySelectorAll(".nav-btn[data-view]")];
  tabs.forEach((btn, idx) => {
    btn.addEventListener("click", () => setActiveTab(btn.dataset.view));
    btn.addEventListener("keydown", (ev) => {
      let nextIdx = -1;
      if (ev.key === "ArrowRight") nextIdx = (idx + 1) % tabs.length;
      else if (ev.key === "ArrowLeft") nextIdx = (idx - 1 + tabs.length) % tabs.length;
      else if (ev.key === "Home") nextIdx = 0;
      else if (ev.key === "End") nextIdx = tabs.length - 1;
      if (nextIdx >= 0) { ev.preventDefault(); tabs[nextIdx].focus(); setActiveTab(tabs[nextIdx].dataset.view); }
    });
  });
  window.addEventListener("hashchange", () => {
    const target = viewFromHash();
    if (target !== state.activeView) setActiveTab(target, { updateHash: false });
  });
  document.getElementById("btn-refresh")?.addEventListener("click", () => refreshAll());
  document.getElementById("btn-theme-toggle")?.addEventListener("click", () => {
    applyTheme(document.documentElement.dataset.theme === "dark" ? "light" : "dark");
  });
  document.getElementById("btn-token-toggle")?.addEventListener("click", () => {
    const bar = document.getElementById("auth-bar");
    setAuthBarOpen(Boolean(bar?.hidden));
  });
  document.getElementById("btn-token-clear")?.addEventListener("click", () => {
    state.token = setStoredToken("");
    const input = document.getElementById("token-input");
    if (input) input.value = "";
    showToast("Jeton effacé de la session.", "warning");
    refreshAll();
  });
  document.getElementById("auth-form")?.addEventListener("submit", (ev) => {
    ev.preventDefault();
    const input = document.getElementById("token-input");
    state.token = setStoredToken(input ? input.value : "");
    setAuthBarOpen(false);
    showToast("Jeton de session mis à jour.");
    refreshAll();
  });
}

function bootstrap() {
  initTheme();
  drawer = createDrawerController();
  const initialView = viewFromHash();
  state.activeView = initialView;
  syncTabChrome(initialView);
  bindEvents();
  refreshAll();
}

document.addEventListener("DOMContentLoaded", bootstrap);
