export interface AiQuickLink {
  id: string;
  label: string;
  url: string;
  prefills: boolean;
}

export interface AiPresetSpec {
  id: string;
  label: string;
  provider: string;
  base_url: string;
  default_model: string;
  seed_models: string[];
  free_tier: boolean;
  commercial_allowed: boolean;
  signup_url: string;
  privacy_note: string;
  cost_note: string;
}

export interface AiPresetListResponse {
  commercial_safe: boolean;
  presets: AiPresetSpec[];
}

export interface AiTestResponse {
  ok: boolean;
  provider: string;
  model: string;
  models: string[];
  detail: string;
}

export interface AiEnhanceResponse {
  ok: boolean;
  offer_id: string;
  subject: string;
  letter: string;
  model_used: string;
  warnings: string[];
  error_code: string;
  detail: string;
}

export interface AiBridgeApplyResponse {
  offer_id: string;
  subject: string;
  letter: string;
  warnings: string[];
  pdf_ready: boolean;
}

export interface FollowupAckResponse {
  ok: boolean;
  offer_id: string;
  acknowledged_at: string;
}

export interface OfferCopyPromptResponse {
  offer_id: string;
  prompt: string;
  category: string;
  category_label: string;
  has_uploaded_cv: boolean;
  resolved_cv_id?: string;
  resolved_cv_name?: string;
  resolved_cv_category: string;
  resolved_cv_filename: string;
  quick_links: AiQuickLink[];
}

export interface CvVaultSlot {
  id: string;
  category: "stage" | "alternance" | "job";
  label: string;
  name: string;
  is_default: boolean;
  uploaded: boolean;
  filename: string;
  size_bytes: number;
  pages: number;
  text_chars: number;
  text_readable: boolean;
  uploaded_at: string;
}

export interface CvVaultListResponse {
  items: CvVaultSlot[];
  any_uploaded: boolean;
  max_items?: number;
}

export interface CvExtractedDraft {
  candidate?: Record<string, string>;
  owned_skills?: string[];
  preset_id?: string;
  zone?: {
    name: string;
    lat: number;
    lon: number;
    km: number;
    department?: string;
    insee?: string;
  } | null;
}

export interface CvVaultUploadResponse extends CvVaultSlot {
  ok: boolean;
  profile_updated: boolean;
  extracted_draft?: CvExtractedDraft | null;
}

export interface OfferPreviewResponse {
  ok: boolean;
  offer_id: string;
  kind: "cv" | "letter";
  template: string;
  pages: number;
  data_url: string;
}

export interface RadarStatusResponse {
  enabled: boolean;
  interval_minutes: number;
  prepare_kits: boolean;
  thread_active: boolean;
  profile_configured: boolean;
  last_tick_at: string | null;
  next_tick_at: string | null;
  last_run_id: number | null;
  last_status: string;
  last_error: string;
}

export interface RadarTickResponse {
  triggered: boolean;
  run_id: number | null;
  detail: string;
  status: RadarStatusResponse;
}

export interface FranceTravailTestResponse {
  ok: boolean;
  http_status: number;
  sample_count: number;
  detail: string;
}

export interface DiscoveredAtsEmployer {
  provider: string;
  slug: string;
  label: string;
  offer_count: number;
  already_configured: boolean;
}

export interface DiscoveredAtsResponse {
  total_offers_scanned: number;
  direct_ats_offers: number;
  aggregator_offers: number;
  breakdown_by_host: Record<string, number>;
  items: DiscoveredAtsEmployer[];
}
