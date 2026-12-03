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

export interface AiBridgePromptResponse {
  offer_id: string;
  prompt: string;
  masked_fields: string[];
  quick_links: AiQuickLink[];
}

export interface AiBridgeApplyResponse {
  offer_id: string;
  subject: string;
  letter: string;
  cv_headline?: string;
  cv_updated?: boolean;
  warnings: string[];
  pdf_ready: boolean;
}

export interface AiEnhanceResponse {
  ok: boolean;
  offer_id: string;
  subject: string;
  letter: string;
  cv_headline: string;
  cv_updated?: boolean;
  model_used: string;
  warnings: string[];
  error_code: string;
  detail: string;
}

export interface OfferCopyPromptResponse {
  offer_id: string;
  prompt: string;
  category: string;
  category_label: string;
  has_uploaded_cv: boolean;
  resolved_cv_category: string;
  resolved_cv_filename: string;
  quick_links: AiQuickLink[];
}

export interface CvVaultSlot {
  category: "stage" | "alternance" | "job";
  label: string;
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
}

export interface CvVaultUploadResponse extends CvVaultSlot {
  ok: boolean;
  profile_updated: boolean;
}

export interface OfferPreviewResponse {
  ok: boolean;
  offer_id: string;
  kind: "cv" | "letter";
  template: string;
  pages: number;
  data_url: string;
}
