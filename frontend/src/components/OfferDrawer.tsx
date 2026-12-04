import { useCallback, useEffect, useRef, useState } from "react";
import type { NotifyFn } from "../lib/types";
import { OfferDetailPanel } from "./OfferDetailPanel";
import { ConfirmModal, useFocusTrap } from "./UiPrimitives";

export function OfferDrawer({
  offerId,
  candidateName = "",
  onClose,
  onChanged,
  onQuickDismiss,
  notify,
}: {
  offerId: string | null;
  candidateName?: string;
  onClose: () => void;
  onChanged: () => void;
  onQuickDismiss?: (offer: { id: string; status: import("../lib/types").OfferStatus }) => void;
  notify: NotifyFn;
}) {
  const [dirtyLetter, setDirtyLetter] = useState(false);
  const [confirmCloseOpen, setConfirmCloseOpen] = useState(false);
  const panelRef = useRef<HTMLDivElement>(null);

  const safeClose = useCallback(() => {
    if (dirtyLetter) {
      setConfirmCloseOpen(true);
      return;
    }
    setDirtyLetter(false);
    onClose();
  }, [dirtyLetter, onClose]);

  useEffect(() => {
    if (!offerId) {
      setDirtyLetter(false);
      setConfirmCloseOpen(false);
    }
  }, [offerId]);

  useFocusTrap(Boolean(offerId) && !confirmCloseOpen, panelRef, safeClose);

  if (!offerId) return null;

  return (
    <>
      <div
        className="fixed inset-0 z-50 flex justify-end bg-black/50"
        role="dialog"
        aria-modal="true"
        aria-label="Détail de l'offre"
      >
        <button type="button" aria-label="Fermer" className="hidden flex-1 sm:block" onClick={safeClose} />
        <div
          ref={panelRef}
          className="h-full w-full max-w-2xl border-l border-hairline bg-surface shadow-xl overflow-hidden"
        >
          <OfferDetailPanel
            offerId={offerId}
            candidateName={candidateName}
            onClose={safeClose}
            onChanged={onChanged}
            onQuickDismiss={onQuickDismiss}
            onDirtyChange={setDirtyLetter}
            notify={notify}
          />
        </div>
      </div>
      <ConfirmModal
        open={confirmCloseOpen}
        title="Fermer sans enregistrer ?"
        message="Des modifications de lettre ne sont pas enregistrées. Fermer quand même ?"
        confirmLabel="Fermer"
        danger
        onConfirm={() => {
          setConfirmCloseOpen(false);
          setDirtyLetter(false);
          onClose();
        }}
        onCancel={() => setConfirmCloseOpen(false)}
      />
    </>
  );
}
