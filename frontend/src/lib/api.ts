import type {
  AiBridgeApplyResponse,
  AiBridgePromptResponse,
  AiEnhanceResponse,
  AiPresetListResponse,
  AiStatusResponse,
  AiTestResponse,
  AnalyticsResponse,
  ApplicationListResponse,
  CitySuggestion,
  CvVaultListResponse,
  CvVaultUploadResponse,
  DiscoveredAtsResponse,
  FollowupListResponse,
  FranceTravailTestResponse,
  InterviewPrepBrief,
  KitSummary,
  OfferCopyPromptResponse,
  OfferDetail,
  OfferLetterResponse,
  OfferListResponse,
  OfferPreviewResponse,
  OfferStatus,
  QualitySummaryResponse,
  RadarStatusResponse,
  RadarTickResponse,
  RunSummary,
  RuntimeSettingsResponse,
  RuntimeSettingsUpdateRequest,
  SetupStatusResponse,
  SourcePluginStatus,
  SpontaneousCompany,
  StatusResponse,
} from "./types";

const TOKEN_STORAGE_KEY = "cc_api_token";

export class ApiError extends Error {
  status: number;
  code: string;

  constructor(status: number, detail: string, code = "api_error") {
    super(detail);
    this.status = status;
    this.code = code;
  }
}

export function getStoredToken(): string {
  try {
    return window.sessionStorage.getItem(TOKEN_STORAGE_KEY) || "";
  } catch {
    return "";
  }
}

export function setStoredToken(token: string): void {
  try {
    const clean = token.trim();
    if (clean) {
      window.sessionStorage.setItem(TOKEN_STORAGE_KEY, clean);
    } else {
      window.sessionStorage.removeItem(TOKEN_STORAGE_KEY);
    }
  } catch {
    // sessionStorage unavailable
  }
}

export async function consumeBootstrapFragment(): Promise<string> {
  const hash = window.location.hash || "";
  const match = hash.match(/[#&]?code=([A-Za-z0-9._-]{16,256})/);
  if (!match) return "";
  const code = match[1];
  window.history.replaceState(null, "", window.location.pathname + window.location.search);
  const res = await fetch("/api/v1/auth/exchange", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ code }),
  });
  if (res.status === 404) {
    throw new ApiError(
      404,
      "Une ancienne version du serveur occupe probablement ce port (route /api/v1/auth/exchange absente).",
      "stale_server",
    );
  }
  if (!res.ok) {
    throw new ApiError(res.status, "Code d'amorçage expiré ou invalide.", "invalid_bootstrap");
  }
  const data = (await res.json()) as { token?: string };
  const token = String(data.token || "").trim();
  if (token) setStoredToken(token);
  return token;
}

export async function apiRequest<T>(
  path: string,
  options: { method?: string; body?: unknown; tokenOverride?: string; signal?: AbortSignal } = {},
): Promise<T> {
  const token = (options.tokenOverride ?? getStoredToken()).trim();
  const headers: Record<string, string> = { Accept: "application/json" };
  if (token) headers.Authorization = `Bearer ${token}`;
  if (options.body !== undefined) headers["Content-Type"] = "application/json";

  const res = await fetch(path, {
    method: options.method || "GET",
    headers,
    body: options.body !== undefined ? JSON.stringify(options.body) : undefined,
    signal: options.signal,
  });
  if (!res.ok) {
    let detail = `Erreur HTTP ${res.status}`;
    let code = `http_${res.status}`;
    try {
      const err = (await res.json()) as { detail?: string; code?: string };
      if (err.detail) detail = err.detail;
      if (err.code) code = err.code;
    } catch {
      // non-json response
    }
    throw new ApiError(res.status, detail, code);
  }
  return (await res.json()) as T;
}

export async function openProtectedPdf(path: string): Promise<void> {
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

export async function downloadProtectedPdf(path: string, filename: string): Promise<void> {
  const token = getStoredToken().trim();
  const res = await fetch(path, {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  });
  if (!res.ok) {
    throw new ApiError(res.status, "Document PDF indisponible.", "pdf_unavailable");
  }
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename || "document.pdf";
  document.body.appendChild(link);
  link.click();
  link.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 10_000);
}

export async function downloadProtectedJson(path: string, filename: string): Promise<void> {
  const token = getStoredToken().trim();
  const res = await fetch(path, {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  });
  if (!res.ok) {
    throw new ApiError(res.status, "Dossier JSON indisponible.", "dossier_unavailable");
  }
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 10_000);
}

export const api = {
  getStatus: (tokenOverride?: string) =>
    apiRequest<StatusResponse>("/api/v1/status", { tokenOverride }),
  getQuality: () => apiRequest<QualitySummaryResponse>("/api/v1/quality/summary"),
  getAnalytics: () => apiRequest<AnalyticsResponse>("/api/v1/analytics"),
  getFollowups: (dueOnly = false) =>
    apiRequest<FollowupListResponse>(`/api/v1/followups?due_only=${dueOnly}`),
  getRuns: () => apiRequest<{ runs: RunSummary[] }>("/api/v1/runs?limit=6"),
  getRun: (runId: number) => apiRequest<RunSummary>(`/api/v1/runs/${runId}`),
  downloadOfferDossier: (id: string) =>
    downloadProtectedJson(`/api/v1/offers/${encodeURIComponent(id)}/dossier`, `dossier-${id}.json`),
  triggerDailyRun: () =>
    apiRequest<{ run_id: number; status: string }>("/api/v1/runs/daily", {
      method: "POST",
      body: { auto_submit: false },
    }),
  listOffers: (params: {
    q?: string;
    track?: string;
    zone?: string;
    location?: string;
    sort?: "score" | "priority" | "recent";
    status?: string;
    minScore?: number;
    eligible?: boolean;
    limit?: number;
    offset?: number;
  }) => {
    const sp = new URLSearchParams();
    if (params.q) sp.set("q", params.q);
    if (params.track) sp.set("track", params.track);
    if (params.zone) sp.set("zone", params.zone);
    if (params.location) sp.set("location", params.location);
    if (params.sort) sp.set("sort", params.sort);
    if (params.status) sp.set("status", params.status);
    if (params.minScore && params.minScore > 0) sp.set("min_score", String(params.minScore));
    if (params.eligible) sp.set("eligible", "true");
    sp.set("limit", String(params.limit ?? 50));
    if (params.offset && params.offset > 0) sp.set("offset", String(params.offset));
    return apiRequest<OfferListResponse>(`/api/v1/offers?${sp.toString()}`);
  },
  getOffer: (id: string, signal?: AbortSignal) =>
    apiRequest<OfferDetail>(`/api/v1/offers/${encodeURIComponent(id)}`, { signal }),
  updateOfferStatus: (id: string, status: OfferStatus, note = "") =>
    apiRequest<OfferDetail>(`/api/v1/offers/${encodeURIComponent(id)}/status`, {
      method: "PATCH",
      body: { status, note },
    }),
  importOffer: (payload: {
    url?: string;
    title?: string;
    company?: string;
    city?: string;
    contract?: string;
    text?: string;
    fetch_remote?: boolean;
  }) =>
    apiRequest<{ ok: boolean; offer: Record<string, unknown> }>("/api/v1/offers/import", {
      method: "POST",
      body: payload,
    }),
  listCvs: () => apiRequest<CvVaultListResponse>("/api/v1/cvs"),
  uploadCv: (
    category: "stage" | "alternance" | "job",
    payload: { pdf_base64: string; filename: string; auto_fill_profile: boolean },
  ) =>
    apiRequest<CvVaultUploadResponse>(`/api/v1/cvs/${encodeURIComponent(category)}`, {
      method: "PUT",
      body: payload,
    }),
  deleteCv: (category: "stage" | "alternance" | "job") =>
    apiRequest<{ ok: boolean; category: string; removed: boolean }>(
      `/api/v1/cvs/${encodeURIComponent(category)}`,
      { method: "DELETE" },
    ),
  getOfferCopyPrompt: (id: string) =>
    apiRequest<OfferCopyPromptResponse>(`/api/v1/offers/${encodeURIComponent(id)}/copy-prompt`),
  generateKit: (id: string, allowAi?: boolean) => {
    const base = `/api/v1/offers/${encodeURIComponent(id)}/kit`;
    const qs = allowAi === false ? "?allow_ai=false" : "";
    return apiRequest<KitSummary>(base + qs, {
      method: "POST",
    });
  },
  getOfferPreview: (
    id: string,
    kind: "cv" | "letter",
    category?: string,
    signal?: AbortSignal,
  ) => {
    const base = `/api/v1/offers/${encodeURIComponent(id)}/kit/preview/${kind}`;
    const qs = category ? `?category=${encodeURIComponent(category)}` : "";
    return apiRequest<OfferPreviewResponse>(base + qs, { signal });
  },
  getOfferLetter: (id: string, signal?: AbortSignal) =>
    apiRequest<OfferLetterResponse>(`/api/v1/offers/${encodeURIComponent(id)}/letter`, { signal }),
  updateOfferLetter: (id: string, subject: string | null, letter: string) =>
    apiRequest<OfferLetterResponse>(`/api/v1/offers/${encodeURIComponent(id)}/letter`, {
      method: "PUT",
      body: { subject, letter },
    }),
  getInterviewPrep: (id: string) =>
    apiRequest<InterviewPrepBrief>(`/api/v1/interview-prep/${encodeURIComponent(id)}`),
  listApplications: (limit = 200) =>
    apiRequest<ApplicationListResponse>(`/api/v1/applications?limit=${limit}`),
  rescoreOffers: () =>
    apiRequest<{
      ok: boolean;
      total_offers: number;
      updated_offers: number;
      eligible_offers: number;
      rejected_offers: number;
    }>("/api/v1/offers/rescore", { method: "POST" }),
  declareManualApplication: (payload: {
    offer_id?: string;
    url?: string;
    channel: string;
    note: string;
  }) =>
    apiRequest<{ changed: boolean }>("/api/v1/applications/manual", {
      method: "POST",
      body: payload,
    }),
  withdrawManualApplication: (offerId: string) =>
    apiRequest<{ changed: boolean }>(
      `/api/v1/applications/manual/${encodeURIComponent(offerId)}`,
      { method: "DELETE" },
    ),
  getSetup: () => apiRequest<SetupStatusResponse>("/api/v1/setup"),
  updateSetup: (payload: Record<string, unknown>) =>
    apiRequest<SetupStatusResponse>("/api/v1/setup", {
      method: "PUT",
      body: payload,
    }),
  importCv: (payload: { raw_text?: string; pdf_base64?: string; apply: boolean }) =>
    apiRequest<{ ok: boolean; applied: boolean; draft: Record<string, unknown> }>(
      "/api/v1/profile/import-cv",
      { method: "POST", body: payload },
    ),
  searchCities: (q: string) =>
    apiRequest<{ query: string; items: CitySuggestion[] }>(
      `/api/v1/geo/cities?q=${encodeURIComponent(q)}&limit=8`,
    ),
  searchSpontaneous: (payload: {
    query: string;
    city: string;
    department?: string;
    include_lba?: boolean;
    pme_only?: boolean;
    degree_level?: "bac3_5" | "bac2" | "cap_bac";
    limit?: number;
  }) =>
    apiRequest<{ total: number; commercial_safe: boolean; items: SpontaneousCompany[] }>(
      "/api/v1/spontaneous/search",
      { method: "POST", body: payload },
    ),
  getSources: () =>
    apiRequest<{ commercial_safe: boolean; items: SourcePluginStatus[] }>("/api/v1/sources"),
  getAiStatus: () => apiRequest<AiStatusResponse>("/api/v1/ai/status"),
  getAiPresets: () => apiRequest<AiPresetListResponse>("/api/v1/ai/presets"),
  testAiConnection: () => apiRequest<AiTestResponse>("/api/v1/ai/test", { method: "POST" }),
  getAiBridgePrompt: (offerId: string) =>
    apiRequest<AiBridgePromptResponse>(
      `/api/v1/offers/${encodeURIComponent(offerId)}/ai/bridge-prompt`,
      { method: "POST" },
    ),
  applyAiBridgeReply: (offerId: string, raw_reply: string, template?: string) =>
    apiRequest<AiBridgeApplyResponse>(
      `/api/v1/offers/${encodeURIComponent(offerId)}/ai/bridge-apply`,
      { method: "POST", body: { raw_reply, template, compile_pdf: true } },
    ),
  enhanceOfferWithAi: (offerId: string) =>
    apiRequest<AiEnhanceResponse>(
      `/api/v1/offers/${encodeURIComponent(offerId)}/ai/enhance`,
      { method: "POST", body: {} },
    ),
  getRuntimeSettings: () => apiRequest<RuntimeSettingsResponse>("/api/v1/settings"),
  updateRuntimeSettings: (payload: RuntimeSettingsUpdateRequest) =>
    apiRequest<RuntimeSettingsResponse>("/api/v1/settings", {
      method: "PUT",
      body: payload,
    }),
  getRadarStatus: () => apiRequest<RadarStatusResponse>("/api/v1/radar/status"),
  triggerRadarTick: () =>
    apiRequest<RadarTickResponse>("/api/v1/radar/tick", {
      method: "POST",
    }),
  testFranceTravail: () =>
    apiRequest<FranceTravailTestResponse>("/api/v1/sources/test-francetravail", {
      method: "POST",
    }),
  getDiscoveredAts: () => apiRequest<DiscoveredAtsResponse>("/api/v1/sources/discovered-ats"),
  getOfferBookmarklet: (origin: string) =>
    apiRequest<{ label: string; origin: string; code: string }>(
      `/api/v1/bookmarklet?origin=${encodeURIComponent(origin)}`,
    ),
  exportRgpdData: () => apiRequest<Record<string, unknown>>("/api/v1/rgpd/export"),
  purgeRgpdData: () =>
    apiRequest<{ ok: boolean; removed: string[] }>("/api/v1/rgpd/purge", {
      method: "POST",
      body: { confirm: "SUPPRIMER" },
    }),
};
