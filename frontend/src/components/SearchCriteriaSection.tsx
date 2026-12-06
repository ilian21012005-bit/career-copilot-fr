import { useState, type SetStateAction } from "react";
import { Plus, X } from "lucide-react";
import type { SetupZone } from "../lib/types";
import { JobSettingsSection, type JobAvailabilityDraft } from "./JobSettingsSection";
import { RomeTitlePicker } from "./RomeTitlePicker";
import { Button } from "./UiPrimitives";
import { ZonePickerField } from "./ZonePickerField";

export const PRESET_OPTIONS = [
  { id: "general_custom", label: "Autre domaine · Recherche libre (Droit, Santé, Hôtellerie, Lettres…)" },
  { id: "business_marketing", label: "Business, Marketing, Gestion & Finance" },
  { id: "engineering_industry", label: "Ingénierie Industrielle, Embarqué & Supply Chain" },
  { id: "software_data", label: "Développement Logiciel, Web & Data / IA" },
  { id: "it_infra_cyber", label: "IT · Systèmes, Réseaux & Cybersécurité" },
  { id: "student_job_only", label: "Job étudiant uniquement" },
];

export function SearchCriteriaSection({
  preset,
  onPresetChange,
  contracts,
  onToggleContract,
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
  customTitles = [],
  onChangeCustomTitles,
  customExcludes = [],
  onChangeCustomExcludes,
}: {
  preset: string;
  onPresetChange: (preset: string) => void;
  contracts: string[];
  onToggleContract: (contract: string) => void;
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
  customTitles?: string[];
  onChangeCustomTitles?: (next: string[]) => void;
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
    <div className="space-y-4">
      <section className="rounded-md border border-hairline bg-surface p-5 space-y-4">
        <div className="border-b border-hairline pb-3">
          <h2 className="font-editorial text-xl font-medium text-ink">Ce que tu recherches</h2>
          <p className="mt-0.5 text-xs text-ink-secondary">
            Coche uniquement tes contrats et tes villes cibles. Les autres offres sont écartées
            automatiquement.
          </p>
        </div>

        <div className="grid gap-4 sm:grid-cols-2">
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
                    aria-pressed={checked}
                    onClick={() => onToggleContract(c)}
                    className={`rounded-md border px-3.5 py-1.5 text-xs font-medium cursor-pointer transition-colors ${
                      checked
                        ? "border-editorial bg-editorial text-on-accent"
                        : "border-hairline bg-canvas text-ink-secondary hover:text-ink"
                    }`}
                  >
                    {c === "job" ? "Job étudiant" : c.charAt(0).toUpperCase() + c.slice(1)}
                  </button>
                );
              })}
            </div>
          </div>

            {wantsAcademic ? (
              <div>
                <label htmlFor="setup-preset" className="block text-xs font-medium text-ink-secondary">
                  Domaine visé <span className="text-sienna">*</span>
                </label>
                <select
                  id="setup-preset"
                  value={preset}
                  onChange={(e) => onPresetChange(e.target.value)}
                  className="mt-1 w-full rounded-md border border-hairline bg-canvas px-3 py-1.5 text-sm text-ink"
                >
                  <option value="">— Choisis ton domaine —</option>
                  {PRESET_OPTIONS.map((opt) => (
                    <option key={opt.id} value={opt.id}>
                      {opt.label}
                    </option>
                  ))}
                </select>
              </div>
            ) : null}
          </div>

          {wantsAcademic && onChangeCustomTitles ? (
            <div className="border-t border-hairline pt-3">
              <RomeTitlePicker
                inputId="setup-custom-titles"
                label={`Métiers ou spécialités visés${preset === "general_custom" ? " (recommandé en mode libre · ROME 4.0)" : " (optionnel · ROME 4.0)"}`}
                titles={customTitles}
                onChangeTitles={onChangeCustomTitles}
              />
            </div>
          ) : null}

        <div className="border-t border-hairline pt-4">
          <ZonePickerField
            inputId="setup-zone-input"
            label={`Villes & rayon (${wantsAcademic ? "Stage / Alternance" : "Communes cibles"}) *`}
            placeholder="Ajouter une ville (ex : Lyon, Bordeaux, Lille…)"
            zones={zones}
            defaultKm={wantsAcademic ? 30 : jobRadiusKm || 15}
            onChangeZones={onChangeZones}
          />
          {zones.length === 0 ? (
            <p className="mt-1.5 text-xs text-warn">
              Ajoute au moins une ville française ci-dessus pour enregistrer ton profil.
            </p>
          ) : null}
        </div>

        <details className="border-t border-hairline pt-3 text-xs">
          <summary className="cursor-pointer font-medium text-ink-secondary hover:text-ink">
            Filtres fins (seuil de score, objectif/jour, mots exclus)
          </summary>
          <div className="mt-3 space-y-4">
            <div className="grid gap-3 sm:grid-cols-2">
              <div>
                <label htmlFor="setup-min-score" className="block text-xs font-medium text-ink-secondary">
                  Seuil de pertinence (0–100)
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
                  Objectif de candidatures / jour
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

            {onChangeCustomExcludes ? (
              <div className="space-y-2">
                <label htmlFor="setup-custom-excludes" className="block text-xs font-medium text-ink-secondary">
                  Mots-clés à exclure des annonces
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
                    placeholder="Ex : nuit, porte-à-porte, commercial terrain… (Entrée)"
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
        </details>
      </section>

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
    </div>
  );
}
