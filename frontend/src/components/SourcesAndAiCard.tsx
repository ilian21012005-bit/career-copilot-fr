import { Cpu, Globe } from "lucide-react";
import type { AiStatusResponse, SourcePluginStatus } from "../lib/types";
import { Badge } from "./UiPrimitives";

function inactiveCredentialsHint(src: SourcePluginStatus): string {
  if (src.id === "francetravail") {
    return "Configure tes identifiants dans la carte « Clés France Travail » juste à côté.";
  }
  if (src.id === "lba") {
    return "Optionnel : ajoute une clé gratuite LBA_API_KEY (api.apprentissage.beta.gouv.fr) dans ton .env local.";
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
  return (
    <section className="rounded-md border border-hairline bg-surface p-4 space-y-3">
      <div className="flex items-center justify-between">
        <h2 className="font-editorial text-lg font-medium text-ink">Sources & IA</h2>
        <Globe className="h-4 w-4 text-ink-muted" />
      </div>
      <ul className="space-y-2 text-xs">
        {sources.map((src) => (
          <li
            key={src.id}
            className="rounded border border-hairline bg-canvas px-2.5 py-2 space-y-1"
          >
            <div className="flex items-center justify-between gap-2">
              <span className="truncate font-medium text-ink">{src.label}</span>
              <Badge tone={src.enabled ? "ok" : "neutral"}>
                {src.enabled ? "Active" : src.requires_credentials ? "Clé requise" : "Inactive"}
              </Badge>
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
          <div className="flex items-center justify-between">
            <span className="inline-flex items-center gap-1.5 text-ink-secondary">
              <Cpu className="h-3.5 w-3.5" />
              IA ({aiState.provider})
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
