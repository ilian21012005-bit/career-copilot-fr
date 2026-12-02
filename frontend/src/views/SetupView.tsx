import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { RefreshCw, Save } from "lucide-react";
import { AtsBoardsCard } from "../components/AtsBoardsCard";
import { CandidateIdentityFields } from "../components/CandidateIdentityFields";
import { CvImportCard } from "../components/CvImportCard";
import { DocumentPrefsSection } from "../components/DocumentPrefsSection";
import { ExperienceProjectsEditor } from "../components/ExperienceProjectsEditor";
import { RgpdCard } from "../components/RgpdCard";
import { RuntimeSettingsCard } from "../components/RuntimeSettingsCard";
import { SearchCriteriaSection } from "../components/SearchCriteriaSection";
import { SkillsFactsCard } from "../components/SkillsFactsCard";
import { SourcesAndAiCard } from "../components/SourcesAndAiCard";
import { Button, ErrorBanner, LoadingSkeleton } from "../components/UiPrimitives";
import { api } from "../lib/api";
import {
  DEFAULT_SETUP_FORM_DRAFT,
  SETUP_TABS,
  buildSetupUpdatePayload,
  hydrateSetupFormDraft,
  type SetupFormDraft,
} from "../lib/setupDraft";
import type {
  AiStatusResponse,
  NotifyFn,
  SetupStatusResponse,
  SourcePluginStatus,
} from "../lib/types";

type SetupTabKey = "profile" | "docs" | "search" | "sources";

export function SetupView({
  refreshKey,
  onRefreshAll,
  notify,
}: {
  refreshKey: number;
  onRefreshAll: () => void;
  notify: NotifyFn;
}) {
  const [setupTab, setSetupTab] = useState<SetupTabKey>("profile");
  const [setup, setSetup] = useState<SetupStatusResponse | null>(null);
  const [sources, setSources] = useState<SourcePluginStatus[]>([]);
  const [aiState, setAiState] = useState<AiStatusResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);
  const [rescoring, setRescoring] = useState(false);
  const [savedSnapshot, setSavedSnapshot] = useState("");
  const [draft, setDraft] = useState<SetupFormDraft>(DEFAULT_SETUP_FORM_DRAFT);

  const setField = useCallback(
    <K extends keyof SetupFormDraft>(
      key: K,
      value: SetupFormDraft[K] | ((prev: SetupFormDraft[K]) => SetupFormDraft[K]),
    ) => {
      setDraft((prev) => ({
        ...prev,
        [key]:
          typeof value === "function"
            ? (value as (p: SetupFormDraft[K]) => SetupFormDraft[K])(prev[key])
            : value,
      }));
    },
    [],
  );

  const currentSnapshot = useMemo(() => JSON.stringify(draft), [draft]);
  const profileDirty = Boolean(savedSnapshot && currentSnapshot !== savedSnapshot);
  const profileDirtyRef = useRef(false);
  profileDirtyRef.current = profileDirty;
  const setupLoadedRef = useRef(false);
  setupLoadedRef.current = Boolean(setup);

  const loadSetup = useCallback(async (force = false) => {
    if (!force && setupLoadedRef.current && profileDirtyRef.current) {
      const [srcRes, aiRes] = await Promise.all([api.getSources(), api.getAiStatus()]).catch(
        () => [null, null],
      );
      if (srcRes) setSources(srcRes.items);
      if (aiRes) setAiState(aiRes);
      return;
    }
    if (!setupLoadedRef.current) setLoading(true);
    setError("");
    try {
      const [sRes, srcRes, aiRes] = await Promise.all([
        api.getSetup(),
        api.getSources(),
        api.getAiStatus(),
      ]);
      const nextDraft = hydrateSetupFormDraft(sRes);
      setSetup(sRes);
      setDraft(nextDraft);
      setSavedSnapshot(JSON.stringify(nextDraft));
      setSources(srcRes.items);
      setAiState(aiRes);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Erreur de chargement du profil.");
    } finally {
      setLoading(false);
    }
  }, []);

  const forceReloadAll = useCallback(() => {
    void loadSetup(true);
    onRefreshAll();
  }, [loadSetup, onRefreshAll]);

  useEffect(() => {
    void loadSetup();
  }, [loadSetup, refreshKey]);

  const toggleContract = (c: string) => {
    setDraft((prev) => ({
      ...prev,
      contracts: prev.contracts.includes(c)
        ? prev.contracts.length > 1
          ? prev.contracts.filter((x) => x !== c)
          : prev.contracts
        : [...prev.contracts, c],
    }));
  };

  const applyQuickMode = (nextContracts: string[], forcePreset?: string) => {
    setDraft((prev) => ({
      ...prev,
      contracts: nextContracts,
      preset: forcePreset
        ? forcePreset
        : prev.preset === "student_job_only"
          ? "it_infra_cyber"
          : prev.preset,
    }));
  };

  const handleSaveSetup = async () => {
    if (draft.zones.length === 0) {
      notify("Ajoute au moins une zone géographique principale avant d'enregistrer.", "error");
      return;
    }
    setSaving(true);
    try {
      const safeDailyMax = Math.max(setup?.daily_max ?? 20, draft.dailyTarget);
      await api.updateSetup(buildSetupUpdatePayload(draft, safeDailyMax));
      setSavedSnapshot(currentSnapshot);
      notify("Profil, réglages CV/Lettre & critères enregistrés localement.", "success");
      onRefreshAll();
    } catch (err) {
      notify(err instanceof Error ? err.message : "Échec de sauvegarde.", "error");
    } finally {
      setSaving(false);
    }
  };

  const handleRescore = async () => {
    setRescoring(true);
    try {
      const res = await api.rescoreOffers();
      notify(
        `${res.updated_offers} offre(s) recalculée(s) · ${res.eligible_offers} éligible(s) · ${res.rejected_offers} écartée(s).`,
        "success",
      );
      onRefreshAll();
    } catch (err) {
      notify(err instanceof Error ? err.message : "Recalcul impossible.", "error");
    } finally {
      setRescoring(false);
    }
  };

  if (loading && !setup) return <LoadingSkeleton rows={5} />;

  const wantsAcademic =
    draft.contracts.includes("stage") || draft.contracts.includes("alternance");

  return (
    <div className="space-y-6 pb-14">
      <div className="flex flex-wrap items-end justify-between gap-4 border-b border-hairline pb-5">
        <div>
          <p className="font-mono text-xs uppercase text-ink-muted">
            Espace actif : {setup?.workspace_label || "local"}
          </p>
          <h1 className="mt-1 font-editorial text-3xl font-medium text-ink">Profil & Sources</h1>
          <p className="mt-1 text-sm text-ink-secondary">
            Personnalise ton profil, tes disponibilités, tes réglages CV/Lettre et tes sources locales.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <div className="inline-flex flex-wrap rounded-md border border-hairline bg-surface p-0.5 text-xs">
            {SETUP_TABS.map((t) => (
              <button
                key={t.id}
                type="button"
                onClick={() => setSetupTab(t.id)}
                className={`rounded px-3 py-1.5 font-medium cursor-pointer ${
                  setupTab === t.id
                    ? "bg-subtle text-editorial"
                    : "text-ink-secondary hover:text-ink"
                }`}
              >
                {t.label}
              </button>
            ))}
          </div>
          {setupTab !== "sources" ? (
            <Button
              variant="primary"
              size="sm"
              disabled={saving || rescoring}
              onClick={() => void handleSaveSetup()}
            >
              <Save className="h-4 w-4" />
              {saving ? "Enregistrement…" : "Enregistrer"}
            </Button>
          ) : null}
        </div>
      </div>

      {error ? <ErrorBanner message={error} onRetry={() => void loadSetup()} /> : null}

      {setupTab === "profile" ? (
        <div className="grid gap-6 lg:grid-cols-3">
          <div className="space-y-6 lg:col-span-2">
            <section className="rounded-md border border-hairline bg-surface p-5 space-y-5">
              <div className="flex items-center justify-between border-b border-hairline pb-3">
                <h2 className="font-editorial text-xl font-medium text-ink">Identité</h2>
                <span className="font-mono text-xs text-ink-muted tabular-nums">
                  {draft.facts.length} faits · {draft.ownedSkills.length} compétences
                </span>
              </div>
              <CandidateIdentityFields
                draft={draft.cand}
                showAcademicSchedule={wantsAcademic}
                showAlternanceRhythm={draft.contracts.includes("alternance")}
                onChange={(patch) =>
                  setDraft((prev) => ({ ...prev, cand: { ...prev.cand, ...patch } }))
                }
              />
            </section>

            <ExperienceProjectsEditor
              experiences={draft.experiences}
              projects={draft.projects}
              onChangeExperiences={(v) => setField("experiences", v)}
              onChangeProjects={(v) => setField("projects", v)}
            />
          </div>

          <div className="space-y-5">
            <CvImportCard onImported={forceReloadAll} notify={notify} />
            <SkillsFactsCard
              skills={draft.ownedSkills}
              facts={draft.facts}
              onChangeSkills={(v) => setField("ownedSkills", v)}
              onChangeFacts={(v) => setField("facts", v)}
            />
          </div>
        </div>
      ) : null}

      {setupTab === "docs" ? (
        <DocumentPrefsSection
          docPrefs={draft.docPrefs}
          onChangeDocPrefs={(v) => setField("docPrefs", v)}
          jobProfile={draft.jobProfile}
          onChangeJobProfile={(v) => setField("jobProfile", v)}
          educations={draft.educations}
          onChangeEducations={(v) => setField("educations", v)}
        />
      ) : null}

      {setupTab === "search" ? (
        <div className="space-y-5">
          <SearchCriteriaSection
            preset={draft.preset}
            onPresetChange={(v) => setField("preset", v)}
            contracts={draft.contracts}
            onToggleContract={toggleContract}
            onApplyQuickMode={applyQuickMode}
            minScore={draft.minScore}
            onMinScoreChange={(v) => setField("minScore", v)}
            dailyTarget={draft.dailyTarget}
            onDailyTargetChange={(v) => setField("dailyTarget", v)}
            zones={draft.zones}
            onChangeZones={(v) => setField("zones", v)}
            jobZones={draft.jobZones}
            onChangeJobZones={(v) => setField("jobZones", v)}
            jobRadiusKm={draft.jobRadiusKm}
            onChangeJobRadiusKm={(v) => setField("jobRadiusKm", v)}
            jobAvail={draft.jobAvail}
            onChangeJobAvail={(v) => setField("jobAvail", v)}
            customExcludes={draft.customExcludes}
            onChangeCustomExcludes={(v) => setField("customExcludes", v)}
          />
          <div className="flex flex-wrap items-center justify-end gap-2">
            <Button
              type="button"
              variant="secondary"
              disabled={saving || rescoring}
              onClick={() => void handleRescore()}
            >
              <RefreshCw className="h-4 w-4" />
              {rescoring ? "Recalcul…" : "Recalculer les scores"}
            </Button>
            <Button
              type="button"
              variant="primary"
              disabled={saving || rescoring}
              onClick={() => void handleSaveSetup()}
            >
              <Save className="h-4 w-4" />
              {saving ? "Enregistrement…" : "Enregistrer mes critères"}
            </Button>
          </div>
        </div>
      ) : null}

      {setupTab === "sources" ? (
        <div className="grid gap-6 lg:grid-cols-3">
          <div className="space-y-6 lg:col-span-2">
            <RuntimeSettingsCard onSaved={onRefreshAll} notify={notify} />
            <AtsBoardsCard onSaved={onRefreshAll} notify={notify} />
          </div>
          <div className="space-y-5">
            <SourcesAndAiCard sources={sources} aiState={aiState} />
            <RgpdCard onPurged={forceReloadAll} notify={notify} />
          </div>
        </div>
      ) : null}

      {profileDirty && setupTab !== "sources" ? (
        <div className="sticky bottom-16 z-20 flex flex-wrap items-center justify-between gap-3 rounded-md border border-editorial/40 bg-surface px-4 py-3 shadow-md lg:bottom-4">
          <p className="text-xs font-medium text-ink">
            Tu as des modifications non enregistrées dans ton profil.
          </p>
          <Button
            type="button"
            variant="primary"
            size="sm"
            disabled={saving || rescoring}
            onClick={() => void handleSaveSetup()}
          >
            <Save className="h-3.5 w-3.5" />
            {saving ? "Enregistrement…" : "Enregistrer le profil"}
          </Button>
        </div>
      ) : null}
    </div>
  );
}
