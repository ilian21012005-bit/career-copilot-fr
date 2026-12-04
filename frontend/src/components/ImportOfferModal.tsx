import { useEffect, useState, type FormEvent } from "react";
import { Bookmark, Copy } from "lucide-react";
import { api } from "../lib/api";
import type { BookmarkletDraft } from "../lib/types";
import { Button, ModalShell } from "./UiPrimitives";

export function ImportOfferModal({
  open,
  initialDraft,
  defaultContract = "stage",
  onClose,
  onImported,
  notify,
}: {
  open: boolean;
  initialDraft?: BookmarkletDraft | null;
  defaultContract?: string;
  onClose: () => void;
  onImported: (offerId: string) => void;
  notify: (text: string, tone?: "info" | "success" | "error") => void;
}) {
  const [url, setUrl] = useState("");
  const [title, setTitle] = useState("");
  const [company, setCompany] = useState("");
  const [city, setCity] = useState("");
  const [contract, setContract] = useState(defaultContract);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);

  const [showBookmarklet, setShowBookmarklet] = useState(false);
  const [bookmarkletCode, setBookmarkletCode] = useState("");
  const [bookmarkletBusy, setBookmarkletBusy] = useState(false);

  useEffect(() => {
    if (!open) {
      setUrl("");
      setTitle("");
      setCompany("");
      setCity("");
      setContract(defaultContract);
      setText("");
      setShowBookmarklet(false);
      return;
    }
    setContract(defaultContract);
    if (!initialDraft) return;
    if (initialDraft.url !== undefined) setUrl(initialDraft.url);
    if (initialDraft.title !== undefined) setTitle(initialDraft.title);
    if (initialDraft.text !== undefined) setText(initialDraft.text);
  }, [open, initialDraft, defaultContract]);

  const handleLoadBookmarklet = async () => {
    setShowBookmarklet((prev) => !prev);
    if (bookmarkletCode) return;
    setBookmarkletBusy(true);
    try {
      const origin = `${window.location.protocol}//${window.location.host}`;
      const res = await api.getOfferBookmarklet(origin);
      setBookmarkletCode(res.code);
    } catch (err) {
      notify(err instanceof Error ? err.message : "Bookmarklet indisponible.", "error");
    } finally {
      setBookmarkletBusy(false);
    }
  };

  const handleCopyBookmarklet = async () => {
    if (!bookmarkletCode) return;
    try {
      await navigator.clipboard.writeText(bookmarkletCode);
      notify("Favori copié — crée un nouveau favori et colle-le comme URL.", "success");
    } catch {
      notify("Copie presse-papiers refusée — copie le code manuellement.", "error");
    }
  };

  const handleSubmit = async (ev: FormEvent) => {
    ev.preventDefault();
    if (!title.trim() && !text.trim() && !url.trim()) return;
    setBusy(true);
    try {
      const res = await api.importOffer({
        url: url.trim() || undefined,
        title: title.trim() || undefined,
        company: company.trim() || undefined,
        city: city.trim() || undefined,
        contract,
        text: text.trim() || undefined,
        fetch_remote: Boolean(url.trim() && !text.trim()),
      });
      setUrl("");
      setTitle("");
      setCompany("");
      setCity("");
      setText("");
      onClose();
      notify("Offre importée et scorée.", "success");
      onImported(String(res.offer?.id || ""));
    } catch (err) {
      notify(err instanceof Error ? err.message : "Échec de l'import.", "error");
    } finally {
      setBusy(false);
    }
  };

  return (
    <ModalShell open={open} title="Importer une offre" onClose={onClose}>
      <form onSubmit={handleSubmit} className="space-y-3">
        <div className="flex items-center justify-between rounded border border-hairline bg-canvas px-3 py-2 text-xs">
          <span className="text-ink-secondary">Importer depuis LinkedIn, WTTJ, Indeed en 1 clic</span>
          <Button
            type="button"
            variant="ghost"
            size="sm"
            onClick={() => void handleLoadBookmarklet()}
          >
            <Bookmark className="h-3.5 w-3.5" />
            Raccourci favori (1 clic)
          </Button>
        </div>

        {showBookmarklet ? (
          <div className="rounded border border-hairline bg-subtle/50 p-3 space-y-2 text-xs">
            <p className="text-ink-secondary">
              Copie ce code et colle-le dans l&apos;URL d&apos;un nouveau favori navigateur : sur
              n&apos;importe quelle annonce, un clic ouvrira cet écran pré-rempli.
            </p>
            <div className="flex items-center gap-2">
              <input
                type="text"
                readOnly
                aria-label="Code du bookmarklet"
                value={bookmarkletBusy ? "Génération…" : bookmarkletCode}
                className="flex-1 rounded border border-hairline bg-surface px-2.5 py-1 font-mono text-[11px] text-ink"
              />
              <Button
                type="button"
                variant="secondary"
                size="sm"
                disabled={!bookmarkletCode}
                onClick={() => void handleCopyBookmarklet()}
              >
                <Copy className="h-3.5 w-3.5" />
                Copier
              </Button>
            </div>
          </div>
        ) : null}

        <div>
          <label htmlFor="imp-url" className="block text-xs font-medium text-ink-secondary">
            URL publique de l&apos;annonce (optionnel)
          </label>
          <input
            id="imp-url"
            type="url"
            value={url}
            onChange={(e) => setUrl(e.target.value)}
            placeholder="https://example.org/offres/..."
            className="mt-1 w-full rounded-md border border-hairline bg-canvas px-3 py-1.5 text-sm text-ink"
          />
        </div>
        <div className="grid gap-3 sm:grid-cols-2">
          <div>
            <label htmlFor="imp-title" className="block text-xs font-medium text-ink-secondary">
              Intitulé du poste
            </label>
            <input
              id="imp-title"
              type="text"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="ex : Stage DevSecOps"
              className="mt-1 w-full rounded-md border border-hairline bg-canvas px-3 py-1.5 text-sm text-ink"
            />
          </div>
          <div>
            <label htmlFor="imp-company" className="block text-xs font-medium text-ink-secondary">
              Entreprise
            </label>
            <input
              id="imp-company"
              type="text"
              value={company}
              onChange={(e) => setCompany(e.target.value)}
              className="mt-1 w-full rounded-md border border-hairline bg-canvas px-3 py-1.5 text-sm text-ink"
            />
          </div>
        </div>
        <div className="grid gap-3 sm:grid-cols-2">
          <div>
            <label htmlFor="imp-city" className="block text-xs font-medium text-ink-secondary">
              Ville
            </label>
            <input
              id="imp-city"
              type="text"
              value={city}
              onChange={(e) => setCity(e.target.value)}
              className="mt-1 w-full rounded-md border border-hairline bg-canvas px-3 py-1.5 text-sm text-ink"
            />
          </div>
          <div>
            <label htmlFor="imp-contract" className="block text-xs font-medium text-ink-secondary">
              Contrat
            </label>
            <select
              id="imp-contract"
              value={contract}
              onChange={(e) => setContract(e.target.value)}
              className="mt-1 w-full rounded-md border border-hairline bg-canvas px-3 py-1.5 text-sm text-ink"
            >
              <option value="stage">Stage</option>
              <option value="alternance">Alternance</option>
              <option value="job_etudiant">Job étudiant</option>
            </select>
          </div>
        </div>
        <div>
          <label htmlFor="imp-text" className="block text-xs font-medium text-ink-secondary">
            Texte de l&apos;annonce
          </label>
          <textarea
            id="imp-text"
            rows={4}
            value={text}
            onChange={(e) => setText(e.target.value)}
            placeholder="Colle la description de l'offre pour le scoring exact et la lettre…"
            className="mt-1 w-full rounded-md border border-hairline bg-canvas p-2.5 text-sm text-ink"
          />
        </div>
        <div className="flex justify-end gap-2 pt-2">
          <Button variant="ghost" onClick={onClose}>
            Annuler
          </Button>
          <Button
            type="submit"
            variant="primary"
            disabled={busy || (!title.trim() && !text.trim() && !url.trim())}
          >
            {busy ? "Import…" : "Importer & Scorer"}
          </Button>
        </div>
      </form>
    </ModalShell>
  );
}
