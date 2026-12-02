import { useCallback, useEffect, useId, useRef, useState } from "react";
import { Check, ClipboardCopy, ExternalLink, Sparkles, Wand2, X } from "lucide-react";
import { api } from "../lib/api";
import type {
  AiBridgeApplyResponse,
  AiBridgePromptResponse,
  AiEnhanceResponse,
  AiPresetSpec,
  AiStatusResponse,
} from "../lib/types";
import { Badge, Button } from "./UiPrimitives";

interface OfferAiAssistantModalProps {
  offerId: string;
  selectedTpl: string;
  onApplied: (res: { letter: string; message: string }) => void;
  onNotify: (msg: { tone: "ok" | "err"; text: string }) => void;
  onClose: () => void;
}

export function OfferAiAssistantModal({
  offerId,
  selectedTpl,
  onApplied,
  onNotify,
  onClose,
}: OfferAiAssistantModalProps) {
  const titleId = useId();
  const replyRef = useRef<HTMLTextAreaElement | null>(null);
  const [bridge, setBridge] = useState<AiBridgePromptResponse | null>(null);
  const [bridgeError, setBridgeError] = useState("");
  const [copied, setCopied] = useState(false);
  const [rawReply, setRawReply] = useState("");
  const [applyingBridge, setApplyingBridge] = useState(false);

  const [aiStatus, setAiStatus] = useState<AiStatusResponse | null>(null);
  const [presets, setPresets] = useState<AiPresetSpec[]>([]);
  const [selectedPresetId, setSelectedPresetId] = useState("gemini_free");
  const [quickKey, setQuickKey] = useState("");
  const [quickBaseUrl, setQuickBaseUrl] = useState("");
  const [activating, setActivating] = useState(false);
  const [enhancing, setEnhancing] = useState(false);
  const [directError, setDirectError] = useState("");
  const [warnings, setWarnings] = useState<string[]>([]);

  const loadInitial = useCallback(async () => {
    setBridgeError("");
    const [promptRes, statusRes, presetsRes] = await Promise.allSettled([
      api.getAiBridgePrompt(offerId),
      api.getAiStatus(),
      api.getAiPresets(),
    ]);
    if (promptRes.status === "fulfilled") {
      setBridge(promptRes.value);
    } else {
      setBridgeError(
        promptRes.reason instanceof Error
          ? promptRes.reason.message
          : "Impossible de préparer le message.",
      );
    }
    if (statusRes.status === "fulfilled") {
      setAiStatus(statusRes.value);
    }
    if (presetsRes.status === "fulfilled") {
      setPresets(presetsRes.value.presets);
      const hasGemini = presetsRes.value.presets.some((p) => p.id === "gemini_free");
      if (!hasGemini && presetsRes.value.presets.length > 0) {
        setSelectedPresetId(presetsRes.value.presets[0].id);
      }
    }
  }, [offerId]);

  useEffect(() => {
    void loadInitial();
  }, [loadInitial]);

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [onClose]);

  async function handleCopyPrompt() {
    if (!bridge) return;
    try {
      await navigator.clipboard.writeText(bridge.prompt);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 2200);
    } catch {
      onNotify({
        tone: "err",
        text: "Copie automatique bloquée : ouvre « Voir le message copié » et sélectionne le texte.",
      });
    }
  }

  async function handleApplyBridge() {
    if (!rawReply.trim()) {
      setBridgeError("Colle d'abord la réponse obtenue dans ton assistant IA.");
      return;
    }
    setApplyingBridge(true);
    setBridgeError("");
    setWarnings([]);
    try {
      const res: AiBridgeApplyResponse = await api.applyAiBridgeReply(
        offerId,
        rawReply,
        selectedTpl,
      );
      setWarnings(res.warnings);
      const warnSuffix =
        res.warnings.length > 0 ? ` (${res.warnings.length} point(s) à relire)` : "";
      const readyLabel = res.cv_updated
        ? "CV et lettre personnalisés et PDF recompilés localement"
        : res.pdf_ready
          ? "Lettre nettoyée et PDF recompilé localement"
          : "Lettre nettoyée et enregistrée";
      onApplied({
        letter: res.letter,
        message: `${readyLabel}${warnSuffix}.`,
      });
    } catch (e) {
      setBridgeError(e instanceof Error ? e.message : "Erreur lors du nettoyage de la lettre.");
    } finally {
      setApplyingBridge(false);
    }
  }

  async function handleEnhanceDirect() {
    setEnhancing(true);
    setDirectError("");
    setWarnings([]);
    try {
      const res: AiEnhanceResponse = await api.enhanceOfferWithAi(offerId, selectedTpl);
      if (!res.ok) {
        setDirectError(res.detail || "L'assistant automatique n'a pas pu répondre.");
        return;
      }
      setWarnings(res.warnings);
      onApplied({
        letter: res.letter,
        message: `CV & lettre améliorés automatiquement (${res.model_used || "IA"}) et PDF mis à jour.`,
      });
    } catch (e) {
      setDirectError(e instanceof Error ? e.message : "Erreur lors de l'appel automatique.");
    } finally {
      setEnhancing(false);
    }
  }

  const activePreset =
    presets.find((p) => p.id === selectedPresetId) || presets[0] || null;
  const needsApiKey = activePreset ? activePreset.provider !== "ollama" : true;
  const needsCustomBaseUrl = Boolean(
    activePreset && activePreset.provider === "openai_compat" && !activePreset.base_url,
  );

  async function handleActivatePreset() {
    if (!activePreset) return;
    if (needsApiKey && !quickKey.trim()) {
      setDirectError("Colle ta clé avant de tester la connexion.");
      return;
    }
    if (needsCustomBaseUrl && !quickBaseUrl.trim()) {
      setDirectError("Renseigne l'URL HTTPS de ton compte avant d'activer ce fournisseur.");
      return;
    }
    setActivating(true);
    setDirectError("");
    try {
      const isOllama = activePreset.provider === "ollama";
      await api.updateRuntimeSettings({
        ai_enabled: true,
        ai_preset: activePreset.id,
        ai_provider: activePreset.provider as "none" | "ollama" | "openai_compat" | "anthropic",
        ai_base_url: isOllama ? "" : needsCustomBaseUrl ? quickBaseUrl.trim() : activePreset.base_url,
        ...(isOllama && activePreset.base_url ? { ollama_url: activePreset.base_url } : {}),
        ai_model: activePreset.default_model,
        ai_api_key: quickKey.trim() || undefined,
      });
      const testRes = await api.testAiConnection();
      if (!testRes.ok) {
        setDirectError(testRes.detail);
        return;
      }
      setQuickKey("");
      const updated = await api.getAiStatus();
      setAiStatus(updated);
      onNotify({ tone: "ok", text: `Assistant IA activé : ${testRes.detail}` });
    } catch (e) {
      setDirectError(e instanceof Error ? e.message : "Échec de l'activation.");
    } finally {
      setActivating(false);
    }
  }

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-3 sm:p-6"
      role="presentation"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        className="w-full max-w-2xl max-h-[90vh] overflow-y-auto rounded-lg border border-hairline bg-surface p-4 sm:p-6 shadow-xl space-y-4"
      >
        <div className="flex items-start justify-between gap-3 border-b border-hairline pb-3">
          <div>
            <h2 id={titleId} className="font-editorial text-xl font-medium text-ink">
              Améliorer CV &amp; lettre avec une IA
            </h2>
            <p className="text-xs text-ink-secondary">
              Données personnelles protégées : nom, email, téléphone et liens masqués
              automatiquement.
            </p>
          </div>
          <Button variant="ghost" size="sm" onClick={onClose} aria-label="Fermer">
            <X className="h-4 w-4" />
          </Button>
        </div>

        {/* Carte 1 : Pont zero-API universel */}
        <section className="rounded-md border border-hairline bg-canvas p-4 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="text-sm font-semibold text-ink">
              1. Avec ton IA habituelle (0 €, sans clé)
            </h3>
            <Badge tone="ok">Recommandé</Badge>
          </div>
          <p className="text-xs text-ink-secondary">
            Copie le message sécurisé, colle-le dans ton assistant préféré (Ctrl+V), puis
            rapatrie sa réponse ci-dessous.
          </p>

          {bridge?.masked_fields.length ? (
            <p className="text-[11px] text-ink-muted">
              Éléments masqués : {bridge.masked_fields.join(", ")}.
            </p>
          ) : null}

          <div className="flex flex-wrap items-center gap-2">
            <Button
              variant="primary"
              size="sm"
              disabled={!bridge}
              onClick={() => void handleCopyPrompt()}
            >
              {copied ? <Check className="h-3.5 w-3.5" /> : <ClipboardCopy className="h-3.5 w-3.5" />}
              {copied ? "Message copié" : "Copier le message prêt à coller"}
            </Button>
            {bridge?.quick_links.map((link) => (
              <a
                key={link.id}
                href={link.url}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-center gap-1 rounded-md border border-hairline bg-surface px-2.5 py-1.5 text-xs font-medium text-ink hover:bg-subtle"
              >
                {link.label}
                <ExternalLink className="h-3 w-3 text-ink-muted" />
              </a>
            ))}
          </div>

          {bridge ? (
            <details className="rounded border border-hairline bg-surface p-2 text-xs">
              <summary className="cursor-pointer font-medium text-ink-secondary">
                Voir le message copié
              </summary>
              <pre className="mt-2 max-h-40 overflow-y-auto whitespace-pre-wrap font-sans text-[11px] text-ink-secondary">
                {bridge.prompt}
              </pre>
            </details>
          ) : null}

          <div className="space-y-1.5">
            <label htmlFor="ai-bridge-reply" className="block text-xs font-medium text-ink">
              Colle la réponse de l&apos;IA ici (même brute)
            </label>
            <textarea
              id="ai-bridge-reply"
              ref={replyRef}
              rows={5}
              value={rawReply}
              onChange={(e) => setRawReply(e.target.value)}
              placeholder="Colle ici la réponse avec balises (<<<CV_TITRE>>> / <<<LETTRE>>>), JSON ou lettre seule..."
              className="w-full rounded-md border border-hairline bg-surface p-2.5 text-xs leading-relaxed text-ink focus:border-editorial focus:outline-none"
            />
          </div>

          {bridgeError ? <p className="text-xs text-err">{bridgeError}</p> : null}

          <Button
            variant="primary"
            size="sm"
            disabled={applyingBridge || !rawReply.trim()}
            onClick={() => void handleApplyBridge()}
          >
            <Wand2 className="h-3.5 w-3.5" />
            {applyingBridge ? "Mise en page..." : "Nettoyer & Mettre en PDF"}
          </Button>
        </section>

        {/* Carte 2 : IA directe en 1 clic */}
        <section className="rounded-md border border-hairline bg-canvas p-4 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="text-sm font-semibold text-ink">
              2. Amélioration directe en 1 clic dans l&apos;application
            </h3>
            <Badge tone={aiStatus?.enabled ? "ok" : "neutral"}>
              {aiStatus?.enabled ? aiStatus.model || "Activée" : "Optionnelle"}
            </Badge>
          </div>

          {aiStatus?.enabled ? (
            <div className="space-y-2">
              <p className="text-xs text-ink-secondary">
                Assistant actif ({aiStatus.provider} · {aiStatus.model}). Tes données
                personnelles restent masquées pendant l&apos;envoi.
              </p>
              <Button
                variant="secondary"
                size="sm"
                disabled={enhancing}
                onClick={() => void handleEnhanceDirect()}
              >
                <Sparkles className="h-3.5 w-3.5" />
                {enhancing ? "Rédaction en cours..." : "Améliorer CV & lettre automatiquement"}
              </Button>
            </div>
          ) : (
            <div className="space-y-2.5 text-xs">
              <p className="text-ink-secondary">
                <strong>{activePreset?.label || "Google Gemini — Gratuit sans carte"}</strong> :{" "}
                {activePreset?.cost_note || "Sans carte bancaire sur quota gratuit."}
              </p>
              <ol className="list-decimal pl-4 space-y-1 text-ink-secondary">
                <li>
                  {activePreset?.signup_url ? (
                    <a
                      href={activePreset.signup_url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="inline-flex items-center gap-1 font-medium text-editorial underline"
                    >
                      Créer une clé gratuite ({activePreset.label.split("—")[0].trim()})
                      <ExternalLink className="h-3 w-3" />
                    </a>
                  ) : (
                    "Vérifie que ton service local est démarré."
                  )}
                </li>
                {needsApiKey ? <li>Colle ta clé ci-dessous (stockée en local uniquement).</li> : null}
                <li>Clique sur « Tester et activer ».</li>
              </ol>

              {needsApiKey ? (
                <input
                  type="password"
                  value={quickKey}
                  onChange={(e) => setQuickKey(e.target.value)}
                  placeholder="Colle ta clé secrète ici..."
                  aria-label="Clé API du fournisseur IA"
                  className="w-full rounded-md border border-hairline bg-surface px-2.5 py-1.5 text-xs text-ink"
                />
              ) : null}
              {needsCustomBaseUrl ? (
                <input
                  type="url"
                  value={quickBaseUrl}
                  onChange={(e) => setQuickBaseUrl(e.target.value)}
                  placeholder="https://api.cloudflare.com/client/v4/accounts/<ACCOUNT_ID>/ai/v1"
                  aria-label="URL de base HTTPS du fournisseur IA"
                  className="w-full rounded-md border border-hairline bg-surface px-2.5 py-1.5 font-mono text-xs text-ink"
                />
              ) : null}

              <div className="flex flex-wrap items-center gap-2">
                <Button
                  variant="secondary"
                  size="sm"
                  disabled={activating}
                  onClick={() => void handleActivatePreset()}
                >
                  {activating ? "Test en cours..." : "Tester et activer"}
                </Button>
              </div>

              {presets.length > 1 ? (
                <details className="rounded border border-hairline bg-surface p-2">
                  <summary className="cursor-pointer font-medium text-ink-secondary">
                    Autres fournisseurs (Gratuit &amp; Payant)
                  </summary>
                  <div className="mt-2 space-y-1.5">
                    <select
                      aria-label="Choisir un fournisseur IA"
                      value={selectedPresetId}
                      onChange={(e) => setSelectedPresetId(e.target.value)}
                      className="w-full rounded border border-hairline bg-canvas px-2 py-1.5 text-xs text-ink"
                    >
                      {presets.map((p) => (
                        <option key={p.id} value={p.id}>
                          {p.label}
                        </option>
                      ))}
                    </select>
                    {activePreset?.privacy_note ? (
                      <p className="text-[11px] text-ink-muted">{activePreset.privacy_note}</p>
                    ) : null}
                  </div>
                </details>
              ) : null}
            </div>
          )}

          {directError ? (
            <div className="rounded border border-hairline bg-surface p-2.5 space-y-1.5">
              <p className="text-xs text-err">{directError}</p>
              <Button
                variant="ghost"
                size="sm"
                onClick={() => replyRef.current?.focus()}
              >
                Utiliser l&apos;option gratuite ci-dessus
              </Button>
            </div>
          ) : null}
        </section>

        {warnings.length > 0 ? (
          <div className="rounded border border-hairline bg-canvas p-2.5 text-xs text-warn space-y-1">
            {warnings.map((w, idx) => (
              <p key={idx}>• {w}</p>
            ))}
          </div>
        ) : null}
      </div>
    </div>
  );
}
