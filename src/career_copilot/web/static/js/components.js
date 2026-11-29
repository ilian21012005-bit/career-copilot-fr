/** Reusable accessible UI components: score tiers, responsive tables, chips, pagination, confirm dialog. */

import { el } from "./dom.js";

export function scoreTierMeta(score) {
  const num = Number(score || 0);
  if (num >= 80) return ["★", "success"];
  if (num >= 60) return ["●", "warning"];
  return ["○", "neutral"];
}

export function scoreBadge(score) {
  const num = Math.max(0, Math.min(100, Number(score || 0)));
  const [symbol, tone] = scoreTierMeta(num);
  return el("span", {
    className: `score-pill badge-${tone}`,
    title: `Score ${num}/100`,
    text: `${symbol} ${num}/100`,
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
