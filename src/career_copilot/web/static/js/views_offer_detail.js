/** Offer detail, letter, and interview prep drawers (workflow stepper, kit/CV actions, application tracking). */

import { careerApi } from "./api.js";
import { downloadBlob, scoreBadge } from "./components.js";
import { badge, el, externalLink, formatDate, showToast, stateBox, statusBadge, statusLabel } from "./dom.js";

export const OFFER_STATUSES = [
  "new", "shortlist", "prepared", "to_finish", "applied",
  "replied", "interview", "submission_pending", "submission_unknown", "ignored",
];

const LOCATION_LABELS = {
  in_zone: "Dans la zone ciblée",
  out_of_zone: "Hors zone",
  unknown: "À vérifier",
};

const WORKFLOW_STAGES = [
  { key: "new", label: "Nouvelle" },
  { key: "shortlist", label: "Shortlistée" },
  { key: "prepared", label: "Kit prêt" },
  { key: "applied", label: "Envoyée" },
  { key: "interview", label: "Entretien" },
];

export const offerTrack = (o) => (o.is_alternance ? "Alternance" : o.is_stage ? "Stage" : o.contract || "Job");

export function statusOptions(cur) {
  return OFFER_STATUSES.map((s) => el("option", { value: s, text: statusLabel(s), selected: s === cur }));
}

function bulletBlock(title, items, emptyText = "") {
  if (!items.length && !emptyText) return null;
  const body = items.length
    ? el("ul", { className: "bullet-list" }, ...items.map((x) => el("li", { text: x })))
    : el("p", { className: "muted", text: emptyText });
  return el("div", { className: "section-block" }, el("h3", { text: title }), body);
}

function stageIndex(offer) {
  const st = String(offer.status || "new").toLowerCase();
  if (st === "interview") return 4;
  if (st === "applied" || st === "replied") return 3;
  if (st === "prepared" || st === "to_finish" || offer.has_kit) return 2;
  if (st === "shortlist") return 1;
  return 0;
}

function buildWorkflowStepper(offer) {
  const activeIdx = offer.status === "ignored" ? -1 : stageIndex(offer);
  return el(
    "div",
    { className: "stepper", "aria-label": "Progression de la candidature" },
    ...WORKFLOW_STAGES.map((stage, idx) => {
      const cls = idx < activeIdx ? "step-item is-done" : idx === activeIdx ? "step-item is-current" : "step-item";
      return el("div", { className: cls, text: `${idx + 1}. ${stage.label}` });
    }),
  );
}

let detailSeq = 0;

function isDrawerStale(seq, dSeq, drawer) {
  return seq !== detailSeq || !drawer.isOpen() || (typeof drawer.getSeq === "function" && dSeq !== drawer.getSeq());
}

export async function openLetterDrawer(offerId, ctx) {
  const seq = ++detailSeq;
  const dSeq = ctx.drawer.open(`Lettre — ${offerId}`, stateBox("loading", "Chargement de la lettre…"));
  try {
    const data = await careerApi.getOfferLetter(ctx.getToken(), offerId);
    if (isDrawerStale(seq, dSeq, ctx.drawer)) return;
    const copyBtn = el("button", {
      type: "button", className: "btn btn-primary btn-sm", text: "Copier la lettre",
      on: {
        click: async () => {
          try {
            await navigator.clipboard.writeText(data.letter);
            showToast("Lettre copiée dans le presse-papiers.");
          } catch {
            showToast("Copie impossible dans ce navigateur.", "warning");
          }
        },
      },
    });
    const pdfBtn = el("button", {
      type: "button", className: "btn btn-secondary btn-sm", text: "Télécharger Lettre PDF",
      on: {
        click: async () => {
          try {
            const { blob } = await careerApi.getOfferLetterPdf(ctx.getToken(), offerId);
            downloadBlob(blob, `lettre-${offerId}.pdf`);
          } catch (err) {
            ctx.handleError(err, "PDF lettre indisponible");
          }
        },
      },
    });
    ctx.drawer.open(
      `Lettre — ${offerId}`,
      el(
        "div", null,
        el("p", { className: "muted", text: `Mise à jour : ${formatDate(data.updated_at)}` }),
        el("div", { className: "action-row" }, copyBtn, pdfBtn),
        el("pre", { className: "code-block", text: data.letter }),
      ),
    );
  } catch (err) {
    if (isDrawerStale(seq, dSeq, ctx.drawer)) return;
    ctx.drawer.open(`Lettre — ${offerId}`, stateBox("error", err.detail || err.message));
  }
}

export async function openInterviewPrepDrawer(offerId, ctx) {
  const seq = ++detailSeq;
  const dSeq = ctx.drawer.open("Préparation d'entretien", stateBox("loading", "Génération du brief…"));
  try {
    const prep = await careerApi.getInterviewPrep(ctx.getToken(), offerId);
    if (isDrawerStale(seq, dSeq, ctx.drawer)) return;
    ctx.drawer.open(
      `Entretien — ${prep.company}`,
      el(
        "div", null,
        el("p", { className: "cell-title", text: prep.title }),
        el("div", { className: "action-row" }, scoreBadge(prep.score), badge(prep.contract || "Contrat", "neutral")),
        bulletBlock("Faits vérifiés correspondants", prep.matched_facts, "Aucun fait associé dans le profil."),
        bulletBlock("Écarts à anticiper", prep.gaps_to_address, "Aucun écart critique relevé."),
        bulletBlock("Questions à préparer", prep.questions_to_prepare, "Aucune question."),
        bulletBlock("Checklist avant entretien", prep.checklist, "Aucune vérification."),
      ),
    );
  } catch (err) {
    if (isDrawerStale(seq, dSeq, ctx.drawer)) return;
    ctx.drawer.open("Préparation d'entretien", stateBox("error", err.detail || err.message));
  }
}

function buildApplicationForm(offer, ctx, reloadDrawer) {
  const channelInput = el("input", {
    id: "drawer-app-channel", className: "input", value: "candidature-manuelle",
    placeholder: "Canal (ex. site-entreprise, email, hellowork)",
  });
  const proofSel = el(
    "select", { id: "drawer-app-proof", className: "select" },
    el("option", { value: "", text: "Sans preuve formelle" }),
    el("option", { value: "authenticated_receipt", text: "Accusé authentifié" }),
    el("option", { value: "ats_receipt", text: "Accusé portail ATS" }),
    el("option", { value: "smtp_accepted", text: "Envoi SMTP accepté" }),
  );
  const refInput = el("input", { id: "drawer-app-ref", className: "input", placeholder: "Référence / ID accusé…" });
  const appNote = el("input", { id: "drawer-app-note", className: "input", placeholder: "Commentaire suivi…" });
  const submitBtn = el("button", { type: "submit", className: "btn btn-primary btn-sm", text: "Enregistrer la candidature" });

  return el(
    "form",
    {
      className: "form-grid",
      on: {
        submit: async (ev) => {
          ev.preventDefault();
          submitBtn.disabled = true;
          try {
            await careerApi.createApplication(ctx.getToken(), {
              offer_id: offer.id,
              channel: channelInput.value.trim() || "candidature-manuelle",
              proof_kind: proofSel.value,
              proof_reference: refInput.value.trim(),
              note: appNote.value.trim(),
            });
            showToast("Candidature enregistrée dans le suivi.");
            await ctx.refreshAll();
            await reloadDrawer();
          } catch (err) {
            ctx.handleError(err, "Enregistrement impossible");
          } finally {
            submitBtn.disabled = false;
          }
        },
      },
    },
    el("div", { className: "field" }, el("label", { for: "drawer-app-channel", text: "Canal" }), channelInput),
    el("div", { className: "field" }, el("label", { for: "drawer-app-proof", text: "Preuve" }), proofSel),
    el("div", { className: "field field-grow" }, el("label", { for: "drawer-app-ref", text: "Référence" }), refInput),
    el("div", { className: "field field-grow" }, el("label", { for: "drawer-app-note", text: "Note" }), appNote),
    submitBtn,
  );
}

export async function openOfferDetailDrawer(offerId, ctx) {
  const seq = ++detailSeq;
  const dSeq = ctx.drawer.open("Détail de l'offre", stateBox("loading", "Chargement de l'offre…"));
  try {
    const offer = await careerApi.getOffer(ctx.getToken(), offerId);
    if (isDrawerStale(seq, dSeq, ctx.drawer)) return;
    let contentSeq = null;
    const reload = () => (seq === detailSeq && ctx.drawer.isOpen() && (contentSeq == null || contentSeq === ctx.drawer.getSeq?.()) ? openOfferDetailDrawer(offer.id, ctx) : undefined);

    const statusSel = el("select", { className: "select", id: "drawer-offer-status" }, ...statusOptions(offer.status));
    const noteInput = el("input", {
      className: "input", id: "drawer-offer-note", type: "text",
      placeholder: "Note opérationnelle…", value: offer.notes || "",
    });
    const statusForm = el(
      "form",
      {
        className: "form-grid",
        on: {
          submit: async (ev) => {
            ev.preventDefault();
            try {
              await careerApi.updateOfferStatus(ctx.getToken(), offer.id, {
                status: statusSel.value, note: noteInput.value.trim(),
              });
              showToast(`Statut mis à jour : ${statusLabel(statusSel.value)}`);
              await ctx.refreshAll();
              await reload();
            } catch (err) {
              ctx.handleError(err, "Mise à jour impossible");
            }
          },
        },
      },
      el("div", { className: "field" }, el("label", { for: "drawer-offer-status", text: "Statut" }), statusSel),
      el("div", { className: "field field-grow" }, el("label", { for: "drawer-offer-note", text: "Note" }), noteInput),
      el("button", { type: "submit", className: "btn btn-primary", text: "Enregistrer" }),
    );

    const kitBtn = el("button", {
      type: "button", className: "btn btn-primary btn-sm",
      text: offer.has_kit ? "Régénérer le kit" : "Générer le kit",
      on: {
        click: async () => {
          kitBtn.disabled = true;
          kitBtn.textContent = "Génération…";
          try {
            const summary = await careerApi.generateOfferKit(ctx.getToken(), offer.id);
            showToast(`Kit généré (${summary.has_cv ? "CV + " : ""}Lettre).`);
            await ctx.refreshAll();
            await reload();
          } catch (err) {
            ctx.handleError(err, "Génération du kit impossible");
          } finally {
            kitBtn.disabled = false;
          }
        },
      },
    });
    const cvBtn = el("button", {
      type: "button", className: "btn btn-secondary btn-sm", text: "Télécharger CV PDF",
      disabled: !offer.has_kit,
      on: {
        click: async () => {
          try {
            const { blob } = await careerApi.getOfferCvPdf(ctx.getToken(), offer.id);
            downloadBlob(blob, `cv-${offer.id}.pdf`);
          } catch (err) {
            ctx.handleError(err, "CV PDF indisponible");
          }
        },
      },
    });

    const links = [
      externalLink(offer.apply_url, "Lien de candidature", "btn btn-secondary btn-sm"),
      externalLink(offer.ats_url, "Portail ATS", "btn btn-secondary btn-sm"),
      externalLink(offer.url, "Annonce source", "btn btn-ghost btn-sm"),
    ].filter(Boolean);

    const kvItems = [
      ["Salaire", offer.salary || "Non précisé"],
      ["Publication", offer.posted_at || "Non précisée"],
      ["Mode de candidature", offer.apply_mode || "Standard"],
      ["Localisation", LOCATION_LABELS[offer.location_status] || offer.location_status || "À vérifier"],
    ];

    const textBlock = (heading, val) =>
      val ? el("div", { className: "section-block" }, el("h3", { text: heading }), el("p", { text: val })) : null;

    contentSeq = ctx.drawer.open(
      `${offer.company || "Entreprise"} — ${offer.title}`,
      el(
        "div", null,
        el(
          "div", { className: "action-row" },
          scoreBadge(offer.score),
          statusBadge(offer.status),
          badge(offerTrack(offer), "neutral"),
          offer.has_kit ? badge("Kit prêt", "success") : null,
        ),
        buildWorkflowStepper(offer),
        el("p", {
          className: "cell-meta",
          text: `${offer.city || "Ville n/c"}${offer.zone ? ` · Zone ${offer.zone}` : ""}${offer.distance_km != null ? ` · ${offer.distance_km} km` : ""} · Vu : ${formatDate(offer.last_seen)}`,
        }),
        el(
          "div", { className: "kv-grid" },
          ...kvItems.map(([k, v]) => el("div", { className: "kv-item" }, el("span", { className: "kv-label", text: k }), el("span", { text: v }))),
        ),
        links.length ? el("div", { className: "action-row" }, ...links) : null,
        el(
          "div", { className: "section-block action-row" },
          kitBtn,
          cvBtn,
          el("button", { type: "button", className: "btn btn-secondary btn-sm", text: "Lettre", on: { click: () => openLetterDrawer(offer.id, ctx) } }),
          el("button", { type: "button", className: "btn btn-secondary btn-sm", text: "Entretien", on: { click: () => openInterviewPrepDrawer(offer.id, ctx) } }),
          el("button", {
            type: "button", className: "btn btn-danger btn-sm", text: "Retirer manuelle",
            on: {
              click: async () => {
                try {
                  await careerApi.withdrawManualApplication(ctx.getToken(), offer.id);
                  showToast("Déclaration manuelle retirée.");
                  await ctx.refreshAll();
                  await reload();
                } catch (err) {
                  ctx.handleError(err, "Retrait impossible");
                }
              },
            },
          }),
        ),
        el("div", { className: "section-block" }, el("h3", { text: "Changer le statut" }), statusForm),
        el("div", { className: "section-block" }, el("h3", { text: "Suivi candidature" }), buildApplicationForm(offer, ctx, reload)),
        bulletBlock("Points forts", offer.reasons),
        bulletBlock("Écarts", offer.gaps),
        textBlock("Missions", offer.missions),
        textBlock("Profil recherché", offer.profile),
        textBlock("Description", offer.description),
      ),
    );
  } catch (err) {
    if (isDrawerStale(seq, dSeq, ctx.drawer)) return;
    ctx.drawer.open("Détail de l'offre", stateBox("error", err.detail || err.message));
  }
}
