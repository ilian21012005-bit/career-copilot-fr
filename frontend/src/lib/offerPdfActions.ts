import { api, downloadProtectedPdf, openProtectedPdf } from "./api";
import type { NotifyFn, OfferDetail } from "./types";

export async function declareOfferApplied(offerId: string, notify: NotifyFn): Promise<OfferDetail | null> {
  try {
    await api.declareManualApplication({
      offer_id: offerId,
      channel: "Portail recruteur",
      note: "Candidature déclarée depuis le dossier",
    });
    notify("Candidature enregistrée dans le suivi (relance J+7 active).", "success");
    return await api.getOffer(offerId).catch(() => null);
  } catch (err) {
    notify(err instanceof Error ? err.message : "Impossible d'enregistrer la candidature.", "error");
    return null;
  }
}

export async function openOfferCvPdf(
  offerId: string,
  notify: NotifyFn,
  category?: string,
  cvId?: string,
): Promise<void> {
  const qs = cvId
    ? `?cv_id=${encodeURIComponent(cvId)}`
    : category
      ? `?category=${encodeURIComponent(category)}`
      : "";
  try {
    await openProtectedPdf(`/api/v1/offers/${encodeURIComponent(offerId)}/cv.pdf${qs}`);
  } catch (err) {
    notify(err instanceof Error ? err.message : "CV PDF indisponible.", "error");
  }
}

export async function downloadOfferCvPdf(
  offerId: string,
  notify: NotifyFn,
  category?: string,
  filename?: string,
  cvId?: string,
): Promise<void> {
  const qs = cvId
    ? `?cv_id=${encodeURIComponent(cvId)}`
    : category
      ? `?category=${encodeURIComponent(category)}`
      : "";
  try {
    await downloadProtectedPdf(
      `/api/v1/offers/${encodeURIComponent(offerId)}/cv.pdf${qs}`,
      filename || "CV.pdf",
    );
  } catch (err) {
    notify(err instanceof Error ? err.message : "Téléchargement CV impossible.", "error");
  }
}

export async function copyTextWithToast(
  text: string,
  successMsg: string,
  notify: NotifyFn,
): Promise<void> {
  if (!text.trim()) return;
  try {
    await navigator.clipboard.writeText(text);
    notify(successMsg, "success");
  } catch {
    notify("Copie impossible sur ce navigateur.", "error");
  }
}

export async function openOfferLetterPdf(offerId: string, notify: NotifyFn): Promise<void> {
  try {
    await openProtectedPdf(`/api/v1/offers/${encodeURIComponent(offerId)}/letter.pdf`);
  } catch (err) {
    notify(err instanceof Error ? err.message : "PDF lettre indisponible.", "error");
  }
}

export async function downloadOfferLetterPdf(offerId: string, notify: NotifyFn): Promise<void> {
  try {
    await downloadProtectedPdf(`/api/v1/offers/${encodeURIComponent(offerId)}/letter.pdf`);
  } catch (err) {
    notify(err instanceof Error ? err.message : "Téléchargement lettre impossible.", "error");
  }
}
