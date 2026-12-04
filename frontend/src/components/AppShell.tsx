import type { ReactNode } from "react";
import {
  Briefcase,
  Building2,
  CheckSquare,
  HelpCircle,
  LayoutDashboard,
  LogOut,
  Moon,
  Search,
  SlidersHorizontal,
  Sun,
} from "lucide-react";
import type { NavTab } from "../lib/types";
import { Button } from "./UiPrimitives";

const NAV_ITEMS: { id: NavTab; label: string; shortLabel: string; Icon: typeof LayoutDashboard }[] = [
  { id: "home", label: "Tableau de bord", shortLabel: "Accueil", Icon: LayoutDashboard },
  { id: "offers", label: "Offres", shortLabel: "Offres", Icon: Briefcase },
  { id: "prospecting", label: "Prospection PME", shortLabel: "PME", Icon: Building2 },
  { id: "board", label: "Suivi & Relances", shortLabel: "Suivi", Icon: CheckSquare },
  { id: "setup", label: "Mon profil", shortLabel: "Profil", Icon: SlidersHorizontal },
];

export function AppShell({
  activeTab,
  onSelectTab,
  darkMode,
  onToggleTheme,
  onOpenGuide,
  onOpenPalette,
  onLogout,
  version,
  workspaceLabel,
  candidateName,
  wideContent = false,
  children,
}: {
  activeTab: NavTab;
  onSelectTab: (tab: NavTab) => void;
  darkMode: boolean;
  onToggleTheme: () => void;
  onOpenGuide: () => void;
  onOpenPalette?: () => void;
  onLogout: () => void;
  version: string;
  workspaceLabel: string;
  candidateName: string;
  wideContent?: boolean;
  children: ReactNode;
}) {
  const isDemoSpace =
    workspaceLabel.startsWith("career-copilot-demo") || workspaceLabel === "demo";
  const spaceDisplay = isDemoSpace
    ? "Mode Démo · Données fictives"
    : !workspaceLabel || workspaceLabel === "local"
      ? "Espace personnel"
      : workspaceLabel;
  const profileDisplay = candidateName || (isDemoSpace ? "Alex Martin" : "Profil non configuré");

  const navContent = (
    <div className="flex min-h-full flex-col justify-between p-4">
      <div>
        <div className="border-b border-hairline pb-4">
          <p className="font-mono text-[11px] uppercase tracking-wider text-ink-muted">
            Privé · 100 % local
          </p>
          <p className="mt-1 font-editorial text-2xl font-medium tracking-tight text-ink">
            Career Copilot
          </p>
          <div className="mt-2.5 rounded border border-hairline bg-canvas px-2.5 py-1.5 text-xs">
            <p className="truncate font-medium text-ink">{profileDisplay}</p>
            <p className="truncate text-[11px] text-ink-muted">{spaceDisplay}</p>
          </div>
          {onOpenPalette ? (
            <button
              type="button"
              onClick={onOpenPalette}
              className="mt-2.5 flex w-full items-center justify-between rounded border border-hairline bg-canvas px-2.5 py-1.5 text-xs text-ink-secondary hover:bg-subtle cursor-pointer"
            >
              <span className="inline-flex items-center gap-1.5">
                <Search className="h-3.5 w-3.5" />
                Action rapide
              </span>
              <span className="font-mono text-[10px] text-ink-muted">Ctrl+K</span>
            </button>
          ) : null}
        </div>

        <nav className="mt-5 space-y-1" aria-label="Navigation principale">
          {NAV_ITEMS.map(({ id, label, Icon }) => {
            const active = activeTab === id;
            return (
              <button
                key={id}
                type="button"
                onClick={() => onSelectTab(id)}
                aria-current={active ? "page" : undefined}
                className={`flex w-full items-center gap-2.5 rounded-md px-3 py-2 text-left text-sm transition-colors cursor-pointer ${
                  active
                    ? "bg-subtle font-semibold text-editorial"
                    : "text-ink-secondary hover:bg-subtle/60 hover:text-ink"
                }`}
              >
                <Icon className="h-4 w-4 shrink-0" />
                <span>{label}</span>
              </button>
            );
          })}
        </nav>
      </div>

      <div className="space-y-2 border-t border-hairline pt-4">
        <div className="flex items-center justify-between text-xs text-ink-muted">
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2 w-2 rounded-full bg-ok" aria-hidden="true" />
            Mode local actif
          </span>
          <span className="font-mono">v{version || "5.5.0"}</span>
        </div>
        <Button variant="secondary" size="sm" className="w-full" onClick={onOpenGuide}>
          <HelpCircle className="h-3.5 w-3.5" />
          Guide & Aide
        </Button>
        <div className="flex items-center gap-2">
          <Button variant="secondary" size="sm" className="flex-1" onClick={onToggleTheme}>
            {darkMode ? <Sun className="h-3.5 w-3.5" /> : <Moon className="h-3.5 w-3.5" />}
            {darkMode ? "Papier" : "Encre"}
          </Button>
          <Button
            variant="ghost"
            size="sm"
            onClick={onLogout}
            title="Changer de clé d'accès"
            aria-label="Déconnexion"
          >
            <LogOut className="h-3.5 w-3.5" />
          </Button>
        </div>
        <a
          href="https://github.com/ilian21012005-bit/career-copilot-fr"
          target="_blank"
          rel="noopener noreferrer"
          className="flex items-center justify-between pt-1 text-[11px] text-ink-muted hover:text-editorial"
        >
          <span>Open Source · AGPL-3.0</span>
          <span>Code source ↗</span>
        </a>
      </div>
    </div>
  );

  return (
    <div className="min-h-screen bg-canvas text-ink lg:flex">
      <header className="sticky top-0 z-30 flex items-center justify-between border-b border-hairline bg-surface px-4 py-3 lg:hidden">
        <div className="min-w-0">
          <span className="font-editorial text-xl font-medium text-ink">Career Copilot FR</span>
          <p className="truncate font-mono text-[11px] text-ink-muted">
            {profileDisplay} · {spaceDisplay}
          </p>
        </div>
        <div className="flex items-center gap-1.5">
          <Button variant="ghost" size="sm" onClick={onOpenGuide} aria-label="Guide et aide">
            <HelpCircle className="h-4 w-4" />
          </Button>
          <Button
            variant="ghost"
            size="sm"
            onClick={onToggleTheme}
            aria-label="Basculer le thème"
          >
            {darkMode ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
          </Button>
          <Button
            variant="ghost"
            size="sm"
            onClick={onLogout}
            title="Changer de clé d'accès"
            aria-label="Déconnexion"
          >
            <LogOut className="h-4 w-4" />
          </Button>
        </div>
      </header>

      <aside className="hidden lg:sticky lg:top-0 lg:flex lg:h-dvh lg:w-60 lg:shrink-0 lg:flex-col lg:overflow-y-auto lg:border-r lg:border-hairline lg:bg-surface">
        {navContent}
      </aside>

      <main
        className={`min-w-0 flex-1 ${
          wideContent
            ? "px-3 pt-4 pb-24 sm:px-5 lg:px-6 lg:py-5"
            : "px-4 pt-6 pb-24 sm:px-8 lg:py-8 lg:pb-8"
        }`}
      >
        <div className={wideContent ? "mx-auto max-w-none" : "mx-auto max-w-6xl"}>
          {isDemoSpace ? (
            <div className="mb-4 rounded-md border border-editorial/30 bg-surface px-4 py-2 text-xs text-ink-secondary">
              <span className="font-semibold text-editorial">Mode Démo (Alex Martin)</span> —
              Jeu de données 100 % fictif. Lance{" "}
              <code className="font-mono text-ink">career-copilot start</code> sur ton poste pour
              créer ton espace privé.
            </div>
          ) : null}
          {children}
        </div>
      </main>

      <nav
        aria-label="Navigation mobile"
        className="fixed bottom-0 inset-x-0 z-30 grid grid-cols-5 border-t border-hairline bg-surface lg:hidden"
      >
        {NAV_ITEMS.map(({ id, shortLabel, Icon }) => {
          const active = activeTab === id;
          return (
            <button
              key={id}
              type="button"
              onClick={() => onSelectTab(id)}
              aria-current={active ? "page" : undefined}
              className={`flex min-h-11 flex-col items-center justify-center gap-0.5 py-2 text-[11px] font-medium cursor-pointer ${
                active ? "text-editorial bg-subtle/60" : "text-ink-secondary hover:text-ink"
              }`}
            >
              <Icon className="h-4 w-4" />
              <span>{shortLabel}</span>
            </button>
          );
        })}
      </nav>
    </div>
  );
}
