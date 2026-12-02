import { useCallback, useEffect, useState } from "react";
import { api, openProtectedPdf } from "../lib/api";
import type {
  CvTemplateSpec,
  InterviewPrepBrief,
  NotifyFn,
  OfferDetail,
  OfferStatus,
} from "../lib/types";
import { OfferAiAssistantModal } from "./OfferAiAssistantModal";
import { OfferDetailHeader } from "./OfferDetailHeader";
import { OfferDetailsBody } from "./OfferDetailsBody";
import { OfferInterviewTab } from "./OfferInterviewTab";
import { OfferLetterTab } from "./OfferLetterTab";
import { externalOfferUrl } from "./offerFormat";
import { ErrorBanner, LoadingSkeleton } from "./UiPrimitives";

export function OfferDetailPanel({
  offerId,
  templates,
  onClose,
  onChanged,
  onQuickDismiss,
  onDirtyChange,
  notify,
}: {
  offerId: string | null;
  templates: CvTemplateSpec[];
  onClose?: () => void;
  onChanged: () => void;
  onQuickDismiss?: (offer: OfferDetail) => void;
  onDirtyChange?: (dirty: boolean) => void;
  notify: NotifyFn;
}) {
  const [offer, setOffer] = useState<OfferDetail | null>(null);
  const [letterText, setLetterText] = useState("");
  const [aiModalOpen, setAiModalOpen] = useState(false);
  const [aiEnabled, setAiEnabled] = useState(false);
  const [aiEnhancing, setAiEnhancing] = useState(false);
  const [aiWarnings, setAiWarnings] = useState<string[]>([]);
  const [savedLetter, setSavedLetter] = useState("");
  const [interview, setInterview] = useState<InterviewPrepBrief | null>(null);
  const [selectedTpl, setSelectedTpl] = useState("classique_fr");
  const [previewRefreshKey, setPreviewRefreshKey] = useState(0);
  const [panelTab, setPanelTab] = useState<"details" | "letter" | "interview">("details");
  const [loading, setLoading] = useState(false);
  const [busyAction, setBusyAction] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    api
      .getSetup()
      .then((res) => {
        const defTpl = res.document_prefs?.cv_template;
        if (defTpl) setSelectedTpl(defTpl);
      })
      .catch(() => {
        // default classique_fr
      });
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
        const prepRes = await api.getInterviewPrep(id).catch(() => null);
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
    onDirtyChange?.(letterText !== savedLetter);
  }, [letterText, savedLetter, onDirtyChange]);

  useEffect(() => {
    if (!offerId) {
      setOffer(null);
      setLetterText("");
      setSavedLetter("");
      return;
    }
    const ctrl = new AbortController();
    setPanelTab("details");
    void loadData(offerId, ctrl.signal);
    return () => ctrl.abort();
  }, [offerId, loadData]);

  const handleStatusChange = async (status: OfferStatus) => {
    if (!offer) return;
    setBusyAction(true);
    try {
      const updated = await api.updateOfferStatus(offer.id, status);
      setOffer(updated);
      if (status === "interview" && !interview) {
        const prepRes = await api.getInterviewPrep(offer.id).catch(() => null);
        setInterview(prepRes);
      } else if (status !== "interview" && panelTab === "interview") {
        setPanelTab("details");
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

  const handleGenerateKit = async () => {
    if (!offer) return;
    setBusyAction(true);
    try {
      await api.generateKit(offer.id, selectedTpl, false);
      await loadData(offer.id);
      setPreviewRefreshKey((k) => k + 1);
      notify("Dossier CV + Lettre Typst généré (1 page ATS).", "success");
      onChanged();
    } catch (err) {
      notify(err instanceof Error ? err.message : "Erreur lors de la génération Typst.", "error");
    } finally {
      setBusyAction(false);
    }
  };

  const handleSaveLetter = async () => {
    if (!offer || letterText.trim().length < 20) return;
    setBusyAction(true);
    try {
      await api.updateOfferLetter(offer.id, null, letterText);
      setSavedLetter(letterText);
      setPreviewRefreshKey((k) => k + 1);
      notify("Lettre sauvegardée et PDF recompilé.", "success");
      onChanged();
    } catch (err) {
      notify(err instanceof Error ? err.message : "Échec d'enregistrement.", "error");
    } finally {
      setBusyAction(false);
    }
  };

  const openPdf = async (kind: "cv" | "letter") => {
    if (!offer) return;
    try {
      await openProtectedPdf(`/api/v1/offers/${encodeURIComponent(offer.id)}/${kind}.pdf`);
    } catch (err) {
      notify(err instanceof Error ? err.message : "PDF indisponible.", "error");
    }
  };

  const handleDeclareApplied = async () => {
    if (!offer) return;
    setBusyAction(true);
    try {
      await api.declareManualApplication({
        offer_id: offer.id,
        channel: "candidature-manuelle",
        note: "Candidature déclarée depuis le dossier",
      });
      await loadData(offer.id);
      notify("Candidature enregistrée dans le suivi (relance J+7 active).", "success");
      onChanged();
    } catch (err) {
      notify(
        err instanceof Error ? err.message : "Impossible d'enregistrer la candidature.",
        "error",
      );
    } finally {
      setBusyAction(false);
    }
  };

  const handleCopyLetter = async () => {
    if (!letterText.trim()) return;
    try {
      await navigator.clipboard.writeText(letterText);
      notify("Lettre copiée dans le presse-papiers.", "success");
    } catch {
      notify("Copie impossible sur ce navigateur.", "error");
    }
  };

  const handleEnhanceDirect = async () => {
    if (!offer) return;
    setAiEnhancing(true);
    setAiWarnings([]);
    try {
      const res = await api.enhanceOfferWithAi(offer.id, selectedTpl);
      if (!res.ok) {
        notify(res.detail || "Adaptation IA impossible.", "error");
        return;
      }
      setLetterText(res.letter);
      setSavedLetter(res.letter);
      setAiWarnings(res.warnings || []);
      await loadData(offer.id);
      setPreviewRefreshKey((k) => k + 1);
      onChanged();
      notify(
        res.cv_updated
          ? `CV + lettre adaptés (${res.model_used || "IA"}) et PDF compilés.`
          : `Lettre adaptée (${res.model_used || "IA"}) et PDF recompilé.`,
        "success",
      );
    } catch (err) {
      notify(err instanceof Error ? err.message : "Erreur lors de l'appel IA.", "error");
    } finally {
      setAiEnhancing(false);
    }
  };

  if (!offerId) {
    return (
      <div className="flex h-full min-h-[320px] items-center justify-center p-8 text-center">
        <div className="max-w-sm space-y-1.5">
          <p className="font-editorial text-lg text-ink">Sélectionne une offre à gauche</p>
          <p className="text-sm text-ink-secondary">
            Lis le détail, vérifie pourquoi elle correspond à ton profil, puis postule directement chez le recruteur.
          </p>
        </div>
      </div>
    );
  }

  const extUrl = offer ? externalOfferUrl(offer) : null;
  const panelTabs: { id: "details" | "letter" | "interview"; label: string }[] = [
    { id: "details", label: "Offre" },
    { id: "letter", label: "CV & Lettre" },
    ...(offer?.status === "interview"
      ? [{ id: "interview" as const, label: "Entretien" }]
      : []),
  ];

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

      <div className="flex gap-1 border-b border-hairline bg-subtle/40 px-5 py-1.5">
        {panelTabs.map((tab) => (
          <button
            key={tab.id}
            type="button"
            onClick={() => setPanelTab(tab.id)}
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

      <div className="flex-1 overflow-y-auto px-5 py-4 space-y-5">
        {loading && !offer ? <LoadingSkeleton rows={4} /> : null}
        {error ? <ErrorBanner message={error} onRetry={() => void loadData(offerId)} /> : null}

        {offer && panelTab === "details" ? <OfferDetailsBody offer={offer} /> : null}
        {offer && panelTab === "letter" ? (
          <OfferLetterTab
            offer={offer}
            templates={templates}
            selectedTpl={selectedTpl}
            onSelectTpl={setSelectedTpl}
            previewRefreshKey={previewRefreshKey}
            letterText={letterText}
            onLetterChange={setLetterText}
            busyAction={busyAction}
            aiEnabled={aiEnabled}
            aiEnhancing={aiEnhancing}
            aiWarnings={aiWarnings}
            onGenerateKit={() => void handleGenerateKit()}
            onEnhanceDirect={() => void handleEnhanceDirect()}
            onOpenAiAssistant={() => setAiModalOpen(true)}
            onSaveLetter={() => void handleSaveLetter()}
            onOpenPdf={(kind) => void openPdf(kind)}
            onDownloadDossier={() =>
              void api.downloadOfferDossier(offer.id).catch((err) => {
                notify(err instanceof Error ? err.message : "Export JSON impossible.", "error");
              })
            }
            onCopyLetter={() => void handleCopyLetter()}
          />
        ) : null}
        {offer && aiModalOpen ? (
          <OfferAiAssistantModal
            offerId={offer.id}
            selectedTpl={selectedTpl}
            onApplied={({ letter, message }) => {
              setLetterText(letter);
              setSavedLetter(letter);
              void loadData(offer.id);
              setPreviewRefreshKey((k) => k + 1);
              onChanged();
              notify(message, "success");
            }}
            onNotify={(msg) => notify(msg.text, msg.tone === "ok" ? "success" : "error")}
            onClose={() => {
              setAiModalOpen(false);
              void api
                .getAiStatus()
                .then((st) => setAiEnabled(Boolean(st.enabled)))
                .catch(() => {});
            }}
          />
        ) : null}
        {offer && panelTab === "interview" ? <OfferInterviewTab interview={interview} /> : null}
      </div>
    </div>
  );
}
