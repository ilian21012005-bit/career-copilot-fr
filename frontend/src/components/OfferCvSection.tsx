import { Download, ExternalLink, Eye } from "lucide-react";
import type { CvVaultSlot } from "../lib/types";
import { Badge, Button } from "./UiPrimitives";

export function OfferCvSection({
  uploadedSlots,
  activeSlot,
  onSelectCategory,
  onDownloadCvPdf,
  onOpenCvPdf,
  onPreviewCv,
}: {
  uploadedSlots: CvVaultSlot[];
  activeSlot: CvVaultSlot | null;
  onSelectCategory: (cat: string) => void;
  onDownloadCvPdf: (category?: string, filename?: string) => void;
  onOpenCvPdf: (category?: string) => void;
  onPreviewCv: () => void;
}) {
  return (
    <section className="rounded-md border border-hairline bg-canvas p-4 space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-sm font-semibold text-ink">1. Mon CV PDF</span>
          {activeSlot ? (
            <>
              <Badge tone="ok">{activeSlot.label}</Badge>
              {!activeSlot.text_readable ? (
                <Badge tone="warn">PDF image (texte peu lisible)</Badge>
              ) : null}
            </>
          ) : (
            <Badge tone="warn">Aucun CV déposé</Badge>
          )}
        </div>
        {uploadedSlots.length > 1 ? (
          <select
            aria-label="Choisir quel CV PDF utiliser"
            value={activeSlot?.category || ""}
            onChange={(e) => onSelectCategory(e.target.value)}
            className="rounded border border-hairline bg-surface px-2.5 py-1 text-xs text-ink"
          >
            {uploadedSlots.map((slot) => (
              <option key={slot.category} value={slot.category}>
                {slot.label} ({slot.filename})
              </option>
            ))}
          </select>
        ) : null}
      </div>

      {activeSlot ? (
        <div className="flex flex-wrap items-center gap-2">
          <Button
            variant="primary"
            size="sm"
            onClick={() => onDownloadCvPdf(activeSlot.category, activeSlot.filename)}
          >
            <Download className="h-3.5 w-3.5" />
            Télécharger {activeSlot.filename}
          </Button>
          <Button
            variant="secondary"
            size="sm"
            onClick={() => onOpenCvPdf(activeSlot.category)}
          >
            <ExternalLink className="h-3.5 w-3.5" />
            Ouvrir PDF
          </Button>
          <Button variant="secondary" size="sm" onClick={onPreviewCv}>
            <Eye className="h-3.5 w-3.5" />
            Aperçu CV
          </Button>
        </div>
      ) : (
        <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-ink-secondary">
          <span>Dépose ton CV PDF (Stage, Alternance ou Job) une seule fois dans ton profil.</span>
          <a href="#setup" className="font-medium text-editorial underline">
            Aller dans Profil → Mes CV PDF
          </a>
        </div>
      )}
    </section>
  );
}
