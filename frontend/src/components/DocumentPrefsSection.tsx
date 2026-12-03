import { useState } from "react";
import { Plus, Trash2, X } from "lucide-react";
import type {
  DocumentPrefsDraft,
  JobProfileDraft,
  ProfileEducation,
} from "../lib/setupDraft";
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
  educations,
  onChangeEducations,
}: {
  docPrefs: DocumentPrefsDraft;
  onChangeDocPrefs: (next: DocumentPrefsDraft) => void;
  jobProfile: JobProfileDraft;
  onChangeJobProfile: (next: JobProfileDraft) => void;
  educations: ProfileEducation[];
  onChangeEducations: (next: ProfileEducation[]) => void;
}) {
  return (
    <div className="space-y-6">
      <section className="rounded-md border border-hairline bg-surface p-5 space-y-4">
        <h2 className="font-editorial text-xl font-medium text-ink">Style des Lettres de motivation</h2>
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
              <option value="dynamique">Dynamique (« Bonjour » · chaleureux PME/startup)</option>
              <option value="direct">Direct (« Bonjour » · court &amp; pragmatique)</option>
            </select>
          </div>
          <div>
            <label htmlFor="doc-lm-start" className="block text-xs font-medium text-ink-secondary">
              Disponibilité de démarrage (Stage / Alternance)
            </label>
            <select
              id="doc-lm-start"
              value={docPrefs.letter_start_mode}
              onChange={(e) => onChangeDocPrefs({ ...docPrefs, letter_start_mode: e.target.value })}
              className="mt-1 w-full rounded-md border border-hairline bg-canvas px-3 py-1.5 text-sm text-ink"
            >
              <option value="dates">Selon mes dates de convention / début</option>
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
            placeholder="Ex : Éligible à l'aide apprentissage PME ou disponible pour un essai en magasin."
            className="mt-1 w-full rounded-md border border-hairline bg-canvas px-3 py-1.5 text-sm text-ink"
          />
        </div>
      </section>

      <section className="rounded-md border border-hairline bg-surface p-5 space-y-4">
        <div className="flex items-center justify-between">
          <div>
            <h2 className="font-editorial text-xl font-medium text-ink">Parcours &amp; Formations (CV)</h2>
            <p className="text-xs text-ink-secondary">
              Laisse vide pour utiliser uniquement ton niveau &amp; école principaux, ou ajoute ton historique (Bac, BTS, Licence…).
            </p>
          </div>
          <Button
            type="button"
            variant="secondary"
            size="sm"
            onClick={() =>
              educations.length < 6 &&
              onChangeEducations([...educations, { degree: "", school: "", period: "", details: "" }])
            }
          >
            <Plus className="h-3.5 w-3.5" />
            Ajouter
          </Button>
        </div>
        {educations.map((edu, idx) => (
          <div key={idx} className="grid gap-2 rounded border border-hairline bg-canvas p-3 sm:grid-cols-3">
            <input
              type="text"
              placeholder="Diplôme (ex : Licence 3 Informatique)"
              value={edu.degree}
              onChange={(e) =>
                onChangeEducations(educations.map((x, i) => (i === idx ? { ...x, degree: e.target.value } : x)))
              }
              className="rounded border border-hairline bg-surface px-2.5 py-1 text-xs text-ink"
            />
            <input
              type="text"
              placeholder="Établissement"
              value={edu.school}
              onChange={(e) =>
                onChangeEducations(educations.map((x, i) => (i === idx ? { ...x, school: e.target.value } : x)))
              }
              className="rounded border border-hairline bg-surface px-2.5 py-1 text-xs text-ink"
            />
            <div className="flex gap-1.5">
              <input
                type="text"
                placeholder="Période (ex : 2023 – 2026)"
                value={edu.period}
                onChange={(e) =>
                  onChangeEducations(educations.map((x, i) => (i === idx ? { ...x, period: e.target.value } : x)))
                }
                className="flex-1 rounded border border-hairline bg-surface px-2.5 py-1 text-xs text-ink"
              />
              <Button
                type="button"
                variant="ghost"
                size="sm"
                onClick={() => onChangeEducations(educations.filter((_, i) => i !== idx))}
              >
                <Trash2 className="h-3.5 w-3.5 text-err" />
              </Button>
            </div>
          </div>
        ))}
      </section>

      <section className="rounded-md border border-hairline bg-surface p-5 space-y-4">
        <h2 className="font-editorial text-xl font-medium text-ink">
          Profil Lettres Job étudiant (zéro affirmation inventée)
        </h2>
        <SimpleTagEditor
          id="jp-tasks"
          label="Tâches déjà pratiquées (si aucune, la lettre reste sobre sans supposer de vécu retail)"
          tags={jobProfile.confirmed_tasks}
          suggestions={JOB_TASK_PRESETS}
          placeholder="Ajouter une tâche confirmée (Entrée ou virgule)…"
          onChange={(next) => onChangeJobProfile({ ...jobProfile, confirmed_tasks: next })}
        />
        <div>
          <label htmlFor="jp-context" className="block text-xs font-medium text-ink-secondary">
            Contexte pratique (utilisé uniquement avec les tâches confirmées)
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
      </section>
    </div>
  );
}
