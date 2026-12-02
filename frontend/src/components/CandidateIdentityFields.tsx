export interface CandidateFormDraft {
  name: string;
  email: string;
  phone: string;
  level: string;
  school: string;
  track: string;
  home: string;
  mobility: string;
  start: string;
  end: string;
  weeks: string;
  period: string;
  driving_license: string;
  alternance_rhythm: string;
  languages: string;
  grammatical_gender: string;
  linkedin_url: string;
  github_url: string;
  portfolio_url: string;
}

export function CandidateIdentityFields({
  draft,
  showAcademicSchedule,
  showAlternanceRhythm,
  onChange,
}: {
  draft: CandidateFormDraft;
  showAcademicSchedule: boolean;
  showAlternanceRhythm?: boolean;
  onChange: (patch: Partial<CandidateFormDraft>) => void;
}) {
  return (
    <div className="space-y-4">
      <div className="grid gap-3 sm:grid-cols-2">
        <div>
          <label htmlFor="cand-name" className="block text-xs font-medium text-ink-secondary">
            Nom complet (affiché sur CV / Lettre)
          </label>
          <input
            id="cand-name"
            type="text"
            value={draft.name}
            onChange={(e) => onChange({ name: e.target.value })}
            className="mt-1 w-full rounded-md border border-hairline bg-canvas px-3 py-1.5 text-sm text-ink"
          />
        </div>
        <div>
          <label htmlFor="cand-home" className="block text-xs font-medium text-ink-secondary">
            Ville de résidence
          </label>
          <input
            id="cand-home"
            type="text"
            value={draft.home}
            onChange={(e) => onChange({ home: e.target.value })}
            className="mt-1 w-full rounded-md border border-hairline bg-canvas px-3 py-1.5 text-sm text-ink"
          />
        </div>
        <div>
          <label htmlFor="cand-email" className="block text-xs font-medium text-ink-secondary">
            Email (local uniquement, 0600)
          </label>
          <input
            id="cand-email"
            type="email"
            value={draft.email}
            onChange={(e) => onChange({ email: e.target.value })}
            placeholder="prenom.nom@example.org"
            className="mt-1 w-full rounded-md border border-hairline bg-canvas px-3 py-1.5 text-sm text-ink"
          />
        </div>
        <div>
          <label htmlFor="cand-phone" className="block text-xs font-medium text-ink-secondary">
            Téléphone (local uniquement)
          </label>
          <input
            id="cand-phone"
            type="text"
            value={draft.phone}
            onChange={(e) => onChange({ phone: e.target.value })}
            placeholder="06 00 00 00 00"
            className="mt-1 w-full rounded-md border border-hairline bg-canvas px-3 py-1.5 text-sm text-ink"
          />
        </div>
        <div>
          <label htmlFor="cand-level" className="block text-xs font-medium text-ink-secondary">
            Niveau d&apos;études
          </label>
          <input
            id="cand-level"
            type="text"
            value={draft.level}
            onChange={(e) => onChange({ level: e.target.value })}
            placeholder="ex : Master 1, BUT 3, Licence 3"
            className="mt-1 w-full rounded-md border border-hairline bg-canvas px-3 py-1.5 text-sm text-ink"
          />
        </div>
        <div>
          <label htmlFor="cand-school" className="block text-xs font-medium text-ink-secondary">
            École / Université
          </label>
          <input
            id="cand-school"
            type="text"
            value={draft.school}
            onChange={(e) => onChange({ school: e.target.value })}
            className="mt-1 w-full rounded-md border border-hairline bg-canvas px-3 py-1.5 text-sm text-ink"
          />
        </div>
        <div>
          <label htmlFor="cand-track" className="block text-xs font-medium text-ink-secondary">
            Spécialité / Parcours
          </label>
          <input
            id="cand-track"
            type="text"
            value={draft.track}
            onChange={(e) => onChange({ track: e.target.value })}
            className="mt-1 w-full rounded-md border border-hairline bg-canvas px-3 py-1.5 text-sm text-ink"
          />
        </div>
        <div>
          <label htmlFor="cand-period" className="block text-xs font-medium text-ink-secondary">
            Période formation (affichée sur CV)
          </label>
          <input
            id="cand-period"
            type="text"
            value={draft.period}
            onChange={(e) => onChange({ period: e.target.value })}
            placeholder="ex : 2024 – 2027"
            className="mt-1 w-full rounded-md border border-hairline bg-canvas px-3 py-1.5 text-sm text-ink"
          />
        </div>
        <div>
          <label htmlFor="cand-mobility" className="block text-xs font-medium text-ink-secondary">
            Mobilité affichée (CV & Lettre)
          </label>
          <input
            id="cand-mobility"
            type="text"
            value={draft.mobility}
            onChange={(e) => onChange({ mobility: e.target.value })}
            placeholder="ex : Lyon, Paris, Télétravail"
            className="mt-1 w-full rounded-md border border-hairline bg-canvas px-3 py-1.5 text-sm text-ink"
          />
        </div>
        <div>
          <label htmlFor="cand-license" className="block text-xs font-medium text-ink-secondary">
            Permis / Transport
          </label>
          <input
            id="cand-license"
            type="text"
            value={draft.driving_license}
            onChange={(e) => onChange({ driving_license: e.target.value })}
            placeholder="ex : Permis B (véhiculé), Transports en commun"
            className="mt-1 w-full rounded-md border border-hairline bg-canvas px-3 py-1.5 text-sm text-ink"
          />
        </div>
        <div>
          <label htmlFor="cand-langs" className="block text-xs font-medium text-ink-secondary">
            Langues (CV)
          </label>
          <input
            id="cand-langs"
            type="text"
            value={draft.languages}
            onChange={(e) => onChange({ languages: e.target.value })}
            placeholder="ex : Français natif · Anglais B2 · Espagnol B1"
            className="mt-1 w-full rounded-md border border-hairline bg-canvas px-3 py-1.5 text-sm text-ink"
          />
        </div>
        <div>
          <label htmlFor="cand-gender" className="block text-xs font-medium text-ink-secondary">
            Accord grammatical (Lettres)
          </label>
          <select
            id="cand-gender"
            value={draft.grammatical_gender}
            onChange={(e) => onChange({ grammatical_gender: e.target.value })}
            className="mt-1 w-full rounded-md border border-hairline bg-canvas px-3 py-1.5 text-sm text-ink"
          >
            <option value="">Masculin (par défaut)</option>
            <option value="feminin">Féminin (Étudiante, Rigoureuse…)</option>
            <option value="neutre">Inclusif / Neutre (Étudiant·e…)</option>
          </select>
        </div>
        <div>
          <label htmlFor="cand-linkedin" className="block text-xs font-medium text-ink-secondary">
            LinkedIn (optionnel, https://)
          </label>
          <input
            id="cand-linkedin"
            type="url"
            value={draft.linkedin_url}
            onChange={(e) => onChange({ linkedin_url: e.target.value })}
            placeholder="https://www.linkedin.com/in/..."
            className="mt-1 w-full rounded-md border border-hairline bg-canvas px-3 py-1.5 text-sm text-ink"
          />
        </div>
        <div>
          <label htmlFor="cand-github" className="block text-xs font-medium text-ink-secondary">
            GitHub (optionnel, https://)
          </label>
          <input
            id="cand-github"
            type="url"
            value={draft.github_url}
            onChange={(e) => onChange({ github_url: e.target.value })}
            placeholder="https://github.com/..."
            className="mt-1 w-full rounded-md border border-hairline bg-canvas px-3 py-1.5 text-sm text-ink"
          />
        </div>
        <div className="sm:col-span-2">
          <label htmlFor="cand-portfolio" className="block text-xs font-medium text-ink-secondary">
            Portfolio / Site personnel (optionnel, https://)
          </label>
          <input
            id="cand-portfolio"
            type="url"
            value={draft.portfolio_url}
            onChange={(e) => onChange({ portfolio_url: e.target.value })}
            placeholder="https://mon-portfolio.example.org"
            className="mt-1 w-full rounded-md border border-hairline bg-canvas px-3 py-1.5 text-sm text-ink"
          />
        </div>
      </div>

      {showAcademicSchedule ? (
        <div className="grid gap-3 rounded-md border border-hairline bg-canvas p-3.5 sm:grid-cols-3">
          <div>
            <label htmlFor="cand-start" className="block text-xs font-medium text-ink-secondary">
              Début souhaité
            </label>
            <input
              id="cand-start"
              type="date"
              value={draft.start}
              onChange={(e) => onChange({ start: e.target.value })}
              className="mt-1 w-full rounded-md border border-hairline bg-surface px-2.5 py-1.5 font-mono text-xs text-ink"
            />
          </div>
          <div>
            <label htmlFor="cand-end" className="block text-xs font-medium text-ink-secondary">
              Fin souhaitée (si stage)
            </label>
            <input
              id="cand-end"
              type="date"
              value={draft.end}
              onChange={(e) => onChange({ end: e.target.value })}
              className="mt-1 w-full rounded-md border border-hairline bg-surface px-2.5 py-1.5 font-mono text-xs text-ink"
            />
          </div>
          <div>
            <label htmlFor="cand-weeks" className="block text-xs font-medium text-ink-secondary">
              Durée (semaines)
            </label>
            <input
              id="cand-weeks"
              type="number"
              min={1}
              max={156}
              value={draft.weeks}
              onChange={(e) => onChange({ weeks: e.target.value })}
              className="mt-1 w-full rounded-md border border-hairline bg-surface px-2.5 py-1.5 font-mono text-sm text-ink"
            />
          </div>
          {showAlternanceRhythm ? (
            <div className="sm:col-span-3">
              <label htmlFor="cand-rhythm" className="block text-xs font-medium text-ink-secondary">
                Rythme d&apos;alternance (CV & Lettre)
              </label>
              <input
                id="cand-rhythm"
                type="text"
                value={draft.alternance_rhythm}
                onChange={(e) => onChange({ alternance_rhythm: e.target.value })}
                placeholder="ex : 1 sem. école / 1 sem. entreprise ou 3 j entreprise / 2 j école"
                className="mt-1 w-full rounded-md border border-hairline bg-surface px-3 py-1.5 text-sm text-ink"
              />
            </div>
          ) : null}
        </div>
      ) : null}
    </div>
  );
}
