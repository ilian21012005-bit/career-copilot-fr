import { useState } from "react";
import { Check, CheckCircle2, ClipboardCopy, Cpu, ExternalLink } from "lucide-react";
import type { AiPresetSpec, AiTestResponse } from "../lib/types";
import { Button } from "./UiPrimitives";

type AiProvider = "none" | "ollama" | "openai_compat" | "anthropic";

const MCP_SNIPPET = JSON.stringify(
  {
    mcpServers: {
      "career-copilot": {
        command: "career-copilot-mcp",
        args: [],
      },
    },
  },
  null,
  2,
);

export interface RuntimeAiSettingsSectionProps {
  presets: AiPresetSpec[];
  aiPreset: string;
  aiEnabled: boolean;
  aiOnRadar: boolean;
  aiProvider: AiProvider;
  aiModel: string;
  aiBaseUrl: string;
  ollamaUrl: string;
  aiApiKey: string;
  hasAiApiKey: boolean;
  commercialSafe: boolean;
  saving: boolean;
  testingAi: boolean;
  aiTestResult: AiTestResponse | null;
  onChangePresetState: (patch: {
    aiPreset?: string;
    aiEnabled?: boolean;
    aiOnRadar?: boolean;
    aiProvider?: AiProvider;
    aiModel?: string;
    aiBaseUrl?: string;
    ollamaUrl?: string;
    aiApiKey?: string;
    commercialSafe?: boolean;
  }) => void;
  onTestAi: () => void;
  onClearAiKey: () => void;
}

export function RuntimeAiSettingsSection({
  presets,
  aiPreset,
  aiEnabled,
  aiOnRadar,
  aiProvider,
  aiModel,
  aiBaseUrl,
  ollamaUrl,
  aiApiKey,
  hasAiApiKey,
  commercialSafe,
  saving,
  testingAi,
  aiTestResult,
  onChangePresetState,
  onTestAi,
  onClearAiKey,
}: RuntimeAiSettingsSectionProps) {
  const [copiedMcp, setCopiedMcp] = useState(false);

  const matchedPreset = presets.find((p) => p.id === aiPreset) || null;
  const selectValue = matchedPreset
    ? matchedPreset.id
    : aiPreset === "custom" || aiProvider !== "none"
      ? "custom"
      : "";

  const handleSelectChange = (val: string) => {
    if (!val) {
      onChangePresetState({ aiPreset: "", aiProvider: "none", aiEnabled: false });
      return;
    }
    if (val === "custom") {
      onChangePresetState({
        aiPreset: "custom",
        aiProvider: aiProvider === "none" ? "openai_compat" : aiProvider,
        aiEnabled: true,
      });
      return;
    }
    const found = presets.find((p) => p.id === val);
    if (!found) return;
    onChangePresetState({
      aiPreset: found.id,
      aiProvider: found.provider as AiProvider,
      aiBaseUrl: found.provider === "ollama" ? "" : found.base_url,
      ...(found.provider === "ollama" && found.base_url ? { ollamaUrl: found.base_url } : {}),
      aiModel: found.default_model,
      aiEnabled: true,
    });
  };

  async function handleCopyMcp() {
    try {
      await navigator.clipboard.writeText(MCP_SNIPPET);
      setCopiedMcp(true);
      window.setTimeout(() => setCopiedMcp(false), 2000);
    } catch {
      setCopiedMcp(false);
    }
  }

  return (
    <div className="space-y-3 rounded-md border border-hairline bg-canvas p-3.5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="inline-flex items-center gap-1.5 text-sm font-medium text-ink">
          <Cpu className="h-4 w-4 text-editorial" />
          IA optionnelle &amp; Conformité
        </span>
        <div className="flex items-center gap-1.5">
          {aiProvider !== "none" ? (
            <Button
              type="button"
              variant="secondary"
              size="sm"
              disabled={testingAi || saving}
              onClick={onTestAi}
            >
              <CheckCircle2 className="h-3.5 w-3.5" />
              {testingAi ? "Test…" : "Tester la connexion IA"}
            </Button>
          ) : null}
          {hasAiApiKey ? (
            <Button type="button" variant="ghost" size="sm" onClick={onClearAiKey}>
              Effacer clé IA
            </Button>
          ) : null}
        </div>
      </div>

      <div className="grid gap-2.5 sm:grid-cols-2">
        <select
          aria-label="Fournisseur IA"
          value={selectValue}
          onChange={(e) => handleSelectChange(e.target.value)}
          className="rounded border border-hairline bg-surface px-2.5 py-1.5 text-xs text-ink"
        >
          <option value="">Désactivée (100 % locale, sans IA)</option>
          {presets.map((p) => (
            <option
              key={p.id}
              value={p.id}
              disabled={commercialSafe && !p.commercial_allowed}
            >
              {p.label}
              {commercialSafe && !p.commercial_allowed ? " (non commercial)" : ""}
            </option>
          ))}
          <option value="custom">Personnalisé (fournisseur manuel)</option>
        </select>

        {aiProvider === "openai_compat" || aiProvider === "anthropic" ? (
          <input
            type="password"
            value={aiApiKey}
            onChange={(e) => onChangePresetState({ aiApiKey: e.target.value })}
            placeholder={
              hasAiApiKey ? "Clé IA enregistrée (vide = inchangée)" : "Clé API IA (stockée en local)"
            }
            className="rounded border border-hairline bg-surface px-2.5 py-1.5 font-mono text-xs text-ink"
          />
        ) : null}
      </div>

      {matchedPreset ? (
        <div className="rounded border border-hairline bg-surface px-2.5 py-2 text-[11px] text-ink-secondary space-y-1">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span>{matchedPreset.cost_note}</span>
            {matchedPreset.signup_url ? (
              <a
                href={matchedPreset.signup_url}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-center gap-1 font-medium text-editorial underline"
              >
                Créer ou gérer la clé
                <ExternalLink className="h-3 w-3" />
              </a>
            ) : null}
          </div>
          <p className="text-ink-muted">{matchedPreset.privacy_note}</p>
          {aiModel ? (
            <p className="font-mono text-[10px] text-ink">Modèle actif : {aiModel}</p>
          ) : null}
        </div>
      ) : null}

      {aiTestResult ? (
        <div className="space-y-1.5 rounded border border-hairline bg-surface p-2 text-[11px]">
          <p className={aiTestResult.ok ? "text-ok font-medium" : "text-err font-medium"}>
            {aiTestResult.detail}
          </p>
          {aiTestResult.models.length > 0 ? (
            <div className="flex flex-wrap items-center gap-1">
              <span className="text-ink-muted">Modèles disponibles :</span>
              {aiTestResult.models.slice(0, 12).map((m) => (
                <button
                  key={m}
                  type="button"
                  onClick={() => onChangePresetState({ aiModel: m })}
                  className={`rounded border px-1.5 py-0.5 font-mono text-[10px] ${
                    aiModel === m
                      ? "border-editorial bg-subtle text-editorial font-semibold"
                      : "border-hairline bg-canvas text-ink-secondary hover:bg-subtle"
                  }`}
                >
                  {m}
                </button>
              ))}
            </div>
          ) : null}
        </div>
      ) : null}

      <div className="flex flex-col gap-1.5 text-xs text-ink-secondary">
        {selectValue !== "" ? (
          <>
            <label className="flex items-center gap-2 cursor-pointer">
              <input
                type="checkbox"
                checked={aiEnabled}
                onChange={(e) => onChangePresetState({ aiEnabled: e.target.checked })}
              />
              Activer l&apos;aide rédactionnelle IA
            </label>
            <label className="flex items-center gap-2 cursor-pointer">
              <input
                type="checkbox"
                checked={aiOnRadar}
                onChange={(e) => onChangePresetState({ aiOnRadar: e.target.checked })}
              />
              Utiliser aussi l&apos;IA lors de la veille automatique (consomme le quota)
            </label>
          </>
        ) : null}
      </div>

      <details className="rounded border border-hairline bg-surface px-2.5 py-2 text-xs">
        <summary className="cursor-pointer font-medium text-ink-secondary">
          Paramètres avancés (URL, modèle &amp; conformité)
        </summary>
        <div className="mt-2.5 grid gap-2 sm:grid-cols-2">
          <select
            aria-label="Protocole fournisseur"
            value={aiProvider}
            onChange={(e) => onChangePresetState({ aiProvider: e.target.value as AiProvider })}
            className="rounded border border-hairline bg-canvas px-2.5 py-1.5 text-xs text-ink"
          >
            <option value="none">Désactivée</option>
            <option value="ollama">Ollama (local)</option>
            <option value="openai_compat">API compatible OpenAI (HTTPS)</option>
            <option value="anthropic">Anthropic</option>
          </select>
          <input
            type="text"
            value={aiModel}
            onChange={(e) => onChangePresetState({ aiModel: e.target.value })}
            disabled={aiProvider === "none"}
            placeholder="Modèle (ex : mistral-small-latest)"
            className="rounded border border-hairline bg-canvas px-2.5 py-1.5 text-xs text-ink disabled:opacity-50"
          />
          {aiProvider === "ollama" ? (
            <input
              type="url"
              value={ollamaUrl}
              onChange={(e) => onChangePresetState({ ollamaUrl: e.target.value })}
              placeholder="http://127.0.0.1:11434"
              className="sm:col-span-2 rounded border border-hairline bg-canvas px-2.5 py-1.5 font-mono text-xs text-ink"
            />
          ) : null}
          {aiProvider === "openai_compat" || aiProvider === "anthropic" ? (
            <input
              type="url"
              value={aiBaseUrl}
              onChange={(e) => onChangePresetState({ aiBaseUrl: e.target.value })}
              placeholder="URL de base HTTPS (optionnel)"
              className="sm:col-span-2 rounded border border-hairline bg-canvas px-2.5 py-1.5 font-mono text-xs text-ink"
            />
          ) : null}
          <label className="sm:col-span-2 flex items-center gap-2 pt-1 text-xs text-ink-secondary cursor-pointer">
            <input
              type="checkbox"
              checked={commercialSafe}
              onChange={(e) => onChangePresetState({ commercialSafe: e.target.checked })}
            />
            Mode commercial strict (désactive La Bonne Alternance &amp; offres gratuites non-commerciales)
          </label>
        </div>
      </details>

      <details className="rounded border border-hairline bg-surface px-2.5 py-2 text-xs">
        <summary className="cursor-pointer font-medium text-ink-secondary">
          Intégration développeurs (MCP stdio)
        </summary>
        <div className="mt-2 space-y-2">
          <p className="text-[11px] text-ink-muted">
            Permet à Claude Desktop, Cursor ou un agent local de lire tes offres sans exposer
            d&apos;accès réseau.
          </p>
          <pre className="overflow-x-auto rounded border border-hairline bg-canvas p-2 font-mono text-[11px] text-ink">
            {MCP_SNIPPET}
          </pre>
          <Button type="button" variant="secondary" size="sm" onClick={() => void handleCopyMcp()}>
            {copiedMcp ? <Check className="h-3.5 w-3.5" /> : <ClipboardCopy className="h-3.5 w-3.5" />}
            {copiedMcp ? "Configuration copiée" : "Copier la config MCP"}
          </Button>
        </div>
      </details>
    </div>
  );
}
