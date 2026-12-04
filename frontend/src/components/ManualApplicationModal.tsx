import { useEffect, useState, type FormEvent } from "react";
import { api } from "../lib/api";
import type { NotifyFn } from "../lib/types";
import { Button, ModalShell } from "./UiPrimitives";

const CHANNEL_OPTIONS = [
  "Portail recruteur",
  "Email direct",
  "LinkedIn - WTTJ",
  "Candidature spontanée",
  "Autre",
];

export function ManualApplicationModal({
  open,
  defaultContract = "stage",
  onClose,
  onSaved,
  notify,
}: {
  open: boolean;
  defaultContract?: string;
  onClose: () => void;
  onSaved: () => void;
  notify: NotifyFn;
}) {
  const [url, setUrl] = useState("");
  const [title, setTitle] = useState("");
  const [company, setCompany] = useState("");
  const [contract, setContract] = useState(defaultContract);
  const [channel, setChannel] = useState(CHANNEL_OPTIONS[0]);
  const [note, setNote] = useState("");
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    if (open) {
      setContract(defaultContract);
      return;
    }
    setUrl("");
    setTitle("");
    setCompany("");
    setContract(defaultContract);
    setChannel(CHANNEL_OPTIONS[0]);
    setNote("");
  }, [open, defaultContract]);

  const canSubmit = Boolean(url.trim() || (title.trim() && company.trim()));

  const handleSubmit = async (ev: FormEvent) => {
    ev.preventDefault();
    if (!canSubmit) return;
    setSubmitting(true);
    try {
      const cleanUrl = url.trim();
      const cleanChannel = channel.trim() || "Portail recruteur";
      const cleanNote = note.trim();
      let declared = false;
      let alreadyRecorded = false;

      if (cleanUrl) {
        try {
          const res = await api.declareManualApplication({
            url: cleanUrl,
            channel: cleanChannel,
            note: cleanNote,
          });
          declared = true;
          alreadyRecorded = res.changed === false;
        } catch (firstErr) {
          const msg = firstErr instanceof Error ? firstErr.message.toLowerCase() : "";
          if (!msg.includes("introuvable") && !msg.includes("404")) throw firstErr;
        }
      }

      if (!declared) {
        const imported = await api.importOffer({
          url: cleanUrl || undefined,
          title: title.trim() || undefined,
          company: company.trim() || undefined,
          contract,
          fetch_remote: Boolean(cleanUrl && !title.trim()),
        });
        const importedId = String(imported.offer?.id || "").trim();
        if (!importedId) {
          throw new Error("Renseigne l'intitulé du poste et l'entreprise pour enregistrer cette candidature.");
        }
        const res = await api.declareManualApplication({
          offer_id: importedId,
          channel: cleanChannel,
          note: cleanNote,
        });
        alreadyRecorded = res.changed === false;
      }

      onClose();
      notify(
        alreadyRecorded
          ? "Cette candidature était déjà enregistrée dans ton suivi."
          : "Candidature enregistrée dans le suivi (relance J+7 active).",
        alreadyRecorded ? "info" : "success",
      );
      onSaved();
    } catch (err) {
      notify(
        err instanceof Error
          ? err.message
          : "Impossible d'enregistrer — renseigne le poste et l'entreprise.",
        "error",
      );
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <ModalShell open={open} title="Déclarer une candidature" onClose={onClose}>
      <form onSubmit={handleSubmit} className="space-y-3">
        <p className="text-xs text-ink-secondary">
          Colle le lien d&apos;une annonce (même trouvée ailleurs) ou renseigne le poste et
          l&apos;entreprise pour activer le suivi et la relance J+7.
        </p>
        <div>
          <label htmlFor="man-url" className="block text-xs font-medium text-ink-secondary">
            Lien de l&apos;annonce (optionnel si poste + entreprise remplis)
          </label>
          <input
            id="man-url"
            type="url"
            value={url}
            onChange={(e) => setUrl(e.target.value)}
            placeholder="https://www.welcometothejungle.com/..."
            className="mt-1 w-full rounded-md border border-hairline bg-canvas px-3 py-1.5 text-sm text-ink"
          />
        </div>
        <div className="grid gap-3 sm:grid-cols-2">
          <div>
            <label htmlFor="man-company" className="block text-xs font-medium text-ink-secondary">
              Entreprise
            </label>
            <input
              id="man-company"
              type="text"
              value={company}
              onChange={(e) => setCompany(e.target.value)}
              placeholder="Ex : Alan, Mirakl…"
              className="mt-1 w-full rounded-md border border-hairline bg-canvas px-3 py-1.5 text-sm text-ink"
            />
          </div>
          <div>
            <label htmlFor="man-title" className="block text-xs font-medium text-ink-secondary">
              Intitulé du poste
            </label>
            <input
              id="man-title"
              type="text"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="Ex : Stage Analyste Data"
              className="mt-1 w-full rounded-md border border-hairline bg-canvas px-3 py-1.5 text-sm text-ink"
            />
          </div>
        </div>
        <div className="grid gap-3 sm:grid-cols-2">
          <div>
            <label htmlFor="man-contract" className="block text-xs font-medium text-ink-secondary">
              Contrat
            </label>
            <select
              id="man-contract"
              value={contract}
              onChange={(e) => setContract(e.target.value)}
              className="mt-1 w-full rounded-md border border-hairline bg-canvas px-3 py-1.5 text-sm text-ink"
            >
              <option value="stage">Stage</option>
              <option value="alternance">Alternance</option>
              <option value="job_etudiant">Job étudiant</option>
            </select>
          </div>
          <div>
            <label htmlFor="man-channel" className="block text-xs font-medium text-ink-secondary">
              Canal utilisé
            </label>
            <select
              id="man-channel"
              value={channel}
              onChange={(e) => setChannel(e.target.value)}
              className="mt-1 w-full rounded-md border border-hairline bg-canvas px-3 py-1.5 text-sm text-ink"
            >
              {CHANNEL_OPTIONS.map((opt) => (
                <option key={opt} value={opt}>
                  {opt}
                </option>
              ))}
            </select>
          </div>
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
            placeholder="Ex : CV + lettre envoyés sur le portail carrière"
            className="mt-1 w-full rounded-md border border-hairline bg-canvas p-2 text-sm text-ink"
          />
        </div>
        <div className="flex justify-end gap-2 pt-2">
          <Button variant="ghost" onClick={onClose}>
            Annuler
          </Button>
          <Button type="submit" variant="primary" disabled={submitting || !canSubmit}>
            {submitting ? "Enregistrement…" : "Enregistrer"}
          </Button>
        </div>
      </form>
    </ModalShell>
  );
}
