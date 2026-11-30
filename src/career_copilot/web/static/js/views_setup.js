/** Profile, separate stage/job zones, and student-job availability setup view. */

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

function createZoneEditor(title, initialZones, defaultKm) {
  const listNode = el("div", { className: "record-list" });
  const rows = [];

  const renderRows = () => {
    listNode.replaceChildren(
      ...rows.map((row, idx) =>
        el(
          "div",
          { className: "record-item" },
          el(
            "div",
            { className: "form-grid" },
            el("div", { className: "field field-grow" }, el("label", { text: "Ville / Bassin" }), row.name),
            el("div", { className: "field field-sm" }, el("label", { text: "Dépt." }), row.dept),
            el("div", { className: "field field-sm" }, el("label", { text: "Latitude" }), row.lat),
            el("div", { className: "field field-sm" }, el("label", { text: "Longitude" }), row.lon),
            el("div", { className: "field field-sm" }, el("label", { text: "Rayon (km)" }), row.km),
          ),
          el("button", {
            type: "button",
            className: "btn btn-danger btn-sm",
            text: "Retirer",
            on: { click: () => { rows.splice(idx, 1); renderRows(); } },
          }),
        ),
      ),
    );
  };

  const addRow = (z = {}) => {
    rows.push({
      name: el("input", { className: "input", type: "text", placeholder: "Ex: Paris", value: z.name || "" }),
      dept: el("input", { className: "input", type: "text", placeholder: "75", value: z.department || "" }),
      lat: el("input", { className: "input", type: "number", step: "0.0001", value: z.lat ?? "" }),
      lon: el("input", { className: "input", type: "number", step: "0.0001", value: z.lon ?? "" }),
      km: el("input", { className: "input", type: "number", min: "1", max: "150", step: "1", value: z.km ?? defaultKm }),
      insee: z.insee || "",
      label: z.label || "",
    });
    renderRows();
  };

  (initialZones || []).forEach(addRow);

  const section = el(
    "div",
    { className: "section-block" },
    el(
      "div",
      { className: "section-head" },
      el("h3", { text: title }),
      el("button", { type: "button", className: "btn btn-secondary btn-sm", text: "+ Ajouter une zone", on: { click: () => addRow() } }),
    ),
    listNode,
  );

  const readZones = () =>
    rows
      .map((r) => {
        const name = r.name.value.trim();
        const latRaw = r.lat.value.trim();
        const lonRaw = r.lon.value.trim();
        if (!name || latRaw === "" || lonRaw === "") return null;
        const lat = Number(latRaw);
        const lon = Number(lonRaw);
        const km = Number(r.km.value) || defaultKm;
        if (!Number.isFinite(lat) || !Number.isFinite(lon)) return null;
        return {
          name,
          department: r.dept.value.trim(),
          insee: r.insee,
          lat,
          lon,
          km,
          label: r.label || (r.dept.value.trim() ? `${name} (${r.dept.value.trim()})` : name),
        };
      })
      .filter(Boolean);

  return { section, readZones, addRow, hasRows: () => rows.length > 0 };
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

export async function renderSetupView(container, ctx) {
  container.replaceChildren(stateBox("loading", "Chargement du profil…"));
  const token = ctx.getToken();
  const setup = await careerApi.getSetup(token);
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
  const radiusInput = el("input", { id: "s-radius", className: "input", type: "number", min: "1", max: "150", value: String(setup.job_radius_km) });
  const minScoreInput = el("input", { id: "s-minscore", className: "input", type: "number", min: "0", max: "100", value: String(setup.min_score) });
  const targetInput = el("input", { id: "s-target", className: "input", type: "number", min: "1", max: "50", value: String(setup.daily_target) });
  const maxInput = el("input", { id: "s-max", className: "input", type: "number", min: "1", max: "50", value: String(setup.daily_max) });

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
    ["exclude_sunday", "Exclure travail le dimanche", Boolean(avail.exclude_sunday)],
    ["exclude_long_weekday_shifts", "Exclure horaires journée lun–ven", Boolean(avail.exclude_long_weekday_shifts)],
    ["part_time_only", "Temps partiel uniquement", avail.part_time_only !== false],
    ["allow_seasonal_full_time", "Autoriser 35h saisonnier / vacances", avail.allow_seasonal_full_time !== false],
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
    placeholder: "Mots-clés exclus job (séparés par des virgules)",
    value: (avail.extra_reject_keywords || []).join(", "),
  });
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
          const zones = stageZonesEd.readZones();
          if (!zones.length) {
            showToast("Renseignez au moins une zone stage valide (nom, lat, lon).", "warning");
            return;
          }
          const jobZones = sepJobChk.checked ? jobZonesEd.readZones() : [];
          if (sepJobChk.checked && !jobZones.length) {
            showToast("Renseignez au moins une zone job étudiant valide (nom, lat, lon).", "warning");
            return;
          }
          const jobAvail = {
            max_weekly_hours: Number(maxHoursInput.value) || 24,
            extra_reject_keywords: extraRejectInput.value.split(",").map((s) => s.trim()).filter(Boolean),
          };
          availChecks.forEach((c) => { jobAvail[c.key] = c.input.checked; });
          const payload = {
            preset: presetSel.value,
            contracts,
            zone_preset: zoneInput.value.trim() || "standalone_example",
            job_radius_km: Number(radiusInput.value),
            job_zones: jobZones,
            job_availability: jobAvail,
            preferences: {
              min_score: Number(minScoreInput.value),
              daily_target: Number(targetInput.value),
              daily_max: Number(maxInput.value),
            },
          };
          if (zones.length) payload.zones = zones;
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
    stageZonesEd.section,
    el("div", { className: "section-block" }, el("label", { className: "field-check" }, sepJobChk, "Utiliser des zones distinctes pour le job étudiant")),
    jobZonesEd.section,
    el("div", { className: "section-block" }, el("h3", { text: "Disponibilités Job étudiant" }), el("div", { className: "action-row" }, ...availChecks.map((c) => c.node)), el("div", { className: "form-grid" }, el("div", { className: "field field-sm" }, el("label", { for: "s-maxhours", text: "Heures max / sem." }), maxHoursInput), el("div", { className: "field field-grow" }, el("label", { for: "s-job-reject", text: "Exclusions job" }), extraRejectInput))),
    el("div", { className: "section-block field" }, el("label", { for: "s-facts", text: "Faits vérifiés du candidat (optionnel)" }), factsArea),
    el("div", { className: "section-block action-row" }, el("button", { type: "submit", className: "btn btn-primary", text: "Enregistrer le profil" })),
  );

  container.replaceChildren(
    el(
      "div",
      { className: "section-head" },
      el("div", null, el("h1", { text: "Profil & Préférences" }), el("p", { className: "muted tabular", text: `Schéma v${setup.schema_version} · ${setup.facts_count} fait(s) · ${setup.skills_count} compétence(s)` })),
      badge(setup.configured ? "Profil configuré" : "Non configuré", setup.configured ? "success" : "warning"),
    ),
    buildSetupSummaryChips(setup),
    ...(setup.load_error ? [stateBox("error", setup.load_error)] : []),
    form,
  );
}
