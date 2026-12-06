import type { OfferDetail } from "../lib/types";
import { formatRelativeAge, partitionOfferReasons, scoreTier } from "./offerFormat";
import { Badge } from "./UiPrimitives";

export function OfferDetailsBody({ offer }: { offer: OfferDetail }) {
  const tier = scoreTier(offer.score);
  const age = formatRelativeAge(offer.first_seen || offer.posted_at);
  const { positives, warnings } = partitionOfferReasons(offer.reasons);
  const attentionItems = [
    ...warnings,
    ...offer.gaps.map((g) => `Compétence non déclarée : ${g}`),
  ];
  const badgeTone = offer.score <= 20 ? "warn" : positives.length > 0 ? "ok" : "neutral";
  return (
    <>
      <div className="rounded-md border border-hairline bg-canvas p-3 space-y-2">
        <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
          <span className="font-semibold text-ink">
            Explication du tri ({offer.score}/100 · {tier.label})
          </span>
          <div className="flex flex-wrap items-center gap-1.5">
            {offer.distance_km != null ? (
              <Badge tone={offer.location_status === "out_zone" ? "warn" : "ok"} mono>
                {Math.round(offer.distance_km)} km
              </Badge>
            ) : null}
            {age ? <Badge mono>{age}</Badge> : null}
            <Badge tone={badgeTone} mono>
              {positives.length} atout(s) · {attentionItems.length} alerte(s)
            </Badge>
          </div>
        </div>
        <div className="grid gap-3 sm:grid-cols-2">
          <div className="rounded-md border border-hairline bg-surface p-3">
            <p className="text-xs font-semibold uppercase tracking-wide text-ok">
              Signaux favorables
            </p>
            <ul className="mt-1.5 list-disc space-y-1 pl-4 text-xs text-ink-secondary">
              {(positives.length > 0
                ? positives
                : ["Peu de signaux favorables détectés — consulte les points de vigilance."]
              ).map((r, idx) => (
                <li key={idx}>{r}</li>
              ))}
            </ul>
          </div>
          <div className="rounded-md border border-hairline bg-surface p-3">
            <p className="text-xs font-semibold uppercase tracking-wide text-warn">
              Points à vérifier
            </p>
            <ul className="mt-1.5 list-disc space-y-1 pl-4 text-xs text-ink-secondary">
              {(attentionItems.length > 0
                ? attentionItems
                : ["Aucun écart majeur détecté."]
              ).map((g, idx) => (
                <li key={idx}>{g}</li>
              ))}
            </ul>
          </div>
        </div>
      </div>

      <div className="max-w-[65ch] space-y-4 text-sm leading-relaxed text-ink-secondary">
        {offer.description ? (
          <div>
            <h3 className="font-semibold text-ink">Description du poste</h3>
            <p className="mt-1.5 whitespace-pre-line">{offer.description}</p>
          </div>
        ) : null}
        {offer.missions ? (
          <div>
            <h3 className="font-semibold text-ink">Missions</h3>
            <p className="mt-1.5 whitespace-pre-line">{offer.missions}</p>
          </div>
        ) : null}
        {offer.profile ? (
          <div>
            <h3 className="font-semibold text-ink">Profil recherché</h3>
            <p className="mt-1.5 whitespace-pre-line">{offer.profile}</p>
          </div>
        ) : null}
      </div>
    </>
  );
}
