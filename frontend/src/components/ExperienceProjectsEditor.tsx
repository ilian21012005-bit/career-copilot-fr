import { useEffect, useState } from "react";
import { Plus, Trash2 } from "lucide-react";
import type { ProfileExperience, ProfileProject } from "../lib/types";
import { Button } from "./UiPrimitives";

function parseTags(raw: string): string[] {
  return raw
    .split(",")
    .map((t) => t.trim())
    .filter(Boolean)
    .slice(0, 15);
}

function cleanBullets(bullets: string[]): string[] {
  return bullets
    .map((b) => b.trim())
    .filter(Boolean)
    .slice(0, 10);
}

function TagInput({
  tags,
  placeholder,
  ariaLabel,
  onCommit,
}: {
  tags: string[];
  placeholder: string;
  ariaLabel: string;
  onCommit: (next: string[]) => void;
}) {
  const [draft, setDraft] = useState(() => tags.join(", "));
  const [focused, setFocused] = useState(false);

  useEffect(() => {
    if (!focused) setDraft(tags.join(", "));
  }, [tags, focused]);

  const commit = (val: string) => {
    const parsed = parseTags(val);
    onCommit(parsed);
    setDraft(parsed.join(", "));
  };

  return (
    <input
      type="text"
      placeholder={placeholder}
      aria-label={ariaLabel}
      value={draft}
      onFocus={() => setFocused(true)}
      onChange={(e) => {
        setDraft(e.target.value);
        onCommit(parseTags(e.target.value));
      }}
      onBlur={() => {
        setFocused(false);
        commit(draft);
      }}
      onKeyDown={(e) => {
        if (e.key === "Enter") {
          e.preventDefault();
          commit(draft);
        }
      }}
      className="w-full rounded border border-hairline bg-surface px-2.5 py-1 text-xs text-ink"
    />
  );
}

export function ExperienceProjectsEditor({
  experiences,
  projects,
  onChangeExperiences,
  onChangeProjects,
}: {
  experiences: ProfileExperience[];
  projects: ProfileProject[];
  onChangeExperiences: (next: ProfileExperience[]) => void;
  onChangeProjects: (next: ProfileProject[]) => void;
}) {
  const addExperience = () => {
    if (experiences.length >= 20) return;
    onChangeExperiences([
      ...experiences,
      { company: "", location: "", dates: "", role: "", bullets: [], tags: [] },
    ]);
  };

  const updateExperience = (idx: number, patch: Partial<ProfileExperience>) => {
    onChangeExperiences(experiences.map((exp, i) => (i === idx ? { ...exp, ...patch } : exp)));
  };

  const addProject = () => {
    if (projects.length >= 20) return;
    onChangeProjects([...projects, { name: "", summary: "", url: "", tags: [] }]);
  };

  const updateProject = (idx: number, patch: Partial<ProfileProject>) => {
    onChangeProjects(projects.map((proj, i) => (i === idx ? { ...proj, ...patch } : proj)));
  };

  return (
    <section className="rounded-md border border-hairline bg-surface p-5 space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-hairline pb-3">
        <div>
          <h2 className="font-editorial text-xl font-medium text-ink">
            Expériences & Projets (CV Typst)
          </h2>
          <p className="text-xs text-ink-secondary">
            Alimente directement tes CV PDF 1 page sans aucune invention.
          </p>
        </div>
      </div>

      <div className="space-y-3">
        <div className="flex items-center justify-between">
          <h3 className="text-xs font-semibold uppercase tracking-wide text-ink-secondary">
            Expériences professionnelles ({experiences.length})
          </h3>
          <Button variant="secondary" size="sm" onClick={addExperience} disabled={experiences.length >= 20}>
            <Plus className="h-3.5 w-3.5" />
            Ajouter une expérience
          </Button>
        </div>
        {experiences.length === 0 ? (
          <p className="text-xs text-ink-muted">Aucune expérience renseignée.</p>
        ) : (
          <div className="space-y-3">
            {experiences.map((exp, idx) => (
              <div
                key={`exp-${idx}`}
                className="rounded border border-hairline bg-canvas p-3.5 space-y-2.5"
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="font-mono text-[11px] text-ink-muted">Expérience #{idx + 1}</span>
                  <Button
                    variant="ghost"
                    size="sm"
                    aria-label={`Supprimer expérience ${idx + 1}`}
                    onClick={() => onChangeExperiences(experiences.filter((_, i) => i !== idx))}
                  >
                    <Trash2 className="h-3.5 w-3.5 text-err" />
                  </Button>
                </div>
                <div className="grid gap-2 sm:grid-cols-2">
                  <input
                    type="text"
                    placeholder="Intitulé du poste"
                    aria-label={`Poste expérience ${idx + 1}`}
                    value={exp.role}
                    onChange={(e) => updateExperience(idx, { role: e.target.value })}
                    className="rounded border border-hairline bg-surface px-2.5 py-1.5 text-xs text-ink"
                  />
                  <input
                    type="text"
                    placeholder="Entreprise / Organisme"
                    aria-label={`Entreprise expérience ${idx + 1}`}
                    value={exp.company}
                    onChange={(e) => updateExperience(idx, { company: e.target.value })}
                    className="rounded border border-hairline bg-surface px-2.5 py-1.5 text-xs text-ink"
                  />
                  <input
                    type="text"
                    placeholder="Ville"
                    aria-label={`Lieu expérience ${idx + 1}`}
                    value={exp.location}
                    onChange={(e) => updateExperience(idx, { location: e.target.value })}
                    className="rounded border border-hairline bg-surface px-2.5 py-1.5 text-xs text-ink"
                  />
                  <input
                    type="text"
                    placeholder="Période (ex : Mai – Août 2026)"
                    aria-label={`Période expérience ${idx + 1}`}
                    value={exp.dates}
                    onChange={(e) => updateExperience(idx, { dates: e.target.value })}
                    className="rounded border border-hairline bg-surface px-2.5 py-1.5 text-xs text-ink"
                  />
                </div>
                <textarea
                  rows={2}
                  placeholder="Réalisations concrètes (1 puce par ligne)"
                  aria-label={`Réalisations expérience ${idx + 1}`}
                  value={exp.bullets.join("\n")}
                  onChange={(e) =>
                    updateExperience(idx, {
                      bullets: e.target.value.split("\n").slice(0, 10),
                    })
                  }
                  onBlur={() => updateExperience(idx, { bullets: cleanBullets(exp.bullets) })}
                  className="w-full rounded border border-hairline bg-surface p-2 text-xs text-ink"
                />
                <TagInput
                  tags={exp.tags}
                  placeholder="Tags filière / stack (ex : linux, devops, python)"
                  ariaLabel={`Tags expérience ${idx + 1}`}
                  onCommit={(nextTags) => updateExperience(idx, { tags: nextTags })}
                />
              </div>
            ))}
          </div>
        )}
      </div>

      <div className="space-y-3 border-t border-hairline pt-4">
        <div className="flex items-center justify-between">
          <h3 className="text-xs font-semibold uppercase tracking-wide text-ink-secondary">
            Projets phares ({projects.length})
          </h3>
          <Button variant="secondary" size="sm" onClick={addProject} disabled={projects.length >= 20}>
            <Plus className="h-3.5 w-3.5" />
            Ajouter un projet
          </Button>
        </div>
        {projects.length === 0 ? (
          <p className="text-xs text-ink-muted">Aucun projet renseigné.</p>
        ) : (
          <div className="space-y-3">
            {projects.map((proj, idx) => (
              <div
                key={`proj-${idx}`}
                className="rounded border border-hairline bg-canvas p-3.5 space-y-2"
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="font-mono text-[11px] text-ink-muted">Projet #{idx + 1}</span>
                  <Button
                    variant="ghost"
                    size="sm"
                    aria-label={`Supprimer projet ${idx + 1}`}
                    onClick={() => onChangeProjects(projects.filter((_, i) => i !== idx))}
                  >
                    <Trash2 className="h-3.5 w-3.5 text-err" />
                  </Button>
                </div>
                <div className="grid gap-2 sm:grid-cols-2">
                  <input
                    type="text"
                    placeholder="Nom du projet"
                    aria-label={`Nom projet ${idx + 1}`}
                    value={proj.name}
                    onChange={(e) => updateProject(idx, { name: e.target.value })}
                    className="rounded border border-hairline bg-surface px-2.5 py-1.5 text-xs text-ink"
                  />
                  <input
                    type="url"
                    placeholder="Lien HTTPS (GitHub, démo…)"
                    aria-label={`URL projet ${idx + 1}`}
                    value={proj.url}
                    onChange={(e) => updateProject(idx, { url: e.target.value })}
                    className="rounded border border-hairline bg-surface px-2.5 py-1.5 text-xs text-ink"
                  />
                </div>
                <input
                  type="text"
                  placeholder="Résumé factuel du projet"
                  aria-label={`Résumé projet ${idx + 1}`}
                  value={proj.summary}
                  onChange={(e) => updateProject(idx, { summary: e.target.value })}
                  className="w-full rounded border border-hairline bg-surface px-2.5 py-1.5 text-xs text-ink"
                />
                <TagInput
                  tags={proj.tags}
                  placeholder="Tags (ex : python, docker, soc)"
                  ariaLabel={`Tags projet ${idx + 1}`}
                  onCommit={(nextTags) => updateProject(idx, { tags: nextTags })}
                />
              </div>
            ))}
          </div>
        )}
      </div>
    </section>
  );
}
