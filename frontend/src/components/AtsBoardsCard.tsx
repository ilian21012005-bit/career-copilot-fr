import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Building2, Copy, PlusCircle, Puzzle, RotateCcw, Save } from "lucide-react";
import { api, getStoredToken } from "../lib/api";
import type { DiscoveredAtsEmployer, DiscoveredAtsResponse } from "../lib/types";
import { Badge, Button } from "./UiPrimitives";

const ATS_PROVIDERS: { key: string; label: string }[] = [
  { key: "smartrecruiters", label: "SmartRecruiters" },
  { key: "greenhouse", label: "Greenhouse" },
  { key: "ashby", label: "Ashby" },
  { key: "lever", label: "Lever" },
  { key: "teamtailor", label: "Teamtailor" },
  { key: "recruitee", label: "Recruitee" },
];

export function AtsBoardsCard({
  onSaved,
  notify,
}: {
  onSaved: () => void;
  notify: (text: string, tone?: "info" | "success" | "error") => void;
}) {
  const [boards, setBoards] = useState<Record<string, string>>({});
  const [defaults, setDefaults] = useState<Record<string, string>>({});
  const [discovered, setDiscovered] = useState<DiscoveredAtsResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);

  const loadBoards = useCallback(async () => {
    setLoading(true);
    try {
      const [cfg, disc] = await Promise.all([
        api.getRuntimeSettings(),
        api.getDiscoveredAts().catch(() => null),
      ]);
      setBoards(cfg.ats_boards || {});
      setDefaults(cfg.ats_defaults || {});
      setDiscovered(disc);
    } catch {
      // non-fatal
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadBoards();
  }, [loadBoards]);

  const handleSave = async (ev: FormEvent) => {
    ev.preventDefault();
    setSaving(true);
    try {
      const updated = await api.updateRuntimeSettings({ ats_boards: boards });
      setBoards(updated.ats_boards || {});
      const disc = await api.getDiscoveredAts().catch(() => null);
      setDiscovered(disc);
      notify("Entreprises directes enregistrées.", "success");
      onSaved();
    } catch (err) {
      notify(err instanceof Error ? err.message : "Échec de sauvegarde ATS.", "error");
    } finally {
      setSaving(false);
    }
  };

  const handleReset = async () => {
    setSaving(true);
    try {
      const updated = await api.updateRuntimeSettings({ ats_boards: {} });
      setBoards(updated.ats_boards || {});
      const disc = await api.getDiscoveredAts().catch(() => null);
      setDiscovered(disc);
      notify("Liste ATS réinitialisée aux entreprises vérifiées par défaut.", "info");
      onSaved();
    } catch (err) {
      notify(err instanceof Error ? err.message : "Erreur lors de la réinitialisation des tableaux ATS.", "error");
    } finally {
      setSaving(false);
    }
  };

  const handleAddDiscovered = async (item: DiscoveredAtsEmployer) => {
    const baseStr = (boards[item.provider] || defaults[item.provider] || "").trim();
    const entry = `${item.slug}:${item.label || item.slug}`;
    const nextStr = baseStr ? `${baseStr}, ${entry}` : entry;
    const nextBoards = { ...boards, [item.provider]: nextStr };
    setSaving(true);
    try {
      const updated = await api.updateRuntimeSettings({ ats_boards: nextBoards });
      setBoards(updated.ats_boards || {});
      const disc = await api.getDiscoveredAts().catch(() => null);
      setDiscovered(disc);
      notify(`${item.slug} ajouté au radar direct (${item.provider}).`, "success");
      onSaved();
    } catch (err) {
      notify(err instanceof Error ? err.message : "Ajout ATS impossible.", "error");
    } finally {
      setSaving(false);
    }
  };

  const handleCopyForExt = async (kind: "url" | "token") => {
    const val = kind === "url" ? window.location.origin : getStoredToken();
    if (!val) {
      notify("Valeur indisponible pour la copie.", "error");
      return;
    }
    try {
      await navigator.clipboard.writeText(val);
      notify(
        kind === "url" ? "URL locale copiée pour l'extension." : "Clé locale copiée pour l'extension.",
        "success",
      );
    } catch {
      notify("Copie impossible sur ce navigateur.", "error");
    }
  };

  if (loading) return null;

  const newDetected = (discovered?.items || []).filter((it) => !it.already_configured);
  const hostEntries = Object.entries(discovered?.breakdown_by_host || {});

  return (
    <div className="space-y-5">
      <section className="rounded-md border border-hairline bg-surface p-5 space-y-3 text-xs">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-hairline pb-3">
          <div className="flex items-center gap-2">
            <Puzzle className="h-5 w-5 text-editorial" />
            <div>
              <h2 className="font-editorial text-xl font-medium text-ink">
                Extension navigateur Co-pilot
              </h2>
              <p className="text-xs text-ink-secondary">
                Pré-remplissage humain + CV PDF sur les portails carrières, avec Copie express 1 clic.
              </p>
            </div>
          </div>
          <div className="flex flex-wrap gap-1.5">
            <Button type="button" variant="secondary" size="sm" onClick={() => void handleCopyForExt("url")}>
              <Copy className="h-3 w-3" />
              Copier URL locale
            </Button>
            <Button type="button" variant="secondary" size="sm" onClick={() => void handleCopyForExt("token")}>
              <Copy className="h-3 w-3" />
              Copier la clé
            </Button>
          </div>
        </div>
        <p className="text-ink-secondary leading-relaxed">
          Télécharge l&apos;archive Chrome/Firefox depuis les{" "}
          <a
            href="https://github.com/ilian21012005-bit/career-copilot-fr/releases/latest"
            target="_blank"
            rel="noopener noreferrer"
            className="font-medium text-editorial underline"
          >
            GitHub Releases ↗
          </a>{" "}
          (ou charge le dossier <code className="font-mono">extension/</code> en mode développeur
          dans <code className="font-mono">chrome://extensions</code> /{" "}
          <code className="font-mono">about:debugging</code>).
        </p>
      </section>

      <section className="rounded-md border border-hairline bg-surface p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-hairline pb-3">
          <div>
            <h2 className="font-editorial text-xl font-medium text-ink">
              Portails carrières directs
            </h2>
            <p className="text-xs text-ink-secondary">
              Collecte gratuite directement sur les sites carrières (liste FR vérifiée par défaut).
            </p>
          </div>
          <Badge tone="ok">Accès direct gratuit</Badge>
        </div>

        {discovered && discovered.total_offers_scanned > 0 ? (
          <div className="rounded-md border border-hairline bg-canvas p-3.5 space-y-2.5 text-xs">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="font-semibold text-ink">Origine des offres en base</span>
              <span className="font-mono text-[11px] text-ink-secondary">
                {discovered.direct_ats_offers} portail(s) direct(s) · {discovered.aggregator_offers}{" "}
                site(s) d&apos;annonces / {discovered.total_offers_scanned} total
              </span>
            </div>
            {hostEntries.length > 0 ? (
              <div className="flex flex-wrap gap-1.5">
                {hostEntries.map(([host, count]) => (
                  <Badge key={host} mono>
                    {host === "manual.local" ? "Import manuel" : host} ({count})
                  </Badge>
                ))}
              </div>
            ) : null}
            {newDetected.length > 0 ? (
              <div className="border-t border-hairline pt-2 space-y-1.5">
                <p className="text-[11px] text-ink-secondary">
                  Nouveaux portails recruteurs détectés dans tes offres :
                </p>
                <div className="flex flex-wrap gap-1.5">
                  {newDetected.map((item) => (
                    <Button
                      key={`${item.provider}-${item.slug}`}
                      type="button"
                      variant="secondary"
                      size="sm"
                      disabled={saving}
                      onClick={() => void handleAddDiscovered(item)}
                    >
                      <PlusCircle className="h-3 w-3" />
                      {item.slug} ({item.provider} · {item.offer_count})
                    </Button>
                  ))}
                </div>
              </div>
            ) : null}
          </div>
        ) : null}

        <details className="rounded-md border border-hairline bg-canvas p-3.5 text-xs">
          <summary className="cursor-pointer font-medium text-ink">
            Sources avancées (entreprises suivies manuellement ·{" "}
            {ATS_PROVIDERS.filter(({ key }) => Boolean((boards[key] || "").trim())).length} configurée(s))
          </summary>
          <form onSubmit={handleSave} className="mt-3 space-y-3">
            <div className="grid gap-3 sm:grid-cols-2">
              {ATS_PROVIDERS.map(({ key, label }) => (
                <div key={key}>
                  <label htmlFor={`ats-${key}`} className="block text-xs font-medium text-ink-secondary">
                    <Building2 className="mr-1 inline h-3.5 w-3.5 text-editorial" />
                    {label}
                  </label>
                  <input
                    id={`ats-${key}`}
                    type="text"
                    value={boards[key] || ""}
                    onChange={(e) => setBoards((prev) => ({ ...prev, [key]: e.target.value }))}
                    placeholder={defaults[key] || "identifiant:Entreprise, ..."}
                    className="mt-1 w-full rounded border border-hairline bg-surface px-2.5 py-1.5 font-mono text-xs text-ink"
                  />
                </div>
              ))}
            </div>
            <div className="flex flex-wrap justify-end gap-2">
              <Button type="button" variant="ghost" size="sm" disabled={saving} onClick={() => void handleReset()}>
                <RotateCcw className="h-3.5 w-3.5" />
                Défauts FR vérifiés
              </Button>
              <Button type="submit" variant="secondary" size="sm" disabled={saving}>
                <Save className="h-3.5 w-3.5" />
                {saving ? "Enregistrement…" : "Enregistrer la liste"}
              </Button>
            </div>
          </form>
        </details>
      </section>
    </div>
  );
}
