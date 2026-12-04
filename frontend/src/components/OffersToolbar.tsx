import { Plus, RotateCcw, Search } from "lucide-react";
import { Button } from "./UiPrimitives";

export type OfferScopeKey = "inbox" | "shortlist" | "ignored" | "all";
export type OfferSortKey = "priority" | "recent" | "score";

const TRACK_TABS = [
  { id: "", label: "Toutes" },
  { id: "stage", label: "Stage" },
  { id: "alternance", label: "Alternance" },
  { id: "job", label: "Job étudiant" },
];

export function OffersToolbar({
  scope,
  onScopeChange,
  sortBy,
  onSortChange,
  query,
  onQueryChange,
  trackFilter,
  onTrackChange,
  zoneFilter,
  onZoneChange,
  zoneOptions,
  hideEsn,
  onToggleHideEsn,
  inboxCount,
  shortlistCount,
  totalBase,
  totalFiltered,
  shownCount = totalFiltered,
  offset = 0,
  allowedTracks,
  showPriorityHint,
  minScoreThreshold,
  hasActiveFilter,
  onResetFilters,
  onOpenImport,
}: {
  scope: OfferScopeKey;
  onScopeChange: (s: OfferScopeKey) => void;
  sortBy: OfferSortKey;
  onSortChange: (s: OfferSortKey) => void;
  query: string;
  onQueryChange: (q: string) => void;
  trackFilter: string;
  onTrackChange: (t: string) => void;
  zoneFilter: string;
  onZoneChange: (z: string) => void;
  zoneOptions: [string, number][];
  hideEsn: boolean;
  onToggleHideEsn: () => void;
  inboxCount: number;
  shortlistCount: number;
  totalBase: number;
  totalFiltered: number;
  shownCount?: number;
  offset?: number;
  allowedTracks?: string[];
  showPriorityHint: boolean;
  minScoreThreshold: number;
  hasActiveFilter: boolean;
  onResetFilters: () => void;
  onOpenImport: () => void;
}) {
  const visibleTrackTabs =
    allowedTracks && allowedTracks.length > 0
      ? TRACK_TABS.filter(
          (t) => t.id === "" || allowedTracks.includes(t.id) || trackFilter === t.id,
        )
      : TRACK_TABS;
  return (
    <>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="font-editorial text-2xl font-medium text-ink">Offres</h1>
          <p className="text-xs text-ink-secondary">
            Trie tes meilleures offres en un coup d'œil, puis postule directement chez le recruteur.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <div className="inline-flex flex-wrap rounded-md border border-hairline bg-surface p-0.5 text-xs">
            {(
              [
                { id: "inbox", label: `À traiter (${inboxCount})` },
                { id: "shortlist", label: `★ Retenues (${shortlistCount})` },
                { id: "ignored", label: "Écartées" },
                { id: "all", label: `Tout (${totalBase})` },
              ] as { id: OfferScopeKey; label: string }[]
            ).map((item) => (
              <button
                key={item.id}
                type="button"
                aria-pressed={scope === item.id}
                onClick={() => onScopeChange(item.id)}
                className={`rounded px-2.5 py-1 font-medium cursor-pointer tabular-nums ${
                  scope === item.id
                    ? "bg-subtle text-editorial"
                    : "text-ink-secondary hover:text-ink"
                }`}
              >
                {item.label}
              </button>
            ))}
          </div>
          <Button variant="primary" size="sm" onClick={onOpenImport}>
            <Plus className="h-4 w-4" />
            Importer
          </Button>
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-2 rounded-md border border-hairline bg-surface px-3 py-2">
        <div className="relative min-w-[200px] flex-1">
          <label htmlFor="offer-search-q" className="sr-only">
            Rechercher une offre
          </label>
          <Search className="pointer-events-none absolute left-2.5 top-2 h-3.5 w-3.5 text-ink-muted" />
          <input
            id="offer-search-q"
            type="search"
            value={query}
            onChange={(e) => onQueryChange(e.target.value)}
            placeholder="Rechercher poste, entreprise, ville…"
            className="w-full rounded border border-hairline bg-canvas py-1 pl-8 pr-2.5 text-xs text-ink"
          />
        </div>

        <div className="inline-flex flex-wrap rounded border border-hairline bg-canvas p-0.5 text-xs">
          {visibleTrackTabs.map((t) => (
            <button
              key={t.id || "all"}
              type="button"
              aria-pressed={trackFilter === t.id}
              onClick={() => onTrackChange(t.id)}
              className={`rounded px-2.5 py-1 font-medium cursor-pointer ${
                trackFilter === t.id
                  ? "bg-surface text-editorial shadow-xs"
                  : "text-ink-secondary hover:text-ink"
              }`}
            >
              {t.label}
            </button>
          ))}
        </div>

        {zoneOptions.length > 0 ? (
          <select
            aria-label="Filtrer par zone"
            value={zoneFilter}
            onChange={(e) => onZoneChange(e.target.value)}
            className="rounded border border-hairline bg-canvas px-2 py-1 text-xs text-ink"
          >
            <option value="">Toutes les zones</option>
            {zoneOptions.map(([zName, count]) => (
              <option key={zName} value={zName}>
                {zName} ({count})
              </option>
            ))}
          </select>
        ) : null}

        <select
          aria-label="Ordre de tri"
          value={sortBy}
          onChange={(e) => onSortChange(e.target.value as OfferSortKey)}
          className="rounded border border-hairline bg-canvas px-2 py-1 text-xs text-ink"
        >
          <option value="priority">Pertinence & proximité</option>
          <option value="recent">Plus récentes</option>
          <option value="score">Score brut</option>
        </select>

        <button
          type="button"
          aria-pressed={hideEsn}
          onClick={onToggleHideEsn}
          className={`rounded border px-2.5 py-1 text-xs font-medium cursor-pointer transition-colors ${
            hideEsn
              ? "border-editorial bg-editorial text-on-accent"
              : "border-hairline bg-canvas text-ink-secondary hover:text-ink"
          }`}
        >
          Masquer ESN / cabinets
        </button>
      </div>

      <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-ink-secondary">
        <p className="tabular-nums">
          {totalFiltered > shownCount && shownCount > 0 ? (
            <>
              Affichage{" "}
              <span className="font-medium text-ink">
                {offset + 1}–{Math.min(offset + shownCount, totalFiltered)}
              </span>{" "}
              sur <span className="font-medium text-ink">{totalFiltered}</span> ({totalBase} en base)
            </>
          ) : (
            <>
              <span className="font-medium text-ink">{totalFiltered}</span> sur{" "}
              <span className="font-medium text-ink">{totalBase}</span> en base
            </>
          )}
          {showPriorityHint
            ? ` · aucune offre ≥ ${minScoreThreshold} dans ta zone (tout est affiché ci-dessous)`
            : ""}
        </p>
        {hasActiveFilter ? (
          <div className="flex flex-wrap items-center gap-1.5">
            {scope !== "inbox" ? (
              <button
                type="button"
                onClick={() => onScopeChange("inbox")}
                className="rounded border border-hairline bg-surface px-2 py-0.5 text-[11px] hover:bg-subtle cursor-pointer"
              >
                Vue : {scope === "all" ? "Tout" : scope === "shortlist" ? "Retenues" : "Écartées"} ×
              </button>
            ) : null}
            {trackFilter ? (
              <button
                type="button"
                onClick={() => onTrackChange("")}
                className="rounded border border-hairline bg-surface px-2 py-0.5 text-[11px] hover:bg-subtle cursor-pointer"
              >
                Filière : {TRACK_TABS.find((t) => t.id === trackFilter)?.label || trackFilter} ×
              </button>
            ) : null}
            {zoneFilter ? (
              <button
                type="button"
                onClick={() => onZoneChange("")}
                className="rounded border border-hairline bg-surface px-2 py-0.5 text-[11px] hover:bg-subtle cursor-pointer"
              >
                Zone : {zoneFilter} ×
              </button>
            ) : null}
            {query.trim() ? (
              <button
                type="button"
                onClick={() => onQueryChange("")}
                className="rounded border border-hairline bg-surface px-2 py-0.5 text-[11px] hover:bg-subtle cursor-pointer"
              >
                Recherche : « {query.trim()} » ×
              </button>
            ) : null}
            <button
              type="button"
              onClick={onResetFilters}
              className="inline-flex items-center gap-1 text-[11px] font-medium text-editorial hover:underline cursor-pointer"
            >
              <RotateCcw className="h-3 w-3" />
              Réinitialiser
            </button>
          </div>
        ) : null}
      </div>
    </>
  );
}
