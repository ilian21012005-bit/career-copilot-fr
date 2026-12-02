import { useState, type ChangeEvent } from "react";
import { Upload } from "lucide-react";
import { api } from "../lib/api";
import { Button } from "./UiPrimitives";

export function CvImportCard({
  onImported,
  notify,
}: {
  onImported: () => void;
  notify: (text: string, tone?: "info" | "success" | "error") => void;
}) {
  const [cvText, setCvText] = useState("");
  const [importing, setImporting] = useState(false);

  const handleTextImport = async () => {
    if (cvText.trim().length < 30) return;
    setImporting(true);
    try {
      await api.importCv({ raw_text: cvText.trim(), apply: true });
      setCvText("");
      notify("CV analysé et intégré au profil local.", "success");
      onImported();
    } catch (err) {
      notify(err instanceof Error ? err.message : "Erreur d'import CV.", "error");
    } finally {
      setImporting(false);
    }
  };

  const handlePdfImport = (ev: ChangeEvent<HTMLInputElement>) => {
    const file = ev.target.files?.[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = async () => {
      const result = String(reader.result || "");
      const b64 = result.includes(",") ? result.split(",")[1] : result;
      setImporting(true);
      try {
        await api.importCv({ pdf_base64: b64, apply: true });
        notify("PDF analysé localement via pypdf et fusionné dans le profil.", "success");
        onImported();
      } catch (err) {
        notify(err instanceof Error ? err.message : "Lecture PDF impossible.", "error");
      } finally {
        setImporting(false);
      }
    };
    reader.readAsDataURL(file);
  };

  return (
    <section className="rounded-md border border-hairline bg-surface p-4 space-y-3">
      <div className="flex items-center justify-between">
        <h2 className="font-editorial text-lg font-medium text-ink">Importer un CV</h2>
        <Upload className="h-4 w-4 text-ink-muted" />
      </div>
      <p className="text-xs text-ink-secondary">
        Extraction 100 % locale (PDF via <span className="font-mono">pypdf</span> ou texte brut).
      </p>
      <label className="block text-xs font-medium text-ink">
        Fichier CV (.pdf)
        <input
          type="file"
          accept=".pdf,application/pdf"
          onChange={handlePdfImport}
          disabled={importing}
          className="mt-1.5 block w-full text-xs text-ink-secondary file:mr-2 file:rounded file:border file:border-hairline file:bg-subtle file:px-2.5 file:py-1 file:text-xs file:text-ink"
        />
      </label>
      <textarea
        rows={4}
        value={cvText}
        onChange={(e) => setCvText(e.target.value)}
        placeholder="Ou colle le texte de ton CV ici…"
        className="w-full rounded-md border border-hairline bg-canvas p-2.5 text-xs text-ink"
      />
      <Button
        variant="secondary"
        size="sm"
        className="w-full"
        disabled={importing || cvText.trim().length < 30}
        onClick={() => void handleTextImport()}
      >
        Extraire & Mettre à jour le profil
      </Button>
    </section>
  );
}
