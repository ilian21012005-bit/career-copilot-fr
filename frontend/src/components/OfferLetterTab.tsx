import { useEffect, useState } from "react";
import { Check, Copy, Download, Eye, FileText, Mail, Sparkles, Wand2 } from "lucide-react";
import { api } from "../lib/api";
import type {
  CvVaultSlot,
  OfferCopyPromptResponse,
  OfferDetail,
  OfferPreviewResponse,
} from "../lib/types";
import { OfferCopyPromptSection } from "./OfferCopyPromptSection";
import { OfferCvSection } from "./OfferCvSection";
import { OfferPreviewLightbox } from "./OfferPreviewLightbox";
import { buildShortEmailMessage } from "./offerFormat";
import { Badge, Button } from "./UiPrimitives";

function countLetterWords(text: string): number {
  const cleaned = text.trim();
  if (!cleaned) return 0;
  return cleaned.split(/\s+/).filter(Boolean).length;
}

export function OfferLetterTab({
  offer,
  candidateName = "",
  isLetterDirty = false,
  previewRefreshKey = 0,
  letterText,
  onLetterChange,
  busyAction,
  aiEnabled,
  aiEnhancing,
  aiWarnings,
  overrideCvId,
  onOverrideCvIdChange,
  onGenerateDraft,
  onEnhanceDirect,
  onSaveLetter,
  onCleanBridgeLetter,
  onOpenCvPdf,
  onDownloadCvPdf,
  onOpenLetterPdf,
  onDownloadLetterPdf,
  onCopyLetter,
  onNotify,
}: {
  offer: OfferDetail;
  candidateName?: string;
  isLetterDirty?: boolean;
  previewRefreshKey?: number;
  letterText: string;
  onLetterChange: (val: string) => void;
  busyAction: boolean;
  aiEnabled: boolean;
  aiEnhancing: boolean;
  aiWarnings: string[];
  overrideCvId: string | null;
  onOverrideCvIdChange: (id: string | null) => void;
  onGenerateDraft: (cvId?: string) => void;
  onEnhanceDirect: (cvId?: string) => void;
  onSaveLetter: (cvId?: string) => Promise<boolean>;
  onCleanBridgeLetter: (raw: string, cvId?: string) => void;
  onOpenCvPdf: (category?: string, cvId?: string) => void;
  onDownloadCvPdf: (category?: string, filename?: string, cvId?: string) => void;
  onOpenLetterPdf: (cvId?: string) => void;
  onDownloadLetterPdf: (cvId?: string) => void;
  onCopyLetter: () => void;
  onNotify: (text: string, tone?: "info" | "success" | "error") => void;
}) {
  const [cvSlots, setCvSlots] = useState<CvVaultSlot[]>([]);
  const [copyPrompt, setCopyPrompt] = useState<OfferCopyPromptResponse | null>(null);
  const [copyPromptError, setCopyPromptError] = useState("");
  const [copyPromptRetryKey, setCopyPromptRetryKey] = useState(0);
  const [suggestedCvId, setSuggestedCvId] = useState<string>("");
  const [copiedPrompt, setCopiedPrompt] = useState(false);

  const [previewKind, setPreviewKind] = useState<"cv" | "letter" | null>(null);
  const [previewData, setPreviewData] = useState<OfferPreviewResponse | null>(null);
  const [previewLoading, setPreviewLoading] = useState(false);
  const [previewError, setPreviewError] = useState("");

  useEffect(() => {
    setCopyPrompt(null);
    setCopyPromptError("");
    setPreviewKind(null);
    setPreviewData(null);
    setPreviewError("");
    setSuggestedCvId("");
    let active = true;
    api
      .listCvs()
      .then((res) => {
        if (active) setCvSlots(res.items);
      })
      .catch(() => {
        // non-blocking
      });
    return () => {
      active = false;
    };
  }, [offer.id]);

  useEffect(() => {
    const ctrl = new AbortController();
    setCopyPromptError("");
    api
      .getOfferCopyPrompt(offer.id, overrideCvId ?? undefined, ctrl.signal)
      .then((res) => {
        if (ctrl.signal.aborted) return;
        setCopyPrompt(res);
        if (!overrideCvId) {
          setSuggestedCvId(res.resolved_cv_id || "");
        }
      })
      .catch((err) => {
        if (ctrl.signal.aborted || (err instanceof DOMException && err.name === "AbortError")) return;
        setCopyPromptError(err instanceof Error ? err.message : "Impossible de préparer le prompt.");
      });
    return () => ctrl.abort();
  }, [offer.id, overrideCvId, copyPromptRetryKey]);

  useEffect(() => {
    if (isLetterDirty) {
      setPreviewData((prev) => (prev?.kind === "letter" ? null : prev));
    }
  }, [isLetterDirty]);

  useEffect(() => {
    setPreviewData((prev) => (prev?.kind === "letter" ? null : prev));
  }, [previewRefreshKey]);

  const uploadedSlots = cvSlots.filter((s) => s.uploaded);
  const activeCvId = overrideCvId ?? suggestedCvId ?? uploadedSlots[0]?.id ?? "";
  const activeSlot =
    uploadedSlots.find((s) => s.id === activeCvId) || uploadedSlots[0] || null;

  useEffect(() => {
    if (!previewKind) return;
    const ctrl = new AbortController();
    setPreviewData(null);
    setPreviewLoading(true);
    setPreviewError("");
    api
      .getOfferPreview(
        offer.id,
        previewKind,
        previewKind === "cv" ? activeSlot?.category || undefined : undefined,
        ctrl.signal,
        previewKind === "cv" ? activeSlot?.id || undefined : undefined,
      )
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
  }, [offer.id, previewKind, activeSlot?.id, activeSlot?.category, previewRefreshKey]);

  const isJobOffer =
    copyPrompt?.category === "job" ||
    (offer.contract || "").toLowerCase().includes("job");
  const wordCount = countLetterWords(letterText);
  const wordTargetLabel = isJobOffer ? "cible 95–140" : "cible 180–250";
  const wordTone: "neutral" | "ok" | "warn" =
    wordCount === 0
      ? "neutral"
      : isJobOffer
        ? wordCount >= 75 && wordCount <= 170
          ? "ok"
          : "warn"
        : wordCount >= 140 && wordCount <= 290
          ? "ok"
          : "warn";

  const handleCleanClick = async () => {
    const trimmed = letterText.trim();
    if (trimmed.length >= 20) {
      if (trimmed.length > 25000) {
        onNotify("Texte trop long (> 25 000 car.) : colle uniquement la réponse de l'IA.", "error");
        return;
      }
      onCleanBridgeLetter(trimmed, activeSlot?.id);
      return;
    }
    try {
      const clip = (await navigator.clipboard.readText()).trim();
      if (clip.length > 25000) {
        onNotify("Presse-papiers trop long (> 25 000 car.) : sélectionne la réponse de l'IA.", "error");
        return;
      }
      if (clip.length >= 20) {
        onCleanBridgeLetter(clip, activeSlot?.id);
        return;
      }
      onNotify("Presse-papiers trop court : colle ta lettre (Ctrl+V) dans le champ.", "info");
    } catch {
      onNotify("Colle d'abord ta lettre (Ctrl+V) dans le champ, puis clique Nettoyer & vérifier.", "info");
    }
  };

  const handleCopyShortEmail = async () => {
    try {
      const hasLetter = Boolean(offer.has_kit || (isLetterDirty && letterText.trim().length >= 20));
      await navigator.clipboard.writeText(buildShortEmailMessage(offer, hasLetter, candidateName));
      onNotify(
        hasLetter
          ? "Message Email copié (pense à joindre CV + Lettre PDF)."
          : "Message Email copié (pense à joindre ton CV PDF).",
        "success",
      );
    } catch {
      onNotify("Copie impossible sur ce navigateur.", "error");
    }
  };

  const handleOpenPreviewLetter = async () => {
    if (isLetterDirty) {
      if (letterText.trim().length < 20) {
        onNotify("Écris au moins 20 caractères avant de prévisualiser le PDF.", "error");
        return;
      }
      const ok = await onSaveLetter(activeSlot?.id);
      if (!ok) return;
    }
    setPreviewKind("letter");
  };

  const handleMailtoClick = () => {
    if (letterText.trim().length > 1600) {
      void navigator.clipboard.writeText(letterText.trim()).catch(() => {});
      onNotify(
        "Lettre longue : texte complet aussi copié dans le presse-papiers si ton logiciel mail le tronque.",
        "info",
      );
    }
  };

  const handleCopyOfferPrompt = async () => {
    if (!copyPrompt) return;
    try {
      await navigator.clipboard.writeText(copyPrompt.prompt);
      setCopiedPrompt(true);
      onNotify("Offre + prompt copiés ! Colle-les dans ChatGPT/Claude avec ton CV PDF.", "success");
      window.setTimeout(() => setCopiedPrompt(false), 2400);
    } catch {
      onNotify("Copie automatique bloquée : ouvre « Voir le texte copié ».", "error");
    }
  };

  const handleQuickChatClick = (label: string, prefills: boolean) => {
    if (!copyPrompt) return;
    void navigator.clipboard
      .writeText(copyPrompt.prompt)
      .then(() => {
        onNotify(
          prefills
            ? `Ouverture de ${label} (prompt copié en secours) — glisse ton CV PDF.`
            : `Prompt copié ! Colle-le avec Ctrl+V dans ${label} et glisse ton CV PDF.`,
          "success",
        );
      })
      .catch(() => {
        if (!prefills) {
          onNotify(`Ouvre « Voir le texte copié » pour coller dans ${label}.`, "info");
        }
      });
  };

  const shortEmailBody = buildShortEmailMessage(offer, offer.has_kit, candidateName);
  const mailSubject = `Candidature — ${offer.title} (${offer.company || "Entreprise"})`;
  const mailtoHref = `mailto:?subject=${encodeURIComponent(mailSubject)}&body=${encodeURIComponent(shortEmailBody)}`;
  const busy = busyAction || aiEnhancing;

  return (
    <div className="max-w-[65ch] space-y-4">
      <OfferCvSection
        uploadedSlots={uploadedSlots}
        activeSlot={activeSlot}
        suggestedCvId={suggestedCvId}
        onSelectCvId={(id) => onOverrideCvIdChange(id)}
        onDownloadCvPdf={onDownloadCvPdf}
        onOpenCvPdf={onOpenCvPdf}
        onPreviewCv={() => setPreviewKind("cv")}
      />

      <OfferCopyPromptSection
        copyPrompt={copyPrompt}
        copiedPrompt={copiedPrompt}
        activeCvName={activeSlot?.name || activeSlot?.label}
        error={copyPromptError}
        onRetry={() => setCopyPromptRetryKey((k) => k + 1)}
        onCopyPrompt={() => void handleCopyOfferPrompt()}
        onQuickChatClick={handleQuickChatClick}
      />

      {/* Bloc 3 : Lettre de motivation + export PDF */}
      <section className="rounded-md border border-hairline bg-canvas p-4 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <span className="text-sm font-semibold text-ink">3. Lettre de motivation (PDF 1 page)</span>
          <div className="flex flex-wrap gap-1.5">
            {aiEnabled ? (
              <Button
                variant="primary"
                size="sm"
                disabled={busy}
                onClick={() => onEnhanceDirect(activeSlot?.id)}
              >
                <Wand2 className="h-3.5 w-3.5" />
                {aiEnhancing ? "Rédaction IA…" : "Générer lettre (IA)"}
              </Button>
            ) : null}
            <Button variant="secondary" size="sm" disabled={busy} onClick={() => void handleCleanClick()}>
              <Check className="h-3.5 w-3.5" />
              Nettoyer &amp; vérifier
            </Button>
            <Button
              variant="secondary"
              size="sm"
              disabled={busy}
              onClick={() => onGenerateDraft(activeSlot?.id)}
            >
              <Sparkles className="h-3.5 w-3.5" />
              Brouillon auto
            </Button>
          </div>
        </div>
        {aiEnabled && activeSlot && !activeSlot.text_readable ? (
          <p className="rounded border border-warn/40 bg-surface px-2.5 py-1.5 text-xs text-warn">
            CV image (sans texte lisible) : la rédaction IA s&apos;appuiera uniquement sur les
            informations de ton profil.
          </p>
        ) : null}

        {aiWarnings.length > 0 ? (
          <div className="rounded border border-hairline bg-surface p-2 text-xs text-warn space-y-0.5">
            {aiWarnings.map((w, idx) => (
              <p key={idx}>• {w}</p>
            ))}
          </div>
        ) : null}

        <textarea
          rows={11}
          value={letterText}
          onChange={(e) => onLetterChange(e.target.value)}
          placeholder="Colle ici la réponse de Gemini / ChatGPT / Claude (même complète, la lettre sera isolée automatiquement puis clique « Nettoyer & vérifier »)…"
          className="w-full rounded-md border border-hairline bg-surface p-3 text-sm leading-relaxed text-ink"
        />

        <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
          <div className="flex flex-wrap items-center gap-1.5">
            <Badge tone={wordTone} mono>
              {wordCount} mots · {wordTargetLabel}
            </Badge>
            {isLetterDirty ? <Badge tone="warn">Modifications non compilées</Badge> : null}
            {!isLetterDirty && previewData && previewData.kind === "letter" && previewData.pages > 0 ? (
              <Badge tone={previewData.pages === 1 ? "ok" : "warn"} mono>
                {previewData.pages === 1 ? "1 page A4" : `${previewData.pages} pages`}
              </Badge>
            ) : null}
          </div>
          <Button
            variant="primary"
            size="sm"
            disabled={busy || letterText.trim().length < 20}
            onClick={() => void onSaveLetter(activeSlot?.id)}
          >
            Enregistrer &amp; Compiler PDF
          </Button>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-2 border-t border-hairline pt-2.5">
          <div className="flex flex-wrap items-center gap-1.5">
            <Button
              variant="secondary"
              size="sm"
              disabled={busy}
              onClick={() => void handleOpenPreviewLetter()}
            >
              <Eye className="h-3.5 w-3.5" />
              Aperçu PDF
            </Button>
            <Button
              variant="secondary"
              size="sm"
              disabled={busy || (!offer.has_kit && letterText.trim().length < 20)}
              onClick={() => onDownloadLetterPdf(activeSlot?.id)}
            >
              <Download className="h-3.5 w-3.5" />
              Télécharger PDF
            </Button>
            <Button
              variant="ghost"
              size="sm"
              disabled={busy || (!offer.has_kit && letterText.trim().length < 20)}
              onClick={() => onOpenLetterPdf(activeSlot?.id)}
            >
              <FileText className="h-3.5 w-3.5" />
              Ouvrir PDF
            </Button>
          </div>
          <div className="flex flex-wrap items-center gap-1.5">
            <Button variant="ghost" size="sm" onClick={() => void handleCopyShortEmail()}>
              <Mail className="h-3.5 w-3.5" />
              Message Email
            </Button>
            {letterText.trim() ? (
              <>
                <Button variant="ghost" size="sm" onClick={onCopyLetter}>
                  <Copy className="h-3.5 w-3.5" />
                  Copier texte
                </Button>
                <a
                  href={mailtoHref}
                  onClick={handleMailtoClick}
                  className="inline-flex items-center gap-1 rounded-md px-2 py-1 text-xs font-medium text-ink-secondary hover:bg-subtle hover:text-ink"
                >
                  <Mail className="h-3.5 w-3.5" />
                  Ouvrir Mail
                </a>
              </>
            ) : null}
          </div>
        </div>
      </section>

      <OfferPreviewLightbox
        kind={previewKind}
        title={
          previewKind === "cv"
            ? activeSlot?.name || activeSlot?.label || "CV PDF"
            : "Lettre de motivation PDF"
        }
        loading={previewLoading}
        error={previewError}
        data={previewData}
        onClose={() => setPreviewKind(null)}
      />
    </div>
  );
}
