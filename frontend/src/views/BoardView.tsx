import { useCallback, useEffect, useMemo, useState } from "react";
import { CalendarClock, Copy, Plus, Trash2 } from "lucide-react";
import { ManualApplicationModal } from "../components/ManualApplicationModal";
import {
  Badge,
  Button,
  EmptyState,
  ErrorBanner,
  LoadingSkeleton,
  StatusBadge,
} from "../components/UiPrimitives";
import { api } from "../lib/api";
import type { AnalyticsResponse, ApplicationSummary, FollowupCandidate, NotifyFn } from "../lib/types";

type BoardFilterKey = "all" | "interview" | "replied" | "pending";

function isPendingStatus(status: string): boolean {
  return ["applied", "sent", "to_finish", "submission_pending", "submission_unknown"].includes(
    status,
  );
}

function formatChannelLabel(raw: string): string {
  const key = (raw || "").trim().toLowerCase();
  if (!key || key === "manual" || key === "candidature-manuelle" || key === "telegram-manuel") {
    return "Portail / Manuel";
  }
  if (key.startsWith("copilot")) return "Extension navigateur";
  if (key === "email" || key === "mail") return "Email";
  if (key === "portal") return "Portail carrière";
  return raw;
}

export function BoardView({
  refreshKey,
  onOpenOffer,
  onRefreshAll,
  notify,
}: {
  refreshKey: number;
  onOpenOffer: (id: string) => void;
  onRefreshAll: () => void;
  notify: NotifyFn;
}) {
  const [applications, setApplications] = useState<ApplicationSummary[]>([]);
  const [totalApplications, setTotalApplications] = useState(0);
  const [appsLimit, setAppsLimit] = useState(200);
  const [appliedToday, setAppliedToday] = useState(0);
  const [followups, setFollowups] = useState<FollowupCandidate[]>([]);
  const [analytics, setAnalytics] = useState<AnalyticsResponse | null>(null);
  const [filterKey, setFilterKey] = useState<BoardFilterKey>("all");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [manualOpen, setManualOpen] = useState(false);

  const loadBoard = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const [appsRes, fupRes, anRes] = await Promise.all([
        api.listApplications(appsLimit),
        api.getFollowups(false),
        api.getAnalytics().catch(() => null),
      ]);
      setApplications(appsRes.items);
      setTotalApplications(appsRes.total);
      setAppliedToday(appsRes.applied_today);
      setFollowups(fupRes.candidates);
      setAnalytics(anRes);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Erreur de chargement du suivi.");
    } finally {
      setLoading(false);
    }
  }, [appsLimit]);

  useEffect(() => {
    void loadBoard();
  }, [loadBoard, refreshKey]);

  const handleMarkStatus = async (offerId: string, status: "applied" | "replied" | "interview") => {
    if (!offerId) return;
    try {
      await api.updateOfferStatus(offerId, status);
      notify(
        status === "interview"
          ? "Passée en entretien."
          : status === "replied"
            ? "Réponse enregistrée."
            : "Statut repassé à Envoyée.",
        "success",
      );
      onRefreshAll();
    } catch (err) {
      notify(err instanceof Error ? err.message : "Erreur de mise à jour.", "error");
    }
  };

  const handleWithdrawManual = async (app: ApplicationSummary) => {
    if (!app.offer_id) return;
    if (!window.confirm(`Retirer la candidature « ${app.title || app.company} » du suivi ?`)) {
      return;
    }
    try {
      await api.withdrawManualApplication(app.offer_id);
      notify("Candidature manuelle retirée.", "info");
      onRefreshAll();
    } catch (err) {
      notify(err instanceof Error ? err.message : "Retrait impossible.", "error");
    }
  };

  const handleCopyFollowup = async (item: FollowupCandidate) => {
    const text = [
      `Bonjour,`,
      ``,
      `Je me permets de revenir vers vous concernant ma candidature au poste de « ${item.title} » chez ${item.company} envoyée il y a ${item.days_since_application} jours.`,
      `Toujours très intéressé(e) par ce poste, je reste à votre entière disposition pour un échange.`,
      ``,
      `Cordialement,`,
    ].join("\n");
    try {
      await navigator.clipboard.writeText(text);
      notify(`Message de relance copié pour ${item.company}.`, "success");
    } catch {
      notify("Copie impossible sur ce navigateur.", "error");
    }
  };

  const counts = useMemo(
    () => ({
      all: applications.length,
      interview: applications.filter((a) => a.status === "interview").length,
      replied: applications.filter((a) => a.status === "replied").length,
      pending: applications.filter((a) => isPendingStatus(a.status)).length,
    }),
    [applications],
  );

  const visibleApps = useMemo(() => {
    if (filterKey === "interview") return applications.filter((a) => a.status === "interview");
    if (filterKey === "replied") return applications.filter((a) => a.status === "replied");
    if (filterKey === "pending") return applications.filter((a) => isPendingStatus(a.status));
    return applications;
  }, [applications, filterKey]);

  const countDue = followups.filter((f) => f.is_due).length;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4 border-b border-hairline pb-5">
        <div>
          <h1 className="font-editorial text-3xl font-medium text-ink">Suivi & Relances</h1>
          <p className="mt-1 text-sm text-ink-secondary">
            Suis tes candidatures envoyées, passe tes entretiens et copie une relance J+7 en 1 clic.
          </p>
        </div>
        <Button variant="primary" size="sm" onClick={() => setManualOpen(true)}>
          <Plus className="h-4 w-4" />
          Déclarer une candidature
        </Button>
      </div>

      <section className="grid grid-cols-2 gap-3 sm:grid-cols-3">
        <div className="rounded-md border border-hairline bg-surface p-4">
          <p className="text-xs text-ink-muted">Total suivi</p>
          <p className="mt-1 font-mono text-2xl tabular-nums text-ink">{totalApplications}</p>
        </div>
        <div className="rounded-md border border-hairline bg-surface p-4">
          <p className="text-xs text-ink-muted">Envoyées aujourd&apos;hui</p>
          <p className="mt-1 font-mono text-2xl tabular-nums text-ink">{appliedToday}</p>
        </div>
        <div className="rounded-md border border-hairline bg-surface p-4">
          <p className="text-xs text-ink-muted">Relances à prévoir</p>
          <p
            className={`mt-1 font-mono text-2xl tabular-nums ${countDue > 0 ? "text-warn" : "text-ink"}`}
          >
            {countDue}
          </p>
        </div>
      </section>
      {analytics ? (
        <section className="grid grid-cols-1 gap-3 sm:grid-cols-3 text-xs">
          <div className="rounded-md border border-hairline bg-canvas px-3.5 py-2.5 flex items-center justify-between">
            <span className="text-ink-muted">Offres en base</span>
            <span className="font-mono font-semibold text-ink tabular-nums">
              {analytics.kpis.offers_total}
            </span>
          </div>
          <div className="rounded-md border border-hairline bg-canvas px-3.5 py-2.5 flex items-center justify-between">
            <span className="text-ink-muted">Réponses / entretiens</span>
            <span className="font-mono font-semibold text-ok tabular-nums">
              {analytics.kpis.reply_total} (
              {analytics.kpis.applications_total > 0
                ? `${Math.round((analytics.kpis.reply_total / analytics.kpis.applications_total) * 100)} %`
                : "0 %"}
              )
            </span>
          </div>
          <div className="rounded-md border border-hairline bg-canvas px-3.5 py-2.5 flex items-center justify-between">
            <span className="text-ink-muted">Dernière collecte</span>
            <span className="font-mono text-ink-secondary">
              {analytics.freshness[0]?.age_hours != null
                ? `il y a ${Math.round(analytics.freshness[0].age_hours)} h`
                : "non exécutée"}
            </span>
          </div>
        </section>
      ) : null}

      {error ? <ErrorBanner message={error} onRetry={() => void loadBoard()} /> : null}
      {loading ? (
        <LoadingSkeleton rows={4} />
      ) : (
        <div className="grid gap-6 lg:grid-cols-3">
          <section className="space-y-3 lg:col-span-2">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="font-editorial text-xl font-medium text-ink">Candidatures enregistrées</h2>
              <div className="inline-flex flex-wrap rounded-md border border-hairline bg-surface p-0.5 text-xs">
                {(
                  [
                    { id: "all", label: `Toutes (${counts.all})` },
                    { id: "interview", label: `Entretiens (${counts.interview})` },
                    { id: "replied", label: `Réponses (${counts.replied})` },
                    { id: "pending", label: `En attente (${counts.pending})` },
                  ] as { id: BoardFilterKey; label: string }[]
                ).map((item) => (
                  <button
                    key={item.id}
                    type="button"
                    onClick={() => setFilterKey(item.id)}
                    className={`rounded px-2.5 py-1 font-medium cursor-pointer tabular-nums ${
                      filterKey === item.id
                        ? "bg-subtle text-editorial"
                        : "text-ink-secondary hover:text-ink"
                    }`}
                  >
                    {item.label}
                  </button>
                ))}
              </div>
            </div>

            {visibleApps.length === 0 ? (
              <EmptyState
                title="Aucune candidature dans cette vue"
                description="Déclare un envoi effectué sur un site recruteur ou depuis le panneau d'une offre."
                action={
                  filterKey !== "all" ? (
                    <Button variant="secondary" onClick={() => setFilterKey("all")}>
                      Voir toutes les candidatures
                    </Button>
                  ) : (
                    <Button variant="primary" onClick={() => setManualOpen(true)}>
                      Déclarer une candidature
                    </Button>
                  )
                }
              />
            ) : (
              <ul role="list" className="divide-y divide-hairline rounded-md border border-hairline bg-surface">
                {visibleApps.map((app, idx) => (
                  <li
                    key={`${app.id ?? app.offer_id}-${idx}`}
                    className="flex flex-wrap items-center justify-between gap-3 px-4 py-3 hover:bg-subtle/25"
                  >
                    {app.offer_id ? (
                      <button
                        type="button"
                        onClick={() => onOpenOffer(app.offer_id)}
                        className="min-w-0 flex-1 text-left cursor-pointer group"
                      >
                        <p className="font-medium text-ink group-hover:text-editorial">
                          {app.title || "Candidature"}
                        </p>
                        <p className="mt-0.5 text-xs text-ink-secondary">
                          {app.company} ·{" "}
                          <span className="font-mono tabular-nums">{app.applied_at.slice(0, 10)}</span> ·{" "}
                          {formatChannelLabel(app.channel)}
                        </p>
                        {app.evidence ? (
                          <p className="mt-1 text-xs text-ink-muted line-clamp-1">{app.evidence}</p>
                        ) : null}
                      </button>
                    ) : (
                      <div className="min-w-0 flex-1">
                        <p className="font-medium text-ink">{app.title || "Candidature"}</p>
                        <p className="mt-0.5 text-xs text-ink-secondary">
                          {app.company} ·{" "}
                          <span className="font-mono tabular-nums">{app.applied_at.slice(0, 10)}</span> ·{" "}
                          {formatChannelLabel(app.channel)}
                        </p>
                      </div>
                    )}

                    <div className="flex shrink-0 items-center gap-2">
                      <StatusBadge status={app.status} />
                      {app.offer_id ? (
                        <select
                          aria-label={`Avancement pour ${app.title || app.company}`}
                          value={
                            app.status === "interview"
                              ? "interview"
                              : app.status === "replied"
                                ? "replied"
                                : "applied"
                          }
                          onChange={(e) =>
                            void handleMarkStatus(
                              app.offer_id,
                              e.target.value as "applied" | "replied" | "interview",
                            )
                          }
                          className="rounded border border-hairline bg-canvas px-2 py-1 text-xs text-ink"
                        >
                          <option value="applied">Envoyée</option>
                          <option value="replied">Réponse reçue</option>
                          <option value="interview">Entretien</option>
                        </select>
                      ) : null}
                      {app.offer_id && app.manual ? (
                        <Button
                          variant="ghost"
                          size="sm"
                          aria-label={`Retirer ${app.title || app.company}`}
                          title="Retirer cette candidature manuelle"
                          onClick={() => void handleWithdrawManual(app)}
                        >
                          <Trash2 className="h-3.5 w-3.5 text-ink-muted hover:text-err" />
                        </Button>
                      ) : null}
                    </div>
                  </li>
                ))}
                {applications.length < totalApplications && appsLimit < 500 ? (
                  <li className="flex items-center justify-between bg-subtle/40 px-4 py-2.5 text-xs">
                    <span className="font-mono text-ink-muted tabular-nums">
                      Affichage {applications.length} sur {totalApplications}
                    </span>
                    <Button variant="secondary" size="sm" onClick={() => setAppsLimit(500)}>
                      Charger jusqu&apos;à 500
                    </Button>
                  </li>
                ) : null}
              </ul>
            )}
          </section>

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
                      <Badge tone={item.is_due ? "warn" : "neutral"} mono>
                        J+{item.days_since_application}
                      </Badge>
                    </div>
                    <Button
                      variant="secondary"
                      size="sm"
                      className="w-full"
                      onClick={() => void handleCopyFollowup(item)}
                    >
                      <Copy className="h-3.5 w-3.5" />
                      Copier relance J+7
                    </Button>
                  </article>
                ))}
              </div>
            )}
          </aside>
        </div>
      )}

      <ManualApplicationModal
        open={manualOpen}
        onClose={() => setManualOpen(false)}
        onSaved={onRefreshAll}
        notify={notify}
      />
    </div>
  );
}
