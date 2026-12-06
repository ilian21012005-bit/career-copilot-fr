import { createDemoMockApi } from "./demoMockApi";
import type {
  AiBridgeApplyResponse,
  AiEnhanceResponse,
  AiPresetListResponse,
  AiStatusResponse,
  AiTestResponse,
  AnalyticsResponse,
  ApplicationListResponse,
  CitySuggestion,
  CvVaultListResponse,
  CvVaultSlot,
  CvVaultUploadResponse,
  DiscoveredAtsResponse,
  FollowupAckResponse,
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
  RomeSuggestion,
  RunDetailResponse,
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

let _authSessionEpoch = 0;
let _inflightBootstrap: { code: string; promise: Promise<string> } | null = null;

export function setStoredToken(token: string): void {
  try {
    const clean = token.trim();
    if (clean) {
      _authSessionEpoch += 1;
      window.sessionStorage.setItem(TOKEN_STORAGE_KEY, clean);
    } else {
      window.sessionStorage.removeItem(TOKEN_STORAGE_KEY);
    }
  } catch {
    // sessionStorage unavailable
  }
}

export const UNAUTHORIZED_EVENT = "career-copilot:unauthorized";

export async function consumeBootstrapFragment(): Promise<string> {
  const hash = window.location.hash || "";
  const match = hash.match(/[#&]?code=([A-Za-z0-9._-]{16,256})/);
  if (!match) return "";
  const code = match[1];
  if (_inflightBootstrap && _inflightBootstrap.code === code) {
    return _inflightBootstrap.promise;
  }
  const doExchange = () =>
    fetch("/api/v1/auth/exchange", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ code }),
    });
  const promise = (async () => {
    let shouldClearHash = false;
    try {
      let res: Response;
      try {
        res = await doExchange();
        if (res.status === 502 || res.status === 503 || res.status === 504) {
          await new Promise((resolve) => window.setTimeout(resolve, 350));
          res = await doExchange();
        }
      } catch {
        await new Promise((resolve) => window.setTimeout(resolve, 350));
        res = await doExchange();
      }
      if (res.status === 404) {
        shouldClearHash = true;
        throw new ApiError(
          404,
          "Une ancienne version du serveur occupe probablement ce port (route /api/v1/auth/exchange absente).",
          "stale_server",
        );
      }
      if (!res.ok) {
        if (res.status === 401 || res.status === 403 || res.status === 400) {
          shouldClearHash = true;
        }
        throw new ApiError(res.status, "Code d'amorçage expiré ou invalide.", "invalid_bootstrap");
      }
      shouldClearHash = true;
      const data = (await res.json()) as { token?: string };
      const token = String(data.token || "").trim();
      if (token) setStoredToken(token);
      return token;
    } finally {
      if (shouldClearHash) {
        window.history.replaceState(null, "", window.location.pathname + window.location.search);
      }
      if (_inflightBootstrap?.code === code) {
        _inflightBootstrap = null;
      }
    }
  })();
  _inflightBootstrap = { code, promise };
  return promise;
}

export async function apiRequest<T>(
  path: string,
  options: { method?: string; body?: unknown; tokenOverride?: string; signal?: AbortSignal } = {},
): Promise<T> {
  const reqEpoch = _authSessionEpoch;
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
      const err = (await res.json()) as {
        detail?: string | Array<{ msg?: string; loc?: Array<string | number> }>;
        code?: string;
      };
      if (typeof err.detail === "string" && err.detail.trim()) {
        detail = err.detail;
      } else if (Array.isArray(err.detail) && err.detail.length > 0) {
        const msgs = err.detail
          .map((item) => (item && typeof item.msg === "string" ? item.msg.trim() : ""))
          .filter(Boolean);
        if (msgs.length > 0) detail = msgs.join(" · ");
      }
      if (err.code) code = err.code;
    } catch {
      // non-json response
    }
    if (res.status === 401 && !options.tokenOverride && reqEpoch === _authSessionEpoch) {
      setStoredToken("");
      window.dispatchEvent(new Event(UNAUTHORIZED_EVENT));
    }
    throw new ApiError(res.status, detail, code);
  }
  return (await res.json()) as T;
}

export const IS_DEMO_STATIC = import.meta.env.VITE_DEMO_STATIC === "1";

export { downloadProtectedPdf, openProtectedPdf } from "./pdfBlob";

const httpApi = {
  getStatus: (tokenOverride?: string) =>
    apiRequest<StatusResponse>("/api/v1/status", { tokenOverride }),
  getQuality: () => apiRequest<QualitySummaryResponse>("/api/v1/quality/summary"),
  getAnalytics: () => apiRequest<AnalyticsResponse>("/api/v1/analytics"),
  getFollowups: (dueOnly = false) =>
    apiRequest<FollowupListResponse>(`/api/v1/followups?due_only=${dueOnly}`),
  acknowledgeFollowup: (offerId: string) =>
    apiRequest<FollowupAckResponse>(`/api/v1/followups/${encodeURIComponent(offerId)}/ack`, {
      method: "POST",
    }),
  listRuns: (limit = 5) => apiRequest<{ runs: RunSummary[] }>(`/api/v1/runs?limit=${limit}`),
  getRun: (runId: number) => apiRequest<RunDetailResponse>(`/api/v1/runs/${runId}`),
  triggerDailyRun: () =>
    apiRequest<{ run_id: number; status: string }>("/api/v1/runs/daily", {
      method: "POST",
      body: { auto_submit: false },
    }),
  listOffers: (
    params: {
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
    },
    signal?: AbortSignal,
  ) => {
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
    return apiRequest<OfferListResponse>(`/api/v1/offers?${sp.toString()}`, { signal });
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
  createCv: (payload: {
    category: "stage" | "alternance" | "job";
    name?: string;
    is_default?: boolean;
    pdf_base64: string;
    filename: string;
    auto_fill_profile: boolean;
  }) =>
    apiRequest<CvVaultUploadResponse>("/api/v1/cvs", {
      method: "POST",
      body: payload,
    }),
  updateCv: (
    cvId: string,
    payload: {
      name?: string;
      category?: "stage" | "alternance" | "job";
      is_default?: boolean;
    },
  ) =>
    apiRequest<CvVaultSlot>(`/api/v1/cvs/item/${encodeURIComponent(cvId)}`, {
      method: "PATCH",
      body: payload,
    }),
  deleteCvById: (cvId: string) =>
    apiRequest<{ ok: boolean; id: string; category: string; removed: boolean }>(
      `/api/v1/cvs/item/${encodeURIComponent(cvId)}`,
      { method: "DELETE" },
    ),
  getCvPreview: (cvId: string, signal?: AbortSignal) =>
    apiRequest<{ ok: boolean; id: string; pages: number; data_url: string }>(
      `/api/v1/cvs/item/${encodeURIComponent(cvId)}/preview`,
      { signal },
    ),
  uploadCv: (
    category: "stage" | "alternance" | "job",
    payload: { pdf_base64: string; filename: string; name?: string; auto_fill_profile: boolean },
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
  getOfferCopyPrompt: (id: string, cvId?: string, signal?: AbortSignal) => {
    const base = `/api/v1/offers/${encodeURIComponent(id)}/copy-prompt`;
    const qs = cvId ? `?cv_id=${encodeURIComponent(cvId)}` : "";
    return apiRequest<OfferCopyPromptResponse>(base + qs, { signal });
  },
  generateKit: (id: string, allowAi?: boolean, cvId?: string) => {
    const base = `/api/v1/offers/${encodeURIComponent(id)}/kit`;
    const sp = new URLSearchParams();
    if (allowAi === false) sp.set("allow_ai", "false");
    if (cvId) sp.set("cv_id", cvId);
    const qs = sp.toString() ? `?${sp.toString()}` : "";
    return apiRequest<KitSummary>(base + qs, {
      method: "POST",
    });
  },
  getOfferPreview: (
    id: string,
    kind: "cv" | "letter",
    category?: string,
    signal?: AbortSignal,
    cvId?: string,
  ) => {
    const base = `/api/v1/offers/${encodeURIComponent(id)}/kit/preview/${kind}`;
    const sp = new URLSearchParams();
    if (cvId) sp.set("cv_id", cvId);
    else if (category) sp.set("category", category);
    const qs = sp.toString() ? `?${sp.toString()}` : "";
    return apiRequest<OfferPreviewResponse>(base + qs, { signal });
  },
  getOfferLetter: (id: string, signal?: AbortSignal) =>
    apiRequest<OfferLetterResponse>(`/api/v1/offers/${encodeURIComponent(id)}/letter`, { signal }),
  updateOfferLetter: (id: string, subject: string | null, letter: string, cvId?: string) =>
    apiRequest<OfferLetterResponse>(`/api/v1/offers/${encodeURIComponent(id)}/letter`, {
      method: "PUT",
      body: { subject, letter, ...(cvId ? { cv_id: cvId } : {}) },
    }),
  getInterviewPrep: (id: string, signal?: AbortSignal) =>
    apiRequest<InterviewPrepBrief>(`/api/v1/interview-prep/${encodeURIComponent(id)}`, { signal }),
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
  searchCities: (q: string) =>
    apiRequest<{ query: string; items: CitySuggestion[] }>(
      `/api/v1/geo/cities?q=${encodeURIComponent(q)}&limit=8`,
    ),
  searchRome: (q: string) =>
    apiRequest<{ query: string; items: RomeSuggestion[] }>(
      `/api/v1/rome/search?q=${encodeURIComponent(q)}&limit=8`,
    ),
  searchSpontaneous: (payload: {
    query: string;
    city: string;
    department?: string;
    include_lba?: boolean;
    pme_only?: boolean;
    include_employing_ei?: boolean;
    degree_level?: "bac3_5" | "bac2" | "cap_bac";
    contract?: "stage" | "alternance" | "job_etudiant";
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
  applyBridgeLetter: (offerId: string, rawReply: string, compilePdf = false, cvId?: string) =>
    apiRequest<AiBridgeApplyResponse>(
      `/api/v1/offers/${encodeURIComponent(offerId)}/ai/bridge-apply`,
      {
        method: "POST",
        body: { raw_reply: rawReply, compile_pdf: compilePdf, ...(cvId ? { cv_id: cvId } : {}) },
      },
    ),
  enhanceOfferWithAi: (offerId: string, cvId?: string) =>
    apiRequest<AiEnhanceResponse>(
      `/api/v1/offers/${encodeURIComponent(offerId)}/ai/enhance`,
      { method: "POST", body: cvId ? { cv_id: cvId } : {} },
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
  exportRgpdData: () => apiRequest<Record<string, unknown>>("/api/v1/rgpd/export"),
  purgeRgpdData: () =>
    apiRequest<{ ok: boolean; removed: string[] }>("/api/v1/rgpd/purge", {
      method: "POST",
      body: { confirm: "SUPPRIMER" },
    }),
};

export const api: typeof httpApi = IS_DEMO_STATIC ? createDemoMockApi() : httpApi;
