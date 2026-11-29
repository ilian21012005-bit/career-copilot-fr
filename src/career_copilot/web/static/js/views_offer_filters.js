/** Filter toolbar and active-filter chip helpers for Offers view. */

import { el, statusLabel } from "./dom.js";
import { statusOptions } from "./views_offer_detail.js";

const TRACK_LABELS = { stage: "Stage", alternance: "Alternance", job: "Job étudiant" };

export function buildOfferFilterBar(filters, zones, onApply, onReset) {
  const trackSel = el(
    "select",
    { id: "f-track", className: "select" },
    el("option", { value: "", text: "Toutes filières", selected: !filters.track }),
    el("option", { value: "stage", text: "Stage", selected: filters.track === "stage" }),
    el("option", { value: "alternance", text: "Alternance", selected: filters.track === "alternance" }),
    el("option", { value: "job", text: "Job étudiant", selected: filters.track === "job" }),
  );
  const statusSel = el(
    "select",
    { id: "f-status", className: "select" },
    el("option", { value: "", text: "Tous statuts", selected: !filters.status }),
    ...statusOptions(filters.status),
  );
  const zoneNames = [...new Set([...(zones || []), ...(filters.zone ? [filters.zone] : [])])];
  const zoneSel = el(
    "select",
    { id: "f-zone", className: "select" },
    el("option", { value: "", text: "Toutes zones", selected: !filters.zone }),
    ...zoneNames.map((z) => el("option", { value: z, text: z, selected: filters.zone === z })),
  );
  const companyInput = el("input", {
    id: "f-company", type: "search", className: "input",
    placeholder: "Filtrer entreprise…", value: filters.company || "",
  });
  const queryInput = el("input", {
    id: "f-q", type: "search", className: "input",
    placeholder: "Recherche plein texte (/)…", value: filters.q || "",
  });
  const scoreInput = el("input", {
    id: "f-score", type: "number", min: "0", max: "100", className: "input",
    placeholder: "0", value: filters.min_score ?? "",
  });
  const eligibleCheck = el("input", { id: "f-eligible", type: "checkbox", checked: Boolean(filters.eligible) });

  return el(
    "form",
    {
      className: "toolbar",
      on: {
        submit: (ev) => {
          ev.preventDefault();
          onApply({
            track: trackSel.value,
            status: statusSel.value,
            zone: zoneSel.value,
            company: companyInput.value.trim(),
            q: queryInput.value.trim(),
            min_score: scoreInput.value === "" ? "" : Number(scoreInput.value),
            eligible: eligibleCheck.checked,
            offset: 0,
            limit: filters.limit || 25,
          });
        },
      },
    },
    el("div", { className: "field" }, el("label", { for: "f-track", text: "Filière" }), trackSel),
    el("div", { className: "field" }, el("label", { for: "f-status", text: "Statut" }), statusSel),
    el("div", { className: "field" }, el("label", { for: "f-zone", text: "Zone" }), zoneSel),
    el("div", { className: "field" }, el("label", { for: "f-company", text: "Entreprise" }), companyInput),
    el("div", { className: "field field-grow" }, el("label", { for: "f-q", text: "Recherche" }), queryInput),
    el("div", { className: "field field-sm" }, el("label", { for: "f-score", text: "Score min" }), scoreInput),
    el("label", { className: "field-check" }, eligibleCheck, "Éligibles"),
    el("button", { type: "submit", className: "btn btn-primary", text: "Filtrer" }),
    el("button", { type: "button", className: "btn btn-ghost", text: "Réinitialiser", on: { click: onReset } }),
  );
}

export function activeOfferChipEntries(f) {
  const entries = [];
  if (f.track) entries.push(["track", `Filière : ${TRACK_LABELS[f.track] || f.track}`]);
  if (f.status) entries.push(["status", `Statut : ${statusLabel(f.status)}`]);
  if (f.zone) entries.push(["zone", `Zone : ${f.zone}`]);
  if (f.company) entries.push(["company", `Entreprise : ${f.company}`]);
  if (f.q) entries.push(["q", `Texte : « ${f.q} »`]);
  if (f.min_score !== "" && f.min_score !== null && f.min_score !== undefined) {
    entries.push(["min_score", `Score ≥ ${f.min_score}`]);
  }
  if (f.eligible) entries.push(["eligible", "Éligibles uniquement"]);
  return entries;
}
