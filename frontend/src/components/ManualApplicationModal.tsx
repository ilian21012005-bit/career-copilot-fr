import { useState, type FormEvent } from "react";
import { api } from "../lib/api";
import type { NotifyFn } from "../lib/types";
import { Button, ModalShell } from "./UiPrimitives";

export function ManualApplicationModal({
  open,
  onClose,
  onSaved,
  notify,
}: {
  open: boolean;
  onClose: () => void;
  onSaved: () => void;
  notify: NotifyFn;
}) {
  const [url, setUrl] = useState("");
  const [channel, setChannel] = useState("candidature-manuelle");
  const [note, setNote] = useState("");
  const [offerId, setOfferId] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const handleSubmit = async (ev: FormEvent) => {
    ev.preventDefault();
    if (!url.trim() && !offerId.trim()) return;
    setSubmitting(true);
    try {
      await api.declareManualApplication({
        offer_id: offerId.trim() || undefined,
        url: url.trim() || undefined,
        channel: channel.trim() || "candidature-manuelle",
        note: note.trim(),
      });
      setUrl("");
      setNote("");
      setOfferId("");
      onClose();
      notify("Candidature enregistrée dans le suivi (relance J+7 active).", "success");
      onSaved();
    } catch (err) {
      notify(err instanceof Error ? err.message : "Impossible d'enregistrer.", "error");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <ModalShell open={open} title="Déclarer une candidature" onClose={onClose}>
      <form onSubmit={handleSubmit} className="space-y-3">
        <div>
          <label htmlFor="man-url" className="block text-xs font-medium text-ink-secondary">
            URL de l&apos;annonce (recommandé)
          </label>
          <input
            id="man-url"
            type="url"
            value={url}
            onChange={(e) => setUrl(e.target.value)}
            placeholder="https://jobs.smartrecruiters.com/..."
            className="mt-1 w-full rounded-md border border-hairline bg-canvas px-3 py-1.5 text-sm text-ink"
          />
        </div>
        <div>
          <label htmlFor="man-channel" className="block text-xs font-medium text-ink-secondary">
            Canal utilisé
          </label>
          <input
            id="man-channel"
            type="text"
            value={channel}
            onChange={(e) => setChannel(e.target.value)}
            placeholder="Site entreprise, Email, LinkedIn…"
            className="mt-1 w-full rounded-md border border-hairline bg-canvas px-3 py-1.5 text-sm text-ink"
          />
        </div>
        <div>
          <label htmlFor="man-note" className="block text-xs font-medium text-ink-secondary">
            Note / preuve d&apos;envoi (optionnel)
          </label>
          <textarea
            id="man-note"
            rows={2}
            value={note}
            onChange={(e) => setNote(e.target.value)}
            placeholder="Ex : CV + lettre envoyés sur le portail SmartRecruiters"
            className="mt-1 w-full rounded-md border border-hairline bg-canvas p-2 text-sm text-ink"
          />
        </div>
        <details className="text-xs text-ink-muted">
          <summary className="cursor-pointer hover:text-ink">
            Ou rattacher via identifiant interne d&apos;offre
          </summary>
          <input
            id="man-oid"
            type="text"
            aria-label="Identifiant interne d'offre"
            value={offerId}
            onChange={(e) => setOfferId(e.target.value)}
            placeholder="Optionnel : identifiant technique de l'offre"
            className="mt-1.5 w-full rounded-md border border-hairline bg-canvas px-3 py-1.5 font-mono text-xs text-ink"
          />
        </details>
        <div className="flex justify-end gap-2 pt-2">
          <Button variant="ghost" onClick={onClose}>
            Annuler
          </Button>
          <Button
            type="submit"
            variant="primary"
            disabled={submitting || (!url.trim() && !offerId.trim())}
          >
            {submitting ? "Enregistrement…" : "Enregistrer"}
          </Button>
        </div>
      </form>
    </ModalShell>
  );
}
