import { Download, ExternalLink, Eye } from "lucide-react";
import type { CvVaultSlot } from "../lib/types";
import { Badge, Button } from "./UiPrimitives";

const GROUP_LABELS: { id: "stage" | "alternance" | "job"; label: string }[] = [
  { id: "stage", label: "Stage" },
  { id: "alternance", label: "Alternance" },
  { id: "job", label: "Job étudiant" },
];

export function OfferCvSection({
  uploadedSlots,
  activeSlot,
  suggestedCvId,
  onSelectCvId,
  onDownloadCvPdf,
  onOpenCvPdf,
  onPreviewCv,
}: {
  uploadedSlots: CvVaultSlot[];
  activeSlot: CvVaultSlot | null;
  suggestedCvId?: string;
  onSelectCvId: (cvId: string) => void;
  onDownloadCvPdf: (category?: string, filename?: string, cvId?: string) => void;
  onOpenCvPdf: (category?: string, cvId?: string) => void;
  onPreviewCv: () => void;
}) {
  const isSuggested = Boolean(
    uploadedSlots.length > 1 && activeSlot && suggestedCvId && activeSlot.id === suggestedCvId,
  );

  return (
    <section className="rounded-md border border-hairline bg-canvas p-4 space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-sm font-semibold text-ink">1. Mon CV PDF</span>
          {activeSlot ? (
            <>
              <Badge tone="ok">{activeSlot.name || activeSlot.label}</Badge>
              {isSuggested ? <Badge tone="neutral">Suggéré</Badge> : null}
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
            value={activeSlot?.id || ""}
            onChange={(e) => onSelectCvId(e.target.value)}
            className="max-w-full rounded border border-hairline bg-surface px-2.5 py-1 text-xs text-ink"
          >
            {GROUP_LABELS.map((group) => {
              const groupItems = uploadedSlots.filter((s) => s.category === group.id);
              if (groupItems.length === 0) return null;
              return (
                <optgroup key={group.id} label={group.label}>
                  {groupItems.map((slot) => (
                    <option key={slot.id} value={slot.id}>
                      {slot.name || slot.label}
                      {slot.is_default ? " ★" : ""} ({slot.filename})
                    </option>
                  ))}
                </optgroup>
              );
            })}
          </select>
        ) : null}
      </div>

      {activeSlot ? (
        <div className="flex flex-wrap items-center gap-2">
          <Button
            variant="primary"
            size="sm"
            onClick={() => onDownloadCvPdf(activeSlot.category, activeSlot.filename, activeSlot.id)}
          >
            <Download className="h-3.5 w-3.5" />
            Télécharger {activeSlot.filename}
          </Button>
          <Button
            variant="secondary"
            size="sm"
            onClick={() => onOpenCvPdf(activeSlot.category, activeSlot.id)}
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
          <span>Dépose tes CV PDF (Stage, Alternance ou Job) dans ton profil.</span>
          <a href="#setup" className="font-medium text-editorial underline">
            Aller dans Profil → Mes CV PDF
          </a>
        </div>
      )}
    </section>
  );
}
