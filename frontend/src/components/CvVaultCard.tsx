import { useCallback, useEffect, useState, type ChangeEvent } from "react";
import { FileText, Plus } from "lucide-react";
import { api, downloadProtectedPdf, openProtectedPdf } from "../lib/api";
import type { CvExtractedDraft, CvVaultSlot, NotifyFn, OfferPreviewResponse } from "../lib/types";
import { CvVaultItemRow } from "./CvVaultItemRow";
import { OfferPreviewLightbox } from "./OfferPreviewLightbox";
import { Badge, ConfirmModal } from "./UiPrimitives";

const VAULT_GROUPS: { id: "stage" | "alternance" | "job"; label: string; hint: string }[] = [
  { id: "stage", label: "CV Stage", hint: "Ex. Stage DevSecOps, Stage SOC, Stage Réseaux…" },
  { id: "alternance", label: "CV Alternance", hint: "Ex. Alternance Infra, Alternance Dev…" },
  { id: "job", label: "CV Job étudiant", hint: "Ex. Job étudiant Commerce, Médiathèque…" },
];

export function CvVaultCard({
  onChanged,
  notify,
}: {
  onChanged: (extractedDraft?: CvExtractedDraft | null) => void;
  notify: NotifyFn;
}) {
  const [items, setItems] = useState<CvVaultSlot[]>([]);
  const [maxItems, setMaxItems] = useState(20);
  const [autoFill, setAutoFill] = useState(true);
  const [draftNames, setDraftNames] = useState<Record<string, string>>({});
  const [busyKey, setBusyKey] = useState("");
  const [pendingDelete, setPendingDelete] = useState<CvVaultSlot | null>(null);
  const [previewItem, setPreviewItem] = useState<CvVaultSlot | null>(null);
  const [previewData, setPreviewData] = useState<OfferPreviewResponse | null>(null);
  const [previewLoading, setPreviewLoading] = useState(false);
  const [previewError, setPreviewError] = useState("");

  const loadVault = useCallback(async () => {
    try {
      const res = await api.listCvs();
      setItems(res.items.filter((it) => it.uploaded));
      if (res.max_items) setMaxItems(res.max_items);
    } catch {
      // handled gracefully if unauthenticated
    }
  }, []);

  useEffect(() => {
    void loadVault();
  }, [loadVault]);

  useEffect(() => {
    if (!previewItem) return;
    const ctrl = new AbortController();
    setPreviewData(null);
    setPreviewError("");
    setPreviewLoading(true);
    api
      .getCvPreview(previewItem.id, ctrl.signal)
      .then((res) => {
        if (!ctrl.signal.aborted) {
          setPreviewData({
            ok: res.ok,
            offer_id: "",
            kind: "cv",
            template: previewItem.name || previewItem.label,
            pages: res.pages,
            data_url: res.data_url,
          });
        }
      })
      .catch((err) => {
        if (ctrl.signal.aborted || (err instanceof DOMException && err.name === "AbortError")) return;
        setPreviewError(err instanceof Error ? err.message : "Aperçu PNG indisponible.");
      })
      .finally(() => {
        if (!ctrl.signal.aborted) setPreviewLoading(false);
      });
    return () => ctrl.abort();
  }, [previewItem]);

  const handleAddCv = (category: "stage" | "alternance" | "job", ev: ChangeEvent<HTMLInputElement>) => {
    const file = ev.target.files?.[0];
    ev.target.value = "";
    if (!file) return;
    if (file.size > 5 * 1024 * 1024) {
      notify("Le CV PDF dépasse 5 Mo.", "error");
      return;
    }
    const customName = (draftNames[category] || "").trim();
    const reader = new FileReader();
    reader.onload = async () => {
      const raw = String(reader.result || "");
      const b64 = raw.includes(",") ? raw.split(",")[1] : raw;
      setBusyKey(`add-${category}`);
      try {
        const saved = await api.createCv({
          category,
          name: customName,
          pdf_base64: b64,
          filename: file.name,
          auto_fill_profile: autoFill,
        });
        setDraftNames((prev) => ({ ...prev, [category]: "" }));
        await loadVault();
        const extra = saved.profile_updated
          ? " · coordonnées & compétences pré-remplies"
          : saved.extracted_draft
            ? " · informations extraites dans le formulaire"
            : "";
        const scanWarn = saved.text_readable
          ? ""
          : " (attention : peu de texte détecté, vérifie que ce n'est pas un PDF scanné)";
        notify(`« ${saved.name || saved.label} » ajouté (${saved.pages} p.)${extra}${scanWarn}.`, "success");
        onChanged(saved.extracted_draft ?? null);
      } catch (err) {
        notify(err instanceof Error ? err.message : "Ajout PDF impossible.", "error");
      } finally {
        setBusyKey("");
      }
    };
    reader.readAsDataURL(file);
  };

  const handleRenameOrMove = async (
    cvId: string,
    payload: { name: string; category: "stage" | "alternance" | "job" },
  ) => {
    setBusyKey(cvId);
    try {
      await api.updateCv(cvId, payload);
      await loadVault();
      notify("CV mis à jour.", "success");
      onChanged();
    } catch (err) {
      notify(err instanceof Error ? err.message : "Mise à jour impossible.", "error");
    } finally {
      setBusyKey("");
    }
  };

  const handleSetDefault = async (cvId: string) => {
    setBusyKey(cvId);
    try {
      await api.updateCv(cvId, { is_default: true });
      await loadVault();
      notify("CV par défaut mis à jour.", "success");
      onChanged();
    } catch (err) {
      notify(err instanceof Error ? err.message : "Action impossible.", "error");
    } finally {
      setBusyKey("");
    }
  };

  const executeDelete = async (item: CvVaultSlot) => {
    setPendingDelete(null);
    setBusyKey(item.id);
    try {
      await api.deleteCvById(item.id);
      await loadVault();
      notify(`« ${item.name || item.label} » supprimé.`, "info");
      onChanged();
    } catch (err) {
      notify(err instanceof Error ? err.message : "Suppression impossible.", "error");
    } finally {
      setBusyKey("");
    }
  };

  const limitReached = items.length >= maxItems;

  return (
    <section className="rounded-md border border-hairline bg-surface p-5 space-y-4">
      <div className="flex flex-wrap items-start justify-between gap-2 border-b border-hairline pb-3">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="font-editorial text-xl font-medium text-ink">Mes CV PDF</h2>
            <Badge tone={limitReached ? "warn" : "neutral"} mono>
              {items.length} / {maxItems}
            </Badge>
          </div>
          <p className="mt-0.5 text-xs text-ink-secondary">
            Dépose autant de variantes que nécessaire par filière (ex. Stage DevSecOps, Stage SOC,
            Job étudiant) et nomme-les. Career Copilot suggère le plus pertinent sur chaque offre et
            te laisse choisir librement avant de télécharger ou postuler.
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
        Pré-remplir automatiquement mes coordonnées &amp; compétences manquantes à l&apos;ajout
      </label>

      <div className="grid gap-4 lg:grid-cols-3">
        {VAULT_GROUPS.map((group) => {
          const catItems = items.filter((it) => it.category === group.id);
          const adding = busyKey === `add-${group.id}`;
          return (
            <div
              key={group.id}
              className="flex flex-col justify-between gap-3 rounded-md border border-hairline bg-canvas p-3.5"
            >
              <div className="space-y-2.5">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-sm font-semibold text-ink">{group.label}</span>
                  <Badge tone={catItems.length > 0 ? "ok" : "neutral"} mono>
                    {catItems.length}
                  </Badge>
                </div>

                {catItems.length > 0 ? (
                  <div className="space-y-2">
                    {catItems.map((item) => {
                      const pdfPath = `/api/v1/cvs/item/${encodeURIComponent(item.id)}.pdf`;
                      return (
                        <CvVaultItemRow
                          key={item.id}
                          item={item}
                          busy={busyKey === item.id}
                          showDefaultControl={catItems.length > 1}
                          onRenameOrMove={handleRenameOrMove}
                          onSetDefault={(id) => void handleSetDefault(id)}
                          onPreview={(it) => setPreviewItem(it)}
                          onOpenPdf={() =>
                            void openProtectedPdf(pdfPath).catch((e) =>
                              notify(e instanceof Error ? e.message : "Ouverture impossible.", "error"),
                            )
                          }
                          onDownloadPdf={(it) =>
                            void downloadProtectedPdf(pdfPath, it.filename).catch((e) =>
                              notify(
                                e instanceof Error ? e.message : "Téléchargement impossible.",
                                "error",
                              ),
                            )
                          }
                          onRequestDelete={(it) => setPendingDelete(it)}
                        />
                      );
                    })}
                  </div>
                ) : (
                  <p className="text-xs text-ink-muted">
                    Aucun CV déposé dans cette catégorie. {group.hint}
                  </p>
                )}
              </div>

              <div className="space-y-2 border-t border-hairline pt-2.5">
                <input
                  type="text"
                  value={draftNames[group.id] || ""}
                  maxLength={80}
                  disabled={adding || limitReached}
                  placeholder={`Nom optionnel (${group.hint.replace("Ex. ", "")})`}
                  aria-label={`Nom du nouveau ${group.label}`}
                  onChange={(e) =>
                    setDraftNames((prev) => ({ ...prev, [group.id]: e.target.value }))
                  }
                  className="w-full rounded border border-hairline bg-surface px-2.5 py-1.5 text-xs text-ink placeholder:text-ink-muted"
                />
                <label
                  className={`inline-flex w-full items-center justify-center gap-1.5 rounded-md border px-2.5 py-1.5 text-xs font-medium ${
                    adding || limitReached
                      ? "border-hairline bg-subtle text-ink-muted cursor-not-allowed"
                      : "border-editorial bg-editorial text-on-accent cursor-pointer hover:opacity-90"
                  }`}
                >
                  <Plus className="h-3.5 w-3.5" />
                  <span>
                    {adding
                      ? "Envoi…"
                      : limitReached
                        ? `Limite atteinte (${maxItems})`
                        : `Ajouter un ${group.label}`}
                  </span>
                  <input
                    type="file"
                    accept=".pdf,application/pdf"
                    disabled={adding || limitReached}
                    onChange={(ev) => handleAddCv(group.id, ev)}
                    className="sr-only"
                  />
                </label>
              </div>
            </div>
          );
        })}
      </div>

      <OfferPreviewLightbox
        kind={previewItem ? "cv" : null}
        title={previewItem ? previewItem.name || previewItem.label : "CV PDF"}
        loading={previewLoading}
        error={previewError}
        data={previewData}
        onClose={() => setPreviewItem(null)}
      />

      <ConfirmModal
        open={Boolean(pendingDelete)}
        title="Supprimer ce CV ?"
        message={
          pendingDelete
            ? `Supprimer définitivement « ${pendingDelete.name || pendingDelete.label} » (${pendingDelete.filename}) de ton coffre local ?`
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
