import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { RefreshCw, Save } from "lucide-react";
import { AtsBoardsCard } from "../components/AtsBoardsCard";
import { CandidateIdentityFields } from "../components/CandidateIdentityFields";
import { CvVaultCard } from "../components/CvVaultCard";
import { DocumentPrefsSection } from "../components/DocumentPrefsSection";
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
  CvExtractedDraft,
  NotifyFn,
  SetupStatusResponse,
  SourcePluginStatus,
} from "../lib/types";

type SetupTabKey = "profile" | "advanced";

export function SetupView({
  refreshKey,
  onRefreshAll,
  onPurged,
  notify,
}: {
  refreshKey: number;
  onRefreshAll: () => void;
  onPurged?: () => void;
  notify: NotifyFn;
}) {
  const [setupTab, setSetupTab] = useState<SetupTabKey>("profile");
  const [purgeVersion, setPurgeVersion] = useState(0);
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

  const handleCvChanged = useCallback(
    (extractedDraft?: CvExtractedDraft | null) => {
      if (extractedDraft) {
        setDraft((prev) => {
          const nextCand = { ...prev.cand };
          for (const [k, v] of Object.entries(extractedDraft.candidate || {})) {
            if (v && !String((nextCand as Record<string, string>)[k] || "").trim()) {
              (nextCand as Record<string, string>)[k] = v;
            }
          }
          const incomingSkills = (extractedDraft.owned_skills || []).filter(
            (s) => s && !prev.ownedSkills.includes(s),
          );
          const nextZones =
            prev.zones.length === 0 && extractedDraft.zone ? [extractedDraft.zone] : prev.zones;
          const nextPreset =
            !prev.preset && extractedDraft.preset_id ? extractedDraft.preset_id : prev.preset;
          return {
            ...prev,
            cand: nextCand,
            ownedSkills: [...prev.ownedSkills, ...incomingSkills],
            zones: nextZones,
            preset: nextPreset,
          };
        });
      }
      void loadSetup(false);
      onRefreshAll();
    },
    [loadSetup, onRefreshAll],
  );

  const forceReloadAll = useCallback(() => {
    setPurgeVersion((v) => v + 1);
    onPurged?.();
    void loadSetup(true);
    onRefreshAll();
  }, [loadSetup, onPurged, onRefreshAll]);

  useEffect(() => {
    void loadSetup();
  }, [loadSetup, refreshKey]);

  const toggleContract = (c: string) => {
    setDraft((prev) => {
      const nextContracts = prev.contracts.includes(c)
        ? prev.contracts.length > 1
          ? prev.contracts.filter((x) => x !== c)
          : prev.contracts
        : [...prev.contracts, c];
      const onlyJob = nextContracts.length === 1 && nextContracts[0] === "job";
      const nextPreset = onlyJob
        ? "student_job_only"
        : prev.preset === "student_job_only"
          ? ""
          : prev.preset;
      return { ...prev, contracts: nextContracts, preset: nextPreset };
    });
  };

  const handleSaveSetup = async () => {
    const needsAcademicPreset = draft.contracts.includes("stage") || draft.contracts.includes("alternance");
    if (needsAcademicPreset && !draft.preset) {
      notify("Choisis ton domaine visé avant d'enregistrer.", "error");
      return;
    }
    if (draft.zones.length === 0) {
      notify("Ajoute au moins une ville cible avant d'enregistrer.", "error");
      return;
    }
    setSaving(true);
    try {
      const safeDailyMax = Math.max(setup?.daily_max ?? 20, draft.dailyTarget);
      const effectiveDraft = {
        ...draft,
        preset: draft.preset || "student_job_only",
      };
      await api.updateSetup(buildSetupUpdatePayload(effectiveDraft, safeDailyMax));
      setSavedSnapshot(currentSnapshot);
      notify("Profil et critères enregistrés.", "success");
      onRefreshAll();
    } catch (err) {
      notify(err instanceof Error ? err.message : "Échec de sauvegarde.", "error");
    } finally {
      setSaving(false);
    }
  };

  const handleRescore = async () => {
    if (profileDirty) {
      notify("Enregistre d'abord tes modifications avant de recalculer les scores.", "info");
      return;
    }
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

  const wantsStage = draft.contracts.includes("stage");
  const wantsAlternance = draft.contracts.includes("alternance");
  const wantsJob = draft.contracts.includes("job");

  return (
    <div className="space-y-6 pb-14">
      <div className="flex flex-wrap items-end justify-between gap-4 border-b border-hairline pb-5">
        <div>
          <h1 className="font-editorial text-3xl font-medium text-ink">Mon profil</h1>
          <p className="mt-1 text-sm text-ink-secondary">
            Tes CV PDF, tes critères de recherche et tes coordonnées privées.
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
                {t.id === "profile" && profileDirty && setupTab !== "profile" ? " •" : ""}
              </button>
            ))}
          </div>
          {setupTab === "profile" ? (
            <>
              <Button
                variant="secondary"
                size="sm"
                disabled={saving || rescoring}
                onClick={() => void handleRescore()}
              >
                <RefreshCw className="h-3.5 w-3.5" />
                {rescoring ? "Recalcul…" : "Recalculer"}
              </Button>
              <Button
                variant="primary"
                size="sm"
                disabled={saving || rescoring}
                onClick={() => void handleSaveSetup()}
              >
                <Save className="h-4 w-4" />
                {saving ? "Enregistrement…" : "Enregistrer"}
              </Button>
            </>
          ) : null}
        </div>
      </div>

      {error ? <ErrorBanner message={error} onRetry={() => void loadSetup()} /> : null}

      {setupTab === "profile" ? (
        <div className="space-y-6">
          <CvVaultCard key={`cv-${purgeVersion}`} onChanged={handleCvChanged} notify={notify} />

          <SearchCriteriaSection
            preset={draft.preset}
            onPresetChange={(v) => setField("preset", v)}
            contracts={draft.contracts}
            onToggleContract={toggleContract}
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
            customTitles={draft.customTitles}
            onChangeCustomTitles={(v) => setField("customTitles", v)}
            customExcludes={draft.customExcludes}
            onChangeCustomExcludes={(v) => setField("customExcludes", v)}
          />

          <details className="rounded-md border border-hairline bg-surface p-4">
            <summary className="flex flex-wrap items-center justify-between gap-2 cursor-pointer text-sm font-medium text-ink">
              <span>Coordonnées détaillées, compétences &amp; faits clés</span>
              <span className="font-mono text-xs text-ink-muted tabular-nums">
                {draft.ownedSkills.length} compétences · {draft.facts.length} faits
              </span>
            </summary>
            <div className="mt-4 grid gap-6 lg:grid-cols-3">
              <div className="space-y-6 lg:col-span-2">
                <section className="rounded-md border border-hairline bg-canvas p-4 space-y-4">
                  <h2 className="font-editorial text-lg font-medium text-ink">Coordonnées &amp; Formation</h2>
                  <CandidateIdentityFields
                    draft={draft.cand}
                    showStageDates={wantsStage}
                    showAlternanceRhythm={wantsAlternance}
                    onChange={(patch) =>
                      setDraft((prev) => ({ ...prev, cand: { ...prev.cand, ...patch } }))
                    }
                  />
                </section>
              </div>
              <div className="space-y-5">
                <SkillsFactsCard
                  skills={draft.ownedSkills}
                  facts={draft.facts}
                  onChangeSkills={(v) => setField("ownedSkills", v)}
                  onChangeFacts={(v) => setField("facts", v)}
                />
              </div>
            </div>
          </details>

          <details className="rounded-md border border-hairline bg-surface p-4">
            <summary className="flex flex-wrap items-center justify-between gap-2 cursor-pointer text-sm font-medium text-ink">
              <span>Style des lettres PDF{wantsJob ? " & profil job étudiant" : ""}</span>
              <span className="text-xs text-ink-muted">
                Ton : {draft.docPrefs.letter_tone || "formel"}
              </span>
            </summary>
            <div className="mt-4">
              <DocumentPrefsSection
                docPrefs={draft.docPrefs}
                onChangeDocPrefs={(v) => setField("docPrefs", v)}
                jobProfile={draft.jobProfile}
                onChangeJobProfile={(v) => setField("jobProfile", v)}
                showJobProfile={wantsJob}
                showStageDates={wantsStage || wantsAlternance}
              />
            </div>
          </details>
        </div>
      ) : null}

      {setupTab === "advanced" ? (
        <div className="grid gap-6 lg:grid-cols-3">
          <div className="space-y-6 lg:col-span-2">
            <RuntimeSettingsCard key={`rt-${purgeVersion}`} onSaved={onRefreshAll} notify={notify} />
            <AtsBoardsCard key={`ats-${purgeVersion}`} onSaved={onRefreshAll} notify={notify} />
          </div>
          <div className="space-y-5">
            <SourcesAndAiCard sources={sources} aiState={aiState} />
            <RgpdCard onPurged={forceReloadAll} notify={notify} />
          </div>
        </div>
      ) : null}

      {profileDirty && setupTab === "profile" ? (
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
            {saving ? "Enregistrement…" : "Enregistrer"}
          </Button>
        </div>
      ) : null}
    </div>
  );
}
