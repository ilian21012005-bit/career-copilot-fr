/** Offers view: quick pills, search, advanced disclosure, active chips, SQL pagination, triage. */

import { careerApi } from "./api.js";
import { buildActiveChips, buildPaginationBar, formatDistanceKm, makeTable, scoreBadge } from "./components.js";
import { badge, el, showToast, stateBox, statusLabel } from "./dom.js";
import {
  offerTrack,
  openLetterDrawer,
  openOfferDetailDrawer,
  statusOptions,
} from "./views_offer_detail.js";
import { activeOfferChipEntries, buildOfferFilterBar } from "./views_offer_filters.js";

const DEFAULT_FILTERS = {
  track: "", status: "", zone: "", company: "", q: "", min_score: "", eligible: false, offset: 0, limit: 25,
};

let shortcutsBound = false;
let currentOffersCtx = null;
let selectedIndex = -1;

function resetFilters(ctx) {
  ctx.state.offerFilters = { ...DEFAULT_FILTERS };
  selectedIndex = -1;
  ctx.renderActiveView();
}

function syncRowHighlight(rows) {
  rows.forEach((tr, idx) => tr.classList.toggle("is-selected", idx === selectedIndex));
  if (selectedIndex >= 0 && rows[selectedIndex]) rows[selectedIndex].scrollIntoView({ block: "nearest" });
}

function ensureOfferShortcuts() {
  if (shortcutsBound) return;
  shortcutsBound = true;
  document.addEventListener("keydown", (ev) => {
    const ctx = currentOffersCtx;
    if (!ctx || ctx.state.activeView !== "offers") return;
    if (ctx.drawer.isOpen() || document.getElementById("confirm-dialog")?.open || document.getElementById("help-dialog")?.open) return;
    const active = document.activeElement;
    const tag = (active?.tagName || "").toLowerCase();
    if (tag === "input" || tag === "textarea" || tag === "select" || active?.isContentEditable) return;
    if (ev.ctrlKey || ev.metaKey || ev.altKey) return;

    if (ev.key === "/") {
      ev.preventDefault();
      document.getElementById("f-q")?.focus();
      return;
    }
    const rows = [...document.querySelectorAll("#panel-content tbody tr[data-offer-id]")];
    if (!rows.length) return;
    if (ev.key === "j") {
      ev.preventDefault();
      selectedIndex = Math.min(rows.length - 1, selectedIndex + 1);
      syncRowHighlight(rows);
    } else if (ev.key === "k") {
      ev.preventDefault();
      selectedIndex = selectedIndex <= 0 ? 0 : selectedIndex - 1;
      syncRowHighlight(rows);
    } else if ((ev.key === "Enter" || ev.key === "o") && selectedIndex >= 0 && rows[selectedIndex]) {
      if (ev.key === "Enter" && active?.closest?.("button, a, summary, [role='tab'], [role='button'], input, textarea, select")) return;
      ev.preventDefault();
      openOfferDetailDrawer(rows[selectedIndex].dataset.offerId, ctx);
    }
  });
}

function formatOfferPlace(offer) {
  const dist = formatDistanceKm(offer.distance_km);
  const parts = [offer.company || "Entreprise n/c", offer.city || "Ville n/c"];
  if (dist) parts.push(dist);
  else if (offer.zone) parts.push(offer.zone);
  return parts.join(" · ");
}

export async function renderOffersView(container, ctx) {
  currentOffersCtx = ctx;
  ensureOfferShortcuts();
  container.replaceChildren(stateBox("loading", "Chargement des offres…"));

  const f = { ...DEFAULT_FILTERS, ...ctx.state.offerFilters };
  const limit = Math.max(10, Number(f.limit || 25));
  const offset = Math.max(0, Number(f.offset || 0));
  const data = await careerApi.listOffers(ctx.getToken(), {
    track: f.track, status: f.status, zone: f.zone, company: f.company,
    q: f.q, min_score: f.min_score, eligible: f.eligible ? true : "", limit, offset,
  });
  if (ctx.isStale?.()) return;
  selectedIndex = -1;

  const head = el(
    "div", { className: "section-head" },
    el(
      "div", null,
      el("h1", { text: "Offres" }),
      el("p", { className: "muted tabular", text: `${data.total} offre(s) · Raccourci / pour chercher, j/k pour naviguer` }),
    ),
  );
  const filterBar = buildOfferFilterBar(
    f,
    ctx.state.zones || [],
    (next) => { ctx.state.offerFilters = next; ctx.renderActiveView(); },
    () => resetFilters(ctx),
  );
  const chips = buildActiveChips(
    activeOfferChipEntries(f),
    (key) => {
      const updated = { ...f, offset: 0 };
      updated[key] = key === "eligible" ? false : "";
      ctx.state.offerFilters = updated;
      ctx.renderActiveView();
    },
    () => resetFilters(ctx),
  );

  if (!data.items.length) {
    const emptyAction = el("button", { type: "button", className: "btn btn-secondary btn-sm", text: "Tout effacer", on: { click: () => resetFilters(ctx) } });
    container.replaceChildren(head, filterBar, ...(chips ? [chips] : []), stateBox("empty", "Aucune offre ne correspond à ces critères.", emptyAction));
    return;
  }

  const rows = data.items.map((offer, idx) => {
    const inlineStatus = el(
      "select",
      {
        className: "select",
        "aria-label": `Statut de ${offer.title}`,
        on: {
          change: async () => {
            const nextStatus = inlineStatus.value;
            try {
              await careerApi.updateOfferStatus(ctx.getToken(), offer.id, { status: nextStatus, note: offer.notes || "" });
              offer.status = nextStatus;
              showToast(`Statut mis à jour : ${statusLabel(nextStatus)}`);
              await ctx.refreshChrome();
            } catch (err) {
              inlineStatus.value = offer.status;
              ctx.handleError(err, "Changement de statut refusé");
            }
          },
        },
      },
      ...statusOptions(offer.status),
    );
    return el(
      "tr",
      {
        dataset: { offerId: offer.id },
        on: {
          click: (ev) => {
            if (["BUTTON", "SELECT", "OPTION"].includes(ev.target.tagName)) return;
            selectedIndex = idx;
            syncRowHighlight([...ev.currentTarget.parentElement.children]);
          },
        },
      },
      el("td", null, scoreBadge(offer.score)),
      el(
        "td", null,
        el("div", { className: "cell-title", text: offer.title || "Poste sans titre" }),
        el("div", { className: "cell-meta", text: formatOfferPlace(offer) }),
      ),
      el(
        "td", null,
        badge(offerTrack(offer), "neutral"),
        ...(offer.has_kit ? [el("div", { className: "cell-meta" }, badge("Dossier prêt", "success"))] : []),
      ),
      el("td", null, inlineStatus),
      el(
        "td", null,
        el(
          "div", { className: "cell-actions" },
          el("button", { type: "button", className: "btn btn-primary btn-sm", text: "Ouvrir", on: { click: () => openOfferDetailDrawer(offer.id, ctx) } }),
          el("button", { type: "button", className: "btn btn-ghost btn-sm", text: "Lettre", on: { click: () => openLetterDrawer(offer.id, ctx) } }),
        ),
      ),
    );
  });

  const pager = buildPaginationBar({
    total: data.total,
    offset,
    limit,
    onPage: (nextOffset) => {
      ctx.state.offerFilters = { ...f, offset: nextOffset };
      ctx.renderActiveView();
    },
  });

  container.replaceChildren(head, filterBar, ...(chips ? [chips] : []), makeTable(["Score", "Offre", "Filière", "Statut", "Actions"], rows), pager);
}
