/** Quick filter pills, search bar, and collapsible advanced filters for Offers view. */

import { badge, el, statusLabel } from "./dom.js";
import { statusOptions } from "./views_offer_detail.js";

const TRACK_LABELS = { stage: "Stage", alternance: "Alternance", job: "Job étudiant" };
const STAGE_PILLS = [
  ["1. À trier", "new,shortlist"],
  ["2. CV prêts", "prepared,to_finish"],
  ["3. Envoyées", "applied,submission_pending,submission_unknown,replied"],
];
const STAGE_LABELS = Object.fromEntries(STAGE_PILLS.map(([label, status]) => [status, label]));

function formatStatusFilterLabel(rawStatus) {
  if (STAGE_LABELS[rawStatus]) return STAGE_LABELS[rawStatus];
  const parts = String(rawStatus || "").split(",").map((s) => s.trim()).filter(Boolean);
  return parts.length > 1 ? parts.map((s) => statusLabel(s)).join(" + ") : statusLabel(rawStatus);
}

function countSecondaryFilters(f) {
  let count = 0;
  if (f.status) count += 1;
  if (f.zone) count += 1;
  if (f.company) count += 1;
  if (f.min_score !== "" && f.min_score !== null && f.min_score !== undefined) count += 1;
  return count;
}

export function buildOfferFilterBar(filters, zones, onApply, onReset) {
  const pill = (label, active, onClick) =>
    el("button", {
      type: "button",
      className: active ? "pill-btn is-active" : "pill-btn",
      "aria-pressed": String(Boolean(active)),
      text: label,
      on: { click: onClick },
    });

  const isAll = !filters.track && !filters.eligible && !filters.status;
  const toggleStatus = (target) => onApply({ ...filters, status: filters.status === target ? "" : target, offset: 0 });
  const quickPills = el(
    "div",
    { className: "pill-group", role: "group", "aria-label": "Filtres rapides" },
    pill("Toutes", isAll, () => onApply({ ...filters, track: "", eligible: false, status: "", offset: 0 })),
    pill("Stage", filters.track === "stage", () => onApply({ ...filters, track: filters.track === "stage" ? "" : "stage", offset: 0 })),
    pill("Job étudiant", filters.track === "job", () => onApply({ ...filters, track: filters.track === "job" ? "" : "job", offset: 0 })),
    pill("Alternance", filters.track === "alternance", () => onApply({ ...filters, track: filters.track === "alternance" ? "" : "alternance", offset: 0 })),
    pill("Éligibles", Boolean(filters.eligible), () => onApply({ ...filters, eligible: !filters.eligible, offset: 0 })),
    ...STAGE_PILLS.map(([label, status]) => pill(label, filters.status === status, () => toggleStatus(status))),
  );

  const queryInput = el("input", {
    id: "f-q",
    type: "search",
    className: "input",
    placeholder: "Rechercher un poste, entreprise, ville…",
    "aria-label": "Rechercher une offre",
    value: filters.q || "",
  });

  const searchForm = el(
    "form",
    {
      className: "search-inline",
      on: {
        submit: (ev) => {
          ev.preventDefault();
          onApply({ ...filters, q: queryInput.value.trim(), offset: 0 });
        },
      },
    },
    queryInput,
    ...(filters.q
      ? [
          el("button", {
            type: "button",
            className: "btn btn-ghost btn-sm",
            "aria-label": "Effacer la recherche",
            text: "×",
            on: { click: () => onApply({ ...filters, q: "", offset: 0 }) },
          }),
        ]
      : []),
    el("button", { type: "submit", className: "btn btn-secondary btn-sm", text: "Chercher" }),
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
    placeholder: "Nom d'entreprise…", value: filters.company || "",
  });
  const scoreInput = el("input", {
    id: "f-score", type: "number", min: "0", max: "100", className: "input",
    placeholder: "0", value: filters.min_score ?? "",
  });

  const advForm = el(
    "form",
    {
      className: "form-grid",
      on: {
        submit: (ev) => {
          ev.preventDefault();
          onApply({
            ...filters,
            status: statusSel.value,
            zone: zoneSel.value,
            company: companyInput.value.trim(),
            q: queryInput.value.trim(),
            min_score: scoreInput.value === "" ? "" : Number(scoreInput.value),
            offset: 0,
            limit: filters.limit || 25,
          });
        },
      },
    },
    el("div", { className: "field" }, el("label", { for: "f-status", text: "Statut" }), statusSel),
    el("div", { className: "field" }, el("label", { for: "f-zone", text: "Zone" }), zoneSel),
    el("div", { className: "field field-grow" }, el("label", { for: "f-company", text: "Entreprise" }), companyInput),
    el("div", { className: "field field-sm" }, el("label", { for: "f-score", text: "Score min" }), scoreInput),
    el("button", { type: "submit", className: "btn btn-primary btn-sm", text: "Appliquer" }),
    el("button", { type: "button", className: "btn btn-ghost btn-sm", text: "Réinitialiser", on: { click: onReset } }),
  );

  const secondaryCount = countSecondaryFilters(filters);
  const advDetails = el(
    "details",
    { className: "disclosure", ...(secondaryCount > 0 ? { open: true } : {}) },
    el(
      "summary",
      null,
      el("span", { text: "Filtres avancés" }),
      ...(secondaryCount > 0 ? [badge(`${secondaryCount} actif(s)`, "accent")] : []),
    ),
    el("div", { className: "disclosure-body" }, advForm),
  );

  return el("div", null, el("div", { className: "pill-bar" }, quickPills, searchForm), advDetails);
}

export function activeOfferChipEntries(f) {
  const entries = [];
  if (f.track) entries.push(["track", `Filière : ${TRACK_LABELS[f.track] || f.track}`]);
  if (f.status) entries.push(["status", `Statut : ${formatStatusFilterLabel(f.status)}`]);
  if (f.zone) entries.push(["zone", `Zone : ${f.zone}`]);
  if (f.company) entries.push(["company", `Entreprise : ${f.company}`]);
  if (f.q) entries.push(["q", `Texte : « ${f.q} »`]);
  if (f.min_score !== "" && f.min_score !== null && f.min_score !== undefined) {
    entries.push(["min_score", `Score ≥ ${f.min_score}`]);
  }
  if (f.eligible) entries.push(["eligible", "Éligibles uniquement"]);
  return entries;
}
