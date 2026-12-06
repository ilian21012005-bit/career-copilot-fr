import { CalendarClock, Check, Copy, Mail } from "lucide-react";
import type { FollowupCandidate } from "../lib/types";
import { Badge, Button } from "./UiPrimitives";

export function FollowupsSidebar({
  followups,
  onOpenOffer,
  onCopyFollowup,
  onAckFollowup,
}: {
  followups: FollowupCandidate[];
  onOpenOffer: (id: string) => void;
  onCopyFollowup: (item: FollowupCandidate) => void;
  onAckFollowup: (item: FollowupCandidate) => void;
}) {
  return (
    <aside className="space-y-3">
      <div className="flex items-center justify-between">
        <h2 className="font-editorial text-xl font-medium text-ink">File de relances</h2>
        <CalendarClock className="h-4 w-4 text-ink-muted" />
      </div>
      {followups.length === 0 ? (
        <div className="rounded-md border border-hairline bg-surface p-4 text-xs text-ink-secondary">
          Aucune relance planifiée pour le moment.
        </div>
      ) : (
        <div className="space-y-2.5">
          {followups.map((item) => (
            <article
              key={`${item.offer_id}-${item.applied_at}`}
              className="rounded-md border border-hairline bg-surface p-3.5 text-xs space-y-2"
            >
              <div className="flex items-start justify-between gap-2">
                {item.offer_id ? (
                  <button
                    type="button"
                    onClick={() => onOpenOffer(item.offer_id)}
                    className="min-w-0 flex-1 text-left cursor-pointer group"
                  >
                    <p className="font-medium text-ink group-hover:text-editorial">
                      {item.company}
                    </p>
                    <p className="mt-0.5 text-ink-secondary">{item.title}</p>
                  </button>
                ) : (
                  <div className="min-w-0 flex-1">
                    <p className="font-medium text-ink">{item.company}</p>
                    <p className="mt-0.5 text-ink-secondary">{item.title}</p>
                  </div>
                )}
                <Badge tone={item.is_due ? "accent" : "neutral"} mono>
                  J+{item.days_since_application}
                </Badge>
              </div>
              <div className="flex gap-1.5">
                <Button
                  variant="secondary"
                  size="sm"
                  className="flex-1"
                  onClick={() => onCopyFollowup(item)}
                >
                  <Copy className="h-3.5 w-3.5" />
                  Copier relance
                </Button>
                <a
                  href={`mailto:?subject=${encodeURIComponent(`Relance candidature – ${item.title} – ${item.company}`)}&body=${encodeURIComponent(`Bonjour,\n\nJe me permets de revenir vers vous suite à ma candidature du ${item.applied_date} pour le poste « ${item.title} » chez ${item.company}.\nJe reste très motivé(e) pour échanger sur ce poste et disponible selon vos disponibilités.\n\nBien cordialement,`)}`}
                  className="inline-flex items-center justify-center rounded-md border border-hairline bg-surface px-2 py-1 text-ink-secondary hover:bg-canvas hover:text-ink"
                  title="Ouvrir un brouillon d'email de relance"
                >
                  <Mail className="h-3.5 w-3.5" />
                </a>
                {item.offer_id ? (
                  <Button
                    variant="ghost"
                    size="sm"
                    title="Marquer cette relance comme effectuée"
                    onClick={() => onAckFollowup(item)}
                  >
                    <Check className="h-3.5 w-3.5" />
                    Faite
                  </Button>
                ) : null}
              </div>
            </article>
          ))}
        </div>
      )}
    </aside>
  );
}
