/** Action-first Accueil view: recommended offers, suggested follow-ups, technical disclosure. */

import { careerApi } from "./api.js";
import { formatDistanceKm, scoreBadge } from "./components.js";
import { badge, el, formatDate, stateBox, statusBadge } from "./dom.js";
import { offerTrack, openOfferDetailDrawer } from "./views_offer_detail.js";
import { openRunDetailDrawer, triggerDailyAction, triggerSyncAction } from "./views_ops.js";

function buildRecommendedOfferCard(offer, ctx) {
  const distText = formatDistanceKm(offer.distance_km);
  const placeParts = [offer.city || "Ville non précisée", ...(distText ? [distText] : [])];
  return el(
    "article",
    { className: "offer-card" },
    el(
      "div",
      null,
      el(
        "div",
        { className: "offer-card-top" },
        scoreBadge(offer.score, true),
        badge(offerTrack(offer), "neutral"),
      ),
      el("h3", { className: "offer-card-title", text: offer.title || "Poste sans titre" }),
      el("p", { className: "offer-card-meta", text: offer.company || "Entreprise non précisée" }),
    ),
    el(
      "div",
      { className: "offer-card-foot" },
      el("span", { className: "offer-card-meta", text: placeParts.join(" · ") }),
      el("button", {
        type: "button",
        className: "btn btn-primary btn-sm",
        text: "Ouvrir",
        on: { click: () => openOfferDetailDrawer(offer.id, ctx) },
      }),
    ),
  );
}

function buildRecommendedSection(offersData, ctx) {
  const items = Array.isArray(offersData?.items) ? offersData.items : [];
  if (!items.length) {
    return el(
      "section",
      { className: "section-block" },
      el("h2", { text: "Offres recommandées" }),
      stateBox(
        "empty",
        "Aucune offre active pour le moment. Vérifiez vos villes ou lancez une recherche.",
        el("button", {
          type: "button",
          className: "btn btn-primary btn-sm",
          text: "Mes réglages",
          on: { click: () => ctx.navigate("setup") },
        }),
      ),
    );
  }
  return el(
    "section",
    { className: "section-block" },
    el(
      "div",
      { className: "section-head" },
      el("h2", { text: "Offres recommandées" }),
      el("button", {
        type: "button",
        className: "btn btn-ghost btn-sm",
        text: `Tout voir (${offersData.total ?? items.length})`,
        on: { click: () => ctx.navigate("offers", { resetOffers: true }) },
      }),
    ),
    el("div", { className: "offer-card-grid" }, ...items.map((o) => buildRecommendedOfferCard(o, ctx))),
  );
}

function buildFollowupsSection(followups, ctx) {
  const candidates = Array.isArray(followups?.candidates) ? followups.candidates : [];
  if (!candidates.length) {
    return el(
      "section",
      { className: "section-block" },
      el("h2", { text: "Relances suggérées" }),
      el("p", { className: "muted", text: "Aucune relance à prévoir aujourd'hui — tout est à jour." }),
    );
  }
  return el(
    "section",
    { className: "section-block" },
    el("h2", { text: "Relances suggérées" }),
    el(
      "ul",
      { className: "record-list" },
      ...candidates.slice(0, 6).map((c) =>
        el(
          "li",
          { className: "record-item" },
          el(
            "div",
            null,
            el("div", { className: "cell-title", text: `${c.company || "Entreprise"} — ${c.title}` }),
            el("div", {
              className: "cell-meta tabular",
              text: `Envoyée il y a ${c.days_since_application} j (${c.applied_date || formatDate(c.applied_at)})`,
            }),
          ),
          el(
            "div",
            { className: "action-row" },
            badge("À relancer", "warning"),
            ...(c.offer_id
              ? [
                  el("button", {
                    type: "button",
                    className: "btn btn-secondary btn-sm",
                    text: "Ouvrir",
                    on: { click: () => openOfferDetailDrawer(c.offer_id, ctx) },
                  }),
                ]
              : []),
          ),
        ),
      ),
    ),
  );
}

function buildTechnicalDisclosure(analytics, runs, quality, ctx) {
  const syncBtn = el("button", {
    type: "button",
    className: "btn btn-secondary btn-sm",
    text: "Synchroniser les réponses mail",
    on: { click: () => triggerSyncAction(ctx, syncBtn) },
  });

  const freshnessList = analytics.freshness.length
    ? el(
        "ul",
        { className: "record-list" },
        ...analytics.freshness.map((f) =>
          el(
            "li",
            { className: "record-item" },
            el("span", { text: `${f.label}${f.age_hours != null ? ` (${f.age_hours.toFixed(1)} h)` : ""}` }),
            statusBadge(f.status),
          ),
        ),
      )
    : el("p", { className: "muted", text: "Aucune source mesurée." });

  const runsList = runs.runs.length
    ? el(
        "ul",
        { className: "record-list" },
        ...runs.runs.map((r) =>
          el(
            "li",
            { className: "record-item" },
            el(
              "div",
              null,
              el("strong", { text: `#${r.id} · ${r.kind === "daily" ? "Recherche" : "Sync mail"}` }),
              el("div", { className: "cell-meta", text: `${formatDate(r.started_at)} · ${r.summary || "Sans résumé"}` }),
            ),
            el(
              "div",
              { className: "action-row" },
              statusBadge(r.status),
              el("button", {
                type: "button",
                className: "btn btn-ghost btn-sm",
                text: "Détail",
                on: { click: () => openRunDetailDrawer(r.id, ctx) },
              }),
            ),
          ),
        ),
      )
    : el("p", { className: "muted", text: "Aucune activité récente." });

  const issueCount = quality.issues.length;
  const summaryBadges = issueCount ? [badge(`${issueCount} point(s) d'attention`, "warning")] : [];

  return el(
    "details",
    { className: "disclosure section-block" },
    el(
      "summary",
      null,
      el("span", { text: "Détails techniques & synchronisation" }),
      ...summaryBadges,
    ),
    el(
      "div",
      { className: "disclosure-body" },
      el("div", { className: "action-row" }, syncBtn),
      ...(issueCount
        ? [
            el(
              "div",
              { className: "section-block" },
              el("h3", { text: "Points d'attention" }),
              el(
                "ul",
                { className: "record-list" },
                ...quality.issues.map((i) =>
                  el(
                    "li",
                    { className: "record-item" },
                    el("div", null, el("strong", { text: i.detail }), el("div", { className: "cell-meta", text: `${i.kind} · occurrences : ${i.count}` })),
                    statusBadge(i.severity),
                  ),
                ),
              ),
            ),
          ]
        : []),
      el(
        "div",
        { className: "split-grid section-block" },
        el("div", null, el("h3", { text: "Fraîcheur des sources" }), freshnessList),
        el("div", null, el("h3", { text: "Recherches & synchronisations récentes" }), runsList),
      ),
    ),
  );
}

export async function renderOverviewView(container, ctx) {
  container.replaceChildren(stateBox("loading", "Chargement du tableau de bord…"));
  const token = ctx.getToken();
  const [offersData, quality, followups, analytics, runs] = await Promise.all([
    careerApi.listOffers(token, { limit: 5 }),
    careerApi.qualitySummary(token),
    careerApi.listFollowups(token, { due_only: true }),
    careerApi.analytics(token),
    careerApi.listRuns(token, 5),
  ]);
  if (ctx.isStale?.()) return;

  const searchBtn = el("button", {
    type: "button",
    className: "btn btn-secondary",
    text: "Lancer une recherche",
    on: { click: () => triggerDailyAction(ctx, false, searchBtn) },
  });

  const head = el(
    "div",
    { className: "section-head" },
    el(
      "div",
      null,
      el("h1", { text: "Tableau de bord" }),
      el("p", {
        className: "muted tabular",
        text: `${followups.count_due} relance(s) à prévoir · ${analytics.kpis.reply_total} réponse(s) · ${quality.metrics.applications_7d} candidature(s) cette semaine`,
      }),
      el("p", {
        className: "cell-meta",
        text: "Parcours : Annonce (Offre) → CV & lettre (Dossier) → Candidature envoyée → Entretien",
      }),
    ),
    el(
      "div",
      { className: "action-row" },
      el("button", {
        type: "button",
        className: "btn btn-primary",
        text: "Voir mon suivi",
        on: { click: () => ctx.navigate("offers") },
      }),
      el("button", {
        type: "button",
        className: "btn btn-secondary",
        text: "Mes réglages",
        on: { click: () => ctx.navigate("setup") },
      }),
      searchBtn,
    ),
  );

  container.replaceChildren(
    head,
    buildRecommendedSection(offersData, ctx),
    buildFollowupsSection(followups, ctx),
    buildTechnicalDisclosure(analytics, runs, quality, ctx),
  );
}
