/** Profile & preferences setup view. */

import { careerApi } from "./api.js";
import { badge, el, showToast, stateBox } from "./dom.js";

const PRESETS = [
  ["it_infra_cyber", "IT Infra, Réseaux & Cyber"],
  ["software_data", "Développement & Data"],
  ["engineering_industry", "Ingénierie & Industrie"],
  ["business_marketing", "Commerce & Marketing"],
  ["student_job_only", "Job étudiant uniquement"],
];

const CONTRACTS = [
  ["stage", "Stage"],
  ["alternance", "Alternance"],
  ["job", "Job étudiant"],
];

export async function renderSetupView(container, ctx) {
  container.replaceChildren(stateBox("loading", "Chargement du profil…"));
  const token = ctx.getToken();
  const setup = await careerApi.getSetup(token);
  const presetSel = el(
    "select",
    { id: "s-preset", className: "select" },
    ...PRESETS.map(([id, label]) => el("option", { value: id, text: label, selected: id === setup.preset })),
  );
  const contractChecks = CONTRACTS.map(([id, label]) => {
    const input = el("input", { type: "checkbox", value: id, checked: setup.contracts.includes(id) });
    return { id, input, node: el("label", { className: "field-check" }, input, label) };
  });
  const zoneInput = el("input", { id: "s-zone", className: "input", value: setup.zone_preset || "standalone_example" });
  const radiusInput = el("input", { id: "s-radius", className: "input", type: "number", min: "1", max: "150", value: String(setup.job_radius_km) });
  const minScoreInput = el("input", { id: "s-minscore", className: "input", type: "number", min: "0", max: "100", value: String(setup.min_score) });
  const targetInput = el("input", { id: "s-target", className: "input", type: "number", min: "1", max: "50", value: String(setup.daily_target) });
  const maxInput = el("input", { id: "s-max", className: "input", type: "number", min: "1", max: "50", value: String(setup.daily_max) });
  const factsArea = el("textarea", {
    id: "s-facts", className: "textarea",
    placeholder: "Optionnel : 1 fait vérifié par ligne (laisser vide pour conserver les faits actuels).",
  });

  const form = el(
    "form",
    {
      className: "card-box",
      on: {
        submit: async (ev) => {
          ev.preventDefault();
          const contracts = contractChecks.filter((c) => c.input.checked).map((c) => c.id);
          if (!contracts.length) { showToast("Sélectionnez au moins un type de contrat.", "warning"); return; }
          const payload = {
            preset: presetSel.value,
            contracts,
            zone_preset: zoneInput.value.trim() || "standalone_example",
            job_radius_km: Number(radiusInput.value),
            preferences: {
              min_score: Number(minScoreInput.value),
              daily_target: Number(targetInput.value),
              daily_max: Number(maxInput.value),
            },
          };
          const rawFacts = factsArea.value.split("\n").map((l) => l.trim()).filter(Boolean);
          if (rawFacts.length) payload.facts = rawFacts;
          try {
            await careerApi.updateSetup(token, payload);
            showToast("Profil enregistré (mode privé 0600).");
            await ctx.refreshAll();
          } catch (err) {
            ctx.handleError(err, "Enregistrement du profil refusé");
          }
        },
      },
    },
    el("div", { className: "form-grid" }, el("div", { className: "field field-grow" }, el("label", { for: "s-preset", text: "Preset métier" }), presetSel), el("div", { className: "field field-grow" }, el("label", { for: "s-zone", text: "Preset de zone" }), zoneInput)),
    el("div", { className: "section-block action-row" }, ...contractChecks.map((c) => c.node)),
    el("div", { className: "section-block form-grid" }, el("div", { className: "field" }, el("label", { for: "s-radius", text: "Rayon job (km)" }), radiusInput), el("div", { className: "field" }, el("label", { for: "s-minscore", text: "Score min" }), minScoreInput), el("div", { className: "field" }, el("label", { for: "s-target", text: "Cible / jour" }), targetInput), el("div", { className: "field" }, el("label", { for: "s-max", text: "Plafond / jour" }), maxInput)),
    el("div", { className: "section-block field" }, el("label", { for: "s-facts", text: "Faits vérifiés du candidat (optionnel)" }), factsArea),
    el("div", { className: "section-block action-row" }, el("button", { type: "submit", className: "btn btn-primary", text: "Enregistrer le profil" })),
  );

  container.replaceChildren(
    el("div", { className: "section-head" }, el("div", null, el("h1", { text: "Profil & Préférences" }), el("p", { className: "muted tabular", text: `Schéma v${setup.schema_version} · ${setup.facts_count} fait(s) · ${setup.skills_count} compétence(s) · ${setup.zones.length} zone(s)` })), badge(setup.configured ? "Profil configuré" : "Non configuré", setup.configured ? "success" : "warning")),
    setup.load_error ? stateBox("error", setup.load_error) : null,
    form,
  );
}
