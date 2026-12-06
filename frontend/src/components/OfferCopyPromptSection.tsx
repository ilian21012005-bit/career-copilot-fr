import { Check, ClipboardCopy, ExternalLink } from "lucide-react";
import type { OfferCopyPromptResponse } from "../lib/types";
import { Badge, Button } from "./UiPrimitives";

export function OfferCopyPromptSection({
  copyPrompt,
  copiedPrompt,
  activeCvName,
  error,
  onRetry,
  onCopyPrompt,
  onQuickChatClick,
}: {
  copyPrompt: OfferCopyPromptResponse | null;
  copiedPrompt: boolean;
  activeCvName?: string;
  error?: string;
  onRetry?: () => void;
  onCopyPrompt: () => void;
  onQuickChatClick: (label: string, prefills: boolean) => void;
}) {
  return (
    <section className="rounded-md border border-hairline bg-canvas p-4 space-y-2.5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="text-sm font-semibold text-ink">
          2. Adapter avec ton IA (ChatGPT / Claude / Gemini)
        </span>
        <Badge tone="neutral">0 € · sans clé</Badge>
      </div>
      <p className="text-xs text-ink-secondary">
        Copie l&apos;offre nettoyée + une consigne courte, puis colle-la dans ton chat habituel en
        glissant ton CV PDF{activeCvName ? ` (« ${activeCvName} »)` : ""}.
      </p>
      {error ? (
        <div className="flex flex-wrap items-center justify-between gap-2 rounded border border-warn/40 bg-surface px-2.5 py-1.5 text-xs text-warn">
          <span>{error}</span>
          {onRetry ? (
            <button
              type="button"
              onClick={onRetry}
              className="font-medium underline cursor-pointer hover:opacity-80"
            >
              Réessayer
            </button>
          ) : null}
        </div>
      ) : null}
      <div className="flex flex-wrap items-center gap-2">
        <Button variant="primary" size="sm" disabled={!copyPrompt} onClick={onCopyPrompt}>
          {copiedPrompt ? <Check className="h-3.5 w-3.5" /> : <ClipboardCopy className="h-3.5 w-3.5" />}
          {copiedPrompt ? "Offre copiée !" : "Copier l'offre + prompt IA"}
        </Button>
        {copyPrompt?.quick_links.map((link) => (
          <a
            key={link.id}
            href={link.url}
            target="_blank"
            rel="noopener noreferrer"
            onClick={() => onQuickChatClick(link.label, link.prefills)}
            className="inline-flex items-center gap-1 rounded-md border border-hairline bg-surface px-2.5 py-1.5 text-xs font-medium text-ink hover:bg-subtle"
          >
            {link.label}
            <ExternalLink className="h-3 w-3 text-ink-muted" />
          </a>
        ))}
      </div>
      {copyPrompt ? (
        <details className="rounded border border-hairline bg-surface p-2 text-xs">
          <summary className="cursor-pointer font-medium text-ink-secondary">
            Voir le texte copié
          </summary>
          <pre className="mt-2 max-h-40 overflow-y-auto whitespace-pre-wrap font-sans text-[11px] text-ink-secondary">
            {copyPrompt.prompt}
          </pre>
        </details>
      ) : null}
    </section>
  );
}
