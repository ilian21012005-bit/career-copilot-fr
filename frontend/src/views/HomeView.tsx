import { useCallback, useEffect, useRef, useState } from "react";
import { AlertTriangle, ArrowRight, Building2, CalendarClock, FileUp, MapPin, Play, Radar } from "lucide-react";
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
  const [quality, setQuality] = useState<QualitySummaryResponse | null>(null);
  const [radarStatus, setRadarStatus] = useState<RadarStatusResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [runningScan, setRunningScan] = useState(false);
  const [liveRun, setLiveRun] = useState<RunSummary | null>(null);
  const pollTimerRef = useRef<number | null>(null);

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
      const setupRes = await api.getSetup().catch(() => null);
      const minScore =
        setupRes && typeof setupRes.min_score === "number" && setupRes.min_score > 0
          ? setupRes.min_score
          : 45;
      const [offersRes, fupRes, qualRes, radarRes] = await Promise.all([
        api.listOffers({
          eligible: true,
          minScore,
          track: priorityTrack || undefined,
          sort: "priority",
          limit: 6,
        }),
        api.getFollowups(false),
        api.getQuality(),
        api.getRadarStatus().catch(() => null),
      ]);
      setTopOffers(offersRes.items);
      setFollowups(fupRes.candidates);
      setDueCount(fupRes.count_due);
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
                if (r.status === "failed" || r.status === "timed_out") {
                  notify(
                    r.summary || "La collecte s'est interrompue — réessaie dans quelques instants.",
                    "error",
                  );
                } else {
                  notify(r.summary || "Collecte terminée — tes offres sont à jour.", "success");
                }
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

  const isUnconfigured = status ? !status.profile_configured : false;
  const activeAlerts = (quality?.issues || []).filter(
    (iss) => iss.severity === "warning" || iss.severity === "critical",
  );

  return (
    <div className="space-y-6">
      <section className="flex flex-wrap items-end justify-between gap-4 border-b border-hairline pb-5">
        <div>
          <p className="font-mono text-xs uppercase tracking-wider text-ink-muted">
            {todayFormatted}
          </p>
          <h1 className="mt-1 font-editorial text-3xl font-medium tracking-tight text-ink">
            Tableau de bord
          </h1>
          <p className="mt-1 text-sm text-ink-secondary">
            {status?.candidate_name
              ? `Bonjour ${status.candidate_name.split(" ")[0]} — tes offres prioritaires et relances du jour.`
              : "Configure ton profil en 1 minute pour trouver des offres ciblées."}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {radarStatus?.enabled ? (
            <Button variant="ghost" size="sm" onClick={() => onNavigate("setup")}>
              <Radar className="h-3.5 w-3.5 text-ok" />
              Veille auto · {radarStatus.interval_minutes} min
            </Button>
          ) : null}
          <Button variant="secondary" onClick={() => onNavigate("prospecting")}>
            <Building2 className="h-4 w-4" />
            Prospecter PME
          </Button>
          <Button
            variant="primary"
            disabled={runningScan}
            onClick={() => {
              if (isUnconfigured) {
                notify("Configure d'abord ton profil et ta ville cible.", "info");
                onNavigate("setup");
                return;
              }
              void handleLaunchDiscovery();
            }}
          >
            <Play className="h-4 w-4" />
            {runningScan ? "Recherche en cours…" : "Trouver des offres"}
          </Button>
        </div>
      </section>

      {isUnconfigured ? (
        <section
          aria-label="Démarrage rapide"
          className="rounded-md border border-editorial/30 bg-surface p-5 space-y-4"
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="font-editorial text-xl font-medium text-ink">
                Démarre en 3 étapes (60 secondes)
              </h2>
              <p className="text-xs text-ink-secondary">
                Dépose ton CV PDF : tes coordonnées et compétences se remplissent automatiquement.
              </p>
            </div>
            <Button variant="primary" size="sm" onClick={() => onNavigate("setup")}>
              Configurer mon profil
              <ArrowRight className="h-3.5 w-3.5" />
            </Button>
          </div>
          <div className="grid gap-3 sm:grid-cols-3">
            <button
              type="button"
              onClick={() => onNavigate("setup")}
              className="rounded border border-hairline bg-canvas p-3.5 text-left transition-colors hover:bg-subtle cursor-pointer"
            >
              <div className="flex items-center gap-2 text-xs font-semibold text-editorial">
                <FileUp className="h-4 w-4" />
                1. Dépose ton CV PDF
              </div>
              <p className="mt-1 text-xs text-ink-secondary">
                Stage, Alternance ou Job étudiant — reste 100 % privé sur ton ordinateur.
              </p>
            </button>
            <button
              type="button"
              onClick={() => onNavigate("setup")}
              className="rounded border border-hairline bg-canvas p-3.5 text-left transition-colors hover:bg-subtle cursor-pointer"
            >
              <div className="flex items-center gap-2 text-xs font-semibold text-editorial">
                <MapPin className="h-4 w-4" />
                2. Choisis contrats &amp; ville
              </div>
              <p className="mt-1 text-xs text-ink-secondary">
                Coche uniquement ce que tu cherches et tes villes cibles en France.
              </p>
            </button>
            <button
              type="button"
              disabled={runningScan}
              onClick={() => {
                if (isUnconfigured) {
                  notify("Commence par l'étape 1 ou 2 dans Mon profil.", "info");
                  onNavigate("setup");
                  return;
                }
                void handleLaunchDiscovery();
              }}
              className="rounded border border-hairline bg-canvas p-3.5 text-left transition-colors hover:bg-subtle cursor-pointer disabled:opacity-50"
            >
              <div className="flex items-center gap-2 text-xs font-semibold text-editorial">
                <Play className="h-4 w-4" />
                3. Lance la recherche
              </div>
              <p className="mt-1 text-xs text-ink-secondary">
                Collecte gratuite d&apos;offres directes et tri automatique par pertinence.
              </p>
            </button>
          </div>
        </section>
      ) : null}

      {liveRun && liveRun.status === "running" ? (
        <div className="flex items-center justify-between rounded-md border border-editorial/30 bg-surface px-4 py-2.5 text-xs text-editorial">
          <span>Recherche d&apos;offres en cours en arrière-plan… Les résultats apparaîtront automatiquement.</span>
        </div>
      ) : null}

      {activeAlerts.length > 0 ? (
        <div className="rounded-md border border-warn/40 bg-surface px-4 py-3 text-xs text-ink-secondary space-y-1">
          <div className="flex items-center gap-1.5 font-semibold text-warn">
            <AlertTriangle className="h-3.5 w-3.5" />
            Points d&apos;attention
          </div>
          {activeAlerts.slice(0, 3).map((iss, idx) => (
            <p key={`${iss.kind}-${idx}`}>• {iss.detail}</p>
          ))}
        </div>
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
                title="Aucune offre prioritaire pour le moment"
                description="Lance une recherche d'offres ou importe une annonce par URL pour démarrer."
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
                  {followups.slice(0, 5).map((fup) => (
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
          </aside>
        </div>
      )}
    </div>
  );
}
