import { useCallback, useEffect, useRef, useState } from "react";
import { ArrowRight, BookOpen, Building2, CalendarClock, Play, Radar, ShieldCheck } from "lucide-react";
import { OfferListRow } from "../components/OfferListRow";
import { Badge, Button, EmptyState, ErrorBanner, LoadingSkeleton } from "../components/UiPrimitives";
import { api } from "../lib/api";
import type {
  FollowupCandidate,
  NavTab,
  NotifyFn,
  OfferSummary,
  QualitySummaryResponse,
  RadarStatusResponse,
  RunSummary,
  StatusResponse,
} from "../lib/types";

const CONTRACT_LABELS: Record<string, string> = {
  stage: "Stage",
  alternance: "Alternance",
  job: "Job étudiant",
};

export function HomeView({
  status,
  refreshKey,
  onOpenOffer,
  onNavigate,
  onRefreshAll,
  notify,
}: {
  status: StatusResponse | null;
  refreshKey: number;
  onOpenOffer: (id: string) => void;
  onNavigate: (tab: NavTab, trackFilter?: string) => void;
  onRefreshAll: () => void;
  notify: NotifyFn;
}) {
  const [topOffers, setTopOffers] = useState<OfferSummary[]>([]);
  const [priorityTrack, setPriorityTrack] = useState<string>("");
  const [followups, setFollowups] = useState<FollowupCandidate[]>([]);
  const [dueCount, setDueCount] = useState(0);
  const [runs, setRuns] = useState<RunSummary[]>([]);
  const [quality, setQuality] = useState<QualitySummaryResponse | null>(null);
  const [radarStatus, setRadarStatus] = useState<RadarStatusResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [runningScan, setRunningScan] = useState(false);
  const [liveRun, setLiveRun] = useState<RunSummary | null>(null);
  const pollTimerRef = useRef<number | null>(null);
  const [guideVisible, setGuideVisible] = useState<boolean>(
    () => !status?.profile_configured || (status?.counts.offers_total ?? 0) < 5,
  );

  useEffect(() => {
    return () => {
      if (pollTimerRef.current !== null) {
        window.clearInterval(pollTimerRef.current);
      }
    };
  }, []);

  const loadHome = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const [offersRes, fupRes, runsRes, qualRes, radarRes] = await Promise.all([
        api.listOffers({
          eligible: true,
          track: priorityTrack || undefined,
          sort: "priority",
          limit: 6,
        }),
        api.getFollowups(false),
        api.getRuns(),
        api.getQuality(),
        api.getRadarStatus().catch(() => null),
      ]);
      setTopOffers(offersRes.items);
      setFollowups(fupRes.candidates);
      setDueCount(fupRes.count_due);
      setRuns(runsRes.runs);
      setQuality(qualRes);
      setRadarStatus(radarRes);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Erreur de chargement du tableau de bord.");
    } finally {
      setLoading(false);
    }
  }, [priorityTrack]);

  useEffect(() => {
    void loadHome();
  }, [loadHome, refreshKey]);

  const handleLaunchDiscovery = async () => {
    setRunningScan(true);
    try {
      const triggered = await api.triggerDailyRun();
      notify("Collecte multi-sources lancée en arrière-plan.", "success");
      if (pollTimerRef.current !== null) window.clearInterval(pollTimerRef.current);
      let ticks = 0;
      const runId = triggered.run_id;
      if (runId) {
        setLiveRun({ id: runId, kind: "daily", status: triggered.status || "running", started_at: "", duration_seconds: null, summary: "" });
        pollTimerRef.current = window.setInterval(() => {
          ticks += 1;
          void api
            .getRun(runId)
            .then((r) => {
              setLiveRun(r);
              if (r.status !== "running" || ticks >= 450) {
                if (pollTimerRef.current !== null) window.clearInterval(pollTimerRef.current);
                pollTimerRef.current = null;
                setRunningScan(false);
                onRefreshAll();
              }
            })
            .catch(() => {
              if (pollTimerRef.current !== null) window.clearInterval(pollTimerRef.current);
              pollTimerRef.current = null;
              setRunningScan(false);
            });
        }, 2000);
      } else {
        setRunningScan(false);
        window.setTimeout(() => onRefreshAll(), 1500);
      }
    } catch (err) {
      setRunningScan(false);
      notify(err instanceof Error ? err.message : "Impossible de lancer le scan.", "error");
    }
  };

  const todayFormatted = new Intl.DateTimeFormat("fr-FR", {
    weekday: "long",
    day: "numeric",
    month: "long",
    year: "numeric",
  }).format(new Date());

  const counts = status?.counts;
  const byStatus = counts?.offers_by_status || {};
  const toReviewCount = (byStatus.new || 0) + (byStatus.shortlist || 0) + (byStatus.prepared || 0);

  const kpis: {
    label: string;
    value: number;
    tab: NavTab;
    warn?: boolean;
  }[] = [
    { label: "À traiter", value: toReviewCount, tab: "offers" },
    { label: "Dossiers prêts", value: counts?.kits_total ?? 0, tab: "offers" },
    { label: "Candidatures", value: counts?.applications_sent ?? 0, tab: "board" },
    { label: "Relances dues", value: dueCount, tab: "board", warn: dueCount > 0 },
  ];

  const steps: { num: string; title: string; desc: string; tab: NavTab }[] = [
    {
      num: "01",
      title: "Profil & CV",
      desc: "Importe ton CV et règle tes villes cibles.",
      tab: "setup",
    },
    {
      num: "02",
      title: "Trier les offres",
      desc: "Retiens ou passe les meilleures offres près de chez toi.",
      tab: "offers",
    },
    {
      num: "03",
      title: "Prospection PME",
      desc: "Repère des PME locales pour des candidatures spontanées.",
      tab: "prospecting",
    },
    {
      num: "04",
      title: "Suivi & Relances",
      desc: "Déclare tes envois et relance à J+7 en 1 clic.",
      tab: "board",
    },
  ];

  return (
    <div className="space-y-6">
      <section className="flex flex-wrap items-end justify-between gap-4 border-b border-hairline pb-5">
        <div>
          <p className="font-mono text-xs uppercase tracking-wider text-ink-muted">
            {todayFormatted} · Espace {status?.workspace_label || "local"}
          </p>
          <h1 className="mt-1 font-editorial text-3xl font-medium tracking-tight text-ink">
            Tableau de bord
          </h1>
          <p className="mt-1 text-sm text-ink-secondary">
            {status?.candidate_name
              ? `Session active pour ${status.candidate_name}.`
              : "Vue rapide de tes offres prioritaires, dossiers et relances."}
          </p>
          {status && status.contracts.length > 0 ? (
            <div className="mt-2 flex flex-wrap items-center gap-1.5 text-xs">
              <span className="text-ink-muted">Filières actives :</span>
              {status.contracts.map((c) => (
                <button
                  key={c}
                  type="button"
                  onClick={() => onNavigate("offers", c)}
                  className="rounded border border-hairline bg-surface px-2 py-0.5 font-medium text-ink hover:border-editorial hover:text-editorial cursor-pointer"
                >
                  {CONTRACT_LABELS[c] || c}
                </button>
              ))}
              <button
                type="button"
                onClick={() => onNavigate("setup")}
                className="text-[11px] text-editorial underline-offset-2 hover:underline cursor-pointer"
              >
                Modifier
              </button>
            </div>
          ) : null}
        </div>
        <div className="flex flex-wrap gap-2">
          <Button variant="ghost" size="sm" onClick={() => onNavigate("setup")}>
            <Radar className="h-3.5 w-3.5" />
            {radarStatus?.enabled
              ? `Radar · ${radarStatus.interval_minutes} min`
              : "Radar en pause"}
          </Button>
          <Button variant="ghost" size="sm" onClick={() => setGuideVisible((v) => !v)}>
            <BookOpen className="h-4 w-4" />
            {guideVisible ? "Masquer l'aide" : "Comment démarrer"}
          </Button>
          <Button variant="secondary" onClick={() => onNavigate("prospecting")}>
            <Building2 className="h-4 w-4" />
            Prospecter PME
          </Button>
          <Button variant="primary" disabled={runningScan} onClick={() => void handleLaunchDiscovery()}>
            <Play className="h-4 w-4" />
            {runningScan ? "Collecte…" : "Lancer une découverte"}
          </Button>
        </div>
      </section>

      {guideVisible ? (
        <section
          aria-label="Parcours en 4 étapes"
          className="grid gap-3 rounded-md border border-hairline bg-surface p-4 sm:grid-cols-2 lg:grid-cols-4"
        >
          {steps.map((s) => (
            <button
              key={s.num}
              type="button"
              onClick={() => onNavigate(s.tab)}
              className="rounded border border-hairline bg-canvas p-3 text-left transition-colors hover:bg-subtle cursor-pointer"
            >
              <span className="font-mono text-[11px] font-semibold text-editorial">
                ÉTAPE {s.num}
              </span>
              <p className="mt-0.5 text-sm font-medium text-ink">{s.title}</p>
              <p className="mt-1 text-xs text-ink-secondary">{s.desc}</p>
            </button>
          ))}
        </section>
      ) : null}

      {error ? <ErrorBanner message={error} onRetry={() => void loadHome()} /> : null}

      <section className="grid grid-cols-2 gap-3 sm:grid-cols-4" aria-label="Indicateurs clés">
        {kpis.map((item) => (
          <button
            key={item.label}
            type="button"
            onClick={() => onNavigate(item.tab)}
            className="rounded-md border border-hairline bg-surface p-4 text-left transition-colors hover:bg-subtle/40 cursor-pointer"
          >
            <p className="text-xs text-ink-muted">{item.label}</p>
            <p
              className={`mt-1 font-mono text-2xl font-medium tabular-nums ${
                item.warn ? "text-warn" : "text-ink"
              }`}
            >
              {item.value}
            </p>
          </button>
        ))}
      </section>

      {loading ? (
        <LoadingSkeleton rows={4} />
      ) : (
        <div className="grid gap-6 lg:grid-cols-3">
          <section className="space-y-3 lg:col-span-2">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex flex-wrap items-center gap-2">
                <h2 className="font-editorial text-xl font-medium text-ink">Priorités du jour</h2>
                <div className="inline-flex flex-wrap rounded border border-hairline bg-surface p-0.5 text-xs">
                  {["", ...(status?.contracts || ["stage", "alternance", "job"])].map((tr) => (
                    <button
                      key={tr || "all"}
                      type="button"
                      onClick={() => setPriorityTrack(tr)}
                      className={`rounded px-2 py-0.5 cursor-pointer ${
                        priorityTrack === tr
                          ? "bg-subtle font-medium text-editorial"
                          : "text-ink-secondary hover:text-ink"
                      }`}
                    >
                      {tr ? CONTRACT_LABELS[tr] || tr : "Toutes"}
                    </button>
                  ))}
                </div>
              </div>
              <Button variant="ghost" size="sm" onClick={() => onNavigate("offers", priorityTrack)}>
                Voir toutes les offres
                <ArrowRight className="h-3.5 w-3.5" />
              </Button>
            </div>

            {topOffers.length === 0 ? (
              <EmptyState
                title="Aucune offre éligible pour le moment"
                description="Lance une découverte ou importe une annonce par URL pour démarrer."
                action={
                  <Button variant="primary" onClick={() => onNavigate("offers")}>
                    Ouvrir Offres
                  </Button>
                }
              />
            ) : (
              <ul
                role="list"
                className="divide-y divide-hairline overflow-hidden rounded-md border border-hairline bg-surface"
              >
                {topOffers.map((offer) => (
                  <OfferListRow
                    key={offer.id}
                    offer={offer}
                    selected={false}
                    showContract={!priorityTrack}
                    onSelect={() => onOpenOffer(offer.id)}
                  />
                ))}
              </ul>
            )}
          </section>

          <aside className="space-y-5">
            <div className="rounded-md border border-hairline bg-surface p-4 space-y-3">
              <div className="flex items-center justify-between">
                <h2 className="font-editorial text-lg font-medium text-ink">Relances & Suivi</h2>
                <CalendarClock className="h-4 w-4 text-ink-muted" />
              </div>
              {followups.length === 0 ? (
                <p className="text-xs text-ink-secondary">
                  Aucune relance en attente. Tes candidatures sont à jour.
                </p>
              ) : (
                <ul className="space-y-2">
                  {followups.slice(0, 4).map((fup) => (
                    <li key={`${fup.offer_id}-${fup.applied_at}`}>
                      <button
                        type="button"
                        onClick={() =>
                          fup.offer_id ? onOpenOffer(fup.offer_id) : onNavigate("board")
                        }
                        className="w-full rounded border border-hairline bg-canvas px-3 py-2 text-left text-xs transition-colors hover:bg-subtle cursor-pointer"
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-medium text-ink">{fup.company}</span>
                          <Badge tone={fup.is_due ? "warn" : "neutral"} mono>
                            J+{fup.days_since_application}
                          </Badge>
                        </div>
                        <p className="mt-0.5 truncate text-ink-secondary">{fup.title}</p>
                      </button>
                    </li>
                  ))}
                </ul>
              )}
              <div className="pt-1 text-right">
                <button
                  type="button"
                  onClick={() => onNavigate("board")}
                  className="text-xs font-medium text-editorial hover:underline cursor-pointer"
                >
                  Ouvrir le suivi →
                </button>
              </div>
            </div>

            <div className="rounded-md border border-hairline bg-surface p-4 space-y-3">
              <div className="flex items-center justify-between">
                <h2 className="font-editorial text-lg font-medium text-ink">Qualité & Cycles</h2>
                <ShieldCheck className="h-4 w-4 text-ok" />
              </div>
              {quality ? (
                <div className="space-y-2">
                  <p className="text-xs text-ink-secondary">
                    {quality.issues.length === 0
                      ? "Aucun point de vigilance qualité détecté."
                      : `${quality.issues.length} alerte(s) qualité relevée(s) :`}
                  </p>
                  {quality.issues.slice(0, 3).map((iss, idx) => (
                    <div
                      key={`${iss.kind}-${idx}`}
                      className="rounded border border-hairline bg-canvas px-2.5 py-1.5 text-xs text-ink-secondary"
                    >
                      <span className="font-medium text-warn">[{iss.severity}]</span> {iss.detail}
                    </div>
                  ))}
                </div>
              ) : null}
              {liveRun && liveRun.status === "running" ? (
                <div className="border-t border-hairline pt-2.5 text-xs text-editorial">
                  Cycle #{liveRun.id} en cours…
                </div>
              ) : null}
              {runs.length > 0 ? (
                <div className="border-t border-hairline pt-2.5 space-y-1.5">
                  <p className="font-mono text-[11px] uppercase text-ink-muted">Dernier cycle</p>
                  <p className="text-xs text-ink">
                    {runs[0].summary || `${runs[0].kind} (${runs[0].status})`}
                  </p>
                </div>
              ) : (
                <p className="text-xs text-ink-muted">Aucun cycle exécuté dans cette session.</p>
              )}
            </div>
          </aside>
        </div>
      )}
    </div>
  );
}
