import { useState } from "react";
import { Check, Download, ExternalLink, Eye, Pencil, Star, Trash2, X } from "lucide-react";
import type { CvVaultSlot } from "../lib/types";
import { Badge, Button } from "./UiPrimitives";

const CATEGORY_CHOICES: { value: "stage" | "alternance" | "job"; label: string }[] = [
  { value: "stage", label: "Stage" },
  { value: "alternance", label: "Alternance" },
  { value: "job", label: "Job étudiant" },
];

function formatSize(bytes: number): string {
  if (bytes <= 0) return "";
  if (bytes < 1024 * 1024) return `${Math.max(1, Math.round(bytes / 1024))} Ko`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} Mo`;
}

export function CvVaultItemRow({
  item,
  busy,
  showDefaultControl,
  onRenameOrMove,
  onSetDefault,
  onPreview,
  onOpenPdf,
  onDownloadPdf,
  onRequestDelete,
}: {
  item: CvVaultSlot;
  busy: boolean;
  showDefaultControl: boolean;
  onRenameOrMove: (
    cvId: string,
    payload: { name: string; category: "stage" | "alternance" | "job" },
  ) => Promise<void>;
  onSetDefault: (cvId: string) => void;
  onPreview: (item: CvVaultSlot) => void;
  onOpenPdf: (item: CvVaultSlot) => void;
  onDownloadPdf: (item: CvVaultSlot) => void;
  onRequestDelete: (item: CvVaultSlot) => void;
}) {
  const [editing, setEditing] = useState(false);
  const [draftName, setDraftName] = useState(item.name || item.label);
  const [draftCat, setDraftCat] = useState<"stage" | "alternance" | "job">(item.category);

  const startEdit = () => {
    setDraftName(item.name || item.label);
    setDraftCat(item.category);
    setEditing(true);
  };

  const commitEdit = async () => {
    const clean = draftName.trim();
    if (!clean) return;
    await onRenameOrMove(item.id, { name: clean, category: draftCat });
    setEditing(false);
  };

  return (
    <div className="rounded-md border border-hairline bg-surface p-3 space-y-2">
      {editing ? (
        <div className="space-y-2">
          <div className="flex flex-wrap items-center gap-1.5">
            <input
              type="text"
              value={draftName}
              maxLength={80}
              aria-label="Nom du CV"
              onChange={(e) => setDraftName(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter") {
                  e.preventDefault();
                  void commitEdit();
                } else if (e.key === "Escape") {
                  setEditing(false);
                }
              }}
              className="min-w-0 flex-1 rounded border border-hairline bg-canvas px-2 py-1 text-xs text-ink"
            />
            <select
              aria-label="Catégorie du CV"
              value={draftCat}
              onChange={(e) => setDraftCat(e.target.value as "stage" | "alternance" | "job")}
              className="rounded border border-hairline bg-canvas px-2 py-1 text-xs text-ink"
            >
              {CATEGORY_CHOICES.map((c) => (
                <option key={c.value} value={c.value}>
                  {c.label}
                </option>
              ))}
            </select>
          </div>
          <div className="flex items-center gap-1.5">
            <Button
              variant="primary"
              size="sm"
              disabled={busy || !draftName.trim()}
              onClick={() => void commitEdit()}
            >
              <Check className="h-3.5 w-3.5" />
              Valider
            </Button>
            <Button variant="ghost" size="sm" onClick={() => setEditing(false)}>
              <X className="h-3.5 w-3.5" />
              Annuler
            </Button>
          </div>
        </div>
      ) : (
        <div className="flex items-start justify-between gap-2">
          <div className="min-w-0 space-y-0.5">
            <div className="flex flex-wrap items-center gap-1.5">
              <span className="truncate text-sm font-medium text-ink" title={item.name || item.label}>
                {item.name || item.label}
              </span>
              {item.is_default && showDefaultControl ? (
                <Badge tone="ok">Par défaut</Badge>
              ) : null}
              <Badge tone={item.text_readable ? "neutral" : "warn"}>
                {item.text_readable ? `${item.pages} p.` : "Peu de texte"}
              </Badge>
            </div>
            <p className="truncate font-mono text-[11px] text-ink-muted" title={item.filename}>
              {item.filename}
              {item.size_bytes > 0 ? ` · ${formatSize(item.size_bytes)}` : ""}
            </p>
          </div>
        </div>
      )}

      {!editing ? (
        <div className="flex flex-wrap items-center gap-1">
          <Button
            variant="secondary"
            size="sm"
            disabled={busy}
            onClick={() => onPreview(item)}
            aria-label={`Aperçu ${item.name || item.label}`}
          >
            <Eye className="h-3.5 w-3.5" />
            Aperçu
          </Button>
          <Button
            variant="secondary"
            size="sm"
            disabled={busy}
            onClick={() => onOpenPdf(item)}
            aria-label={`Ouvrir ${item.name || item.label}`}
          >
            <ExternalLink className="h-3.5 w-3.5" />
          </Button>
          <Button
            variant="secondary"
            size="sm"
            disabled={busy}
            onClick={() => onDownloadPdf(item)}
            aria-label={`Télécharger ${item.name || item.label}`}
          >
            <Download className="h-3.5 w-3.5" />
          </Button>
          <Button
            variant="ghost"
            size="sm"
            disabled={busy}
            onClick={startEdit}
            aria-label={`Renommer ${item.name || item.label}`}
          >
            <Pencil className="h-3.5 w-3.5" />
          </Button>
          {showDefaultControl && !item.is_default ? (
            <Button
              variant="ghost"
              size="sm"
              disabled={busy}
              onClick={() => onSetDefault(item.id)}
              aria-label={`Définir ${item.name || item.label} par défaut`}
              title="Définir comme CV par défaut de cette catégorie"
            >
              <Star className="h-3.5 w-3.5" />
            </Button>
          ) : null}
          <Button
            variant="ghost"
            size="sm"
            disabled={busy}
            onClick={() => onRequestDelete(item)}
            aria-label={`Supprimer ${item.name || item.label}`}
          >
            <Trash2 className="h-3.5 w-3.5" />
          </Button>
        </div>
      ) : null}
    </div>
  );
}
