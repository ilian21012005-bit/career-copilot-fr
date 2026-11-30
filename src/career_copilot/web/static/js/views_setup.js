/** Guided Profil & Zones view: 3 numbered steps, zone editors, and advanced disclosure. */

import { careerApi } from "./api.js";
import { badge, el, showToast, stateBox } from "./dom.js";
import { createZoneEditor } from "./setup_zones.js";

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

function stepCard(num, title, ...body) {
  return el(
    "section",
    { className: "step-card" },
    el(
      "div",
      { className: "step-header" },
      el("span", { className: "step-badge", "aria-hidden": "true", text: String(num) }),
      el("h2", { text: title }),
    ),
    ...body,
  );
}

export function buildSetupSummaryChips(setup) {
  const zones = Array.isArray(setup?.zones) ? setup.zones : [];
  const jobZones = Array.isArray(setup?.job_zones) ? setup.job_zones : [];
  const avail = setup?.job_availability || {};
  const maxHours = Number(avail.max_weekly_hours) || 24;

  const chips = [
    badge(`${zones.length} zone(s) Stage`, zones.length ? "accent" : "warning"),
    jobZones.length
      ? badge(`${jobZones.length} zone(s) Job`, "accent")
      : badge("Zones Job : Mêmes que Stage", "neutral"),
  ];
  if (avail.exclude_sunday) {
    chips.push(badge("Dimanche exclu", "success"));
  }
  if (avail.part_time_only !== false) {
    chips.push(badge(`Temps partiel <= ${maxHours}h`, "accent"));
  }
  if (avail.exclude_long_weekday_shifts) {
    chips.push(badge("Journées semaine exclues", "success"));
  }
  return el(
    "div",
    { id: "setup-summary-chips", className: "filter-chips", "aria-label": "Résumé des zones et disponibilités" },
    ...chips,
  );
}

function parseNumField(input, label, min, max, integer = true) {
  const raw = input.value.trim();
  const val = raw === "" ? Number.NaN : Number(raw);
  const valid = Number.isFinite(val) && val >= min && val <= max && (!integer || Number.isInteger(val));
  if (!valid) {
    showToast(`${label} doit être ${integer ? "un entier" : "un nombre"} entre ${min} et ${max}.`, "warning");
    return null;
  }
  return val;
}

export async function renderSetupView(container, ctx) {
  container.replaceChildren(stateBox("loading", "Chargement du profil…"));
  const token = ctx.getToken();
  const setup = await careerApi.getSetup(token);
  if (ctx.isStale?.()) return;
  const avail = setup.job_availability || {};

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
  const radiusInput = el("input", { id: "s-radius", className: "input", type: "number", min: "1", max: "150", step: "any", value: String(setup.job_radius_km) });
  const minScoreInput = el("input", { id: "s-minscore", className: "input", type: "number", min: "0", max: "100", value: String(setup.min_score) });
  const targetInput = el("input", { id: "s-target", className: "input", type: "number", min: "1", max: "100", value: String(setup.daily_target) });
  const maxInput = el("input", { id: "s-max", className: "input", type: "number", min: "1", max: "200", value: String(setup.daily_max) });

  const stageZonesEd = createZoneEditor("Zones Stage / Alternance", setup.zones, 30);
  const hasSeparateJob = Array.isArray(setup.job_zones) && setup.job_zones.length > 0;
  const sepJobChk = el("input", { id: "s-sep-job-zones", type: "checkbox", checked: hasSeparateJob });
  const jobZonesEd = createZoneEditor(
    "Zones Job étudiant (périmètre dédié)",
    hasSeparateJob ? setup.job_zones : [],
    Number(setup.job_radius_km) || 12,
  );
  jobZonesEd.section.hidden = !hasSeparateJob;
  sepJobChk.addEventListener("change", () => {
    jobZonesEd.section.hidden = !sepJobChk.checked;
    if (sepJobChk.checked && !jobZonesEd.hasRows() && setup.zones?.length) {
      jobZonesEd.addRow({ ...setup.zones[0], km: Number(radiusInput.value) || 12 });
    }
  });

  const availChecks = [
    ["exclude_sunday", "Pas de travail le dimanche", Boolean(avail.exclude_sunday)],
    ["exclude_long_weekday_shifts", "Pas de journées complètes lun–ven", Boolean(avail.exclude_long_weekday_shifts)],
    ["part_time_only", "Temps partiel uniquement", avail.part_time_only !== false],
    ["allow_seasonal_full_time", "Autoriser 35h pendant les vacances", avail.allow_seasonal_full_time !== false],
  ].map(([key, label, checked]) => {
    const input = el("input", { type: "checkbox", checked });
    return { key, input, node: el("label", { className: "field-check" }, input, label) };
  });

  const maxHoursInput = el("input", {
    id: "s-maxhours", className: "input", type: "number", min: "4", max: "40",
    value: String(avail.max_weekly_hours ?? 24),
  });
  const extraRejectInput = el("input", {
    id: "s-job-reject", className: "input", type: "text",
    placeholder: "Mots-clés à éviter (séparés par des virgules)",
    value: (avail.extra_reject_keywords || []).join(", "),
  });
  const factsArea = el("textarea", {
    id: "s-facts", className: "textarea",
    placeholder: "Optionnel : 1 fait vérifié par ligne (laisser vide pour conserver les faits actuels).",
  });

  const form = el(
    "form",
    {
      className: "setup-stack",
      novalidate: true,
      on: {
        submit: async (ev) => {
          ev.preventDefault();
          const contracts = contractChecks.filter((c) => c.input.checked).map((c) => c.id);
          if (!contracts.length) { showToast("Sélectionnez au moins un type de contrat.", "warning"); return; }
          const stageRes = stageZonesEd.readZonesDetailed();
          if (stageRes.incompleteCount > 0) {
            showToast("Complétez ou retirez les zones incomplètes (ville, latitude, longitude, rayon).", "warning");
            return;
          }
          if (!stageRes.zones.length) {
            showToast("Renseignez au moins une zone stage valide (ville et coordonnées GPS).", "warning");
            return;
          }
          const jobRes = sepJobChk.checked ? jobZonesEd.readZonesDetailed() : { zones: [], incompleteCount: 0 };
          if (sepJobChk.checked && jobRes.incompleteCount > 0) {
            showToast("Complétez ou retirez les zones incomplètes (ville, latitude, longitude, rayon).", "warning");
            return;
          }
          if (sepJobChk.checked && !jobRes.zones.length) {
            showToast("Renseignez au moins une zone job étudiant valide (ville et coordonnées GPS).", "warning");
            return;
          }
          const maxHours = parseNumField(maxHoursInput, "Heures max / semaine", 4, 40, true);
          const jobRadius = parseNumField(radiusInput, "Rayon job par défaut", 1, 150, false);
          const minScore = parseNumField(minScoreInput, "Score minimum", 0, 100, true);
          const dailyTarget = parseNumField(targetInput, "Cible / jour", 1, 100, true);
          const dailyMax = parseNumField(maxInput, "Plafond / jour", 1, 200, true);
          if ([maxHours, jobRadius, minScore, dailyTarget, dailyMax].some((v) => v === null)) return;
          if (dailyMax < dailyTarget) {
            showToast("Le plafond / jour doit être supérieur ou égal à la cible / jour.", "warning");
            return;
          }
          const jobAvail = {
            max_weekly_hours: maxHours,
            extra_reject_keywords: extraRejectInput.value.split(",").map((s) => s.trim()).filter(Boolean),
          };
          availChecks.forEach((c) => { jobAvail[c.key] = c.input.checked; });
          const payload = {
            preset: presetSel.value,
            contracts,
            zone_preset: zoneInput.value.trim() || "standalone_example",
            job_radius_km: jobRadius,
            job_zones: jobRes.zones,
            job_availability: jobAvail,
            preferences: { min_score: minScore, daily_target: dailyTarget, daily_max: dailyMax },
          };
          if (stageRes.zones.length) payload.zones = stageRes.zones;
          const rawFacts = factsArea.value.split("\n").map((l) => l.trim()).filter(Boolean);
          if (rawFacts.length) payload.facts = rawFacts;
          try {
            await careerApi.updateSetup(token, payload);
            showToast("Préférences enregistrées.");
            await ctx.refreshAll();
          } catch (err) {
            ctx.handleError(err, "Enregistrement refusé");
          }
        },
      },
    },
    stepCard(
      1,
      "Ce que je recherche",
      el("div", { className: "field field-grow" }, el("label", { for: "s-preset", text: "Domaine métier" }), presetSel),
      el("div", { className: "section-block action-row" }, ...contractChecks.map((c) => c.node)),
    ),
    stepCard(
      2,
      "Où je cherche",
      stageZonesEd.section,
      el("div", { className: "section-block" }, el("label", { className: "field-check" }, sepJobChk, "Utiliser une zone différente pour le job étudiant")),
      jobZonesEd.section,
    ),
    stepCard(
      3,
      "Mes disponibilités Job étudiant",
      el("div", { className: "action-row" }, ...availChecks.map((c) => c.node)),
      el("div", { className: "field field-sm section-block" }, el("label", { for: "s-maxhours", text: "Heures max / semaine" }), maxHoursInput),
    ),
    el(
      "details",
      { className: "disclosure" },
      el("summary", { text: "Réglages avancés" }),
      el(
        "div",
        { className: "disclosure-body" },
        el(
          "div",
          { className: "form-grid" },
          el("div", { className: "field field-grow" }, el("label", { for: "s-zone", text: "Preset de zone" }), zoneInput),
          el("div", { className: "field field-sm" }, el("label", { for: "s-radius", text: "Rayon job par défaut (km)" }), radiusInput),
          el("div", { className: "field field-sm" }, el("label", { for: "s-minscore", text: "Score minimum" }), minScoreInput),
          el("div", { className: "field field-sm" }, el("label", { for: "s-target", text: "Cible / jour" }), targetInput),
          el("div", { className: "field field-sm" }, el("label", { for: "s-max", text: "Plafond / jour" }), maxInput),
        ),
        el("div", { className: "section-block field" }, el("label", { for: "s-job-reject", text: "Mots-clés exclus job" }), extraRejectInput),
        el("div", { className: "section-block field" }, el("label", { for: "s-facts", text: "Faits vérifiés du candidat (optionnel)" }), factsArea),
      ),
    ),
    el("div", { className: "action-row" }, el("button", { type: "submit", className: "btn btn-primary", text: "Enregistrer mes préférences" })),
  );

  container.replaceChildren(
    el(
      "div",
      { className: "section-head" },
      el("div", null, el("h1", { text: "Profil & Zones" }), el("p", { className: "muted tabular", text: `${setup.facts_count} fait(s) vérifié(s) · ${setup.skills_count} compétence(s)` })),
      badge(setup.configured ? "Profil complet" : "Profil à régler", setup.configured ? "success" : "warning"),
    ),
    buildSetupSummaryChips(setup),
    ...(setup.load_error ? [stateBox("error", setup.load_error)] : []),
    form,
  );
}
