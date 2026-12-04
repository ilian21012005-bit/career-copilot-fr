import { useState } from "react";
import { Plus, X } from "lucide-react";
import type { DocumentPrefsDraft, JobProfileDraft } from "../lib/setupDraft";
import { Button } from "./UiPrimitives";

const JOB_TASK_PRESETS: string[] = [
  "accueil des clients",
  "tenue de caisse",
  "mise en rayon",
  "préparation de commandes",
  "gestion des stocks",
  "conseil de vente",
  "service en salle",
  "accueil téléphonique",
];

function SimpleTagEditor({
  id,
  label,
  tags,
  placeholder,
  suggestions,
  onChange,
}: {
  id: string;
  label: string;
  tags: string[];
  placeholder: string;
  suggestions?: string[];
  onChange: (next: string[]) => void;
}) {
  const [draft, setDraft] = useState("");
  const addTokens = (raw: string) => {
    const toks = raw
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean);
    if (toks.length === 0) return;
    const next = [...tags];
    for (const t of toks) {
      if (!next.includes(t)) next.push(t);
    }
    onChange(next);
    setDraft("");
  };

  return (
    <div className="space-y-1.5">
      <label htmlFor={id} className="block text-xs font-medium text-ink-secondary">
        {label}
      </label>
      {suggestions ? (
        <div className="flex flex-wrap gap-1.5">
          {suggestions.map((sug) => {
            const on = tags.includes(sug);
            return (
              <button
                key={sug}
                type="button"
                aria-pressed={on}
                onClick={() =>
                  onChange(on ? tags.filter((t) => t !== sug) : [...tags, sug])
                }
                className={`rounded border px-2 py-0.5 text-xs cursor-pointer ${
                  on
                    ? "border-editorial bg-editorial text-on-accent font-medium"
                    : "border-hairline bg-canvas text-ink-secondary hover:text-ink"
                }`}
              >
                {sug}
              </button>
            );
          })}
        </div>
      ) : null}
      <div className="flex gap-1.5">
        <input
          id={id}
          type="text"
          value={draft}
          onChange={(e) => {
            if (e.target.value.includes(",")) addTokens(e.target.value);
            else setDraft(e.target.value);
          }}
          onKeyDown={(e) => {
            if (e.key === "Enter") {
              e.preventDefault();
              addTokens(draft);
            }
          }}
          placeholder={placeholder}
          className="flex-1 rounded border border-hairline bg-canvas px-2.5 py-1.5 text-xs text-ink"
        />
        <Button type="button" variant="secondary" size="sm" onClick={() => addTokens(draft)}>
          <Plus className="h-3.5 w-3.5" />
        </Button>
      </div>
      {tags.length > 0 ? (
        <div className="flex flex-wrap gap-1.5">
          {tags.map((t) => (
            <span
              key={t}
              className="inline-flex items-center gap-1 rounded border border-hairline bg-canvas px-2 py-0.5 text-xs text-ink"
            >
              {t}
              <button
                type="button"
                onClick={() => onChange(tags.filter((x) => x !== t))}
                className="text-ink-muted hover:text-err cursor-pointer"
              >
                <X className="h-3 w-3" />
              </button>
            </span>
          ))}
        </div>
      ) : null}
    </div>
  );
}

export function DocumentPrefsSection({
  docPrefs,
  onChangeDocPrefs,
  jobProfile,
  onChangeJobProfile,
  showJobProfile = false,
  showStageDates = true,
}: {
  docPrefs: DocumentPrefsDraft;
  onChangeDocPrefs: (next: DocumentPrefsDraft) => void;
  jobProfile: JobProfileDraft;
  onChangeJobProfile: (next: JobProfileDraft) => void;
  showJobProfile?: boolean;
  showStageDates?: boolean;
}) {
  return (
    <details className="rounded-md border border-hairline bg-surface p-5">
      <summary className="cursor-pointer font-editorial text-lg font-medium text-ink">
        Personnaliser le style des lettres de motivation (optionnel)
      </summary>
      <div className="mt-4 space-y-5">
        <div className="space-y-4">
          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label htmlFor="doc-lm-tone" className="block text-xs font-medium text-ink-secondary">
                Ton &amp; formule de politesse
              </label>
              <select
                id="doc-lm-tone"
                value={docPrefs.letter_tone}
                onChange={(e) => onChangeDocPrefs({ ...docPrefs, letter_tone: e.target.value })}
                className="mt-1 w-full rounded-md border border-hairline bg-canvas px-3 py-1.5 text-sm text-ink"
              >
                <option value="formel">Formel (« Madame, Monsieur » · classique)</option>
                <option value="dynamique">Dynamique (« Bonjour » · PME/startup)</option>
                <option value="direct">Direct (« Bonjour » · court &amp; pragmatique)</option>
              </select>
            </div>
            <div>
              <label htmlFor="doc-lm-start" className="block text-xs font-medium text-ink-secondary">
                Disponibilité de démarrage
              </label>
              <select
                id="doc-lm-start"
                value={docPrefs.letter_start_mode}
                onChange={(e) => onChangeDocPrefs({ ...docPrefs, letter_start_mode: e.target.value })}
                className="mt-1 w-full rounded-md border border-hairline bg-canvas px-3 py-1.5 text-sm text-ink"
              >
                <option value="dates">
                  {showStageDates
                    ? "Selon mes dates de convention / début"
                    : "Selon mes disponibilités renseignées"}
                </option>
                <option value="immediate">Disponible immédiatement</option>
                <option value="flexible">Flexible selon votre calendrier</option>
              </select>
            </div>
          </div>
          <div>
            <label htmlFor="doc-lm-note" className="block text-xs font-medium text-ink-secondary">
              Phrase complémentaire en fin de lettre (optionnelle)
            </label>
            <input
              id="doc-lm-note"
              type="text"
              value={docPrefs.letter_closing_note}
              onChange={(e) => onChangeDocPrefs({ ...docPrefs, letter_closing_note: e.target.value })}
              placeholder={
                showStageDates
                  ? "Ex : Éligible à l'aide apprentissage PME ou disponible pour un essai."
                  : "Ex : Disponible soirs, week-ends et vacances scolaires, mobile à proximité."
              }
              className="mt-1 w-full rounded-md border border-hairline bg-canvas px-3 py-1.5 text-sm text-ink"
            />
          </div>
        </div>

        {showJobProfile ? (
          <div className="space-y-4 border-t border-hairline pt-4">
            <h3 className="text-sm font-semibold text-ink">
              Expérience Job étudiant (citée dans tes lettres job)
            </h3>
            <SimpleTagEditor
              id="jp-tasks"
              label="Tâches déjà pratiquées"
              tags={jobProfile.confirmed_tasks}
              suggestions={JOB_TASK_PRESETS}
              placeholder="Ajouter une tâche confirmée (Entrée ou virgule)…"
              onChange={(next) => onChangeJobProfile({ ...jobProfile, confirmed_tasks: next })}
            />
            <div>
              <label htmlFor="jp-context" className="block text-xs font-medium text-ink-secondary">
                Contexte pratique
              </label>
              <input
                id="jp-context"
                type="text"
                value={jobProfile.retail_context}
                onChange={(e) => onChangeJobProfile({ ...jobProfile, retail_context: e.target.value })}
                className="mt-1 w-full rounded-md border border-hairline bg-canvas px-3 py-1.5 text-sm text-ink"
              />
            </div>
            <div>
              <label htmlFor="jp-summary" className="block text-xs font-medium text-ink-secondary">
                Phrases de vécu personnalisées (1 par ligne, optionnel)
              </label>
              <textarea
                id="jp-summary"
                rows={2}
                value={jobProfile.summary_sentences.join("\n")}
                onChange={(e) =>
                  onChangeJobProfile({
                    ...jobProfile,
                    summary_sentences: e.target.value.split("\n"),
                  })
                }
                onBlur={() =>
                  onChangeJobProfile({
                    ...jobProfile,
                    summary_sentences: jobProfile.summary_sentences.map((s) => s.trim()).filter(Boolean),
                  })
                }
                placeholder="Ex : Mon expérience associative m'a habitué à l'accueil public et au travail d'équipe."
                className="mt-1 w-full rounded-md border border-hairline bg-canvas px-3 py-1.5 text-xs text-ink"
              />
            </div>
          </div>
        ) : null}
      </div>
    </details>
  );
}
