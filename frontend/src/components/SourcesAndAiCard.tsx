import { Cpu, Globe } from "lucide-react";
import type { AiStatusResponse, SourcePluginStatus } from "../lib/types";
import { Badge } from "./UiPrimitives";

const AI_PROVIDER_LABELS: Record<string, string> = {
  none: "IA directe",
  ollama: "IA locale (Ollama)",
  openai_compat: "IA cloud",
  anthropic: "IA Claude",
};

function inactiveCredentialsHint(src: SourcePluginStatus): string {
  if (src.id === "francetravail") {
    return "Configure tes identifiants dans la carte « Clés France Travail » juste à côté.";
  }
  if (src.id === "lba") {
    return "Optionnel (variable LBA_API_KEY dans .env) : clé gratuite sur api.apprentissage.beta.gouv.fr.";
  }
  return src.legal_notice;
}

export function SourcesAndAiCard({
  sources,
  aiState,
}: {
  sources: SourcePluginStatus[];
  aiState: AiStatusResponse | null;
}) {
  const providerLabel = AI_PROVIDER_LABELS[aiState?.provider || "none"] || "IA directe";
  return (
    <section className="rounded-md border border-hairline bg-surface p-4 space-y-3">
      <div className="flex items-center justify-between">
        <h2 className="font-editorial text-lg font-medium text-ink">Sources &amp; IA</h2>
        <Globe className="h-4 w-4 text-ink-muted" />
      </div>
      <ul className="space-y-2 text-xs">
        {sources.map((src) => (
          <li
            key={src.id}
            className="rounded border border-hairline bg-canvas px-2.5 py-2 space-y-1"
          >
            <div className="flex items-start justify-between gap-2">
              <span className="font-medium leading-snug text-ink">{src.label}</span>
              <span className="shrink-0">
                <Badge tone={src.enabled ? "ok" : "neutral"}>
                  {src.enabled ? "Active" : src.requires_credentials ? "Clé requise" : "Inactive"}
                </Badge>
              </span>
            </div>
            <p className="text-[11px] text-ink-muted">
              {src.requires_credentials && !src.enabled
                ? inactiveCredentialsHint(src)
                : src.legal_notice}
            </p>
          </li>
        ))}
      </ul>
      {aiState ? (
        <div className="border-t border-hairline pt-2.5 space-y-1 text-xs">
          <div className="flex items-center justify-between gap-2">
            <span className="inline-flex items-center gap-1.5 text-ink-secondary">
              <Cpu className="h-3.5 w-3.5" />
              {providerLabel}
            </span>
            <Badge tone={aiState.enabled ? "ok" : "neutral"}>
              {aiState.enabled ? aiState.model || "Active" : "Désactivée"}
            </Badge>
          </div>
          <p className="text-[11px] text-ink-muted">
            {aiState.enabled
              ? "Reformulation stylistique active sans invention de faits."
              : "Désactivée par défaut : tes lettres automatiques restent 100 % factuelles et gratuites."}
          </p>
        </div>
      ) : null}
    </section>
  );
}
