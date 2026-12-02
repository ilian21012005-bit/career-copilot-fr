import { useState } from "react";
import { Download, ShieldAlert, Trash2 } from "lucide-react";
import { api } from "../lib/api";
import { Button, ModalShell } from "./UiPrimitives";

export function RgpdCard({
  onPurged,
  notify,
}: {
  onPurged: () => void;
  notify: (text: string, tone?: "info" | "success" | "error") => void;
}) {
  const [exporting, setExporting] = useState(false);
  const [purgeOpen, setPurgeOpen] = useState(false);
  const [confirmText, setConfirmText] = useState("");
  const [purging, setPurging] = useState(false);

  const handleExport = async () => {
    setExporting(true);
    try {
      const archive = await api.exportRgpdData();
      const blob = new Blob([JSON.stringify(archive, null, 2)], { type: "application/json" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `career-copilot-export-${new Date().toISOString().slice(0, 10)}.json`;
      a.click();
      window.setTimeout(() => URL.revokeObjectURL(url), 10_000);
      notify("Export RGPD (Art. 20) téléchargé.", "success");
    } catch (err) {
      notify(err instanceof Error ? err.message : "Échec de l'export RGPD.", "error");
    } finally {
      setExporting(false);
    }
  };

  const handlePurge = async () => {
    if (confirmText.trim() !== "SUPPRIMER") return;
    setPurging(true);
    try {
      const res = await api.purgeRgpdData();
      setPurgeOpen(false);
      setConfirmText("");
      notify(`Données locales effacées (${res.removed.length} élément(s)).`, "success");
      onPurged();
    } catch (err) {
      notify(err instanceof Error ? err.message : "Échec de l'effacement RGPD.", "error");
    } finally {
      setPurging(false);
    }
  };

  return (
    <section className="rounded-md border border-hairline bg-surface p-4 space-y-3">
      <div className="flex items-center justify-between">
        <h2 className="font-editorial text-lg font-medium text-ink">Mes données (RGPD)</h2>
        <ShieldAlert className="h-4 w-4 text-ink-muted" />
      </div>
      <p className="text-xs text-ink-secondary">
        Portabilité complète JSON (Art. 20) ou suppression locale immédiate (Art. 17).
      </p>
      <div className="space-y-2">
        <Button
          variant="secondary"
          size="sm"
          className="w-full"
          disabled={exporting}
          onClick={() => void handleExport()}
        >
          <Download className="h-3.5 w-3.5" />
          {exporting ? "Préparation…" : "Exporter mes données (JSON — Art. 20)"}
        </Button>
        <Button
          variant="danger"
          size="sm"
          className="w-full"
          onClick={() => {
            setConfirmText("");
            setPurgeOpen(true);
          }}
        >
          <Trash2 className="h-3.5 w-3.5" />
          Effacer toutes les données locales (Art. 17)
        </Button>
      </div>

      <ModalShell
        open={purgeOpen}
        title="Effacer toutes les données locales ?"
        onClose={() => setPurgeOpen(false)}
      >
        <div className="space-y-3 text-sm text-ink-secondary">
          <p>
            Cette action supprime définitivement ton profil, la base SQLite des offres et
            candidatures, ainsi que tes dossiers CV/lettres générés dans cet espace local.
          </p>
          <div>
            <label htmlFor="rgpd-confirm-input" className="block text-xs font-medium text-ink">
              Tape <span className="font-mono font-semibold text-err">SUPPRIMER</span> pour
              confirmer
            </label>
            <input
              id="rgpd-confirm-input"
              type="text"
              value={confirmText}
              onChange={(e) => setConfirmText(e.target.value)}
              placeholder="SUPPRIMER"
              className="mt-1 w-full rounded-md border border-hairline bg-canvas px-3 py-1.5 font-mono text-sm text-ink"
            />
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <Button variant="ghost" onClick={() => setPurgeOpen(false)}>
              Annuler
            </Button>
            <Button
              variant="danger"
              disabled={purging || confirmText.trim() !== "SUPPRIMER"}
              onClick={() => void handlePurge()}
            >
              {purging ? "Suppression…" : "Confirmer l'effacement"}
            </Button>
          </div>
        </div>
      </ModalShell>
    </section>
  );
}
