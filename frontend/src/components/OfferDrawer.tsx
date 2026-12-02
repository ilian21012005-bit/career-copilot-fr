import { useCallback, useEffect, useState } from "react";
import type { CvTemplateSpec, NotifyFn } from "../lib/types";
import { OfferDetailPanel } from "./OfferDetailPanel";

export function OfferDrawer({
  offerId,
  templates,
  onClose,
  onChanged,
  notify,
}: {
  offerId: string | null;
  templates: CvTemplateSpec[];
  onClose: () => void;
  onChanged: () => void;
  notify: NotifyFn;
}) {
  const [dirtyLetter, setDirtyLetter] = useState(false);

  const safeClose = useCallback(() => {
    if (dirtyLetter && !window.confirm("Des modifications de lettre ne sont pas enregistrées. Fermer quand même ?")) {
      return;
    }
    setDirtyLetter(false);
    onClose();
  }, [dirtyLetter, onClose]);

  useEffect(() => {
    if (!offerId) {
      setDirtyLetter(false);
      return;
    }
    const onKey = (ev: KeyboardEvent) => {
      if (ev.key === "Escape") safeClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [offerId, safeClose]);

  if (!offerId) return null;

  return (
    <div
      className="fixed inset-0 z-50 flex justify-end bg-black/50"
      role="dialog"
      aria-modal="true"
      aria-label="Détail de l'offre"
    >
      <button type="button" aria-label="Fermer" className="hidden flex-1 sm:block" onClick={safeClose} />
      <div className="h-full w-full max-w-2xl border-l border-hairline bg-surface shadow-xl overflow-hidden">
        <OfferDetailPanel
          offerId={offerId}
          templates={templates}
          onClose={safeClose}
          onChanged={onChanged}
          onDirtyChange={setDirtyLetter}
          notify={notify}
        />
      </div>
    </div>
  );
}
