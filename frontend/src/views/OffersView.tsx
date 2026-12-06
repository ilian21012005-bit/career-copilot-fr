import { useCallback, useDeferredValue, useEffect, useMemo, useRef, useState } from "react";
import { ChevronDown } from "lucide-react";
import { ActiveScanBanner } from "../components/ActiveScanBanner";
import { ImportOfferModal } from "../components/ImportOfferModal";
import { OfferDetailPanel } from "../components/OfferDetailPanel";
import { OfferListFooter, OfferListRow } from "../components/OfferListRow";
import { type OfferScopeKey, type OfferSortKey, OffersToolbar } from "../components/OffersToolbar";
import { defaultContractFor, externalOfferUrl, isLikelyEsnOffer } from "../components/offerFormat";
import { Button, ConfirmModal, EmptyState, ErrorBanner, LoadingSkeleton } from "../components/UiPrimitives";
import { api } from "../lib/api";
import type { BookmarkletDraft, NavTab, NotifyFn, OfferDetail, OfferStatus, OfferSummary, StatusResponse } from "../lib/types";

const PAGE_SIZE = 50;

const SCOPE_STATUS: Record<OfferScopeKey, string | undefined> = {
  inbox: "new,shortlist,prepared",
  shortlist: "shortlist",
  ignored: "ignored",
  all: undefined,
};

export function OffersView({
  status,
  trackFilter,
  onTrackFilterChange,
  pendingImportDraft,
  onClearImportDraft,
  refreshKey,
  onOpenOffer,
  onNavigate,
  onRefreshAll,
  notify,
}: {
  status: StatusResponse | null;
  trackFilter: string;
  onTrackFilterChange: (track: string) => void;
  pendingImportDraft?: BookmarkletDraft | null;
  onClearImportDraft?: () => void;
  refreshKey: number;
  onOpenOffer: (id: string) => void;
  onNavigate: (tab: NavTab, trackFilter?: string) => void;
  onRefreshAll: () => void;
  notify: NotifyFn;
}) {
  const [scope, setScope] = useState<OfferScopeKey>("inbox");
  const [sortBy, setSortBy] = useState<OfferSortKey>("priority");
  const [query, setQuery] = useState("");
  const deferredQuery = useDeferredValue(query);
  const [zoneFilter, setZoneFilter] = useState("");
  const [hideEsn, setHideEsn] = useState(false);
  const [offset, setOffset] = useState(0);
  const [minScoreThreshold, setMinScoreThreshold] = useState(45);

  const [offers, setOffers] = useState<OfferSummary[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [importOpen, setImportOpen] = useState(false);

  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [pendingSwitchId, setPendingSwitchId] = useState<string | null>(null);
  const [showSecondary, setShowSecondary] = useState(false);
  const [dirtyLetter, setDirtyLetter] = useState(false);
  const [isDesktop, setIsDesktop] = useState(() =>
    typeof window !== "undefined" ? window.matchMedia("(min-width: 1024px)").matches : true,
  );
  const isDesktopRef = useRef(isDesktop);
  const pendingSelectIdRef = useRef<string | null>(null);

  useEffect(() => {
    api.getSetup().then((res) => {
      if (typeof res.min_score === "number" && res.min_score > 0) setMinScoreThreshold(res.min_score);
    }).catch(() => {});
  }, [refreshKey]);

  useEffect(() => {
    const mq = window.matchMedia("(min-width: 1024px)");
    const sync = () => {
      isDesktopRef.current = mq.matches;
      setIsDesktop(mq.matches);
    };
    sync();
    mq.addEventListener("change", sync);
    return () => mq.removeEventListener("change", sync);
  }, []);

  const fetchOffers = useCallback(
    async (signal?: AbortSignal) => {
      setLoading(true);
      setError("");
      try {
        const res = await api.listOffers(
          {
            q: deferredQuery.trim() || undefined,
            track: trackFilter || undefined,
            zone: zoneFilter || undefined,
            status: SCOPE_STATUS[scope],
            sort: sortBy,
            limit: PAGE_SIZE,
            offset,
          },
          signal,
        );
        if (signal?.aborted) return;
        if (res.items.length === 0 && offset > 0 && res.total > 0) {
          setOffset(Math.max(0, Math.floor((res.total - 1) / PAGE_SIZE) * PAGE_SIZE));
          return;
        }
        setOffers(res.items);
        setTotal(res.total);
        const preferred = pendingSelectIdRef.current;
        if (preferred && res.items.some((i) => i.id === preferred)) {
          pendingSelectIdRef.current = null;
          setSelectedId(preferred);
        }
      } catch (err) {
        if (signal?.aborted || (err instanceof DOMException && err.name === "AbortError")) return;
        setError(err instanceof Error ? err.message : "Erreur de chargement des offres.");
      } finally {
        if (!signal?.aborted) setLoading(false);
      }
    },
    [deferredQuery, trackFilter, zoneFilter, scope, sortBy, offset],
  );

  useEffect(() => {
    setOffset(0);
  }, [trackFilter]);

  useEffect(() => {
    if (pendingImportDraft) setImportOpen(true);
  }, [pendingImportDraft]);

  useEffect(() => {
    const ctrl = new AbortController();
    void fetchOffers(ctrl.signal);
    return () => ctrl.abort();
  }, [fetchOffers, refreshKey]);

  const filteredOffers = useMemo(
    () => (hideEsn ? offers.filter((o) => !isLikelyEsnOffer(o)) : offers),
    [offers, hideEsn],
  );
  const splitActive =
    scope === "inbox" && sortBy === "priority" && !deferredQuery.trim() && !zoneFilter;
  const { priorityOffers, secondaryOffers } = useMemo(() => {
    if (!splitActive) {
      return { priorityOffers: filteredOffers, secondaryOffers: [] as OfferSummary[] };
    }
    const prio: OfferSummary[] = [];
    const rest: OfferSummary[] = [];
    for (const item of filteredOffers) {
      const isSecondary = item.score < minScoreThreshold || item.location_status === "out_zone";
      if (isSecondary) rest.push(item);
      else prio.push(item);
    }
    return { priorityOffers: prio, secondaryOffers: rest };
  }, [filteredOffers, splitActive, minScoreThreshold]);

  const showAllInline = !splitActive;
  const visibleOffers = useMemo(
    () =>
      showAllInline
        ? filteredOffers
        : showSecondary
          ? [...priorityOffers, ...secondaryOffers]
          : priorityOffers,
    [showAllInline, filteredOffers, showSecondary, priorityOffers, secondaryOffers],
  );

  useEffect(() => {
    if (visibleOffers.length === 0) {
      setSelectedId(null);
      return;
    }
    if (!selectedId || !visibleOffers.some((o) => o.id === selectedId)) {
      setSelectedId(visibleOffers[0].id);
    }
  }, [visibleOffers, selectedId]);

  const guardSelect = useCallback(
    (nextId: string) => {
      if (nextId === selectedId) {
        if (!isDesktopRef.current) onOpenOffer(nextId);
        return;
      }
      if (dirtyLetter) {
        setPendingSwitchId(nextId);
        return;
      }
      setDirtyLetter(false);
      setSelectedId(nextId);
      if (!isDesktopRef.current) {
        onOpenOffer(nextId);
      }
    },
    [selectedId, dirtyLetter, onOpenOffer],
  );

  const runStatusUpdate = useCallback(
    async (offerId: string, nextStatus: OfferStatus, msg?: string, tone: "info" | "success" = "success", reselect = false) => {
      if (reselect) pendingSelectIdRef.current = offerId;
      try {
        await api.updateOfferStatus(offerId, nextStatus);
        if (reselect) setSelectedId(offerId);
        if (msg) notify(msg, tone);
        onRefreshAll();
        return true;
      } catch (err) {
        if (reselect) pendingSelectIdRef.current = null;
        notify(err instanceof Error ? err.message : "Erreur de mise à jour.", "error");
        return false;
      }
    },
    [notify, onRefreshAll],
  );

  const handleDismissWithUndo = useCallback(
    async (target: { id: string; status: OfferStatus }, alreadyUpdated = false) => {
      const prevStatus: OfferStatus = target.status === "ignored" ? "new" : target.status;
      const idx = visibleOffers.findIndex((o) => o.id === target.id);
      const nextItem = visibleOffers[idx + 1] || visibleOffers[idx - 1] || null;
      if (!alreadyUpdated && !(await runStatusUpdate(target.id, "ignored"))) return;
      if (nextItem) setSelectedId(nextItem.id);
      notify("Offre archivée.", "info", {
        label: "Annuler",
        onClick: () => void runStatusUpdate(target.id, prevStatus, undefined, "info", true),
      });
    },
    [visibleOffers, notify, runStatusUpdate],
  );

  useEffect(() => {
    const onKey = (ev: KeyboardEvent) => {
      if (!isDesktopRef.current || importOpen || visibleOffers.length === 0) return;
      if (document.querySelector('[role="dialog"]')) return;
      const tag = (ev.target as HTMLElement | null)?.tagName;
      if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT") return;
      if (ev.metaKey || ev.ctrlKey || ev.altKey) return;

      const idx = visibleOffers.findIndex((o) => o.id === selectedId);
      if (ev.key === "j" || ev.key === "ArrowDown") {
        ev.preventDefault();
        const next = visibleOffers[Math.min(visibleOffers.length - 1, Math.max(0, idx + 1))];
        if (next) guardSelect(next.id);
      } else if (ev.key === "k" || ev.key === "ArrowUp") {
        ev.preventDefault();
        const prev = visibleOffers[Math.max(0, idx - 1)];
        if (prev) guardSelect(prev.id);
      } else if (ev.key === "Enter" && selectedId && !isDesktopRef.current) {
        onOpenOffer(selectedId);
      } else if (ev.key === "r" && selectedId) {
        const cur = visibleOffers.find((o) => o.id === selectedId);
        if (!cur) return;
        const nextStatus: OfferStatus = cur.status === "shortlist" ? "new" : "shortlist";
        void runStatusUpdate(cur.id, nextStatus, nextStatus === "shortlist" ? "Offre retenue." : "Retirée des retenues.", "success", true);
      } else if (ev.key === "x" && selectedId) {
        const cur = visibleOffers.find((o) => o.id === selectedId);
        if (cur && cur.status !== "ignored") {
          void handleDismissWithUndo(cur, false);
        }
      } else if (ev.key === "o" && selectedId) {
        const cur = visibleOffers.find((o) => o.id === selectedId);
        const url = cur ? externalOfferUrl(cur) : null;
        if (url) window.open(url, "_blank", "noopener,noreferrer");
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [importOpen, visibleOffers, selectedId, guardSelect, handleDismissWithUndo, notify, onRefreshAll]);

  const handleResetFilters = () => {
    setScope("inbox"); setSortBy("priority"); setQuery("");
    setZoneFilter(""); setHideEsn(false); onTrackFilterChange(""); setOffset(0);
  };
  const byStatus = status?.counts.offers_by_status || {};
  const inboxCount = (byStatus.new || 0) + (byStatus.shortlist || 0) + (byStatus.prepared || 0);
  const shortlistCount = byStatus.shortlist || 0;
  const totalBase = status?.counts.offers_total ?? total;
  const zoneOptions = Object.entries(status?.counts.offers_by_zone || {}).sort((a, b) => b[1] - a[1]);
  const hasActiveFilter = Boolean(query.trim() || trackFilter || zoneFilter || hideEsn || scope !== "inbox");

  return (
    <div className="space-y-3">
      <OffersToolbar
        scope={scope}
        onScopeChange={(s) => { setScope(s); setOffset(0); }}
        sortBy={sortBy}
        onSortChange={(s) => { setSortBy(s); setOffset(0); }}
        query={query}
        onQueryChange={(q) => { setQuery(q); setOffset(0); }}
        trackFilter={trackFilter}
        onTrackChange={(t) => { onTrackFilterChange(t); setOffset(0); }}
        zoneFilter={zoneFilter}
        onZoneChange={(z) => { setZoneFilter(z); setOffset(0); }}
        zoneOptions={zoneOptions}
        hideEsn={hideEsn}
        onToggleHideEsn={() => setHideEsn((h) => !h)}
        inboxCount={inboxCount}
        shortlistCount={shortlistCount}
        totalBase={totalBase}
        totalFiltered={total}
        shownCount={filteredOffers.length}
        offset={offset}
        allowedTracks={status?.contracts}
        showPriorityHint={splitActive && priorityOffers.length === 0 && filteredOffers.length > 0}
        minScoreThreshold={minScoreThreshold}
        hasActiveFilter={hasActiveFilter}
        onResetFilters={handleResetFilters}
        onOpenImport={() => setImportOpen(true)}
      />

      <ActiveScanBanner refreshKey={refreshKey} onDone={onRefreshAll} />
      {error ? <ErrorBanner message={error} onRetry={() => void fetchOffers()} /> : null}

      {loading && offers.length === 0 ? (
        <LoadingSkeleton rows={5} />
      ) : filteredOffers.length === 0 ? (
        <EmptyState
          title="Aucune offre dans cette vue"
          description="Élargis les filtres, importe une annonce ou explore directement les PME locales."
          action={
            <div className="flex flex-wrap justify-center gap-2">
              {hasActiveFilter ? (
                <Button variant="secondary" onClick={handleResetFilters}>Revenir à « À traiter »</Button>
              ) : null}
              <Button variant="secondary" onClick={() => onNavigate("prospecting")}>Explorer les PME locales →</Button>
              <Button variant="primary" onClick={() => setImportOpen(true)}>Importer une offre</Button>
            </div>
          }
        />
      ) : (
        <div className="overflow-hidden rounded-md border border-hairline bg-surface lg:grid lg:h-[calc(100vh-13rem)] lg:min-h-[520px] lg:grid-cols-[minmax(330px,36%)_1fr]">
          <div className="flex flex-col border-hairline lg:overflow-y-auto lg:border-r">
            <ul className="divide-y divide-hairline">
              {(showAllInline ? filteredOffers : priorityOffers).map((offer) => (
                <OfferListRow
                  key={offer.id}
                  offer={offer}
                  selected={offer.id === selectedId}
                  showContract={!trackFilter}
                  onSelect={() => guardSelect(offer.id)}
                />
              ))}
            </ul>

            {!showAllInline && priorityOffers.length === 0 && secondaryOffers.length > 0 ? (
              <p className="px-3.5 py-4 text-xs text-ink-secondary">
                Aucune offre prioritaire (&ge; {minScoreThreshold}/100 en zone). Déplie le bloc ci-dessous pour inspecter les offres secondaires.
              </p>
            ) : null}

            {!showAllInline && secondaryOffers.length > 0 ? (
              <div className="border-t border-hairline">
                <button
                  type="button"
                  onClick={() => setShowSecondary((prev) => !prev)}
                  className="flex w-full items-center justify-between bg-subtle/50 px-3.5 py-2 text-xs font-medium text-ink-secondary hover:bg-subtle cursor-pointer"
                >
                  <span>
                    Autres offres (&lt; {minScoreThreshold} ou hors zone) · {secondaryOffers.length}
                  </span>
                  <ChevronDown
                    className={`h-3.5 w-3.5 transition-transform ${showSecondary ? "rotate-180" : ""}`}
                  />
                </button>
                {showSecondary ? (
                  <ul className="divide-y divide-hairline border-t border-hairline">
                    {secondaryOffers.map((offer) => (
                      <OfferListRow
                        key={offer.id}
                        offer={offer}
                        selected={offer.id === selectedId}
                        showContract={!trackFilter}
                        onSelect={() => guardSelect(offer.id)}
                      />
                    ))}
                  </ul>
                ) : null}
              </div>
            ) : null}

            <OfferListFooter
              offset={offset}
              pageSize={PAGE_SIZE}
              countOnPage={offers.length}
              total={total}
              onPrev={() => setOffset((p) => Math.max(0, p - PAGE_SIZE))}
              onNext={() => setOffset((p) => p + PAGE_SIZE)}
              onOpenProspecting={() => onNavigate("prospecting")}
            />
          </div>

          {isDesktop ? (
            <div className="hidden lg:block lg:overflow-hidden">
              <OfferDetailPanel
                offerId={selectedId}
                candidateName={status?.candidate_name || ""}
                onChanged={onRefreshAll}
                onQuickDismiss={(cur: OfferDetail) => void handleDismissWithUndo(cur, true)}
                onDirtyChange={setDirtyLetter}
                notify={notify}
              />
            </div>
          ) : null}
        </div>
      )}

      <ImportOfferModal
        open={importOpen}
        initialDraft={pendingImportDraft}
        defaultContract={defaultContractFor(status?.contracts)}
        onClose={() => {
          setImportOpen(false);
          onClearImportDraft?.();
        }}
        onImported={(newId) => {
          onClearImportDraft?.();
          if (newId) {
            pendingSelectIdRef.current = newId;
            setSelectedId(newId);
            if (!isDesktopRef.current) onOpenOffer(newId);
          }
          onRefreshAll();
        }}
        notify={notify}
      />
      <ConfirmModal
        open={Boolean(pendingSwitchId)}
        title="Changer d'offre ?"
        message="Des modifications de lettre ne sont pas enregistrées. Changer d'offre quand même ?"
        confirmLabel="Changer d'offre"
        danger
        onConfirm={() => {
          const nextId = pendingSwitchId;
          setPendingSwitchId(null);
          if (!nextId) return;
          setDirtyLetter(false);
          setSelectedId(nextId);
          if (!isDesktopRef.current) onOpenOffer(nextId);
        }}
        onCancel={() => setPendingSwitchId(null)}
      />
    </div>
  );
}
