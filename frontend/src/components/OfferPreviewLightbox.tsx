import { useEffect } from "react";
import { X } from "lucide-react";
import type { OfferPreviewResponse } from "../lib/types";
import { Badge, Button } from "./UiPrimitives";

export function OfferPreviewLightbox({
  kind,
  title,
  loading,
  error,
  data,
  onClose,
}: {
  kind: "cv" | "letter" | null;
  title: string;
  loading: boolean;
  error: string;
  data: OfferPreviewResponse | null;
  onClose: () => void;
}) {
  useEffect(() => {
    if (!kind) return;
    const onKey = (ev: KeyboardEvent) => {
      if (ev.key === "Escape") {
        ev.preventDefault();
        ev.stopImmediatePropagation();
        onClose();
      }
    };
    window.addEventListener("keydown", onKey, true);
    return () => window.removeEventListener("keydown", onKey, true);
  }, [kind, onClose]);

  if (!kind) return null;

  const pages = data && data.kind === kind ? data.pages : 0;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4"
      role="dialog"
      aria-modal="true"
      aria-label={kind === "cv" ? "Aperçu du CV PDF" : "Aperçu de la lettre PDF"}
      onClick={onClose}
    >
      <div
        className="flex max-h-[90vh] w-full max-w-3xl flex-col rounded-md border border-hairline bg-surface shadow-xl"
        onClick={(ev) => ev.stopPropagation()}
      >
        <div className="flex items-center justify-between gap-2 border-b border-hairline px-4 py-3">
          <div className="flex flex-wrap items-center gap-2">
            <span className="font-editorial text-lg font-medium text-ink">Aperçu — {title}</span>
            {pages > 0 ? (
              <Badge tone={pages === 1 ? "ok" : "warn"} mono>
                {pages === 1 ? "1 page A4" : `${pages} pages`}
              </Badge>
            ) : null}
          </div>
          <Button variant="ghost" size="sm" onClick={onClose} aria-label="Fermer l'aperçu">
            <X className="h-4 w-4" />
          </Button>
        </div>
        <div className="overflow-y-auto bg-canvas p-4">
          {loading ? (
            <p className="py-12 text-center text-sm text-ink-secondary">
              Chargement de l&apos;aperçu…
            </p>
          ) : null}
          {error ? <p className="text-sm text-err">{error}</p> : null}
          {data && data.kind === kind && !error ? (
            <img
              src={data.data_url}
              alt={kind === "cv" ? "Aperçu du CV PDF" : "Aperçu de la lettre PDF"}
              className="mx-auto w-full max-w-2xl rounded border border-hairline bg-white shadow-sm"
            />
          ) : null}
        </div>
      </div>
    </div>
  );
}
