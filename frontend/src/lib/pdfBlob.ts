import { ApiError, IS_DEMO_STATIC, getStoredToken } from "./api";

function filenameFromDisposition(header: string | null, fallback: string): string {
  if (header) {
    const m = header.match(/filename\*?=(?:UTF-8''|"?)([^";\r\n]+)/i);
    if (m && m[1]) {
      const cleaned = decodeURIComponent(m[1]).replace(/[/\\"]/g, "").trim();
      if (cleaned) return cleaned;
    }
  }
  return fallback || "document.pdf";
}

export async function openProtectedPdf(path: string): Promise<void> {
  if (IS_DEMO_STATIC) {
    throw new ApiError(
      400,
      "Aperçu PDF disponible dans l'application locale (uvx career-copilot-fr demo).",
      "demo_static",
    );
  }
  const token = getStoredToken().trim();
  const res = await fetch(path, {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  });
  if (!res.ok) {
    throw new ApiError(res.status, "Document PDF indisponible.", "pdf_unavailable");
  }
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  window.open(url, "_blank", "noopener,noreferrer");
  window.setTimeout(() => URL.revokeObjectURL(url), 60_000);
}

export async function downloadProtectedPdf(
  path: string,
  fallbackFilename?: string,
): Promise<void> {
  if (IS_DEMO_STATIC) {
    throw new ApiError(
      400,
      "Téléchargement PDF disponible dans l'application locale (uvx career-copilot-fr demo).",
      "demo_static",
    );
  }
  const token = getStoredToken().trim();
  const res = await fetch(path, {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  });
  if (!res.ok) {
    throw new ApiError(res.status, "Document PDF indisponible.", "pdf_unavailable");
  }
  const blob = await res.blob();
  const resolvedName =
    fallbackFilename ||
    filenameFromDisposition(res.headers.get("Content-Disposition"), "document.pdf");
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = resolvedName;
  document.body.appendChild(link);
  link.click();
  link.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 10_000);
}
