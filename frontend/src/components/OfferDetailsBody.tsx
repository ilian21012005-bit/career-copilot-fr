import type { OfferDetail } from "../lib/types";

export function OfferDetailsBody({ offer }: { offer: OfferDetail }) {
  return (
    <>
      {offer.reasons.length > 0 || offer.gaps.length > 0 ? (
        <div className="grid gap-3 sm:grid-cols-2">
          <div className="rounded-md border border-hairline bg-canvas/60 p-3.5">
            <p className="text-xs font-semibold uppercase tracking-wide text-ok">
              Pourquoi ça matche
            </p>
            <ul className="mt-2 list-disc space-y-1 pl-4 text-xs text-ink-secondary">
              {(offer.reasons.length > 0
                ? offer.reasons
                : ["Peu de mots-clés communs détectés sur cette annonce — consulte le descriptif pour juger par toi-même."]
              ).map((r, idx) => (
                <li key={idx}>{r}</li>
              ))}
            </ul>
          </div>
          <div className="rounded-md border border-hairline bg-canvas/60 p-3.5">
            <p className="text-xs font-semibold uppercase tracking-wide text-warn">
              Points à vérifier
            </p>
            <ul className="mt-2 list-disc space-y-1 pl-4 text-xs text-ink-secondary">
              {(offer.gaps.length > 0 ? offer.gaps : ["Aucun écart majeur détecté."]).map(
                (g, idx) => (
                  <li key={idx}>{g}</li>
                ),
              )}
            </ul>
          </div>
        </div>
      ) : null}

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
