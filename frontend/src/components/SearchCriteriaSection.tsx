import { useState, type SetStateAction } from "react";
import { Plus, X } from "lucide-react";
import type { SetupZone } from "../lib/types";
import { JobSettingsSection, type JobAvailabilityDraft } from "./JobSettingsSection";
import { Button } from "./UiPrimitives";
import { ZonePickerField } from "./ZonePickerField";

const PRESET_OPTIONS = [
  { id: "it_infra_cyber", label: "IT · Systèmes, Réseaux & Cybersécurité" },
  { id: "software_data", label: "Développement Logiciel, Web & Data / IA" },
  { id: "engineering_industry", label: "Ingénierie Industrielle, Embarqué & Supply Chain" },
  { id: "business_marketing", label: "Business, Marketing, Gestion & Finance" },
  { id: "student_job_only", label: "Job étudiant uniquement" },
];

const QUICK_MODES: { label: string; contracts: string[]; forcePreset?: string }[] = [
  { label: "Stage seul", contracts: ["stage"] },
  { label: "Alternance seule", contracts: ["alternance"] },
  { label: "Job étudiant seul", contracts: ["job"], forcePreset: "student_job_only" },
  { label: "Stage + Alternance", contracts: ["stage", "alternance"] },
  { label: "Stage + Job", contracts: ["stage", "job"] },
  { label: "Alternance + Job", contracts: ["alternance", "job"] },
  { label: "Stage + Alternance + Job", contracts: ["stage", "alternance", "job"] },
];

export function SearchCriteriaSection({
  preset,
  onPresetChange,
  contracts,
  onToggleContract,
  onApplyQuickMode,
  minScore,
  onMinScoreChange,
  dailyTarget,
  onDailyTargetChange,
  zones,
  onChangeZones,
  jobZones,
  onChangeJobZones,
  jobRadiusKm,
  onChangeJobRadiusKm,
  jobAvail,
  onChangeJobAvail,
  customExcludes = [],
  onChangeCustomExcludes,
}: {
  preset: string;
  onPresetChange: (preset: string) => void;
  contracts: string[];
  onToggleContract: (contract: string) => void;
  onApplyQuickMode: (contracts: string[], forcePreset?: string) => void;
  minScore: number;
  onMinScoreChange: (val: number) => void;
  dailyTarget: number;
  onDailyTargetChange: (val: number) => void;
  zones: SetupZone[];
  onChangeZones: (zones: SetupZone[]) => void;
  jobZones: SetupZone[];
  onChangeJobZones: (zones: SetupZone[]) => void;
  jobRadiusKm: number;
  onChangeJobRadiusKm: (km: number) => void;
  jobAvail: JobAvailabilityDraft;
  onChangeJobAvail: (avail: SetStateAction<JobAvailabilityDraft>) => void;
  customExcludes?: string[];
  onChangeCustomExcludes?: (next: string[]) => void;
}) {
  const [exDraft, setExDraft] = useState("");
  const wantsAcademic = contracts.includes("stage") || contracts.includes("alternance");
  const wantsJob = contracts.includes("job");

  const addExclude = () => {
    if (!onChangeCustomExcludes) return;
    const clean = exDraft.trim().toLowerCase();
    if (!clean || customExcludes.includes(clean)) return;
    onChangeCustomExcludes([...customExcludes, clean]);
    setExDraft("");
  };

  return (
    <div className="space-y-5">
      <div className="rounded-md border border-hairline bg-surface p-5 space-y-4">
        <div>
          <span className="block text-xs font-medium text-ink-secondary">
            Mode de recherche rapide (indépendant ou combiné)
          </span>
          <div className="mt-2 flex flex-wrap gap-1.5">
            {QUICK_MODES.map((m) => {
              const active =
                contracts.length === m.contracts.length &&
                m.contracts.every((c) => contracts.includes(c));
              return (
                <button
                  key={m.label}
                  type="button"
                  onClick={() => onApplyQuickMode(m.contracts, m.forcePreset)}
                  className={`rounded border px-2.5 py-1 text-xs cursor-pointer ${
                    active
                      ? "border-editorial bg-subtle font-semibold text-editorial"
                      : "border-hairline bg-canvas text-ink-secondary hover:text-ink"
                  }`}
                >
                  {m.label}
                </button>
              );
            })}
          </div>
        </div>

        <div className="grid gap-4 sm:grid-cols-2">
          <div className="sm:col-span-2">
            <label htmlFor="setup-preset" className="block text-xs font-medium text-ink-secondary">
              Domaine ciblé
            </label>
            <select
              id="setup-preset"
              value={preset}
              onChange={(e) => onPresetChange(e.target.value)}
              className="mt-1 w-full rounded-md border border-hairline bg-canvas px-3 py-2 text-sm text-ink"
            >
              {PRESET_OPTIONS.map((opt) => (
                <option key={opt.id} value={opt.id}>
                  {opt.label}
                </option>
              ))}
            </select>
          </div>

          <div>
            <span className="block text-xs font-medium text-ink-secondary">
              Contrats recherchés
            </span>
            <div className="mt-2 flex flex-wrap gap-2">
              {["stage", "alternance", "job"].map((c) => {
                const checked = contracts.includes(c);
                return (
                  <button
                    key={c}
                    type="button"
                    onClick={() => onToggleContract(c)}
                    className={`rounded border px-3 py-1 text-xs font-medium cursor-pointer ${
                      checked
                        ? "border-editorial bg-subtle text-editorial"
                        : "border-hairline bg-canvas text-ink-secondary"
                    }`}
                  >
                    {c === "job" ? "Job étudiant" : c.charAt(0).toUpperCase() + c.slice(1)}
                  </button>
                );
              })}
            </div>
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label htmlFor="setup-min-score" className="block text-xs font-medium text-ink-secondary">
                Seuil de pertinence
              </label>
              <input
                id="setup-min-score"
                type="number"
                min={0}
                max={100}
                value={minScore}
                onChange={(e) => onMinScoreChange(Number(e.target.value) || 0)}
                className="mt-1 w-full rounded-md border border-hairline bg-canvas px-2.5 py-1.5 font-mono text-sm tabular-nums text-ink"
              />
            </div>
            <div>
              <label htmlFor="setup-daily-target" className="block text-xs font-medium text-ink-secondary">
                Objectif / jour
              </label>
              <input
                id="setup-daily-target"
                type="number"
                min={1}
                max={30}
                value={dailyTarget}
                onChange={(e) => onDailyTargetChange(Number(e.target.value) || 1)}
                className="mt-1 w-full rounded-md border border-hairline bg-canvas px-2.5 py-1.5 font-mono text-sm tabular-nums text-ink"
              />
            </div>
          </div>
        </div>

        <div className="border-t border-hairline pt-4">
          <ZonePickerField
            inputId="setup-zone-input"
            label={`Zones principales (${wantsAcademic ? "Stage / Alternance" : "Communes cibles"})`}
            placeholder="Ajouter une commune (ex : Bordeaux, Lille, Rennes…)"
            zones={zones}
            defaultKm={30}
            onChangeZones={onChangeZones}
          />
        </div>
      </div>

      {wantsJob ? (
        <JobSettingsSection
          jobZones={jobZones}
          onChangeJobZones={onChangeJobZones}
          jobRadiusKm={jobRadiusKm}
          onChangeJobRadiusKm={onChangeJobRadiusKm}
          availability={jobAvail}
          onChangeAvailability={onChangeJobAvail}
        />
      ) : null}

      {onChangeCustomExcludes ? (
        <div className="rounded-md border border-hairline bg-surface p-4 space-y-2">
          <label htmlFor="setup-custom-excludes" className="block text-xs font-medium text-ink-secondary">
            Mots-clés exclus dans les titres / annonces (toutes filières)
          </label>
          <div className="flex gap-1.5">
            <input
              id="setup-custom-excludes"
              type="text"
              value={exDraft}
              onChange={(e) => setExDraft(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter") {
                  e.preventDefault();
                  addExclude();
                }
              }}
              placeholder="Ex : sap, salesforce, php, commercial… (Entrée)"
              className="flex-1 rounded border border-hairline bg-canvas px-2.5 py-1.5 text-xs text-ink"
            />
            <Button type="button" variant="secondary" size="sm" onClick={addExclude}>
              <Plus className="h-3.5 w-3.5" />
            </Button>
          </div>
          {customExcludes.length > 0 ? (
            <div className="flex flex-wrap gap-1.5">
              {customExcludes.map((kw) => (
                <span
                  key={kw}
                  className="inline-flex items-center gap-1 rounded border border-hairline bg-canvas px-2 py-0.5 text-xs text-ink"
                >
                  {kw}
                  <button
                    type="button"
                    onClick={() => onChangeCustomExcludes(customExcludes.filter((x) => x !== kw))}
                    className="text-ink-muted hover:text-err cursor-pointer"
                  >
                    <X className="h-3 w-3" />
                  </button>
                </span>
              ))}
            </div>
          ) : null}
        </div>
      ) : null}
    </div>
  );
}
