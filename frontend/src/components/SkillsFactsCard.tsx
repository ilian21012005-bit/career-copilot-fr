import { useState } from "react";
import { Plus, X } from "lucide-react";
import { Badge, Button } from "./UiPrimitives";

export function SkillsFactsCard({
  skills,
  facts,
  onChangeSkills,
  onChangeFacts,
}: {
  skills: string[];
  facts: string[];
  onChangeSkills: (next: string[]) => void;
  onChangeFacts: (next: string[]) => void;
}) {
  const [skillDraft, setSkillDraft] = useState("");
  const [factDraft, setFactDraft] = useState("");
  const [showAllSkills, setShowAllSkills] = useState(false);

  const addSkillTokens = (raw: string) => {
    const incoming = raw
      .split(",")
      .map((s) => s.trim().toLowerCase())
      .filter(Boolean);
    if (incoming.length === 0) return;
    const merged = [...skills];
    for (const tok of incoming) {
      if (!merged.includes(tok) && merged.length < 150) merged.push(tok);
    }
    onChangeSkills(merged);
    setSkillDraft("");
  };

  const addFact = () => {
    const clean = factDraft.trim();
    if (!clean || facts.includes(clean) || facts.length >= 60) return;
    onChangeFacts([...facts, clean]);
    setFactDraft("");
  };

  const collapsedLimit = 14;
  const visibleSkills = showAllSkills ? skills : skills.slice(0, collapsedLimit);
  const hiddenCount = Math.max(0, skills.length - collapsedLimit);

  return (
    <section className="rounded-md border border-hairline bg-surface p-5 space-y-5">
      <div>
        <h2 className="font-editorial text-xl font-medium text-ink">Compétences &amp; Atouts</h2>
        <p className="text-xs text-ink-secondary">
          Utilisés pour noter les offres et rédiger tes lettres sans rien inventer (pré-remplis
          automatiquement depuis ton CV PDF).
        </p>
      </div>

      <div className="space-y-2">
        <div className="flex items-center justify-between gap-2">
          <label htmlFor="skill-add-input" className="block text-xs font-medium text-ink-secondary">
            Compétences ({skills.length})
          </label>
          {hiddenCount > 0 ? (
            <button
              type="button"
              onClick={() => setShowAllSkills((v) => !v)}
              className="text-xs font-medium text-editorial hover:underline cursor-pointer"
            >
              {showAllSkills ? "Réduire" : `Voir les ${hiddenCount} autres`}
            </button>
          ) : null}
        </div>
        <div className="flex gap-1.5">
          <input
            id="skill-add-input"
            type="text"
            value={skillDraft}
            onChange={(e) => {
              if (e.target.value.includes(",")) {
                addSkillTokens(e.target.value);
              } else {
                setSkillDraft(e.target.value);
              }
            }}
            onKeyDown={(e) => {
              if (e.key === "Enter") {
                e.preventDefault();
                addSkillTokens(skillDraft);
              }
            }}
            placeholder="Ajouter : gestion de projet, droit social, excel, soins, python… (Entrée)"
            className="flex-1 rounded border border-hairline bg-canvas px-2.5 py-1.5 text-xs text-ink"
          />
          <Button type="button" variant="secondary" size="sm" onClick={() => addSkillTokens(skillDraft)}>
            <Plus className="h-3.5 w-3.5" />
          </Button>
        </div>
        {skills.length > 0 ? (
          <div className="flex flex-wrap gap-1.5 pt-1">
            {visibleSkills.map((sk) => (
              <span
                key={sk}
                className="inline-flex items-center gap-1 rounded border border-hairline bg-canvas px-2 py-0.5 text-xs text-ink"
              >
                {sk}
                <button
                  type="button"
                  aria-label={`Supprimer ${sk}`}
                  onClick={() => onChangeSkills(skills.filter((s) => s !== sk))}
                  className="text-ink-muted hover:text-err cursor-pointer"
                >
                  <X className="h-3 w-3" />
                </button>
              </span>
            ))}
          </div>
        ) : (
          <Badge>Aucune compétence ajoutée</Badge>
        )}
      </div>

      <details className="border-t border-hairline pt-3.5 text-xs">
        <summary className="cursor-pointer font-medium text-ink-secondary hover:text-ink">
          Points forts à citer dans tes lettres ({facts.length}) — optionnel
        </summary>
        <div className="mt-3 space-y-2">
          <div className="flex gap-1.5">
            <input
              id="fact-add-input"
              type="text"
              value={factDraft}
              onChange={(e) => setFactDraft(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter") {
                  e.preventDefault();
                  addFact();
                }
              }}
              placeholder="Ex : Rédaction de synthèses juridiques, gestion de projet ou accueil client…"
              className="flex-1 rounded border border-hairline bg-canvas px-2.5 py-1.5 text-xs text-ink"
            />
            <Button type="button" variant="secondary" size="sm" onClick={addFact}>
              <Plus className="h-3.5 w-3.5" />
            </Button>
          </div>
          {facts.length > 0 ? (
            <ul className="space-y-1.5 pt-1">
              {facts.map((f, idx) => (
                <li key={idx} className="flex items-start gap-1.5">
                  <input
                    type="text"
                    aria-label={`Point fort ${idx + 1}`}
                    value={f}
                    onChange={(e) =>
                      onChangeFacts(facts.map((cur, i) => (i === idx ? e.target.value : cur)))
                    }
                    className="flex-1 rounded border border-hairline bg-canvas px-2.5 py-1 text-xs text-ink"
                  />
                  <button
                    type="button"
                    aria-label="Supprimer ce point fort"
                    onClick={() => onChangeFacts(facts.filter((_, i) => i !== idx))}
                    className="mt-1 text-ink-muted hover:text-err cursor-pointer"
                  >
                    <X className="h-3.5 w-3.5" />
                  </button>
                </li>
              ))}
            </ul>
          ) : null}
        </div>
      </details>
    </section>
  );
}
