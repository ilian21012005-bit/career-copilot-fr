import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "../lib/api";
import {
  copyTextWithToast,
  declareOfferApplied,
  downloadOfferCvPdf,
  downloadOfferLetterPdf,
  openOfferCvPdf,
  openOfferLetterPdf,
} from "../lib/offerPdfActions";
import type { InterviewPrepBrief, NotifyFn, OfferDetail, OfferStatus } from "../lib/types";
import { OfferDetailHeader } from "./OfferDetailHeader";
import { OfferDetailsBody } from "./OfferDetailsBody";
import { OfferInterviewTab } from "./OfferInterviewTab";
import { OfferLetterTab } from "./OfferLetterTab";
import { externalOfferUrl } from "./offerFormat";
import { ConfirmModal, ErrorBanner, LoadingSkeleton } from "./UiPrimitives";

type PanelTab = "details" | "letter" | "interview";
type ConfirmState = { title: string; message: string; confirmLabel: string; danger?: boolean; onConfirm: () => void } | null;
const PANEL_TABS: readonly { id: PanelTab; label: string }[] = [
  { id: "details", label: "Offre" },
  { id: "letter", label: "Candidature" },
  { id: "interview", label: "Entretien" },
];

export function OfferDetailPanel({
  offerId,
  candidateName = "",
  onClose,
  onChanged,
  onQuickDismiss,
  onDirtyChange,
  notify,
}: {
  offerId: string | null;
  candidateName?: string;
  onClose?: () => void;
  onChanged: () => void;
  onQuickDismiss?: (offer: OfferDetail) => void;
  onDirtyChange?: (dirty: boolean) => void;
  notify: NotifyFn;
}) {
  const [offer, setOffer] = useState<OfferDetail | null>(null);
  const [letterText, setLetterText] = useState("");
  const [aiEnabled, setAiEnabled] = useState(false);
  const [aiEnhancing, setAiEnhancing] = useState(false);
  const [aiWarnings, setAiWarnings] = useState<string[]>([]);
  const [savedLetter, setSavedLetter] = useState("");
  const [interview, setInterview] = useState<InterviewPrepBrief | null>(null);
  const [loadingInterview, setLoadingInterview] = useState(false);
  const [previewRefreshKey, setPreviewRefreshKey] = useState(0);
  const [panelTab, setPanelTab] = useState<PanelTab>("details");
  const [loading, setLoading] = useState(false);
  const [busyAction, setBusyAction] = useState(false);
  const [error, setError] = useState("");
  const [confirmState, setConfirmState] = useState<ConfirmState>(null);
  const interviewAbortRef = useRef<AbortController | null>(null);

  useEffect(() => {
    api
      .getAiStatus()
      .then((st) => setAiEnabled(Boolean(st.enabled)))
      .catch(() => setAiEnabled(false));
  }, []);

  const loadData = useCallback(async (id: string, signal?: AbortSignal) => {
    setLoading(true);
    setError("");
    try {
      const [detail, letterRes] = await Promise.all([
        api.getOffer(id, signal),
        api.getOfferLetter(id, signal).catch(() => null),
      ]);
      if (signal?.aborted) return;
      setOffer(detail);
      const txt = letterRes ? letterRes.letter : "";
      setLetterText(txt);
      setSavedLetter(txt);
      if (detail.status === "interview") {
        const prepRes = await api.getInterviewPrep(id, signal).catch(() => null);
        if (!signal?.aborted) setInterview(prepRes);
      } else {
        setInterview(null);
      }
    } catch (err) {
      if (signal?.aborted || (err instanceof DOMException && err.name === "AbortError")) return;
      setError(err instanceof Error ? err.message : "Impossible de charger l'offre.");
    } finally {
      if (!signal?.aborted) setLoading(false);
    }
  }, []);

  useEffect(() => {
    const dirty = letterText !== savedLetter;
    onDirtyChange?.(dirty);
    if (!dirty) return;
    const onBeforeUnload = (ev: BeforeUnloadEvent) => {
      ev.preventDefault();
      ev.returnValue = "";
    };
    window.addEventListener("beforeunload", onBeforeUnload);
    return () => window.removeEventListener("beforeunload", onBeforeUnload);
  }, [letterText, savedLetter, onDirtyChange]);

  useEffect(() => {
    interviewAbortRef.current?.abort();
    interviewAbortRef.current = null;
    setAiWarnings([]);
    setInterview(null);
    setLoadingInterview(false);
    setError("");
    if (!offerId) {
      setOffer(null);
      setLetterText("");
      setSavedLetter("");
      return;
    }
    const ctrl = new AbortController();
    setPanelTab("details");
    void loadData(offerId, ctrl.signal);
    return () => {
      ctrl.abort();
      interviewAbortRef.current?.abort();
      interviewAbortRef.current = null;
    };
  }, [offerId, loadData]);

  const executeStatusChange = async (status: OfferStatus) => {
    if (!offer) return;
    setBusyAction(true);
    try {
      const updated = await api.updateOfferStatus(offer.id, status);
      setOffer(updated);
      if (status === "interview" && !interview) {
        const prepRes = await api.getInterviewPrep(offer.id).catch(() => null);
        setInterview(prepRes);
      }
      if (status === "ignored" && onQuickDismiss) {
        onQuickDismiss(offer);
      } else {
        notify("Statut mis à jour.", "success");
      }
      onChanged();
    } catch (err) {
      notify(err instanceof Error ? err.message : "Échec de mise à jour.", "error");
    } finally {
      setBusyAction(false);
    }
  };

  const askConfirm = (title: string, message: string, confirmLabel: string, action: () => void, danger = false) => {
    setConfirmState({
      title,
      message,
      confirmLabel,
      danger,
      onConfirm: () => {
        setConfirmState(null);
        action();
      },
    });
  };

  const handleStatusChange = (status: OfferStatus) => {
    if (!offer) return;
    if (status === "ignored" && letterText !== savedLetter) {
      askConfirm(
        "Écarter l'offre ?",
        "Des modifications de lettre ne sont pas enregistrées. Écarter cette offre quand même ?",
        "Écarter",
        () => void executeStatusChange(status),
        true,
      );
      return;
    }
    void executeStatusChange(status);
  };

  const executeGenerateDraft = async (cvId?: string) => {
    if (!offer) return;
    setBusyAction(true);
    try {
      await api.generateKit(offer.id, false, cvId);
      await loadData(offer.id);
      setPreviewRefreshKey((k) => k + 1);
      notify("Brouillon de lettre et PDF générés.", "success");
      onChanged();
    } catch (err) {
      notify(err instanceof Error ? err.message : "Erreur lors de la génération.", "error");
    } finally {
      setBusyAction(false);
    }
  };

  const confirmIfDirty = (title: string, msg: string, label: string, fn: () => Promise<void>) => {
    if (!offer) return;
    if (letterText.trim() && letterText !== savedLetter) {
      askConfirm(title, msg, label, () => void fn());
      return;
    }
    void fn();
  };

  const handleGenerateDraft = (cvId?: string) =>
    confirmIfDirty(
      "Remplacer le brouillon ?",
      "Remplacer tes modifications non enregistrées par un brouillon automatique ?",
      "Remplacer",
      () => executeGenerateDraft(cvId),
    );

  const handleSaveLetter = async (): Promise<boolean> => {
    if (!offer || letterText.trim().length < 20) return false;
    setBusyAction(true);
    try {
      await api.updateOfferLetter(offer.id, null, letterText);
      const refreshed = await api.getOffer(offer.id).catch(() => null);
      if (refreshed) setOffer(refreshed);
      setSavedLetter(letterText);
      setPreviewRefreshKey((k) => k + 1);
      notify("Lettre sauvegardée et PDF compilé.", "success");
      onChanged();
      return true;
    } catch (err) {
      notify(err instanceof Error ? err.message : "Échec d'enregistrement.", "error");
      return false;
    } finally {
      setBusyAction(false);
    }
  };

  const openLetterPdf = async () => {
    if (!offer || (letterText !== savedLetter && !(await handleSaveLetter()))) return;
    await openOfferLetterPdf(offer.id, notify);
  };

  const downloadLetterPdf = async () => {
    if (!offer || (letterText !== savedLetter && !(await handleSaveLetter()))) return;
    await downloadOfferLetterPdf(offer.id, notify);
  };

  const handleCleanBridgeLetter = async (rawText: string, cvId?: string) => {
    if (!offer) return;
    setBusyAction(true);
    setAiWarnings([]);
    try {
      const res = await api.applyBridgeLetter(offer.id, rawText, true, cvId);
      const refreshed = await api.getOffer(offer.id).catch(() => null);
      if (refreshed) setOffer(refreshed);
      setLetterText(res.letter);
      setSavedLetter(res.letter);
      setAiWarnings(res.warnings || []);
      setPreviewRefreshKey((k) => k + 1);
      onChanged();
      notify(
        res.warnings.length > 0
          ? "Lettre nettoyée et PDF compilé — relis les points signalés ci-dessous."
          : "Lettre nettoyée, vérifiée (0 alerte) et PDF compilé.",
        "success",
      );
    } catch (err) {
      notify(err instanceof Error ? err.message : "Nettoyage impossible.", "error");
    } finally {
      setBusyAction(false);
    }
  };

  const handleDeclareApplied = async () => {
    if (!offer) return;
    setBusyAction(true);
    try {
      const refreshed = await declareOfferApplied(offer.id, notify);
      if (refreshed) {
        setOffer(refreshed);
        onChanged();
      }
    } finally {
      setBusyAction(false);
    }
  };

  const handleCopyLetter = () => {
    void copyTextWithToast(letterText, "Lettre copiée dans le presse-papiers.", notify);
  };

  const executeEnhanceDirect = async (cvId?: string) => {
    if (!offer) return;
    setAiEnhancing(true);
    setAiWarnings([]);
    try {
      const res = await api.enhanceOfferWithAi(offer.id, cvId);
      if (!res.ok) {
        notify(res.detail || "Rédaction IA impossible.", "error");
        return;
      }
      setLetterText(res.letter);
      setSavedLetter(res.letter);
      setAiWarnings(res.warnings || []);
      const refreshed = await api.getOffer(offer.id).catch(() => null);
      if (refreshed) setOffer(refreshed);
      setPreviewRefreshKey((k) => k + 1);
      onChanged();
      notify(`Lettre générée (${res.model_used || "IA"}) et PDF compilé.`, "success");
    } catch (err) {
      notify(err instanceof Error ? err.message : "Erreur lors de l'appel IA.", "error");
    } finally {
      setAiEnhancing(false);
    }
  };

  const handleEnhanceDirect = (cvId?: string) =>
    confirmIfDirty(
      "Remplacer par l'IA ?",
      "Remplacer tes modifications non enregistrées par une lettre générée par l'IA ?",
      "Générer",
      () => executeEnhanceDirect(cvId),
    );

  if (!offerId) {
    return (
      <div className="flex h-full min-h-[320px] items-center justify-center p-8 text-center">
        <div className="max-w-sm space-y-1.5">
          <p className="font-editorial text-lg text-ink">Sélectionne une offre à gauche</p>
          <p className="text-sm text-ink-secondary">Lis le détail, télécharge ton CV PDF ou copie l&apos;offre en 1 clic pour ton IA.</p>
        </div>
      </div>
    );
  }

  const handleSelectTab = (tabId: PanelTab) => {
    setPanelTab(tabId);
    if (tabId === "interview" && offer && !interview && !loadingInterview) {
      interviewAbortRef.current?.abort();
      const ctrl = new AbortController();
      interviewAbortRef.current = ctrl;
      setLoadingInterview(true);
      api
        .getInterviewPrep(offer.id, ctrl.signal)
        .then((prepRes) => {
          if (!ctrl.signal.aborted) setInterview(prepRes);
        })
        .catch(() => {
          if (!ctrl.signal.aborted) setInterview(null);
        })
        .finally(() => {
          if (!ctrl.signal.aborted) setLoadingInterview(false);
        });
    }
  };

  const extUrl = offer ? externalOfferUrl(offer) : null;

  return (
    <div className="flex h-full flex-col bg-surface">
      <div className="border-b border-hairline px-5 py-4 space-y-3">
        <OfferDetailHeader
          offer={offer}
          extUrl={extUrl}
          busyAction={busyAction}
          onClose={onClose}
          onGoLetter={() => setPanelTab("letter")}
          onStatusChange={(st) => void handleStatusChange(st)}
          onDeclareApplied={() => void handleDeclareApplied()}
        />
      </div>

      <div
        role="tablist"
        aria-label="Sections de l'offre"
        className="flex gap-1 border-b border-hairline bg-subtle/40 px-5 py-1.5"
      >
        {PANEL_TABS.map((tab) => (
          <button
            key={tab.id}
            id={`tab-${tab.id}`}
            role="tab"
            aria-selected={panelTab === tab.id}
            aria-controls={`panel-${tab.id}`}
            type="button"
            onClick={() => handleSelectTab(tab.id)}
            className={`rounded px-3 py-1.5 text-xs font-medium cursor-pointer ${
              panelTab === tab.id
                ? "bg-surface text-editorial border border-hairline"
                : "text-ink-secondary hover:text-ink"
            }`}
          >
            {tab.label}
          </button>
        ))}
      </div>

      <div
        id={`panel-${panelTab}`}
        role="tabpanel"
        aria-labelledby={`tab-${panelTab}`}
        className="flex-1 overflow-y-auto px-5 py-4 space-y-5"
      >
        {loading && !offer ? <LoadingSkeleton rows={4} /> : null}
        {error ? <ErrorBanner message={error} onRetry={() => void loadData(offerId)} /> : null}

        {offer && panelTab === "details" ? <OfferDetailsBody offer={offer} /> : null}
        {offer && panelTab === "letter" ? (
          <OfferLetterTab
            key={offer.id}
            offer={offer}
            candidateName={candidateName}
            isLetterDirty={letterText !== savedLetter}
            previewRefreshKey={previewRefreshKey}
            letterText={letterText}
            onLetterChange={setLetterText}
            busyAction={busyAction}
            aiEnabled={aiEnabled}
            aiEnhancing={aiEnhancing}
            aiWarnings={aiWarnings}
            onGenerateDraft={(cvId) => void handleGenerateDraft(cvId)}
            onEnhanceDirect={(cvId) => void handleEnhanceDirect(cvId)}
            onSaveLetter={() => handleSaveLetter()}
            onCleanBridgeLetter={(raw, cvId) => void handleCleanBridgeLetter(raw, cvId)}
            onOpenCvPdf={(cat, cvId) => void openOfferCvPdf(offer.id, notify, cat, cvId)}
            onDownloadCvPdf={(cat, fname, cvId) =>
              void downloadOfferCvPdf(offer.id, notify, cat, fname, cvId)
            }
            onOpenLetterPdf={() => void openLetterPdf()}
            onDownloadLetterPdf={() => void downloadLetterPdf()}
            onCopyLetter={() => void handleCopyLetter()}
            onNotify={notify}
          />
        ) : null}
        {offer && panelTab === "interview" ? (
          <OfferInterviewTab interview={interview} loading={loadingInterview} />
        ) : null}
      </div>
      <ConfirmModal
        open={Boolean(confirmState)}
        title={confirmState?.title || ""}
        message={confirmState?.message || ""}
        confirmLabel={confirmState?.confirmLabel}
        danger={confirmState?.danger}
        onConfirm={() => confirmState?.onConfirm()}
        onCancel={() => setConfirmState(null)}
      />
    </div>
  );
}
