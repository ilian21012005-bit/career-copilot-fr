import { useEffect, useMemo, useRef, useState } from "react";
import {
  Briefcase,
  Building2,
  CheckSquare,
  HelpCircle,
  LayoutDashboard,
  Moon,
  Play,
  Plus,
  Search,
  SlidersHorizontal,
  Sun,
} from "lucide-react";
import type { NavTab } from "../lib/types";
import { useFocusTrap } from "./UiPrimitives";

export interface PaletteCommand {
  id: string;
  label: string;
  hint: string;
  keywords: string;
  Icon: typeof LayoutDashboard;
  run: () => void;
}

export function CommandPalette({
  open,
  darkMode,
  onClose,
  onNavigate,
  onRunScan,
  onOpenImport,
  onToggleTheme,
  onOpenGuide,
}: {
  open: boolean;
  darkMode: boolean;
  onClose: () => void;
  onNavigate: (tab: NavTab) => void;
  onRunScan: () => void;
  onOpenImport: () => void;
  onToggleTheme: () => void;
  onOpenGuide: () => void;
}) {
  const [query, setQuery] = useState("");
  const [activeIdx, setActiveIdx] = useState(0);
  const boxRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  useFocusTrap(open, boxRef, onClose);

  useEffect(() => {
    if (open) {
      setQuery("");
      setActiveIdx(0);
      window.setTimeout(() => inputRef.current?.focus(), 10);
    }
  }, [open]);

  const commands = useMemo<PaletteCommand[]>(
    () => [
      {
        id: "nav-home",
        label: "Aller à Tableau de bord",
        hint: "Vue d'accueil",
        keywords: "accueil dashboard home priorites",
        Icon: LayoutDashboard,
        run: () => onNavigate("home"),
      },
      {
        id: "nav-offers",
        label: "Aller à Offres",
        hint: "Liste & tri",
        keywords: "offres stage alternance job filtre",
        Icon: Briefcase,
        run: () => onNavigate("offers"),
      },
      {
        id: "nav-prospecting",
        label: "Aller à Prospection PME",
        hint: "Candidatures spontanées",
        keywords: "pme sirene prospection spontanee",
        Icon: Building2,
        run: () => onNavigate("prospecting"),
      },
      {
        id: "nav-board",
        label: "Aller à Suivi & Relances",
        hint: "Candidatures envoyées",
        keywords: "suivi relance board entretien",
        Icon: CheckSquare,
        run: () => onNavigate("board"),
      },
      {
        id: "nav-setup",
        label: "Aller à Mon profil",
        hint: "CV PDF, critères, clés",
        keywords: "profil setup cv reglages parametres",
        Icon: SlidersHorizontal,
        run: () => onNavigate("setup"),
      },
      {
        id: "act-scan",
        label: "Trouver de nouvelles offres maintenant",
        hint: "Collecte multi-sources",
        keywords: "scan recherche collecte trouver offres",
        Icon: Play,
        run: onRunScan,
      },
      {
        id: "act-import",
        label: "Importer une offre par URL ou texte",
        hint: "Ajout manuel",
        keywords: "importer url lien offre ajouter",
        Icon: Plus,
        run: onOpenImport,
      },
      {
        id: "act-theme",
        label: darkMode ? "Passer en thème clair (Papier)" : "Passer en thème sombre (Encre)",
        hint: "Apparence",
        keywords: "theme clair sombre dark light papier encre",
        Icon: darkMode ? Sun : Moon,
        run: onToggleTheme,
      },
      {
        id: "act-guide",
        label: "Ouvrir le Guide & Aide",
        hint: "Documentation rapide",
        keywords: "aide guide doc raccourcis",
        Icon: HelpCircle,
        run: onOpenGuide,
      },
    ],
    [darkMode, onNavigate, onRunScan, onOpenImport, onToggleTheme, onOpenGuide],
  );

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return commands;
    return commands.filter(
      (c) =>
        c.label.toLowerCase().includes(q) ||
        c.hint.toLowerCase().includes(q) ||
        c.keywords.toLowerCase().includes(q),
    );
  }, [commands, query]);

  useEffect(() => {
    setActiveIdx(0);
  }, [query]);

  if (!open) return null;

  const exec = (cmd?: PaletteCommand) => {
    if (!cmd) return;
    onClose();
    cmd.run();
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-start justify-center bg-black/50 px-4 pt-20"
      role="dialog"
      aria-modal="true"
      aria-label="Palette de commandes rapides"
      onClick={(ev) => {
        if (ev.target === ev.currentTarget) onClose();
      }}
      onKeyDown={(ev) => {
        if (ev.key === "Escape") onClose();
      }}
    >
      <div
        ref={boxRef}
        className="w-full max-w-lg overflow-hidden rounded-md border border-hairline bg-surface shadow-xl"
      >
        <div className="flex items-center gap-2 border-b border-hairline px-3.5 py-2.5">
          <Search className="h-4 w-4 text-ink-muted shrink-0" />
          <input
            ref={inputRef}
            type="text"
            aria-label="Rechercher une vue ou une action"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            onKeyDown={(ev) => {
              if (ev.key === "ArrowDown") {
                ev.preventDefault();
                setActiveIdx((i) => Math.min(filtered.length - 1, i + 1));
              } else if (ev.key === "ArrowUp") {
                ev.preventDefault();
                setActiveIdx((i) => Math.max(0, i - 1));
              } else if (ev.key === "Enter") {
                ev.preventDefault();
                exec(filtered[activeIdx]);
              }
            }}
            placeholder="Aller à une vue ou lancer une action…"
            className="w-full bg-transparent text-sm text-ink placeholder:text-ink-muted focus:outline-none"
          />
          <span className="rounded border border-hairline px-1.5 py-0.5 font-mono text-[10px] text-ink-muted">
            Échap
          </span>
        </div>

        <ul className="max-h-72 overflow-y-auto py-1.5" aria-label="Commandes disponibles">
          {filtered.length === 0 ? (
            <li className="px-4 py-6 text-center text-xs text-ink-muted">
              Aucune commande correspondante.
            </li>
          ) : (
            filtered.map((cmd, idx) => {
              const active = idx === activeIdx;
              const Icon = cmd.Icon;
              return (
                <li key={cmd.id}>
                  <button
                    type="button"
                    onMouseEnter={() => setActiveIdx(idx)}
                    onClick={() => exec(cmd)}
                    className={`flex w-full items-center justify-between gap-3 px-4 py-2 text-left text-xs cursor-pointer ${
                      active ? "bg-subtle text-editorial font-medium" : "text-ink hover:bg-subtle/50"
                    }`}
                  >
                    <span className="inline-flex items-center gap-2.5">
                      <Icon className="h-4 w-4 shrink-0" />
                      <span>{cmd.label}</span>
                    </span>
                    <span className="text-[11px] text-ink-muted">{cmd.hint}</span>
                  </button>
                </li>
              );
            })
          )}
        </ul>
      </div>
    </div>
  );
}
