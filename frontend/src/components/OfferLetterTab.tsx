import { useEffect, useState } from "react";
import {
  Check,
  ClipboardCopy,
  Copy,
  Download,
  ExternalLink,
  Eye,
  FileText,
  Mail,
  Sparkles,
  Wand2,
} from "lucide-react";
import { api } from "../lib/api";
import type {
  CvVaultSlot,
  OfferCopyPromptResponse,
  OfferDetail,
  OfferPreviewResponse,
} from "../lib/types";
import { OfferCvSection } from "./OfferCvSection";
import { OfferPreviewLightbox } from "./OfferPreviewLightbox";
import { Badge, Button } from "./UiPrimitives";

function countLetterWords(text: string): number {
  const cleaned = text.trim();
  if (!cleaned) return 0;
  return cleaned.split(/\s+/).filter(Boolean).length;
}

function buildShortEmailMessage(offer: OfferDetail): string {
  const company = offer.company || "votre équipe";
  return [
    "Bonjour,",
    "",
    `Je vous adresse ma candidature pour le poste « ${offer.title} » chez ${company}.`,
    "Vous trouverez ci-joint mon CV ainsi que ma lettre de motivation au format PDF.",
    "Je reste disponible pour échanger lors d'un entretien.",
    "",
    "Bien cordialement,",
  ].join("\n");
}

export function OfferLetterTab({
  offer,
  previewRefreshKey = 0,
  letterText,
  onLetterChange,
  busyAction,
  aiEnabled,
  aiEnhancing,
  aiWarnings,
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
  previewRefreshKey?: number;
  letterText: string;
  onLetterChange: (val: string) => void;
  busyAction: boolean;
  aiEnabled: boolean;
  aiEnhancing: boolean;
  aiWarnings: string[];
  onGenerateDraft: () => void;
  onEnhanceDirect: () => void;
  onSaveLetter: () => void;
  onCleanBridgeLetter: (raw: string) => void;
  onOpenCvPdf: (category?: string) => void;
  onDownloadCvPdf: (category?: string, filename?: string) => void;
  onOpenLetterPdf: () => void;
  onDownloadLetterPdf: () => void;
  onCopyLetter: () => void;
  onNotify: (text: string, tone?: "info" | "success" | "error") => void;
}) {
  const [cvSlots, setCvSlots] = useState<CvVaultSlot[]>([]);
  const [copyPrompt, setCopyPrompt] = useState<OfferCopyPromptResponse | null>(null);
  const [selectedCategory, setSelectedCategory] = useState<string>("");
  const [copiedPrompt, setCopiedPrompt] = useState(false);

  const [previewKind, setPreviewKind] = useState<"cv" | "letter" | null>(null);
  const [previewData, setPreviewData] = useState<OfferPreviewResponse | null>(null);
  const [previewLoading, setPreviewLoading] = useState(false);
  const [previewError, setPreviewError] = useState("");

  useEffect(() => {
    setPreviewData(null);
    setPreviewError("");
    setSelectedCategory("");
    let active = true;
    Promise.allSettled([api.listCvs(), api.getOfferCopyPrompt(offer.id)]).then(
      ([cvsRes, promptRes]) => {
        if (!active) return;
        if (cvsRes.status === "fulfilled") setCvSlots(cvsRes.value.items);
        if (promptRes.status === "fulfilled") {
          setCopyPrompt(promptRes.value);
          if (promptRes.value.resolved_cv_category) {
            setSelectedCategory(promptRes.value.resolved_cv_category);
          }
        }
      },
    );
    return () => {
      active = false;
    };
  }, [offer.id]);

  useEffect(() => {
    if (!previewKind) return;
    const ctrl = new AbortController();
    setPreviewLoading(true);
    setPreviewError("");
    api
      .getOfferPreview(
        offer.id,
        previewKind,
        previewKind === "cv" ? selectedCategory || undefined : undefined,
        ctrl.signal,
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
  }, [offer.id, previewKind, selectedCategory, previewRefreshKey]);

  const uploadedSlots = cvSlots.filter((s) => s.uploaded);
  const activeSlot =
    uploadedSlots.find((s) => s.category === selectedCategory) || uploadedSlots[0] || null;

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
      onCleanBridgeLetter(trimmed);
      return;
    }
    try {
      const clip = (await navigator.clipboard.readText()).trim();
      if (clip.length >= 20) {
        onCleanBridgeLetter(clip);
        return;
      }
      onNotify("Presse-papiers trop court : colle ta lettre (Ctrl+V) dans le champ.", "info");
    } catch {
      onNotify("Colle d'abord ta lettre (Ctrl+V) dans le champ, puis clique Nettoyer & vérifier.", "info");
    }
  };

  const handleCopyShortEmail = async () => {
    try {
      await navigator.clipboard.writeText(buildShortEmailMessage(offer));
      onNotify("Message court Email copié (pense à joindre CV + Lettre PDF).", "success");
    } catch {
      onNotify("Copie impossible sur ce navigateur.", "error");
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

  const mailSubject = `Candidature — ${offer.title} (${offer.company || "Entreprise"})`;
  const mailtoHref = `mailto:?subject=${encodeURIComponent(mailSubject)}&body=${encodeURIComponent(letterText.trim().slice(0, 1600))}`;
  const busy = busyAction || aiEnhancing;

  return (
    <div className="max-w-[65ch] space-y-4">
      <OfferCvSection
        uploadedSlots={uploadedSlots}
        activeSlot={activeSlot}
        onSelectCategory={setSelectedCategory}
        onDownloadCvPdf={onDownloadCvPdf}
        onOpenCvPdf={onOpenCvPdf}
        onPreviewCv={() => setPreviewKind("cv")}
      />

      {/* Bloc 2 : Copier l'offre pour ChatGPT / Claude / Gemini */}
      <section className="rounded-md border border-hairline bg-canvas p-4 space-y-2.5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <span className="text-sm font-semibold text-ink">
            2. Adapter avec ton IA (ChatGPT / Claude / Gemini)
          </span>
          <Badge tone="neutral">0 € · sans clé</Badge>
        </div>
        <p className="text-xs text-ink-secondary">
          Copie l&apos;offre nettoyée + une consigne courte, puis colle-la dans ton chat habituel en
          glissant ton CV PDF.
        </p>
        <div className="flex flex-wrap items-center gap-2">
          <Button
            variant="primary"
            size="sm"
            disabled={!copyPrompt}
            onClick={() => void handleCopyOfferPrompt()}
          >
            {copiedPrompt ? <Check className="h-3.5 w-3.5" /> : <ClipboardCopy className="h-3.5 w-3.5" />}
            {copiedPrompt ? "Offre copiée !" : "Copier l'offre + prompt IA"}
          </Button>
          {copyPrompt?.quick_links.map((link) => (
            <a
              key={link.id}
              href={link.url}
              target="_blank"
              rel="noopener noreferrer"
              onClick={() => handleQuickChatClick(link.label, link.prefills)}
              className="inline-flex items-center gap-1 rounded-md border border-hairline bg-surface px-2.5 py-1.5 text-xs font-medium text-ink hover:bg-subtle"
            >
              {link.label}
              <ExternalLink className="h-3 w-3 text-ink-muted" />
            </a>
          ))}
        </div>
        {copyPrompt ? (
          <details className="rounded border border-hairline bg-surface p-2 text-xs">
            <summary className="cursor-pointer font-medium text-ink-secondary">
              Voir le texte copié
            </summary>
            <pre className="mt-2 max-h-40 overflow-y-auto whitespace-pre-wrap font-sans text-[11px] text-ink-secondary">
              {copyPrompt.prompt}
            </pre>
          </details>
        ) : null}
      </section>

      {/* Bloc 3 : Lettre de motivation + export PDF */}
      <section className="rounded-md border border-hairline bg-canvas p-4 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <span className="text-sm font-semibold text-ink">3. Lettre de motivation (PDF 1 page)</span>
          <div className="flex flex-wrap gap-1.5">
            {aiEnabled ? (
              <Button variant="primary" size="sm" disabled={busy} onClick={onEnhanceDirect}>
                <Wand2 className="h-3.5 w-3.5" />
                {aiEnhancing ? "Rédaction IA…" : "Générer lettre (IA)"}
              </Button>
            ) : null}
            <Button variant="secondary" size="sm" disabled={busy} onClick={() => void handleCleanClick()}>
              <Check className="h-3.5 w-3.5" />
              Nettoyer &amp; vérifier
            </Button>
            <Button variant="secondary" size="sm" disabled={busy} onClick={onGenerateDraft}>
              <Sparkles className="h-3.5 w-3.5" />
              Brouillon auto
            </Button>
            <Button
              variant="secondary"
              size="sm"
              onClick={() => setPreviewKind("letter")}
            >
              <Eye className="h-3.5 w-3.5" />
              Aperçu Lettre
            </Button>
            {offer.has_kit ? (
              <>
                <Button variant="secondary" size="sm" onClick={onDownloadLetterPdf}>
                  <Download className="h-3.5 w-3.5" />
                  Télécharger PDF
                </Button>
                <Button variant="secondary" size="sm" onClick={onOpenLetterPdf}>
                  <FileText className="h-3.5 w-3.5" />
                  Ouvrir PDF
                </Button>
              </>
            ) : null}
          </div>
        </div>
        {aiEnabled && activeSlot && !activeSlot.text_readable ? (
          <p className="rounded border border-warn/40 bg-surface px-2.5 py-1.5 text-xs text-warn">
            CV scanné (image seule, sans texte lisible) : la rédaction IA s&apos;appuiera uniquement
            sur les informations de ton profil.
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
          placeholder="Colle ici la lettre générée par ChatGPT/Claude (puis clique « Nettoyer & vérifier »), ou clique sur « Brouillon auto »…"
          className="w-full rounded-md border border-hairline bg-surface p-3 text-sm leading-relaxed text-ink"
        />

        <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
          <div className="flex flex-wrap items-center gap-1.5">
            <Badge tone={wordTone} mono>
              {wordCount} mots · {wordTargetLabel}
            </Badge>
            {previewData && previewData.kind === "letter" && previewData.pages > 0 ? (
              <Badge tone={previewData.pages === 1 ? "ok" : "warn"} mono>
                {previewData.pages === 1 ? "1 page A4" : `${previewData.pages} pages`}
              </Badge>
            ) : null}
          </div>
          <Button variant="ghost" size="sm" onClick={() => void handleCopyShortEmail()}>
            <Mail className="h-3.5 w-3.5" />
            Copier message court Email
          </Button>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-wrap gap-2">
            {letterText.trim() ? (
              <>
                <Button variant="secondary" size="sm" onClick={onCopyLetter}>
                  <Copy className="h-3.5 w-3.5" />
                  Copier la lettre
                </Button>
                <a
                  href={mailtoHref}
                  className="inline-flex items-center gap-1 rounded-md border border-hairline bg-surface px-2.5 py-1.5 text-xs font-medium text-ink-secondary hover:bg-subtle"
                >
                  <Mail className="h-3.5 w-3.5" />
                  Ouvrir dans Mail
                </a>
              </>
            ) : null}
          </div>
          <Button
            variant="primary"
            size="sm"
            disabled={busy || letterText.trim().length < 20}
            onClick={onSaveLetter}
          >
            Enregistrer &amp; Compiler Lettre PDF
          </Button>
        </div>
      </section>

      <OfferPreviewLightbox
        kind={previewKind}
        title={previewKind === "cv" ? activeSlot?.label || "CV PDF" : "Lettre de motivation PDF"}
        loading={previewLoading}
        error={previewError}
        data={previewData}
        onClose={() => setPreviewKind(null)}
      />
    </div>
  );
}
