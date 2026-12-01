/** Reusable accessible UI components: score tiers, responsive tables, chips, pagination, confirm dialog. */

import { el, showToast } from "./dom.js";

export function scoreTierMeta(score) {
  const num = Number(score || 0);
  if (num >= 80) return ["★", "success"];
  if (num >= 60) return ["●", "warning"];
  return ["○", "neutral"];
}

export function formatDistanceKm(km) {
  if (km === null || km === undefined || km === "") return "";
  const num = Number(km);
  if (!Number.isFinite(num)) return "";
  return `${num.toLocaleString("fr-FR", { maximumFractionDigits: 1 })} km`;
}

export function scoreBadge(score, compact = false) {
  const num = Math.max(0, Math.min(100, Number(score || 0)));
  const [symbol, tone] = scoreTierMeta(num);
  return el("span", {
    className: `score-pill badge-${tone}`,
    title: `Score ${num}/100`,
    text: compact ? `${symbol} ${num}` : `${symbol} ${num}/100`,
  });
}

export function makeTable(headers, rowNodes) {
  const labeledRows = rowNodes.map((tr) => {
    const cells = [...tr.children];
    cells.forEach((td, idx) => {
      if (td.tagName === "TD" && headers[idx] && !td.dataset.label) {
        td.dataset.label = headers[idx];
      }
    });
    return tr;
  });
  return el(
    "div",
    { className: "table-wrap" },
    el(
      "table",
      { className: "data-table" },
      el("thead", null, el("tr", null, ...headers.map((h) => el("th", { scope: "col", text: h })))),
      el("tbody", null, ...labeledRows),
    ),
  );
}

export function buildActiveChips(entries, onRemove, onClearAll) {
  if (!entries.length) return null;
  return el(
    "div",
    { className: "filter-chips", "aria-label": "Filtres actifs" },
    ...entries.map(([key, label]) =>
      el(
        "span",
        { className: "filter-chip" },
        el("span", { text: label }),
        el("button", {
          type: "button",
          className: "chip-remove",
          "aria-label": `Retirer le filtre ${label}`,
          text: "×",
          on: { click: () => onRemove(key) },
        }),
      ),
    ),
    el("button", {
      type: "button",
      className: "btn btn-ghost btn-sm",
      text: "Tout effacer",
      on: { click: onClearAll },
    }),
  );
}

export function buildPaginationBar({ total, offset, limit, onPage }) {
  const safeLimit = Math.max(1, Number(limit || 25));
  const safeOffset = Math.max(0, Number(offset || 0));
  const totalCount = Math.max(0, Number(total || 0));
  const start = totalCount ? safeOffset + 1 : 0;
  const end = Math.min(totalCount, safeOffset + safeLimit);
  const currentPage = Math.floor(safeOffset / safeLimit) + 1;
  const totalPages = Math.max(1, Math.ceil(totalCount / safeLimit));
  const prevOffset = Math.max(0, safeOffset - safeLimit);
  const nextOffset = safeOffset + safeLimit;

  return el(
    "div",
    { className: "pagination-bar" },
    el("span", {
      className: "muted tabular",
      text: totalCount
        ? `Affichage ${start}–${end} sur ${totalCount} (page ${currentPage}/${totalPages})`
        : "0 résultat",
    }),
    el(
      "div",
      { className: "action-row" },
      el("button", {
        type: "button",
        className: "btn btn-secondary btn-sm",
        disabled: safeOffset <= 0,
        text: "Précédent",
        on: { click: () => onPage(prevOffset) },
      }),
      el("button", {
        type: "button",
        className: "btn btn-secondary btn-sm",
        disabled: nextOffset >= totalCount,
        text: "Suivant",
        on: { click: () => onPage(nextOffset) },
      }),
    ),
  );
}

export function downloadBlob(blob, filename) {
  const blobUrl = URL.createObjectURL(blob);
  const a = el("a", { href: blobUrl, download: filename });
  document.body.appendChild(a);
  a.click();
  a.remove();
  window.setTimeout(() => URL.revokeObjectURL(blobUrl), 2000);
}

export function confirmDialog({ title = "Confirmation", message = "", confirmLabel = "Confirmer" }) {
  const dialog = document.getElementById("confirm-dialog");
  const titleEl = document.getElementById("confirm-title");
  const msgEl = document.getElementById("confirm-message");
  const acceptBtn = document.getElementById("confirm-accept");
  if (!dialog || typeof dialog.showModal !== "function") {
    return Promise.resolve(window.confirm(message || title));
  }
  if (titleEl) titleEl.textContent = title;
  if (msgEl) msgEl.textContent = message;
  if (acceptBtn) acceptBtn.textContent = confirmLabel;

  return new Promise((resolve) => {
    const onClose = () => {
      dialog.removeEventListener("close", onClose);
      resolve(dialog.returnValue === "confirm");
    };
    dialog.addEventListener("close", onClose);
    dialog.returnValue = "cancel";
    dialog.showModal();
  });
}

const THEME_STORAGE_KEY = "career_copilot_theme";

export function applyTheme(theme) {
  const dark = theme === "dark";
  document.documentElement.dataset.theme = dark ? "dark" : "light";
  const btn = document.getElementById("btn-theme-toggle");
  if (btn) {
    btn.textContent = dark ? "Thème clair" : "Thème sombre";
    btn.setAttribute("aria-pressed", String(dark));
  }
  try {
    window.localStorage.setItem(THEME_STORAGE_KEY, dark ? "dark" : "light");
  } catch {
    // Ignore storage unavailability.
  }
}

export function initTheme() {
  let saved = "";
  try {
    saved = window.localStorage.getItem(THEME_STORAGE_KEY) || "";
  } catch {
    saved = "";
  }
  if (!saved && window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches) {
    saved = "dark";
  }
  applyTheme(saved === "dark" ? "dark" : "light");
}

export function createHelpDialogController() {
  const dialog = document.getElementById("help-dialog");
  const closeBtn = document.getElementById("help-close");
  let previousFocus = null;

  const restoreFocus = () => {
    const fallback = document.getElementById("btn-help") || document.getElementById("panel-content");
    const target = previousFocus && previousFocus.isConnected && typeof previousFocus.focus === "function" ? previousFocus : fallback;
    if (target && typeof target.focus === "function") target.focus();
    previousFocus = null;
  };

  dialog?.addEventListener("close", restoreFocus);
  closeBtn?.addEventListener("click", () => dialog?.close());
  dialog?.addEventListener("click", (ev) => {
    if (ev.target !== dialog || typeof dialog.getBoundingClientRect !== "function") return;
    const r = dialog.getBoundingClientRect();
    const inside = ev.clientX >= r.left && ev.clientX <= r.right && ev.clientY >= r.top && ev.clientY <= r.bottom;
    if (!inside) dialog.close();
  });

  const open = () => {
    if (!dialog || dialog.open || typeof dialog.showModal !== "function") return;
    previousFocus = document.activeElement;
    dialog.showModal();
    closeBtn?.focus();
  };
  return { open, isOpen: () => Boolean(dialog?.open) };
}

export function getDefaultOfferViewMode() {
  try {
    const saved = typeof window !== "undefined" ? window.localStorage?.getItem("career_copilot_offer_view") : "";
    if (saved === "board" || saved === "list") return saved;
  } catch { /* ignore storage errors */ }
  return (typeof window !== "undefined" ? window.innerWidth || 1280 : 1280) >= 960 ? "board" : "list";
}

export function sanitizeAccessKeyInput(raw) {
  let cleaned = String(raw || "").trim();
  const stripQuotes = (s) =>
    (s.startsWith('"') && s.endsWith('"')) || (s.startsWith("'") && s.endsWith("'"))
      ? s.slice(1, -1).trim()
      : s;
  cleaned = stripQuotes(cleaned);
  if (cleaned.startsWith("CAREER_COPILOT_TOKEN=")) {
    cleaned = stripQuotes(cleaned.slice("CAREER_COPILOT_TOKEN=".length).trim());
  }
  if (/^bearer\s+/i.test(cleaned)) {
    cleaned = cleaned.replace(/^bearer\s+/i, "").trim();
  }
  cleaned = cleaned.trim();
  if (!cleaned) {
    return {
      ok: false,
      token: "",
      error: "Collez votre clé d'accès avant de valider.",
    };
  }
  const lower = cleaned.toLowerCase();
  const isCommand =
    lower.startsWith("cat ") ||
    lower.startsWith("wl-copy ") ||
    lower.startsWith("printf ") ||
    cleaned.startsWith("./") ||
    /^\/(?:home|users)\//i.test(cleaned) ||
    /\s/.test(cleaned);
  if (isCommand) {
    return {
      ok: false,
      token: "",
      error: "Vous avez collé une commande ou plusieurs mots — exécutez-la d'abord dans un terminal puis collez la clé affichée.",
    };
  }
  return { ok: true, token: cleaned };
}

export function buildWelcomeCard({ onOpenAuth, onOpenHelp }) {
  const cmd = "wl-copy < bot/data/career-copilot-token";
  const copyBtn = el("button", {
    type: "button",
    className: "btn btn-secondary btn-sm",
    text: "Copier la commande",
    on: {
      click: async () => {
        try {
          await navigator.clipboard.writeText(cmd);
          showToast("Commande copiée.");
        } catch {
          showToast("Copie manuelle requise.", "warning");
        }
      },
    },
  });
  return el(
    "div",
    { className: "welcome-card" },
    el("h1", { text: "Bienvenue sur Career Copilot" }),
    el("p", {
      className: "muted",
      text: "Votre espace local pour trier vos offres de stage, d'alternance et de job étudiant, préparer vos dossiers et suivre vos candidatures sans quitter votre ordinateur.",
    }),
    el("p", { text: "Pour déverrouiller vos données locales, copiez votre clé d'accès depuis un terminal :" }),
    el("div", { className: "welcome-snippet" }, el("code", { className: "mono", text: cmd }), copyBtn),
    el("p", { className: "muted", text: "Ou cat bot/data/career-copilot-token; echo" }),
    el(
      "div",
      { className: "action-row" },
      el("button", { type: "button", className: "btn btn-primary", text: "Entrer ma clé d'accès", on: { click: onOpenAuth } }),
      el("button", { type: "button", className: "btn btn-secondary", text: "? Aide", on: { click: onOpenHelp } }),
    ),
  );
}
