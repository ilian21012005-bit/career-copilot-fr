export type NavTab = "home" | "offers" | "prospecting" | "board" | "setup";

export interface ToastAction {
  label: string;
  onClick: () => void;
}

export type NotifyFn = (
  text: string,
  tone?: "info" | "success" | "error",
  action?: ToastAction,
) => void;

export type OfferStatus =
  | "new"
  | "shortlist"
  | "prepared"
  | "applied"
  | "to_finish"
  | "replied"
  | "interview"
  | "rejected"
  | "submission_unknown"
  | "submission_pending"
  | "ignored";

export interface StatusResponse {
  service: string;
  version: string;
  schema_version: number;
  workspace_label: string;
  candidate_name: string;
  profile_configured: boolean;
  preset_id: string;
  contracts: string[];
  db_ok: boolean;
  offers_active: number;
  applications_total: number;
  last_run_at: string | null;
  last_auto_success_at?: string | null;
  last_summary?: string;
  counts: {
    offers_total: number;
    offers_by_status: Record<string, number>;
    offers_by_zone: Record<string, number>;
    kits_total: number;
    applications_sent: number;
    applied_today: number;
  };
  checked_at: string;
}

export interface OfferSummary {
  id: string;
  url: string;
  title: string;
  company: string;
  city: string;
  department: string;
  contract: string;
  salary: string;
  score: number;
  status: OfferStatus;
  zone: string;
  distance_km: number | null;
  location_status: string;
  is_stage: boolean;
  is_alternance: boolean;
  apply_url: string | null;
  apply_capability?: string;
  contact_email?: string;
  partner_url?: string;
  ats_url?: string;
  first_seen: string;
  last_seen: string;
  notes: string;
  has_kit: boolean;
  reasons: string[];
  gaps: string[];
}

export interface OfferDetail extends OfferSummary {
  posted_at: string;
  description: string;
  missions: string;
  profile: string;
  benefits: string;
  apply_mode: string;
}

export interface OfferListResponse {
  total: number;
  offset: number;
  items: OfferSummary[];
}

export interface OfferLetterResponse {
  offer_id: string;
  letter: string;
  updated_at: string | null;
  is_customized?: boolean;
  pdf_ready?: boolean;
}

export interface KitSummary {
  offer_id: string;
  company: string;
  title: string;
  subject: string;
  created_at: string;
  updated_at: string;
  has_cv: boolean;
  has_letter: boolean;
  has_dossier: boolean;
  is_current: boolean;
}

export interface InterviewQuestionItem {
  question?: string;
  title?: string;
  topic?: string;
  answer?: string;
  answer_hint?: string;
  hint?: string;
  angle?: string;
  key_project?: string;
  pitfall?: string;
}

export interface InterviewPrepBrief {
  offer_id: string;
  company: string;
  title: string;
  contract: string;
  score: number;
  matched_facts: string[];
  gaps_to_address: string[];
  questions_to_prepare: string[];
  checklist: string[];
  pitch_2min?: string;
  technical_questions?: InterviewQuestionItem[];
  rh_questions?: InterviewQuestionItem[];
  questions_for_recruiter?: string[];
}

export interface AnalyticsResponse {
  kpis: {
    offers_total: number;
    applications_total: number;
    reply_total: number;
  };
  freshness: {
    label: string;
    status: "fresh" | "stale" | "unknown";
    age_hours: number | null;
  }[];
  application_statuses: { label: string; value: number }[];
}

export interface ApplicationSummary {
  id: number | null;
  offer_id: string;
  company: string;
  title: string;
  applied_at: string;
  channel: string;
  url: string;
  evidence: string;
  proof_kind: string;
  proof_reference: string;
  has_proof: boolean;
  manual: boolean;
  status: string;
}

export interface ApplicationListResponse {
  total: number;
  applied_today: number;
  items: ApplicationSummary[];
  kits: KitSummary[];
}

export interface FollowupCandidate {
  offer_id: string;
  company: string;
  title: string;
  applied_date: string;
  applied_at: string;
  days_since_application: number;
  is_due: boolean;
  url: string;
}

export interface FollowupListResponse {
  count_due: number;
  candidates: FollowupCandidate[];
}

export interface QualityIssue {
  kind: string;
  severity: "info" | "warning" | "critical";
  detail: string;
  count: number;
}

export interface QualitySummaryResponse {
  checked_at: string;
  metrics: {
    offers: number;
    applications: number;
    applications_7d: number;
  };
  issues: QualityIssue[];
}

export interface RunSummary {
  id: number;
  kind: "daily";
  status: string;
  started_at: string;
  duration_seconds: number | null;
  summary: string;
}

export interface RunDetailResponse extends RunSummary {
  run_id: number;
  finished_at: string | null;
  error_code: string;
  synced_messages: number;
}

export interface SetupZone {
  name: string;
  lat: number;
  lon: number;
  km: number;
  department?: string;
  insee?: string;
}

export interface ProfileExperience {
  company: string;
  location: string;
  dates: string;
  role: string;
  bullets: string[];
  tags: string[];
}

export interface ProfileProject {
  name: string;
  summary: string;
  url: string;
  tags: string[];
}

export interface BookmarkletDraft {
  url?: string;
  title?: string;
  text?: string;
}

export interface SetupStatusResponse {
  configured: boolean;
  schema_version: number;
  workspace_label: string;
  candidate: Record<string, string>;
  owned_skills: string[];
  facts: string[];
  experiences: ProfileExperience[];
  projects: ProfileProject[];
  educations?: { degree: string; school: string; period: string; details: string }[];
  preset: string;
  contracts: string[];
  zone_preset: string;
  zones: SetupZone[];
  job_zones: SetupZone[];
  job_radius_km: number;
  job_availability: {
    exclude_sunday?: boolean;
    part_time_only?: boolean;
    max_weekly_hours?: number | null;
    exclude_long_weekday_shifts?: boolean;
    allow_seasonal_full_time?: boolean;
    slots?: string[];
    flexible_with_timetable?: boolean;
    availability_note?: string;
    extra_reject_keywords?: string[];
    job_categories?: string[];
  };
  job_profile?: {
    confirmed_tasks?: string[];
    retail_context?: string;
    summary_sentences?: string[];
  };
  document_prefs?: {
    letter_tone?: string;
    letter_start_mode?: string;
    letter_closing_note?: string;
  };
  custom_stage_titles?: string[];
  custom_exclude_keywords?: string[];
  facts_count: number;
  skills_count: number;
  min_score: number;
  daily_target: number;
  daily_max: number;
  load_error: string;
}

export interface SourcePluginStatus {
  id: string;
  label: string;
  commercial_safe: boolean;
  contracts: string[];
  requires_credentials: boolean;
  legal_notice: string;
  enabled: boolean;
  blocked_by_commercial_mode: boolean;
}

export interface AiStatusResponse {
  enabled: boolean;
  provider: string;
  model: string;
  configured: boolean;
  disable_ai: boolean;
}

export interface CitySuggestion {
  name: string;
  department: string;
  postal_code: string;
  insee: string;
  lat: number;
  lon: number;
  label: string;
}

export interface RomeSuggestion {
  code_rome: string;
  label: string;
  title: string;
  domain: string;
  score: number;
}

export interface SpontaneousCompany {
  source: string;
  siren: string;
  siret: string;
  name: string;
  naf: string;
  city: string;
  department: string;
  postal_code: string;
  address: string;
  employees_label: string;
  is_pme?: boolean;
  aid_amount_eur?: number;
  net_aid_eur?: number;
  hiring_potential?: number | null;
  annuaire_url?: string;
  website_search_url?: string;
  linkedin_search_url?: string;
  contact_script?: string;
  alternance_pitch: string;
  attribution: string;
}

export interface RuntimeSettingsResponse {
  radar_enabled: boolean;
  radar_interval_minutes: number;
  radar_prepare_kits: boolean;
  commercial_safe: boolean;
  ai_enabled: boolean;
  ai_preset: string;
  ai_on_radar: boolean;
  ai_provider: "none" | "ollama" | "openai_compat" | "anthropic";
  ai_model: string;
  ai_base_url: string;
  ollama_url: string;
  csp_index_url?: string;
  ats_boards?: Record<string, string>;
  ats_defaults?: Record<string, string>;
  has_ft_credentials: boolean;
  ft_client_id_hint: string;
  has_ai_api_key: boolean;
  has_lba_api_key?: boolean;
}

export interface RuntimeSettingsUpdateRequest {
  radar_enabled?: boolean;
  radar_interval_minutes?: number;
  radar_prepare_kits?: boolean;
  commercial_safe?: boolean;
  ai_enabled?: boolean;
  ai_preset?: string;
  ai_on_radar?: boolean;
  ai_provider?: "none" | "ollama" | "openai_compat" | "anthropic";
  ai_model?: string;
  ai_base_url?: string;
  ollama_url?: string;
  ats_boards?: Record<string, string>;
  ft_client_id?: string;
  ft_client_secret?: string;
  clear_ft_credentials?: boolean;
  ai_api_key?: string;
  clear_ai_api_key?: boolean;
  lba_api_key?: string;
  clear_lba_api_key?: boolean;
  csp_index_url?: string;
}

export type * from "./typesAi";

export interface ToastMessage {
  id: number;
  text: string;
  tone: "info" | "success" | "error";
  actionLabel?: string;
  onAction?: () => void;
}
