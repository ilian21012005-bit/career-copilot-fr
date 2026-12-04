import { CheckCircle2, ExternalLink, Sparkles, Star, X } from "lucide-react";
import { formatRelativeAge, formatShortContract, formatSourceLabel, scoreTier } from "./offerFormat";
import type { OfferDetail, OfferStatus } from "../lib/types";
import { Badge, Button, StatusBadge } from "./UiPrimitives";

const STATUS_OPTIONS: { value: OfferStatus; label: string }[] = [
  { value: "new", label: "Nouvelle" },
  { value: "shortlist", label: "Retenue" },
  { value: "prepared", label: "Dossier prêt" },
  { value: "applied", label: "Envoyée" },
  { value: "replied", label: "Réponse reçue" },
  { value: "interview", label: "Entretien" },
  { value: "rejected", label: "Refusée" },
  { value: "ignored", label: "Écartée" },
];

export function OfferDetailHeader({
  offer,
  extUrl,
  busyAction,
  onClose,
  onGoLetter,
  onStatusChange,
  onDeclareApplied,
}: {
  offer: OfferDetail | null;
  extUrl: string | null;
  busyAction: boolean;
  onClose?: () => void;
  onGoLetter: () => void;
  onStatusChange: (status: OfferStatus) => void;
  onDeclareApplied: () => void;
}) {
  const srcMeta = offer ? formatSourceLabel(extUrl || offer.url, offer.apply_mode) : null;
  const tier = offer ? scoreTier(offer.score) : null;
  const age = offer ? formatRelativeAge(offer.first_seen) : "";
  const isShortlisted = offer?.status === "shortlist";

  return (
    <>
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-ink-secondary">
            <span className="font-medium text-ink">{offer?.company || "Entreprise"}</span>
            <span>·</span>
            <span>
              {offer?.city || "France"}
              {offer?.department ? ` (${offer.department})` : ""}
            </span>
            {offer?.distance_km != null ? (
              <>
                <span>·</span>
                <span className={offer.location_status === "out_zone" ? "text-warn font-medium" : ""}>
                  {Math.round(offer.distance_km)} km
                  {offer.location_status === "out_zone" ? " (hors zone)" : ""}
                </span>
              </>
            ) : null}
            {age ? (
              <>
                <span>·</span>
                <span>{age}</span>
              </>
            ) : null}
          </div>
          <h2 className="mt-1 font-editorial text-xl font-medium leading-snug text-ink">
            {offer?.title || "Chargement…"}
          </h2>
          {offer && tier && srcMeta ? (
            <div className="mt-2 flex flex-wrap items-center gap-1.5">
              <Badge tone={tier.tone} mono>
                {tier.label} · {offer.score}
              </Badge>
              <StatusBadge status={offer.status} />
              {offer.contract ? <Badge>{formatShortContract(offer.contract)}</Badge> : null}
              <Badge tone={srcMeta.isDirect ? "ok" : srcMeta.isAggregator ? "warn" : "neutral"}>
                {srcMeta.isDirect ? `Direct · ${srcMeta.label}` : srcMeta.label}
              </Badge>
            </div>
          ) : null}
        </div>
        {onClose ? (
          <Button variant="ghost" size="sm" onClick={onClose} aria-label="Fermer le panneau">
            <X className="h-4 w-4" />
          </Button>
        ) : null}
      </div>

      {offer ? (
        <div className="flex flex-wrap items-center gap-1.5 pt-0.5">
          {extUrl && srcMeta ? (
            <a
              href={extUrl}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex items-center gap-1.5 rounded-md border border-editorial bg-editorial px-2.5 py-1.5 text-xs font-medium text-on-accent hover:opacity-90"
            >
              <ExternalLink className="h-3.5 w-3.5" />
              Postuler sur {srcMeta.label}
            </a>
          ) : (
            <Button variant="primary" size="sm" onClick={onGoLetter}>
              <Sparkles className="h-3.5 w-3.5" />
              Préparer la lettre
            </Button>
          )}
          <Button
            variant={isShortlisted ? "primary" : "secondary"}
            size="sm"
            disabled={busyAction}
            onClick={() => onStatusChange(isShortlisted ? "new" : "shortlist")}
          >
            <Star className="h-3.5 w-3.5" />
            {isShortlisted ? "Retenue" : "Retenir"}
          </Button>
          {offer.status !== "ignored" ? (
            <Button
              variant="ghost"
              size="sm"
              disabled={busyAction}
              onClick={() => onStatusChange("ignored")}
            >
              <X className="h-3.5 w-3.5" />
              Écarter
            </Button>
          ) : null}
          {!["applied", "replied", "interview", "rejected", "ignored"].includes(offer.status) ? (
            <Button
              variant="secondary"
              size="sm"
              disabled={busyAction}
              onClick={onDeclareApplied}
            >
              <CheckCircle2 className="h-3.5 w-3.5" />
              Déclarer envoyée
            </Button>
          ) : null}
          <select
            aria-label="Avancement de l'offre"
            value={offer.status}
            disabled={busyAction}
            onChange={(e) => onStatusChange(e.target.value as OfferStatus)}
            className="ml-auto rounded border border-hairline bg-canvas px-2 py-1 text-xs text-ink-secondary"
          >
            <option value="" disabled>
              Étape…
            </option>
            {STATUS_OPTIONS.map((opt) => (
              <option key={opt.value} value={opt.value}>
                {opt.label}
              </option>
            ))}
          </select>
        </div>
      ) : null}
    </>
  );
}
