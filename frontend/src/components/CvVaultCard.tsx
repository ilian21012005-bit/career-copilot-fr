import { useCallback, useEffect, useState, type ChangeEvent } from "react";
import { Download, ExternalLink, FileText, Trash2, Upload } from "lucide-react";
import { api, downloadProtectedPdf, openProtectedPdf } from "../lib/api";
import type { CvExtractedDraft, CvVaultSlot, NotifyFn } from "../lib/types";
import { Badge, Button, ConfirmModal } from "./UiPrimitives";

function formatSize(bytes: number): string {
  if (bytes <= 0) return "";
  if (bytes < 1024 * 1024) return `${Math.max(1, Math.round(bytes / 1024))} Ko`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} Mo`;
}

export function CvVaultCard({
  onChanged,
  notify,
}: {
  onChanged: (extractedDraft?: CvExtractedDraft | null) => void;
  notify: NotifyFn;
}) {
  const [slots, setSlots] = useState<CvVaultSlot[]>([]);
  const [autoFill, setAutoFill] = useState(true);
  const [busyCat, setBusyCat] = useState<string>("");
  const [pendingDelete, setPendingDelete] = useState<CvVaultSlot | null>(null);

  const loadVault = useCallback(async () => {
    try {
      const res = await api.listCvs();
      setSlots(res.items);
    } catch {
      // handled gracefully if unauthenticated
    }
  }, []);

  useEffect(() => {
    void loadVault();
  }, [loadVault]);

  const handleUpload = (category: "stage" | "alternance" | "job", ev: ChangeEvent<HTMLInputElement>) => {
    const file = ev.target.files?.[0];
    ev.target.value = "";
    if (!file) return;
    if (file.size > 5 * 1024 * 1024) {
      notify("Le CV PDF dépasse 5 Mo.", "error");
      return;
    }
    const reader = new FileReader();
    reader.onload = async () => {
      const raw = String(reader.result || "");
      const b64 = raw.includes(",") ? raw.split(",")[1] : raw;
      setBusyCat(category);
      try {
        const saved = await api.uploadCv(category, {
          pdf_base64: b64,
          filename: file.name,
          auto_fill_profile: autoFill,
        });
        await loadVault();
        const extra = saved.profile_updated
          ? " · coordonnées & compétences pré-remplies"
          : saved.extracted_draft
            ? " · informations extraites dans le formulaire"
            : "";
        const scanWarn = saved.text_readable
          ? ""
          : " (attention : peu de texte détecté, vérifie que ce n'est pas un PDF scanné)";
        notify(`${saved.label} enregistré (${saved.pages} p.)${extra}${scanWarn}.`, "success");
        onChanged(saved.extracted_draft ?? null);
      } catch (err) {
        notify(err instanceof Error ? err.message : "Upload PDF impossible.", "error");
      } finally {
        setBusyCat("");
      }
    };
    reader.readAsDataURL(file);
  };

  const executeDelete = async (slot: CvVaultSlot) => {
    setPendingDelete(null);
    setBusyCat(slot.category);
    try {
      await api.deleteCv(slot.category);
      await loadVault();
      notify(`${slot.label} supprimé.`, "info");
      onChanged();
    } catch (err) {
      notify(err instanceof Error ? err.message : "Suppression impossible.", "error");
    } finally {
      setBusyCat("");
    }
  };

  return (
    <section className="rounded-md border border-hairline bg-surface p-5 space-y-4">
      <div className="flex flex-wrap items-start justify-between gap-2 border-b border-hairline pb-3">
        <div>
          <h2 className="font-editorial text-xl font-medium text-ink">Mes CV PDF</h2>
          <p className="mt-0.5 text-xs text-ink-secondary">
            Dépose tes CV PDF (Stage, Alternance, Job étudiant). Ils restent privés sur ton
            ordinateur et sont associés automatiquement à chaque offre et à l&apos;extension
            navigateur.
          </p>
        </div>
        <FileText className="h-5 w-5 text-editorial shrink-0" />
      </div>

      <label className="inline-flex items-center gap-2 text-xs text-ink-secondary cursor-pointer">
        <input
          type="checkbox"
          checked={autoFill}
          onChange={(e) => setAutoFill(e.target.checked)}
        />
        Pré-remplir automatiquement mes coordonnées &amp; compétences manquantes à l&apos;upload
      </label>

      <div className="grid gap-3 md:grid-cols-3">
        {slots.map((slot) => {
          const busy = busyCat === slot.category;
          const pdfPath = `/api/v1/cvs/${encodeURIComponent(slot.category)}.pdf`;
          return (
            <div
              key={slot.category}
              className="flex flex-col justify-between gap-3 rounded-md border border-hairline bg-canvas p-3.5"
            >
              <div className="space-y-1.5">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-sm font-semibold text-ink">{slot.label}</span>
                  {slot.uploaded ? (
                    <Badge tone={slot.text_readable ? "ok" : "warn"}>
                      {slot.text_readable ? `${slot.pages} p. · Lisible` : "Peu de texte"}
                    </Badge>
                  ) : (
                    <Badge tone="neutral">Vide</Badge>
                  )}
                </div>
                {slot.uploaded ? (
                  <p className="truncate font-mono text-[11px] text-ink-secondary" title={slot.filename}>
                    {slot.filename} · {formatSize(slot.size_bytes)}
                  </p>
                ) : (
                  <p className="text-xs text-ink-muted">
                    Aucun PDF déposé. Si un seul CV est déposé, il sert de repli pour toutes les offres.
                  </p>
                )}
              </div>

              <div className="flex flex-wrap items-center gap-1.5">
                <label className="inline-flex items-center gap-1.5 rounded-md border border-editorial bg-editorial px-2.5 py-1.5 text-xs font-medium text-on-accent cursor-pointer hover:opacity-90">
                  <Upload className="h-3.5 w-3.5" />
                  <span>{busy ? "Envoi…" : slot.uploaded ? "Remplacer" : "Importer PDF"}</span>
                  <input
                    type="file"
                    accept=".pdf,application/pdf"
                    disabled={busy}
                    onChange={(ev) => handleUpload(slot.category, ev)}
                    className="sr-only"
                  />
                </label>
                {slot.uploaded ? (
                  <>
                    <Button
                      variant="secondary"
                      size="sm"
                      disabled={busy}
                      onClick={() =>
                        void openProtectedPdf(pdfPath).catch((e) =>
                          notify(e instanceof Error ? e.message : "Ouverture impossible.", "error"),
                        )
                      }
                      aria-label={`Ouvrir ${slot.label}`}
                    >
                      <ExternalLink className="h-3.5 w-3.5" />
                    </Button>
                    <Button
                      variant="secondary"
                      size="sm"
                      disabled={busy}
                      onClick={() =>
                        void downloadProtectedPdf(pdfPath, slot.filename).catch((e) =>
                          notify(e instanceof Error ? e.message : "Téléchargement impossible.", "error"),
                        )
                      }
                      aria-label={`Télécharger ${slot.label}`}
                    >
                      <Download className="h-3.5 w-3.5" />
                    </Button>
                    <Button
                      variant="ghost"
                      size="sm"
                      disabled={busy}
                      onClick={() => setPendingDelete(slot)}
                      aria-label={`Supprimer ${slot.label}`}
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </Button>
                  </>
                ) : null}
              </div>
            </div>
          );
        })}
      </div>
      <ConfirmModal
        open={Boolean(pendingDelete)}
        title="Supprimer ce CV ?"
        message={
          pendingDelete
            ? `Supprimer définitivement « ${pendingDelete.label} » (${pendingDelete.filename}) de ton coffre local ?`
            : ""
        }
        confirmLabel="Supprimer"
        danger
        onConfirm={() => {
          if (pendingDelete) void executeDelete(pendingDelete);
        }}
        onCancel={() => setPendingDelete(null)}
      />
    </section>
  );
}
