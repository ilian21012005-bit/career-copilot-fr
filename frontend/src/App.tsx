import { lazy, Suspense, useCallback, useEffect, useState } from "react";
import { AppShell } from "./components/AppShell";
import { AuthGate } from "./components/AuthGate";
import { CommandPalette } from "./components/CommandPalette";
import { GuideModal } from "./components/GuideModal";
import { OfferDrawer } from "./components/OfferDrawer";
import { ErrorBoundary, LoadingSkeleton } from "./components/UiPrimitives";
import {
  ApiError,
  IS_DEMO_STATIC,
  UNAUTHORIZED_EVENT,
  api,
  consumeBootstrapFragment,
  getStoredToken,
  setStoredToken,
} from "./lib/api";
import type { BookmarkletDraft, NavTab, StatusResponse, ToastMessage } from "./lib/types";
import { HomeView } from "./views/HomeView";
import { OffersView } from "./views/OffersView";

const ProspectingView = lazy(() =>
  import("./views/ProspectingView").then((m) => ({ default: m.ProspectingView })),
);
const BoardView = lazy(() =>
  import("./views/BoardView").then((m) => ({ default: m.BoardView })),
);
const SetupView = lazy(() =>
  import("./views/SetupView").then((m) => ({ default: m.SetupView })),
);

const VALID_TABS: NavTab[] = ["home", "offers", "prospecting", "board", "setup"];

function tabFromHash(): NavTab {
  const clean = window.location.hash.replace(/^#/, "").trim() as NavTab;
  return VALID_TABS.includes(clean) ? clean : "home";
}

function consumeImportDraftFromLocation(): BookmarkletDraft | null {
  const hash = window.location.hash || "";
  if (hash.startsWith("#import=")) {
    const sp = new URLSearchParams(hash.slice("#import=".length));
    window.history.replaceState(null, "", `${window.location.pathname}${window.location.search}#offers`);
    return {
      url: sp.get("url") || undefined,
      title: sp.get("title") || undefined,
      text: sp.get("text") || undefined,
    };
  }
  const sp = new URLSearchParams(window.location.search || "");
  const sharedUrl = sp.get("url");
  const sharedTitle = sp.get("title");
  const sharedText = sp.get("text");
  if (window.location.pathname === "/share" || sharedUrl || sharedTitle || sharedText) {
    window.history.replaceState(null, "", "/#offers");
    return {
      url: sharedUrl || undefined,
      title: sharedTitle || undefined,
      text: sharedText || undefined,
    };
  }
  return null;
}

export function App() {
  const [tab, setTab] = useState<NavTab>(() => tabFromHash());
  const [darkMode, setDarkMode] = useState<boolean>(() => {
    try {
      return window.localStorage.getItem("cc_theme") === "dark";
    } catch {
      return false;
    }
  });
  const [authenticated, setAuthenticated] = useState<boolean>(false);
  const [bootstrapping, setBootstrapping] = useState<boolean>(true);
  const [authBusy, setAuthBusy] = useState<boolean>(false);
  const [authError, setAuthError] = useState<string>("");

  const [status, setStatus] = useState<StatusResponse | null>(null);
  const [refreshKey, setRefreshKey] = useState(0);
  const [offersTrack, setOffersTrack] = useState<string>("");
  const [pendingImportDraft, setPendingImportDraft] = useState<BookmarkletDraft | null>(null);
  const [drawerOfferId, setDrawerOfferId] = useState<string | null>(null);
  const [guideOpen, setGuideOpen] = useState<boolean>(false);
  const [paletteOpen, setPaletteOpen] = useState<boolean>(false);
  const [toasts, setToasts] = useState<ToastMessage[]>([]);

  const notify = useCallback(
    (
      text: string,
      tone: "info" | "success" | "error" = "info",
      action?: { label: string; onClick: () => void },
    ) => {
      const id = Date.now() + Math.floor(Math.random() * 1000);
      setToasts((prev) => [
        ...prev.slice(-2),
        { id, text, tone, actionLabel: action?.label, onAction: action?.onClick },
      ]);
      window.setTimeout(
        () => {
          setToasts((prev) => prev.filter((t) => t.id !== id));
        },
        action ? 5500 : 4200,
      );
    },
    [],
  );

  useEffect(() => {
    document.documentElement.classList.toggle("dark", darkMode);
    try {
      window.localStorage.setItem("cc_theme", darkMode ? "dark" : "light");
    } catch {
      // ignore storage errors
    }
  }, [darkMode]);

  useEffect(() => {
    const syncHash = () => {
      setDrawerOfferId(null);
      const imp = consumeImportDraftFromLocation();
      if (imp) {
        setPendingImportDraft(imp);
        setTab("offers");
        return;
      }
      setTab(tabFromHash());
    };
    syncHash();
    window.addEventListener("hashchange", syncHash);
    return () => window.removeEventListener("hashchange", syncHash);
  }, []);

  const verifyAndLoadShell = useCallback(
    async (tokenCandidate?: string) => {
      const st = await api.getStatus(tokenCandidate);
      if (tokenCandidate) {
        setStoredToken(tokenCandidate);
      }
      setStatus(st);
      setAuthenticated(true);
    },
    [],
  );

  useEffect(() => {
    let active = true;
    const init = async () => {
      try {
        if (IS_DEMO_STATIC && active) {
          await verifyAndLoadShell();
          return;
        }
        const exchanged = await consumeBootstrapFragment();
        const tok = exchanged || getStoredToken();
        if (tok && active) {
          await verifyAndLoadShell(tok);
        }
      } catch (err) {
        if (active) {
          setAuthenticated(false);
          if (err instanceof ApiError) {
            if (err.code === "invalid_bootstrap" || err.code === "stale_server") {
              setStoredToken("");
              setAuthError(err.message);
            } else if (err.status === 401) {
              setStoredToken("");
              setAuthError(
                "Session expirée ou clé d'accès modifiée — reconnecte-toi ou relance career-copilot start.",
              );
            } else {
              setAuthError(
                `Serveur local indisponible (HTTP ${err.status}) — recharge la page ou vérifie career-copilot start.`,
              );
            }
          } else {
            setAuthError(
              "Impossible de joindre le serveur local Career Copilot — vérifie qu'il tourne puis recharge.",
            );
          }
        }
      } finally {
        if (active) setBootstrapping(false);
      }
    };
    void init();
    return () => {
      active = false;
    };
  }, [verifyAndLoadShell]);

  useEffect(() => {
    const onUnauthorized = () => {
      setAuthenticated(false);
      setStatus(null);
      setDrawerOfferId(null);
      setAuthError(
        "Session expirée ou serveur redémarré avec une nouvelle clé — reconnecte-toi.",
      );
    };
    window.addEventListener(UNAUTHORIZED_EVENT, onUnauthorized);
    return () => window.removeEventListener(UNAUTHORIZED_EVENT, onUnauthorized);
  }, []);

  useEffect(() => {
    const onKey = (ev: KeyboardEvent) => {
      if (!authenticated) return;
      if ((ev.metaKey || ev.ctrlKey) && ev.key.toLowerCase() === "k") {
        ev.preventDefault();
        setPaletteOpen((p) => !p);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [authenticated]);

  const handleSubmitToken = async (token: string) => {
    setAuthBusy(true);
    setAuthError("");
    try {
      await verifyAndLoadShell(token);
      setStoredToken(token);
      setRefreshKey((k) => k + 1);
    } catch (err) {
      setStoredToken("");
      setAuthError(
        err instanceof ApiError
          ? err.status === 401
            ? "Clé d'accès refusée par le serveur local."
            : `Connexion locale impossible (code ${err.status}) : ${err.message}. Vérifie qu'une ancienne fenêtre du serveur n'est pas déjà ouverte.`
          : "Impossible de joindre Career Copilot en local.",
      );
    } finally {
      setAuthBusy(false);
    }
  };

  const handleRefreshAll = useCallback(() => {
    setRefreshKey((k) => k + 1);
    void verifyAndLoadShell().catch(() => {
      // silent refresh fallback
    });
  }, [verifyAndLoadShell]);

  const navigateTab = (next: NavTab, trackFilter?: string) => {
    setDrawerOfferId(null);
    if (trackFilter !== undefined) {
      setOffersTrack(trackFilter);
    }
    setTab(next);
    window.location.hash = next;
  };

  const handleLogout = () => {
    setStoredToken("");
    setAuthenticated(false);
    setStatus(null);
    setDrawerOfferId(null);
  };

  if (bootstrapping) {
    return (
      <main className="flex min-h-screen items-center justify-center bg-canvas text-sm text-ink-secondary">
        Initialisation de Career Copilot FR…
      </main>
    );
  }

  if (!authenticated) {
    return <AuthGate onSubmitToken={handleSubmitToken} busy={authBusy} error={authError} />;
  }

  return (
    <>
      <AppShell
        activeTab={tab}
        onSelectTab={navigateTab}
        darkMode={darkMode}
        onToggleTheme={() => setDarkMode((d) => !d)}
        onOpenGuide={() => setGuideOpen(true)}
        onOpenPalette={() => setPaletteOpen(true)}
        onLogout={handleLogout}
        version={status?.version || "6.0.0"}
        workspaceLabel={status?.workspace_label || ""}
        candidateName={status?.candidate_name || ""}
        wideContent={tab === "offers"}
      >
        {tab === "home" ? (
          <HomeView
            status={status}
            refreshKey={refreshKey}
            onOpenOffer={setDrawerOfferId}
            onNavigate={navigateTab}
            onRefreshAll={handleRefreshAll}
            notify={notify}
          />
        ) : null}
        {tab === "offers" ? (
          <OffersView
            status={status}
            trackFilter={offersTrack}
            onTrackFilterChange={setOffersTrack}
            pendingImportDraft={pendingImportDraft}
            onClearImportDraft={() => setPendingImportDraft(null)}
            refreshKey={refreshKey}
            onOpenOffer={setDrawerOfferId}
            onNavigate={navigateTab}
            onRefreshAll={handleRefreshAll}
            notify={notify}
          />
        ) : null}
        {tab === "prospecting" ? (
          <ErrorBoundary key="prospecting">
            <Suspense fallback={<LoadingSkeleton rows={4} />}>
              <ProspectingView
                status={status}
                onCreatedOffer={(newId) => {
                  handleRefreshAll();
                  setDrawerOfferId(newId);
                }}
                notify={notify}
              />
            </Suspense>
          </ErrorBoundary>
        ) : null}
        {tab === "board" ? (
          <ErrorBoundary key="board">
            <Suspense fallback={<LoadingSkeleton rows={4} />}>
              <BoardView
                status={status}
                refreshKey={refreshKey}
                onOpenOffer={setDrawerOfferId}
                onRefreshAll={handleRefreshAll}
                notify={notify}
              />
            </Suspense>
          </ErrorBoundary>
        ) : null}
        {tab === "setup" ? (
          <ErrorBoundary key="setup">
            <Suspense fallback={<LoadingSkeleton rows={4} />}>
              <SetupView
                refreshKey={refreshKey}
                onRefreshAll={handleRefreshAll}
                onPurged={() => setOffersTrack("")}
                notify={notify}
              />
            </Suspense>
          </ErrorBoundary>
        ) : null}
      </AppShell>

      <OfferDrawer
        offerId={drawerOfferId}
        candidateName={status?.candidate_name || ""}
        onClose={() => setDrawerOfferId(null)}
        onChanged={handleRefreshAll}
        onQuickDismiss={(cur) => {
          const prevStatus = cur.status === "ignored" ? "new" : cur.status;
          setDrawerOfferId(null);
          notify("Offre archivée.", "info", {
            label: "Annuler",
            onClick: () => {
              void api
                .updateOfferStatus(cur.id, prevStatus)
                .then(() => {
                  handleRefreshAll();
                  setDrawerOfferId(cur.id);
                })
                .catch(() => {});
            },
          });
        }}
        notify={notify}
      />

      <GuideModal open={guideOpen} onClose={() => setGuideOpen(false)} />

      <CommandPalette
        open={paletteOpen}
        darkMode={darkMode}
        onClose={() => setPaletteOpen(false)}
        onNavigate={(nextTab) => navigateTab(nextTab)}
        onRunScan={() => {
          navigateTab("home");
          void api
            .triggerDailyRun()
            .then(() => notify("Collecte multi-sources lancée.", "success"))
            .catch((err) =>
              notify(err instanceof Error ? err.message : "Scan indisponible.", "error"),
            );
        }}
        onOpenImport={() => {
          setPendingImportDraft({});
          navigateTab("offers");
        }}
        onToggleTheme={() => setDarkMode((d) => !d)}
        onOpenGuide={() => setGuideOpen(true)}
      />

      {toasts.length > 0 ? (
        <div
          aria-live="polite"
          className="fixed bottom-16 left-4 right-4 z-50 flex flex-col gap-2 sm:left-auto sm:max-w-sm lg:bottom-4"
        >
          {toasts.map((t) => (
            <div
              key={t.id}
              className={`flex items-center justify-between gap-3 rounded-md border px-4 py-2.5 text-sm shadow-md bg-surface ${
                t.tone === "error"
                  ? "border-err text-err"
                  : t.tone === "success"
                    ? "border-ok text-ok"
                    : "border-hairline text-ink"
              }`}
            >
              <span>{t.text}</span>
              {t.actionLabel && t.onAction ? (
                <button
                  type="button"
                  onClick={() => {
                    t.onAction?.();
                    setToasts((prev) => prev.filter((item) => item.id !== t.id));
                  }}
                  className="shrink-0 rounded border border-hairline bg-canvas px-2 py-0.5 text-xs font-semibold text-editorial hover:bg-subtle cursor-pointer"
                >
                  {t.actionLabel}
                </button>
              ) : null}
            </div>
          ))}
        </div>
      ) : null}
    </>
  );
}
export default App;
