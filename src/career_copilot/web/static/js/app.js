/** Main Career Copilot standalone UI orchestrator (tabs, KPI nav, auth, help, theme). */

import { ApiError, careerApi, getStoredToken, setStoredToken } from "./api.js";
import { applyTheme, buildWelcomeCard, createHelpDialogController, getDefaultOfferViewMode, initTheme, sanitizeAccessKeyInput } from "./components.js";
import { createDrawerController, el, showToast, stateBox } from "./dom.js";
import { renderOverviewView } from "./views_home.js";
import { renderOffersView } from "./views_offers.js";
import { renderApplicationsView, renderKitsView, renderRunsView } from "./views_ops.js";
import { renderSetupView } from "./views_setup.js";

const VIEW_RENDERERS = {
  overview: renderOverviewView, offers: renderOffersView, applications: renderApplicationsView,
  kits: renderKitsView, runs: renderRunsView, setup: renderSetupView,
};

const BLANK_OFFERS = { track: "", status: "", zone: "", company: "", q: "", min_score: "", eligible: false, offset: 0, limit: 25 };

const state = {
  activeView: "overview",
  token: getStoredToken(),
  zones: [],
  offerViewMode: getDefaultOfferViewMode(),
  offerFilters: { ...BLANK_OFFERS },
  appSinceDays: 30,
  kitsReadyOnly: false,
  renderSeq: 0,
};

let drawer = null;
let helpDialog = null;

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
  pill.textContent = isOk ? "● Prêt" : "● À surveiller";
  pill.title = isOk
    ? `Base locale prête (WAL OK · schéma v${schemaVer})`
    : `État local : ${health?.status || "dégradé"}`;
}

function updateSummaryStrip(status) {
  const counts = status?.counts || {};
  const byStatus = counts.offers_by_status;
  state.zones = Object.keys(counts.offers_by_zone || {});
  updateText("metric-offers", byStatus ? (byStatus.new ?? 0) + (byStatus.shortlist ?? 0) : (status?.offers_active ?? 0));
  updateText("metric-offers-sub", `Total suivi : ${counts.offers_total ?? 0}`);
  updateText("metric-kits", counts.kits_total ?? 0);
  updateText("metric-profile-sub", status?.profile_configured ? "Profil configuré" : "Profil à régler");
  updateText("metric-sent", counts.applications_sent ?? 0);
  updateText("metric-reconcile-sub", counts.unreconciled_submissions ? "À vérifier" : "Suivi OK");
  updateText("metric-today", counts.applied_today ?? 0);
  updateText("metric-planned-sub", `Planifiées : ${counts.planned_today ?? 0}`);
}

function handleError(err, prefix = "Erreur") {
  if (err instanceof ApiError && err.status === 401) {
    setAuthBarOpen(true, "Clé d'accès requise ou expirée. Collez votre clé locale pour continuer.");
    showToast("Clé d'accès requise pour cette action.", "warning");
    return;
  }
  const detail = err?.detail || err?.message || "Erreur inattendue";
  showToast(`${prefix} : ${detail}`, "danger");
}

function renderUnauthenticatedPanel(panel) {
  panel.replaceChildren(buildWelcomeCard({ onOpenAuth: () => setAuthBarOpen(true), onOpenHelp: () => helpDialog?.open() }));
}

async function refreshChrome() {
  try {
    updateHealthPill(await careerApi.healthz());
  } catch {
    const pill = document.getElementById("health-pill");
    if (pill) {
      pill.className = "badge badge-danger";
      pill.textContent = "● Hors ligne";
      pill.title = "API locale inaccessible";
    }
  }
  try {
    updateSummaryStrip(await careerApi.status(state.token));
    return true;
  } catch (err) {
    if (err instanceof ApiError && err.status === 401) {
      setAuthBarOpen(true, "Collez votre clé d'accès locale pour ouvrir votre espace.");
      return false;
    }
    throw err;
  }
}

async function renderActiveView() {
  const panel = document.getElementById("panel-content");
  if (!panel) return;
  const seq = ++state.renderSeq;
  const renderer = VIEW_RENDERERS[state.activeView] || renderOverviewView;
  try {
    await renderer(panel, buildContext(seq));
  } catch (err) {
    if (seq !== state.renderSeq) return;
    if (err instanceof ApiError && err.status === 401) {
      setAuthBarOpen(true, "Clé d'accès requise pour accéder à cet onglet.");
      renderUnauthenticatedPanel(panel);
      return;
    }
    const retryBtn = el("button", { type: "button", className: "btn btn-secondary", text: "Réessayer", on: { click: () => refreshAll() } });
    panel.replaceChildren(
      el("div", { className: "section-head" }, el("h1", { text: "Chargement impossible" })),
      stateBox("error", `Impossible d'afficher cette vue : ${err?.detail || err?.message || err}`, retryBtn),
    );
  }
}

async function refreshAll() {
  const seq = ++state.renderSeq;
  try {
    const ok = await refreshChrome();
    if (seq !== state.renderSeq) return;
    if (ok) await renderActiveView();
    else {
      const panel = document.getElementById("panel-content");
      if (panel) renderUnauthenticatedPanel(panel);
    }
  } catch (err) {
    if (seq === state.renderSeq) handleError(err, "Actualisation impossible");
  }
}

function buildContext(seq = state.renderSeq) {
  return {
    state,
    drawer,
    getToken: () => state.token,
    isStale: () => seq !== state.renderSeq,
    navigate: (viewName, { resetOffers = false } = {}) => {
      if (resetOffers && viewName === "offers") state.offerFilters = { ...BLANK_OFFERS };
      setActiveTab(viewName);
    },
    refreshChrome,
    renderActiveView,
    refreshAll,
    handleError,
  };
}

function syncTabChrome(viewName) {
  const panel = document.getElementById("panel-content");
  const navTarget = viewName === "applications" || viewName === "kits" ? "offers" : viewName;
  for (const btn of document.querySelectorAll(".nav-btn[data-view]")) {
    const active = btn.dataset.view === navTarget;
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
  for (const kpiBtn of document.querySelectorAll(".metric-card-btn[data-go-view]")) {
    kpiBtn.addEventListener("click", () => {
      const target = kpiBtn.dataset.goView;
      if (target === "offers" || kpiBtn.dataset.goStage) {
        state.offerFilters = { ...BLANK_OFFERS, status: kpiBtn.dataset.stageStatus || "", offset: 0 };
      }
      setActiveTab(target);
    });
  }
  window.addEventListener("hashchange", () => { const t = viewFromHash(); if (t !== state.activeView) setActiveTab(t, { updateHash: false }); });
  document.getElementById("btn-refresh")?.addEventListener("click", () => refreshAll());
  document.getElementById("btn-help")?.addEventListener("click", () => helpDialog?.open());
  document.getElementById("btn-theme-toggle")?.addEventListener("click", () => applyTheme(document.documentElement.dataset.theme === "dark" ? "light" : "dark"));
  document.getElementById("btn-token-toggle")?.addEventListener("click", () => setAuthBarOpen(Boolean(document.getElementById("auth-bar")?.hidden)));
  document.getElementById("btn-token-clear")?.addEventListener("click", () => {
    state.token = setStoredToken("");
    const input = document.getElementById("token-input");
    if (input) input.value = "";
    showToast("Clé d'accès effacée de la session.", "warning");
    refreshAll();
  });
  document.getElementById("auth-form")?.addEventListener("submit", (ev) => {
    ev.preventDefault();
    const input = document.getElementById("token-input");
    const check = sanitizeAccessKeyInput(input ? input.value : "");
    if (!check.ok) { setAuthBarOpen(true, check.error); showToast(check.error, "warning"); return; }
    state.token = setStoredToken(check.token);
    setAuthBarOpen(false);
    showToast("Clé d'accès enregistrée pour cette session.");
    refreshAll();
  });
  document.addEventListener("keydown", (ev) => {
    const active = document.activeElement;
    if (ev.key !== "?" || ev.ctrlKey || ev.metaKey || ev.altKey || active?.isContentEditable) return;
    if (["input", "textarea", "select"].includes((active?.tagName || "").toLowerCase())) return;
    if (drawer?.isOpen() || helpDialog?.isOpen() || document.getElementById("confirm-dialog")?.open) return;
    ev.preventDefault();
    helpDialog?.open();
  });
}

function bootstrap() {
  initTheme();
  drawer = createDrawerController();
  helpDialog = createHelpDialogController();
  const initialView = viewFromHash();
  state.activeView = initialView;
  syncTabChrome(initialView);
  bindEvents();
  refreshAll();
}

document.addEventListener("DOMContentLoaded", bootstrap);
