import { useEffect, useState } from "react";
import { Copy, Download, Eye, EyeOff, FileJson, FileText, Mail, Sparkles, Wand2 } from "lucide-react";
import { api } from "../lib/api";
import type { CvTemplateSpec, OfferDetail, OfferPreviewResponse } from "../lib/types";
import { Button } from "./UiPrimitives";

export function OfferLetterTab({
  offer,
  templates,
  selectedTpl,
  onSelectTpl,
  previewRefreshKey = 0,
  letterText,
  onLetterChange,
  busyAction,
  aiEnabled,
  aiEnhancing,
  aiWarnings,
  onGenerateKit,
  onEnhanceDirect,
  onOpenAiAssistant,
  onSaveLetter,
  onOpenPdf,
  onDownloadDossier,
  onCopyLetter,
}: {
  offer: OfferDetail;
  templates: CvTemplateSpec[];
  selectedTpl: string;
  onSelectTpl: (tpl: string) => void;
  previewRefreshKey?: number;
  letterText: string;
  onLetterChange: (val: string) => void;
  busyAction: boolean;
  aiEnabled: boolean;
  aiEnhancing: boolean;
  aiWarnings: string[];
  onGenerateKit: () => void;
  onEnhanceDirect: () => void;
  onOpenAiAssistant: () => void;
  onSaveLetter: () => void;
  onOpenPdf: (kind: "cv" | "letter") => void;
  onDownloadDossier: () => void;
  onCopyLetter: () => void;
}) {
  const [previewKind, setPreviewKind] = useState<"cv" | "letter" | null>(null);
  const [previewData, setPreviewData] = useState<OfferPreviewResponse | null>(null);
  const [previewLoading, setPreviewLoading] = useState(false);
  const [previewError, setPreviewError] = useState("");

  useEffect(() => {
    setPreviewData(null);
    setPreviewError("");
  }, [offer.id]);

  useEffect(() => {
    if (!previewKind) return;
    const ctrl = new AbortController();
    setPreviewLoading(true);
    setPreviewError("");
    api
      .getOfferPreview(offer.id, previewKind, selectedTpl, ctrl.signal)
      .then((res) => {
        if (!ctrl.signal.aborted) setPreviewData(res);
      })
      .catch((err) => {
        if (ctrl.signal.aborted || (err instanceof DOMException && err.name === "AbortError")) {
          return;
        }
        setPreviewError(err instanceof Error ? err.message : "Aperçu PNG indisponible.");
      })
      .finally(() => {
        if (!ctrl.signal.aborted) setPreviewLoading(false);
      });
    return () => ctrl.abort();
  }, [offer.id, previewKind, selectedTpl, previewRefreshKey]);

  const mailSubject = `Candidature — ${offer.title} (${offer.company || "Entreprise"})`;
  const mailtoHref = `mailto:?subject=${encodeURIComponent(mailSubject)}&body=${encodeURIComponent(letterText.trim().slice(0, 1600))}`;
  const busy = busyAction || aiEnhancing;

  return (
    <div className="max-w-[65ch] space-y-4">
      <div className="rounded-md border border-hairline bg-canvas p-4 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <label htmlFor="cv-tpl-select" className="text-sm font-medium text-ink">
            Modèle de CV (PDF 1 page ATS)
          </label>
          <select
            id="cv-tpl-select"
            value={selectedTpl}
            onChange={(e) => onSelectTpl(e.target.value)}
            className="rounded border border-hairline bg-surface px-2.5 py-1.5 text-sm text-ink"
          >
            {(templates.length > 0
              ? templates
              : [
                  {
                    id: "classique_fr",
                    label: "Éditorial 1 colonne FR (Recommandé ATS)",
                    description: "",
                    default: true,
                  },
                ]
            ).map((tpl) => (
              <option key={tpl.id} value={tpl.id}>
                {tpl.label}
              </option>
            ))}
          </select>
        </div>
        {selectedTpl === "bicolonne_fr" ? (
          <p className="text-xs text-ink-secondary">
            Idéal en envoi direct/PME ; privilégie 1 colonne sur portails ATS stricts (Workday, Taleo).
          </p>
        ) : null}
        <div className="flex flex-wrap gap-2">
          {aiEnabled ? (
            <>
              <Button variant="primary" size="sm" disabled={busy} onClick={onEnhanceDirect}>
                <Wand2 className="h-3.5 w-3.5" />
                {aiEnhancing ? "Adaptation CV + Lettre…" : "Adapter CV + Lettre (IA)"}
              </Button>
              <Button variant="secondary" size="sm" disabled={busy} onClick={onGenerateKit}>
                <Sparkles className="h-3.5 w-3.5" />
                {offer.has_kit ? "Régénérer sans IA" : "Générer sans IA"}
              </Button>
              <Button variant="ghost" size="sm" disabled={busy} onClick={onOpenAiAssistant}>
                Options IA
              </Button>
            </>
          ) : (
            <>
              <Button variant="primary" size="sm" disabled={busy} onClick={onGenerateKit}>
                <Sparkles className="h-3.5 w-3.5" />
                {offer.has_kit ? "Régénérer CV + Lettre PDF" : "Générer CV + Lettre PDF"}
              </Button>
              <Button variant="secondary" size="sm" disabled={busy} onClick={onOpenAiAssistant}>
                <Wand2 className="h-3.5 w-3.5" />
                Améliorer avec une IA
              </Button>
            </>
          )}
          <Button
            variant="secondary"
            size="sm"
            onClick={() => setPreviewKind((cur) => (cur === "cv" ? null : "cv"))}
          >
            <Eye className="h-3.5 w-3.5" />
            {previewKind === "cv" ? "Masquer aperçu CV" : "Aperçu CV"}
          </Button>
          <Button
            variant="secondary"
            size="sm"
            onClick={() => setPreviewKind((cur) => (cur === "letter" ? null : "letter"))}
          >
            <Eye className="h-3.5 w-3.5" />
            {previewKind === "letter" ? "Masquer aperçu Lettre" : "Aperçu Lettre"}
          </Button>
          {offer.has_kit ? (
            <>
              <Button variant="secondary" size="sm" onClick={() => onOpenPdf("cv")}>
                <Download className="h-3.5 w-3.5" />
                CV PDF
              </Button>
              <Button variant="secondary" size="sm" onClick={() => onOpenPdf("letter")}>
                <FileText className="h-3.5 w-3.5" />
                Lettre PDF
              </Button>
            </>
          ) : null}
          <Button variant="ghost" size="sm" onClick={onDownloadDossier}>
            <FileJson className="h-3.5 w-3.5" />
            Dossier JSON
          </Button>
          {letterText.trim() ? (
            <>
              <Button variant="secondary" size="sm" onClick={onCopyLetter}>
                <Copy className="h-3.5 w-3.5" />
                Copier
              </Button>
              <a
                href={mailtoHref}
                className="inline-flex items-center gap-1 rounded-md border border-hairline bg-surface px-2.5 py-1.5 text-xs font-medium text-ink-secondary hover:bg-subtle"
              >
                <Mail className="h-3.5 w-3.5" />
                Ouvrir dans Mail
              </a>
            </>
          ) : null}
        </div>
        {aiWarnings.length > 0 ? (
          <div className="rounded border border-hairline bg-surface p-2 text-xs text-warn space-y-0.5">
            {aiWarnings.map((w, idx) => (
              <p key={idx}>• {w}</p>
            ))}
          </div>
        ) : null}
      </div>

      {previewKind ? (
        <div className="rounded-md border border-hairline bg-canvas p-3 space-y-2">
          <div className="flex items-center justify-between gap-2">
            <span className="text-xs font-medium text-ink">
              Aperçu A4 — {previewKind === "cv" ? "CV" : "Lettre de motivation"} ({selectedTpl})
            </span>
            <Button variant="ghost" size="sm" onClick={() => setPreviewKind(null)}>
              <EyeOff className="h-3.5 w-3.5" />
              Masquer
            </Button>
          </div>
          {previewLoading ? (
            <p className="text-xs text-ink-secondary">Rendu Typst en cours…</p>
          ) : null}
          {previewError ? <p className="text-xs text-err">{previewError}</p> : null}
          {previewData && previewData.kind === previewKind && !previewError ? (
            <img
              src={previewData.data_url}
              alt={previewKind === "cv" ? "Aperçu A4 du CV" : "Aperçu A4 de la lettre"}
              className="w-full rounded border border-hairline bg-white shadow-sm"
            />
          ) : null}
        </div>
      ) : null}

      <div className="space-y-2">
        <p className="text-xs text-ink-secondary">
          Modifie la lettre puis enregistre : le PDF est recompilé localement.
        </p>
        <textarea
          rows={13}
          value={letterText}
          onChange={(e) => onLetterChange(e.target.value)}
          placeholder="Génère d'abord le dossier pour pré-remplir la lettre factuelle…"
          className="w-full rounded-md border border-hairline bg-canvas p-3 text-sm leading-relaxed text-ink"
        />
        <div className="flex justify-end">
          <Button
            variant="primary"
            size="sm"
            disabled={busy || letterText.trim().length < 20}
            onClick={onSaveLetter}
          >
            Enregistrer &amp; Recompiler PDF
          </Button>
        </div>
      </div>
    </div>
  );
}
