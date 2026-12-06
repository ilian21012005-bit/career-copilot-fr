import { useState, type ChangeEvent } from "react";
import { ArrowLeft, ArrowRight, CheckCircle2, FileUp, MapPin, Play, Sparkles } from "lucide-react";
import { api } from "../lib/api";
import { buildSetupUpdatePayload, DEFAULT_SETUP_FORM_DRAFT, type SetupFormDraft } from "../lib/setupDraft";
import type { CvExtractedDraft, NotifyFn } from "../lib/types";
import { PRESET_OPTIONS } from "./SearchCriteriaSection";
import { RomeTitlePicker } from "./RomeTitlePicker";
import { Badge, Button } from "./UiPrimitives";
import { ZonePickerField } from "./ZonePickerField";

export function OnboardingWizard({
  onCompleted,
  onOpenFullSetup,
  notify,
}: {
  onCompleted: (scanTriggered: boolean) => void;
  onOpenFullSetup: () => void;
  notify: NotifyFn;
}) {
  const [step, setStep] = useState<1 | 2 | 3>(1);
  const [cvCategory, setCvCategory] = useState<"stage" | "alternance" | "job">("stage");
  const [uploading, setUploading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [cvSummary, setCvSummary] = useState<string>("");
  const [draft, setDraft] = useState<SetupFormDraft>(() => ({
    ...DEFAULT_SETUP_FORM_DRAFT,
    preset: "",
    contracts: ["stage", "alternance"],
    zones: [],
    minScore: 45,
  }));

  const mergeCvDraft = (extracted?: CvExtractedDraft | null) => {
    if (!extracted) return;
    setDraft((prev) => {
      const nextCand = { ...prev.cand };
      for (const [k, v] of Object.entries(extracted.candidate || {})) {
        if (v && !String((nextCand as Record<string, string>)[k] || "").trim()) {
          (nextCand as Record<string, string>)[k] = v;
        }
      }
      const nextSkills = (extracted.owned_skills || []).filter(Boolean);
      const nextContracts = [cvCategory];
      const nextPreset =
        cvCategory === "job"
          ? "student_job_only"
          : !prev.preset && extracted.preset_id
            ? extracted.preset_id
            : prev.preset;
      const nextZone =
        prev.zones.length === 0 && extracted.zone
          ? [{ ...extracted.zone, km: cvCategory === "job" ? 15 : extracted.zone.km }]
          : prev.zones;
      return {
        ...prev,
        cand: nextCand,
        contracts: nextContracts,
        ownedSkills: Array.from(new Set([...prev.ownedSkills, ...nextSkills])),
        preset: nextPreset,
        zones: nextZone,
      };
    });
  };

  const handleCvUpload = (ev: ChangeEvent<HTMLInputElement>) => {
    const file = ev.target.files?.[0];
    ev.target.value = "";
    if (!file) return;
    if (file.size > 5 * 1024 * 1024) {
      notify("Le CV PDF dépasse 5 Mo.", "error");
      return;
    }
    const reader = new FileReader();
    reader.onload = async () => {
      const raw = String(reader.result || "");
      const b64 = raw.includes(",") ? raw.split(",")[1] : raw;
      setUploading(true);
      try {
        const res = await api.uploadCv(cvCategory, {
          pdf_base64: b64,
          filename: file.name,
          auto_fill_profile: true,
        });
        mergeCvDraft(res.extracted_draft);
        const extractedName = res.extracted_draft?.candidate?.name;
        const skillCount = res.extracted_draft?.owned_skills?.length || 0;
        setCvSummary(
          `${res.filename} (${res.pages} p.)${extractedName ? ` · ${extractedName}` : ""}${skillCount > 0 ? ` · ${skillCount} compétences détectées` : ""}`,
        );
        notify("CV enregistré en local.", "success");
        setStep(2);
      } catch (err) {
        notify(err instanceof Error ? err.message : "Upload PDF impossible.", "error");
      } finally {
        setUploading(false);
      }
    };
    reader.readAsDataURL(file);
  };

  const toggleContract = (c: string) => {
    setDraft((prev) => {
      const next = prev.contracts.includes(c)
        ? prev.contracts.length > 1
          ? prev.contracts.filter((x) => x !== c)
          : prev.contracts
        : [...prev.contracts, c];
      const onlyJob = next.length === 1 && next[0] === "job";
      const targetKm = onlyJob ? 15 : 30;
      return {
        ...prev,
        contracts: next,
        preset: onlyJob ? "student_job_only" : prev.preset === "student_job_only" ? "" : prev.preset,
        zones: prev.zones.map((z) => (z.km === (onlyJob ? 30 : 15) ? { ...z, km: targetKm } : z)),
      };
    });
  };

  const wantsAcademic = draft.contracts.includes("stage") || draft.contracts.includes("alternance");

  const handleFinishAndScan = async () => {
    if (wantsAcademic && !draft.preset) {
      notify("Choisis ton domaine visé avant de continuer.", "error");
      setStep(2);
      return;
    }
    if (draft.zones.length === 0) {
      notify("Ajoute au moins une ville cible.", "error");
      setStep(2);
      return;
    }
    setSaving(true);
    try {
      const effective = { ...draft, preset: draft.preset || "student_job_only" };
      await api.updateSetup(buildSetupUpdatePayload(effective, 20));
      let scanTriggered = false;
      try {
        await api.triggerDailyRun();
        scanTriggered = true;
      } catch {
        // runner optional in test environments
      }
      notify("Profil configuré ! Bienvenue sur Career Copilot.", "success");
      onCompleted(scanTriggered);
    } catch (err) {
      notify(err instanceof Error ? err.message : "Enregistrement impossible.", "error");
    } finally {
      setSaving(false);
    }
  };

  return (
    <section
      aria-label="Démarrage rapide en 3 étapes"
      className="rounded-md border border-editorial/30 bg-surface p-5 space-y-4"
    >
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-hairline pb-3">
        <div>
          <p className="font-mono text-[11px] uppercase tracking-wider text-editorial">
            Configuration rapide · Étape {step} / 3
          </p>
          <h2 className="mt-0.5 font-editorial text-xl font-medium text-ink">
            Démarre en moins d&apos;une minute
          </h2>
        </div>
        <button
          type="button"
          onClick={onOpenFullSetup}
          className="text-xs font-medium text-ink-secondary hover:text-editorial cursor-pointer underline"
        >
          Ouvrir le profil complet →
        </button>
      </div>

      {step === 1 ? (
        <div className="space-y-4">
          <p className="text-sm text-ink-secondary">
            Dépose ton CV PDF (il reste 100 % privé sur ton appareil) : nous pré-remplissons ton nom,
            ta ville et tes compétences automatiquement.
          </p>
          <div className="flex flex-wrap items-center gap-2">
            {(["stage", "alternance", "job"] as const).map((cat) => (
              <button
                key={cat}
                type="button"
                aria-pressed={cvCategory === cat}
                onClick={() => setCvCategory(cat)}
                className={`rounded-md border px-3 py-1.5 text-xs font-medium cursor-pointer ${
                  cvCategory === cat
                    ? "border-editorial bg-editorial text-on-accent"
                    : "border-hairline bg-canvas text-ink-secondary hover:text-ink"
                }`}
              >
                {cat === "job" ? "CV Job étudiant" : cat === "stage" ? "CV Stage" : "CV Alternance"}
              </button>
            ))}
          </div>
          <div className="flex flex-wrap items-center gap-3">
            <label className="inline-flex items-center gap-2 rounded-md border border-editorial bg-editorial px-4 py-2 text-xs font-medium text-on-accent cursor-pointer hover:opacity-90">
              <FileUp className="h-4 w-4" />
              <span>{uploading ? "Analyse du CV…" : "Importer mon CV PDF"}</span>
              <input
                type="file"
                accept=".pdf,application/pdf"
                disabled={uploading}
                onChange={handleCvUpload}
                className="sr-only"
              />
            </label>
            <Button variant="ghost" size="sm" onClick={() => setStep(2)}>
              Continuer sans CV
              <ArrowRight className="h-3.5 w-3.5" />
            </Button>
          </div>
        </div>
      ) : null}

      {step === 2 ? (
        <div className="space-y-4">
          {cvSummary ? (
            <div className="flex items-center gap-2 rounded border border-ok/30 bg-canvas px-3 py-2 text-xs text-ink">
              <CheckCircle2 className="h-4 w-4 text-ok shrink-0" />
              <span>{cvSummary}</span>
            </div>
          ) : null}
          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <span className="block text-xs font-medium text-ink-secondary">Contrats visés</span>
              <div className="mt-1.5 flex flex-wrap gap-1.5">
                {["stage", "alternance", "job"].map((c) => {
                  const active = draft.contracts.includes(c);
                  return (
                    <button
                      key={c}
                      type="button"
                      aria-pressed={active}
                      onClick={() => toggleContract(c)}
                      className={`rounded border px-3 py-1.5 text-xs font-medium cursor-pointer ${
                        active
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
                <label htmlFor="onb-preset" className="block text-xs font-medium text-ink-secondary">
                  Domaine visé <span className="text-sienna">*</span>
                </label>
                <select
                  id="onb-preset"
                  value={draft.preset}
                  onChange={(e) => setDraft((p) => ({ ...p, preset: e.target.value }))}
                  className="mt-1.5 w-full rounded-md border border-hairline bg-canvas px-3 py-1.5 text-sm text-ink"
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
          {wantsAcademic && draft.preset === "general_custom" ? (
            <RomeTitlePicker
              inputId="onb-custom-titles"
              label="Métiers ou spécialités visés (autocomplétion ROME 4.0 ou saisie libre)"
              titles={draft.customTitles}
              onChangeTitles={(next) => setDraft((p) => ({ ...p, customTitles: next }))}
            />
          ) : null}
          <ZonePickerField
            inputId="onb-zone-input"
            label="Ville(s) cible(s) en France *"
            placeholder="Tape une ville (ex : Lyon, Paris, Toulouse…)"
            zones={draft.zones}
            defaultKm={wantsAcademic ? 30 : 15}
            onChangeZones={(zones) => setDraft((p) => ({ ...p, zones }))}
          />
          <div className="flex items-center justify-between pt-2">
            <Button variant="ghost" size="sm" onClick={() => setStep(1)}>
              <ArrowLeft className="h-3.5 w-3.5" />
              Retour
            </Button>
            <Button
              variant="primary"
              size="sm"
              onClick={() => {
                if (wantsAcademic && !draft.preset) {
                  notify("Choisis ton domaine visé.", "error");
                  return;
                }
                if (
                  wantsAcademic &&
                  draft.preset === "general_custom" &&
                  draft.customTitles.length === 0
                ) {
                  notify(
                    "Ajoute au moins un métier ou une spécialité visée (ex. Juriste, Infirmier, Architecte…).",
                    "error",
                  );
                  return;
                }
                if (draft.zones.length === 0) {
                  notify("Ajoute au moins une ville cible.", "error");
                  return;
                }
                setStep(3);
              }}
            >
              Vérifier &amp; lancer
              <ArrowRight className="h-3.5 w-3.5" />
            </Button>
          </div>
        </div>
      ) : null}

      {step === 3 ? (
        <div className="space-y-4">
          <div className="rounded-md border border-hairline bg-canvas p-3.5 space-y-2 text-xs">
            <div className="flex flex-wrap items-center gap-2">
              <Badge tone="accent">{draft.contracts.join(" + ")}</Badge>
              {draft.preset ? (
                <Badge>
                  {PRESET_OPTIONS.find((p) => p.id === draft.preset)?.label || draft.preset}
                </Badge>
              ) : null}
              <Badge tone="ok" mono>
                <MapPin className="mr-1 h-3 w-3 inline" />
                {draft.zones.map((z) => `${z.name} (${z.km} km)`).join(", ")}
              </Badge>
            </div>
            <p className="text-ink-secondary">
              {draft.cand.name ? `Candidat : ${draft.cand.name} · ` : ""}
              {draft.ownedSkills.length > 0
                ? `${draft.ownedSkills.length} compétence(s) prête(s) pour le tri.`
                : "Prêt à collecter les offres gratuites autour de ta ville."}
            </p>
          </div>
          <div className="flex items-center justify-between">
            <Button variant="ghost" size="sm" onClick={() => setStep(2)}>
              <ArrowLeft className="h-3.5 w-3.5" />
              Modifier
            </Button>
            <Button variant="primary" disabled={saving} onClick={() => void handleFinishAndScan()}>
              {saving ? <Sparkles className="h-4 w-4 motion-safe:animate-spin" /> : <Play className="h-4 w-4" />}
              {saving ? "Lancement…" : "Enregistrer et trouver mes offres"}
            </Button>
          </div>
        </div>
      ) : null}
    </section>
  );
}
