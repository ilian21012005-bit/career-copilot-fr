import type { Dispatch, MutableRefObject, SetStateAction } from "react";
import { api } from "./api";
import type { NotifyFn, OfferDetail } from "./types";

interface OfferLetterActionsParams {
  offer: OfferDetail | null;
  activeOfferIdRef: MutableRefObject<string | null>;
  loadData: (id: string, signal?: AbortSignal) => Promise<void>;
  setOffer: Dispatch<SetStateAction<OfferDetail | null>>;
  setLetterText: Dispatch<SetStateAction<string>>;
  setSavedLetter: Dispatch<SetStateAction<string>>;
  setAiWarnings: Dispatch<SetStateAction<string[]>>;
  setBusyAction: Dispatch<SetStateAction<boolean>>;
  setAiEnhancing: Dispatch<SetStateAction<boolean>>;
  setPreviewRefreshKey: Dispatch<SetStateAction<number>>;
  onChanged: () => void;
  notify: NotifyFn;
}

export function createOfferLetterActions({
  offer,
  activeOfferIdRef,
  loadData,
  setOffer,
  setLetterText,
  setSavedLetter,
  setAiWarnings,
  setBusyAction,
  setAiEnhancing,
  setPreviewRefreshKey,
  onChanged,
  notify,
}: OfferLetterActionsParams) {
  const executeGenerateDraft = async (cvId?: string) => {
    if (!offer) return;
    const targetId = offer.id;
    setBusyAction(true);
    try {
      await api.generateKit(targetId, false, cvId);
      if (activeOfferIdRef.current !== targetId) return;
      await loadData(targetId);
      if (activeOfferIdRef.current !== targetId) return;
      setPreviewRefreshKey((k) => k + 1);
      notify("Brouillon de lettre et PDF générés.", "success");
      onChanged();
    } catch (err) {
      if (activeOfferIdRef.current === targetId) {
        notify(err instanceof Error ? err.message : "Erreur lors de la génération.", "error");
      }
    } finally {
      if (activeOfferIdRef.current === targetId) setBusyAction(false);
    }
  };

  const handleCleanBridgeLetter = async (rawText: string, cvId?: string) => {
    if (!offer) return;
    const targetId = offer.id;
    setBusyAction(true);
    setAiWarnings([]);
    try {
      const res = await api.applyBridgeLetter(targetId, rawText, true, cvId);
      if (activeOfferIdRef.current !== targetId) return;
      const refreshed = await api.getOffer(targetId).catch(() => null);
      if (activeOfferIdRef.current !== targetId) return;
      if (refreshed) setOffer(refreshed);
      setLetterText(res.letter);
      setSavedLetter(res.letter);
      setAiWarnings(res.warnings || []);
      setPreviewRefreshKey((k) => k + 1);
      onChanged();
      if (!res.pdf_ready) {
        notify("Lettre nettoyée et enregistrée, mais la compilation PDF a échoué.", "info");
      } else {
        notify(
          res.warnings.length > 0
            ? "Lettre nettoyée et PDF compilé — relis les points signalés ci-dessous."
            : "Lettre nettoyée, vérifiée (0 alerte) et PDF compilé.",
          "success",
        );
      }
    } catch (err) {
      if (activeOfferIdRef.current === targetId) {
        notify(err instanceof Error ? err.message : "Nettoyage impossible.", "error");
      }
    } finally {
      if (activeOfferIdRef.current === targetId) setBusyAction(false);
    }
  };

  const executeEnhanceDirect = async (cvId?: string) => {
    if (!offer) return;
    const targetId = offer.id;
    setAiEnhancing(true);
    setAiWarnings([]);
    try {
      const res = await api.enhanceOfferWithAi(targetId, cvId);
      if (activeOfferIdRef.current !== targetId) return;
      if (!res.ok) {
        notify(res.detail || "Rédaction IA impossible.", "error");
        return;
      }
      setLetterText(res.letter);
      setSavedLetter(res.letter);
      setAiWarnings(res.warnings || []);
      const refreshed = await api.getOffer(targetId).catch(() => null);
      if (activeOfferIdRef.current !== targetId) return;
      if (refreshed) setOffer(refreshed);
      setPreviewRefreshKey((k) => k + 1);
      onChanged();
      notify(`Lettre générée (${res.model_used || "IA"}) et PDF compilé.`, "success");
    } catch (err) {
      if (activeOfferIdRef.current === targetId) {
        notify(err instanceof Error ? err.message : "Erreur lors de l'appel IA.", "error");
      }
    } finally {
      if (activeOfferIdRef.current === targetId) setAiEnhancing(false);
    }
  };

  return { executeGenerateDraft, handleCleanBridgeLetter, executeEnhanceDirect };
}
