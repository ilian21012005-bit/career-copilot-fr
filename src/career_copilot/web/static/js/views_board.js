/** 4-column Kanban pipeline board for Mon suivi: Annonce -> CV & lettre -> Envoyée -> Entretien. */

import { careerApi } from "./api.js";
import { formatDistanceKm, scoreBadge } from "./components.js";
import { badge, el, showToast, statusBadge } from "./dom.js";
import {
  offerTrack,
  openInterviewPrepDrawer,
  openLetterDrawer,
  openOfferDetailDrawer,
} from "./views_offer_detail.js";

export const BOARD_COLUMNS = [
  { key: "triage", title: "1. Annonces à trier", subtitle: "Annonces à examiner" },
  { key: "ready", title: "2. CV & lettre prêts", subtitle: "Dossier prêt à envoyer" },
  { key: "sent", title: "3. Envoyées", subtitle: "Candidatures envoyées" },
  { key: "positive", title: "4. Réponses & entretiens", subtitle: "Retours positifs" },
];

const NOTABLE_STATUSES = new Set([
  "shortlist",
  "to_finish",
  "replied",
  "interview",
  "submission_pending",
  "submission_unknown",
  "ignored",
]);

function formatCardPlace(offer) {
  const dist = formatDistanceKm(offer.distance_km);
  const parts = [offer.company || "Entreprise n/c", offer.city || "Ville n/c"];
  if (dist) parts.push(dist);
  else if (offer.zone) parts.push(offer.zone);
  return parts.join(" · ");
}

export function classifyBoardColumn(offer, { includeIgnored = false } = {}) {
  const st = String(offer?.status || "new").toLowerCase();
  if (st === "replied" || st === "interview") return "positive";
  if (st === "applied" || st === "submission_pending" || st === "submission_unknown" || st === "sent") {
    return "sent";
  }
  if (st === "ignored") return includeIgnored ? "triage" : null;
  if (st === "prepared" || st === "to_finish" || Boolean(offer?.has_kit)) return "ready";
  return "triage";
}

export function groupOffersForBoard(offers, { includeIgnored = false } = {}) {
  const columns = { triage: [], ready: [], sent: [], positive: [] };
  let ignoredCount = 0;
  for (const offer of Array.isArray(offers) ? offers : []) {
    const colKey = classifyBoardColumn(offer, { includeIgnored });
    if (!colKey) {
      ignoredCount += 1;
      continue;
    }
    columns[colKey].push(offer);
  }
  return { columns, ignoredCount };
}

function makeLockedActionBtn(label, busyLabel, handler, className = "btn btn-secondary btn-sm") {
  const btn = el("button", {
    type: "button",
    className,
    text: label,
    on: {
      click: async () => {
        if (btn.disabled) return;
        btn.disabled = true;
        btn.textContent = busyLabel;
        try {
          await handler();
        } finally {
          if (btn.isConnected !== false) {
            btn.disabled = false;
            btn.textContent = label;
          }
        }
      },
    },
  });
  return btn;
}

async function patchOfferStatus(offer, nextStatus, toastText, ctx) {
  try {
    await careerApi.updateOfferStatus(ctx.getToken(), offer.id, {
      status: nextStatus,
      note: offer.notes || "",
    });
    showToast(toastText);
    await ctx.refreshAll();
  } catch (err) {
    ctx.handleError(err, "Mise à jour impossible");
  }
}

async function generateKitFromCard(offer, ctx) {
  try {
    const summary = await careerApi.generateOfferKit(ctx.getToken(), offer.id);
    showToast(`CV & lettre prêts (${summary?.has_cv ? "CV + " : ""}Lettre).`);
    await ctx.refreshAll();
  } catch (err) {
    ctx.handleError(err, "Préparation du dossier impossible");
  }
}

function buildContextualActions(offer, colKey, ctx) {
  const st = String(offer?.status || "new").toLowerCase();
  if (st === "ignored") return [];
  if (colKey === "triage") {
    if (st === "shortlist") {
      return [
        makeLockedActionBtn("Préparer CV", "Préparation…", () => generateKitFromCard(offer, ctx)),
      ];
    }
    return [
      makeLockedActionBtn("Garder", "En cours…", () =>
        patchOfferStatus(offer, "shortlist", "Annonce ajoutée à garder.", ctx),
      ),
    ];
  }
  if (colKey === "ready") {
    const secondary = offer.has_kit
      ? el("button", {
          type: "button",
          className: "btn btn-ghost btn-sm",
          text: "Lettre",
          on: { click: () => openLetterDrawer(offer.id, ctx) },
        })
      : st === "to_finish" || st === "prepared"
        ? makeLockedActionBtn("Préparer CV", "Préparation…", () => generateKitFromCard(offer, ctx), "btn btn-ghost btn-sm")
        : null;
    return [
      makeLockedActionBtn("Marquer envoyée", "Envoi…", () =>
        patchOfferStatus(offer, "applied", "Candidature marquée comme envoyée.", ctx),
      ),
      ...(secondary ? [secondary] : []),
    ];
  }
  if (colKey === "sent" || st === "replied") {
    return [
      makeLockedActionBtn("Entretien", "En cours…", () =>
        patchOfferStatus(offer, "interview", "Offre passée en entretien.", ctx),
      ),
    ];
  }
  return [
    el("button", {
      type: "button",
      className: "btn btn-secondary btn-sm",
      text: "Brief entretien",
      on: { click: () => openInterviewPrepDrawer(offer.id, ctx) },
    }),
  ];
}

function buildKanbanCard(offer, colKey, ctx) {
  const st = String(offer?.status || "new").toLowerCase();
  const badges = [
    scoreBadge(offer.score, true),
    badge(offerTrack(offer), "neutral"),
    ...(offer.has_kit ? [badge("CV prêt", "success")] : []),
    ...(NOTABLE_STATUSES.has(st) ? [statusBadge(st)] : []),
  ];
  return el(
    "article",
    { className: "kanban-card", dataset: { offerId: offer.id } },
    el("div", { className: "kanban-card-badges" }, ...badges),
    el("h3", { className: "kanban-card-title", text: offer.title || "Poste sans titre" }),
    el("div", { className: "kanban-card-meta", text: formatCardPlace(offer) }),
    el(
      "div",
      { className: "kanban-card-actions" },
      el("button", {
        type: "button",
        className: "btn btn-primary btn-sm",
        text: "Ouvrir",
        on: { click: () => openOfferDetailDrawer(offer.id, ctx) },
      }),
      ...buildContextualActions(offer, colKey, ctx),
    ),
  );
}

export function renderKanbanBoard(offers, ctx, { includeIgnored = false } = {}) {
  const { columns, ignoredCount } = groupOffersForBoard(offers, { includeIgnored });
  const board = el(
    "div",
    { className: "kanban-board", role: "region", "aria-label": "Tableau Kanban de suivi" },
    ...BOARD_COLUMNS.map((col) => {
      const items = columns[col.key];
      const body = items.length
        ? el("div", { className: "kanban-list" }, ...items.map((o) => buildKanbanCard(o, col.key, ctx)))
        : el("div", { className: "kanban-col-empty", text: "Aucune offre à cette étape." });
      return el(
        "section",
        { className: "kanban-col", dataset: { column: col.key } },
        el(
          "header",
          { className: "kanban-col-head" },
          el(
            "div",
            null,
            el("h2", { className: "kanban-col-title", text: col.title }),
            el("div", { className: "kanban-col-sub", text: col.subtitle }),
          ),
          badge(String(items.length), items.length ? "accent" : "neutral"),
        ),
        body,
      );
    }),
  );
  if (!ignoredCount) return board;
  return el(
    "div",
    null,
    board,
    el("p", {
      className: "muted cell-meta",
      text: `${ignoredCount} annonce(s) ignorée(s) masquée(s) du tableau (filtrez le statut « Ignorée » pour les revoir).`,
    }),
  );
}
