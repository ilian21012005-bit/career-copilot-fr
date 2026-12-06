import { useCallback, useEffect, useState, type FormEvent } from "react";
import { CheckCircle2, KeyRound, Play, Radar, Save, Trash2 } from "lucide-react";
import { api } from "../lib/api";
import type {
  AiPresetSpec,
  AiTestResponse,
  FranceTravailTestResponse,
  RadarStatusResponse,
  RuntimeSettingsResponse,
} from "../lib/types";
import { RuntimeAiSettingsSection } from "./RuntimeAiSettingsSection";
import { Badge, Button } from "./UiPrimitives";

const INTERVAL_OPTIONS = [
  { value: 15, label: "Toutes les 15 min" },
  { value: 30, label: "Toutes les 30 min" },
  { value: 60, label: "Toutes les heures" },
  { value: 120, label: "Toutes les 2 heures" },
];

export function RuntimeSettingsCard({
  onSaved,
  notify,
}: {
  onSaved: () => void;
  notify: (text: string, tone?: "info" | "success" | "error") => void;
}) {
  const [settings, setSettings] = useState<RuntimeSettingsResponse | null>(null);
  const [radarStatus, setRadarStatus] = useState<RadarStatusResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [ticking, setTicking] = useState(false);
  const [testingFt, setTestingFt] = useState(false);
  const [ftTestResult, setFtTestResult] = useState<FranceTravailTestResponse | null>(null);

  const [radarEnabled, setRadarEnabled] = useState(false);
  const [radarInterval, setRadarInterval] = useState(30);
  const [radarPrepareKits, setRadarPrepareKits] = useState(false);

  const [ftClientId, setFtClientId] = useState("");
  const [ftClientSecret, setFtClientSecret] = useState("");
  const [lbaApiKey, setLbaApiKey] = useState("");
  const [cspIndexUrl, setCspIndexUrl] = useState("");

  const [aiEnabled, setAiEnabled] = useState(false);
  const [aiPreset, setAiPreset] = useState("");
  const [aiOnRadar, setAiOnRadar] = useState(false);
  const [presets, setPresets] = useState<AiPresetSpec[]>([]);
  const [testingAi, setTestingAi] = useState(false);
  const [aiTestResult, setAiTestResult] = useState<AiTestResponse | null>(null);
  const [aiProvider, setAiProvider] = useState<"none" | "ollama" | "openai_compat" | "anthropic">(
    "none",
  );
  const [aiModel, setAiModel] = useState("");
  const [aiBaseUrl, setAiBaseUrl] = useState("");
  const [ollamaUrl, setOllamaUrl] = useState("http://127.0.0.1:11434");
  const [aiApiKey, setAiApiKey] = useState("");

  const loadSettings = useCallback(async () => {
    setLoading(true);
    try {
      const [cfg, rStat, presetRes] = await Promise.all([
        api.getRuntimeSettings(),
        api.getRadarStatus(),
        api.getAiPresets().catch(() => ({ commercial_safe: false, presets: [] })),
      ]);
      setSettings(cfg);
      setRadarStatus(rStat);
      setPresets(presetRes.presets);
      setRadarEnabled(cfg.radar_enabled);
      setRadarInterval(cfg.radar_interval_minutes);
      setRadarPrepareKits(cfg.radar_prepare_kits);
      setAiEnabled(cfg.ai_enabled);
      setAiPreset(cfg.ai_preset || "");
      setAiOnRadar(Boolean(cfg.ai_on_radar));
      setAiProvider(cfg.ai_provider);
      setAiModel(cfg.ai_model);
      setAiBaseUrl(cfg.ai_base_url);
      setOllamaUrl(cfg.ollama_url || "http://127.0.0.1:11434");
      setCspIndexUrl(cfg.csp_index_url || "");
    } catch {
      // non-fatal if older server lacks /settings
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadSettings();
  }, [loadSettings]);

  const handleSave = async (ev: FormEvent) => {
    ev.preventDefault();
    setSaving(true);
    try {
      const updated = await api.updateRuntimeSettings({
        radar_enabled: radarEnabled,
        radar_interval_minutes: radarInterval,
        radar_prepare_kits: radarPrepareKits,
        ai_enabled: aiProvider !== "none" && aiEnabled,
        ai_preset: aiPreset,
        ai_on_radar: aiOnRadar,
        ai_provider: aiProvider,
        ai_model: aiModel.trim(),
        ai_base_url: aiProvider === "ollama" ? "" : aiBaseUrl.trim(),
        ollama_url: ollamaUrl.trim(),
        csp_index_url: cspIndexUrl.trim(),
        ...(ftClientId.trim() ? { ft_client_id: ftClientId.trim() } : {}),
        ...(ftClientSecret.trim() ? { ft_client_secret: ftClientSecret.trim() } : {}),
        ...(lbaApiKey.trim() ? { lba_api_key: lbaApiKey.trim() } : {}),
        ...(aiApiKey.trim() ? { ai_api_key: aiApiKey.trim() } : {}),
      });
      setSettings(updated);
      setFtClientId("");
      setFtClientSecret("");
      setLbaApiKey("");
      setAiApiKey("");
      const [rStat, presetRes] = await Promise.all([
        api.getRadarStatus(),
        api.getAiPresets().catch(() => null),
      ]);
      setRadarStatus(rStat);
      if (presetRes) setPresets(presetRes.presets);
      notify("Réglages & clés enregistrés sur ton ordinateur.", "success");
      onSaved();
    } catch (err) {
      notify(err instanceof Error ? err.message : "Échec de sauvegarde des réglages.", "error");
    } finally {
      setSaving(false);
    }
  };

  const handleClearFt = async () => {
    setSaving(true);
    try {
      const updated = await api.updateRuntimeSettings({ clear_ft_credentials: true });
      setSettings(updated);
      setFtTestResult(null);
      notify("Clés France Travail effacées.", "info");
      onSaved();
    } catch (err) {
      notify(err instanceof Error ? err.message : "Erreur lors de l'effacement des clés France Travail.", "error");
    } finally {
      setSaving(false);
    }
  };

  const handleTestFt = async () => {
    setTestingFt(true);
    setFtTestResult(null);
    try {
      const res = await api.testFranceTravail();
      setFtTestResult(res);
      notify(res.detail, res.ok ? "success" : "error");
    } catch (err) {
      notify(err instanceof Error ? err.message : "Échec du test France Travail.", "error");
    } finally {
      setTestingFt(false);
    }
  };

  const handleClearAiKey = async () => {
    setSaving(true);
    try {
      const updated = await api.updateRuntimeSettings({ clear_ai_api_key: true, ai_enabled: false });
      setSettings(updated);
      setAiEnabled(false);
      setAiTestResult(null);
      notify("Clé IA effacée.", "info");
      onSaved();
    } catch (err) {
      notify(err instanceof Error ? err.message : "Erreur lors de l'effacement de la clé IA.", "error");
    } finally {
      setSaving(false);
    }
  };

  const handleTestAi = async () => {
    setTestingAi(true);
    setAiTestResult(null);
    try {
      const updated = await api.updateRuntimeSettings({
        ai_enabled: aiProvider !== "none" ? true : aiEnabled,
        ai_preset: aiPreset,
        ai_on_radar: aiOnRadar,
        ai_provider: aiProvider,
        ai_model: aiModel.trim(),
        ai_base_url: aiBaseUrl.trim(),
        ollama_url: ollamaUrl.trim(),
        ...(aiApiKey.trim() ? { ai_api_key: aiApiKey.trim() } : {}),
      });
      setSettings(updated);
      setAiEnabled(updated.ai_enabled);
      setAiApiKey("");
      const res = await api.testAiConnection();
      setAiTestResult(res);
      if (res.ok && res.model) {
        setAiModel(res.model);
      }
      notify(res.detail, res.ok ? "success" : "error");
      onSaved();
    } catch (err) {
      notify(err instanceof Error ? err.message : "Échec du test IA.", "error");
    } finally {
      setTestingAi(false);
    }
  };

  const handleTickNow = async () => {
    setTicking(true);
    try {
      const res = await api.triggerRadarTick();
      setRadarStatus(res.status);
      notify(res.detail, res.triggered ? "success" : "info");
      if (res.triggered) onSaved();
    } catch (err) {
      notify(err instanceof Error ? err.message : "Impossible de déclencher le radar.", "error");
    } finally {
      setTicking(false);
    }
  };

  if (loading || !settings) return null;

  return (
    <form
      onSubmit={handleSave}
      className="rounded-md border border-hairline bg-surface p-5 space-y-5"
    >
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-hairline pb-3">
        <div>
          <h2 className="font-editorial text-xl font-medium text-ink">
            Veille automatique, France Travail &amp; IA
          </h2>
          <p className="text-xs text-ink-secondary">
            Tout reste stocké en privé sur ton ordinateur.
          </p>
        </div>
        <Badge tone={radarEnabled ? "ok" : "neutral"}>
          {radarEnabled ? `Veille · ${radarInterval} min` : "Veille manuelle"}
        </Badge>
      </div>

      <div className="space-y-3 rounded-md border border-hairline bg-canvas p-3.5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <span className="inline-flex items-center gap-1.5 text-sm font-medium text-ink">
            <Radar className="h-4 w-4 text-editorial" />
            Veille automatique locale
          </span>
          <Button type="button" variant="secondary" size="sm" disabled={ticking} onClick={() => void handleTickNow()}>
            <Play className="h-3.5 w-3.5" />
            {ticking ? "Scan…" : "Scanner maintenant"}
          </Button>
        </div>
        <label className="flex items-center gap-2 text-xs text-ink cursor-pointer">
          <input
            type="checkbox"
            checked={radarEnabled}
            onChange={(e) => setRadarEnabled(e.target.checked)}
          />
          Activer la veille automatique continue (offres fraîches, zéro envoi auto)
        </label>
        <div className="grid gap-3 sm:grid-cols-2">
          <div>
            <label htmlFor="radar-interval" className="block text-xs text-ink-secondary">
              Fréquence de veille
            </label>
            <select
              id="radar-interval"
              value={radarInterval}
              onChange={(e) => setRadarInterval(Number(e.target.value))}
              className="mt-1 w-full rounded border border-hairline bg-surface px-2.5 py-1.5 text-xs text-ink"
            >
              {INTERVAL_OPTIONS.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>
          </div>
          <label className="flex items-center gap-2 text-xs text-ink-secondary pt-4 cursor-pointer">
            <input
              type="checkbox"
              checked={radarPrepareKits}
              onChange={(e) => setRadarPrepareKits(e.target.checked)}
            />
            Pré-générer les lettres PDF à l&apos;avance (optionnel)
          </label>
        </div>
        {radarStatus ? (
          <p className="text-[11px] text-ink-muted">
            Statut :{" "}
            {radarStatus.last_status === "idle"
              ? "En attente"
              : radarStatus.last_status === "running"
                ? "Scan en cours"
                : radarStatus.last_status === "waiting_profile"
                  ? "En attente du profil"
                  : radarStatus.last_status === "run_already_active"
                    ? "Collecte déjà en cours"
                    : radarStatus.last_status === "ok" || radarStatus.last_status === "completed"
                      ? "Dernier scan terminé"
                      : "Prêt"}
            {radarStatus.last_tick_at ? ` · Dernier scan ${radarStatus.last_tick_at}` : ""}
          </p>
        ) : null}
      </div>

      <div className="space-y-3 rounded-md border border-hairline bg-canvas p-3.5">
        <div className="flex items-center justify-between gap-2">
          <span className="inline-flex items-center gap-1.5 text-sm font-medium text-ink">
            <KeyRound className="h-4 w-4 text-editorial" />
            Clés France Travail Offres v2
          </span>
          {settings.has_ft_credentials ? (
            <div className="flex items-center gap-1.5">
              <Badge tone="ok" mono>
                {settings.ft_client_id_hint || "Configuré"}
              </Badge>
              <Button
                type="button"
                variant="secondary"
                size="sm"
                disabled={testingFt || saving}
                onClick={() => void handleTestFt()}
              >
                <CheckCircle2 className="h-3.5 w-3.5" />
                {testingFt ? "Test…" : "Tester"}
              </Button>
              <Button type="button" variant="ghost" size="sm" onClick={() => void handleClearFt()}>
                <Trash2 className="h-3.5 w-3.5" />
              </Button>
            </div>
          ) : (
            <Badge>Optionnel</Badge>
          )}
        </div>
        {ftTestResult ? (
          <p className={`text-[11px] ${ftTestResult.ok ? "text-ok" : "text-err"}`}>
            {ftTestResult.detail}
          </p>
        ) : null}
        <p className="text-[11px] leading-relaxed text-ink-muted">
          Compte gratuit sur{" "}
          <a
            href="https://francetravail.io/"
            target="_blank"
            rel="noopener noreferrer"
            className="font-medium text-editorial underline"
          >
            francetravail.io ↗
          </a>{" "}
          : crée une application et abonne-toi aux APIs gratuites{" "}
          <span className="font-medium text-ink">Offres d&apos;emploi v2</span> et{" "}
          <span className="font-medium text-ink">La Bonne Boîte v2</span>.
        </p>
        <div className="grid gap-2.5 sm:grid-cols-2">
          <input
            type="text"
            value={ftClientId}
            onChange={(e) => setFtClientId(e.target.value)}
            placeholder={
              settings.has_ft_credentials ? "Nouveau Client ID (laisser vide pour garder)" : "Client ID France Travail"
            }
            className="rounded border border-hairline bg-surface px-2.5 py-1.5 font-mono text-xs text-ink"
          />
          <input
            type="password"
            value={ftClientSecret}
            onChange={(e) => setFtClientSecret(e.target.value)}
            placeholder={
              settings.has_ft_credentials ? "Nouveau Client Secret" : "Client Secret France Travail"
            }
            className="rounded border border-hairline bg-surface px-2.5 py-1.5 font-mono text-xs text-ink"
          />
          <input
            type="password"
            value={lbaApiKey}
            onChange={(e) => setLbaApiKey(e.target.value)}
            placeholder={
              settings.has_lba_api_key
                ? "Clé La Bonne Alternance configurée (laisser vide pour garder)"
                : "Clé API La Bonne Alternance (optionnel)"
            }
            className="rounded border border-hairline bg-surface px-2.5 py-1.5 font-mono text-xs text-ink"
          />
          <input
            type="url"
            value={cspIndexUrl}
            onChange={(e) => setCspIndexUrl(e.target.value)}
            placeholder="URL micro-index Fonction Publique DGAFP (.json.gz, optionnel)"
            className="rounded border border-hairline bg-surface px-2.5 py-1.5 font-mono text-xs text-ink"
          />
        </div>
      </div>

      <RuntimeAiSettingsSection
        presets={presets}
        aiPreset={aiPreset}
        aiEnabled={aiEnabled}
        aiOnRadar={aiOnRadar}
        aiProvider={aiProvider}
        aiModel={aiModel}
        aiBaseUrl={aiBaseUrl}
        ollamaUrl={ollamaUrl}
        aiApiKey={aiApiKey}
        hasAiApiKey={settings.has_ai_api_key}
        saving={saving}
        testingAi={testingAi}
        aiTestResult={aiTestResult}
        onChangePresetState={(patch) => {
          if (patch.aiPreset !== undefined) setAiPreset(patch.aiPreset);
          if (patch.aiEnabled !== undefined) setAiEnabled(patch.aiEnabled);
          if (patch.aiOnRadar !== undefined) setAiOnRadar(patch.aiOnRadar);
          if (patch.aiProvider !== undefined) setAiProvider(patch.aiProvider);
          if (patch.aiModel !== undefined) setAiModel(patch.aiModel);
          if (patch.aiBaseUrl !== undefined) setAiBaseUrl(patch.aiBaseUrl);
          if (patch.ollamaUrl !== undefined) setOllamaUrl(patch.ollamaUrl);
          if (patch.aiApiKey !== undefined) setAiApiKey(patch.aiApiKey);
          setAiTestResult(null);
        }}
        onTestAi={() => void handleTestAi()}
        onClearAiKey={() => void handleClearAiKey()}
      />

      <div className="flex justify-end">
        <Button type="submit" variant="primary" size="sm" disabled={saving}>
          <Save className="h-3.5 w-3.5" />
          {saving ? "Enregistrement…" : "Enregistrer les réglages"}
        </Button>
      </div>
    </form>
  );
}
