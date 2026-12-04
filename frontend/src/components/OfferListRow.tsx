import { useEffect, useRef } from "react";
import { ChevronLeft, ChevronRight } from "lucide-react";
import type { OfferSummary } from "../lib/types";
import { formatRelativeAge, formatShortContract } from "./offerFormat";
import { Button } from "./UiPrimitives";

function rowSignal(offer: OfferSummary): { text: string; toneClass: string } | null {
  if (offer.has_kit) return { text: "Dossier prêt", toneClass: "text-ok font-medium" };
  if (offer.status === "shortlist") return { text: "★ Retenue", toneClass: "text-editorial font-medium" };
  if (offer.status === "interview") return { text: "Entretien", toneClass: "text-ok font-medium" };
  if (offer.status === "replied") return { text: "Réponse", toneClass: "text-ok font-medium" };
  if (offer.status === "applied") return { text: "Envoyée", toneClass: "text-editorial" };
  if (offer.status === "rejected") return { text: "Refusée", toneClass: "text-ink-muted" };
  if (offer.status === "ignored") return { text: "Écartée", toneClass: "text-ink-muted" };
  const age = formatRelativeAge(offer.first_seen);
  return age ? { text: age, toneClass: "text-ink-muted tabular-nums" } : null;
}

function scoreToneClass(score: number): string {
  if (score >= 70) return "text-ok border-hairline bg-subtle";
  if (score >= 50) return "text-sienna border-hairline bg-subtle";
  return "text-ink-muted border-hairline bg-canvas";
}

export function OfferListRow({
  offer,
  selected,
  showContract,
  onSelect,
}: {
  offer: OfferSummary;
  selected: boolean;
  showContract: boolean;
  onSelect: () => void;
}) {
  const btnRef = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    if (selected) btnRef.current?.scrollIntoView({ block: "nearest" });
  }, [selected]);

  const signal = rowSignal(offer);
  const contractLabel = showContract ? formatShortContract(offer.contract) : "";
  const isOutOfZone = offer.location_status === "out_zone";
  const distText =
    offer.distance_km != null
      ? `${Math.round(offer.distance_km)} km`
      : isOutOfZone
        ? "hors zone"
        : "";

  return (
    <li>
      <button
        ref={btnRef}
        type="button"
        onClick={onSelect}
        aria-current={selected ? "true" : undefined}
        className={`w-full min-h-[74px] border-l-[3px] px-3.5 py-3 text-left transition-colors cursor-pointer ${
          selected
            ? "border-l-editorial bg-subtle/70"
            : "border-l-transparent bg-surface hover:bg-subtle/35"
        }`}
      >
        <div className="flex items-start justify-between gap-2.5">
          <span className="min-w-0 flex-1 text-sm font-medium leading-snug text-ink line-clamp-2 lg:line-clamp-1">
            {offer.title}
          </span>
          <span
            className={`shrink-0 rounded border px-1.5 py-0.5 font-mono text-xs font-semibold tabular-nums ${scoreToneClass(offer.score)}`}
          >
            {offer.score}
          </span>
        </div>

        <div className="mt-1.5 flex items-center justify-between gap-2 text-xs text-ink-secondary">
          <span className="min-w-0 truncate">
            <span>{offer.company || "Entreprise"}</span>
            <span> · {offer.city || "France"}</span>
            {distText ? (
              <span className={isOutOfZone ? "text-warn font-medium" : "text-ink-muted tabular-nums"}>
                {" "}
                ({distText})
              </span>
            ) : null}
          </span>
          <span className="shrink-0 flex items-center gap-1.5 text-[11px]">
            {contractLabel ? <span className="text-ink-muted">{contractLabel}</span> : null}
            {contractLabel && signal ? <span className="text-ink-muted">·</span> : null}
            {signal ? <span className={signal.toneClass}>{signal.text}</span> : null}
          </span>
        </div>
      </button>
    </li>
  );
}

export function OfferListFooter({
  offset,
  pageSize,
  countOnPage,
  total,
  onPrev,
  onNext,
  onOpenProspecting,
}: {
  offset: number;
  pageSize: number;
  countOnPage: number;
  total: number;
  onPrev: () => void;
  onNext: () => void;
  onOpenProspecting: () => void;
}) {
  return (
    <div className="mt-auto border-t border-hairline bg-subtle/30 px-3.5 py-2.5 space-y-2">
      {total > pageSize ? (
        <div className="flex items-center justify-between text-xs">
          <span className="font-mono text-ink-muted tabular-nums">
            {offset + 1}–{Math.min(offset + countOnPage, total)} / {total}
          </span>
          <div className="flex items-center gap-1.5">
            <Button variant="secondary" size="sm" disabled={offset === 0} onClick={onPrev}>
              <ChevronLeft className="h-3.5 w-3.5" />
            </Button>
            <Button variant="secondary" size="sm" disabled={offset + pageSize >= total} onClick={onNext}>
              <ChevronRight className="h-3.5 w-3.5" />
            </Button>
          </div>
        </div>
      ) : null}
      <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-ink-muted">
        <span className="hidden xl:inline whitespace-nowrap">↑↓ naviguer · r retenir · x écarter</span>
        <button
          type="button"
          onClick={onOpenProspecting}
          className="ml-auto whitespace-nowrap font-medium text-editorial hover:underline cursor-pointer"
        >
          Explorer les PME locales →
        </button>
      </div>
    </div>
  );
}
