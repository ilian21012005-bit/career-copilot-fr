import type { CandidateFormDraft } from "../components/CandidateIdentityFields";
import type { JobAvailabilityDraft } from "./availabilityPreview";
import type { SetupStatusResponse } from "./types";

export {
  AVAILABILITY_PRESETS,
  QUICK_AVAILABILITY_SLOTS,
  WEEKDAY_SLOTS,
  previewJobAvailability,
  type AvailabilityPresetSpec,
  type JobAvailabilityDraft,
} from "./availabilityPreview";

export interface DocumentPrefsDraft {
  cv_template: string;
  cv_headline: string;
  cv_qualities: string[];
  cv_show_keywords: boolean;
  cv_show_qualities: boolean;
  letter_tone: string;
  letter_start_mode: string;
  letter_closing_note: string;
}

export interface JobProfileDraft {
  confirmed_tasks: string[];
  retail_context: string;
  summary_sentences: string[];
}

export interface ProfileEducation {
  degree: string;
  school: string;
  period: string;
  details: string;
}

export const EMPTY_CANDIDATE_DRAFT: CandidateFormDraft = {
  name: "",
  email: "",
  phone: "",
  level: "",
  school: "",
  track: "",
  home: "",
  mobility: "",
  start: "",
  end: "",
  weeks: "16",
  period: "",
  driving_license: "",
  alternance_rhythm: "",
  languages: "",
  grammatical_gender: "",
  linkedin_url: "",
  github_url: "",
  portfolio_url: "",
};

export function hydrateCandidateDraft(sRes: SetupStatusResponse): CandidateFormDraft {
  const c = sRes.candidate || {};
  return {
    name: c.name || "",
    email: c.email || "",
    phone: c.phone || "",
    level: c.level || "",
    school: c.school || "",
    track: c.track || "",
    home: c.home || "",
    mobility: c.mobility || "",
    start: c.start || "",
    end: c.end || "",
    weeks: c.weeks || "16",
    period: c.period || "",
    driving_license: c.driving_license || "",
    alternance_rhythm: c.alternance_rhythm || "",
    languages: c.languages || "",
    grammatical_gender: c.grammatical_gender || "",
    linkedin_url: c.linkedin_url || "",
    github_url: c.github_url || "",
    portfolio_url: c.portfolio_url || "",
  };
}

export function buildCandidatePatch(cand: CandidateFormDraft): Record<string, unknown> {
  const patch: Record<string, unknown> = {
    name: cand.name.trim(),
    email: cand.email.trim(),
    phone: cand.phone.trim(),
    level: cand.level.trim(),
    school: cand.school.trim(),
    track: cand.track.trim(),
    home: cand.home.trim(),
    mobility: cand.mobility.trim(),
    period: cand.period.trim(),
    driving_license: cand.driving_license.trim(),
    alternance_rhythm: cand.alternance_rhythm.trim(),
    languages: cand.languages.trim(),
    grammatical_gender: cand.grammatical_gender.trim(),
    linkedin_url: cand.linkedin_url.trim(),
    github_url: cand.github_url.trim(),
    portfolio_url: cand.portfolio_url.trim(),
  };
  if (cand.start.trim()) patch.start = cand.start.trim();
  if (cand.end.trim()) patch.end = cand.end.trim();
  const parsedWeeks = Number(cand.weeks);
  if (Number.isFinite(parsedWeeks) && parsedWeeks >= 1 && parsedWeeks <= 156) {
    patch.weeks = Math.round(parsedWeeks);
  }
  return patch;
}

export const DEFAULT_DOC_PREFS: DocumentPrefsDraft = {
  cv_template: "classique_fr",
  cv_headline: "",
  cv_qualities: [],
  cv_show_keywords: true,
  cv_show_qualities: true,
  letter_tone: "formel",
  letter_start_mode: "dates",
  letter_closing_note: "",
};

export const DEFAULT_JOB_PROFILE: JobProfileDraft = {
  confirmed_tasks: [],
  retail_context: "en accueil et relation client",
  summary_sentences: [],
};

export const DEFAULT_JOB_AVAILABILITY: JobAvailabilityDraft = {
  exclude_sunday: false,
  part_time_only: true,
  max_weekly_hours: 24,
  exclude_long_weekday_shifts: false,
  allow_seasonal_full_time: true,
  slots: [],
  flexible_with_timetable: false,
  availability_note: "",
  extra_reject_keywords: [],
};

export function hydrateDocumentPrefs(sRes: SetupStatusResponse): DocumentPrefsDraft {
  const dp = sRes.document_prefs || {};
  return {
    cv_template: dp.cv_template || "classique_fr",
    cv_headline: dp.cv_headline || "",
    cv_qualities: Array.isArray(dp.cv_qualities) ? dp.cv_qualities : [],
    cv_show_keywords: dp.cv_show_keywords !== false,
    cv_show_qualities: dp.cv_show_qualities !== false,
    letter_tone: dp.letter_tone || "formel",
    letter_start_mode: dp.letter_start_mode || "dates",
    letter_closing_note: dp.letter_closing_note || "",
  };
}

export function hydrateJobProfile(sRes: SetupStatusResponse): JobProfileDraft {
  const jp = sRes.job_profile || {};
  return {
    confirmed_tasks: Array.isArray(jp.confirmed_tasks) ? jp.confirmed_tasks : [],
    retail_context: jp.retail_context || "en accueil et relation client",
    summary_sentences: Array.isArray(jp.summary_sentences) ? jp.summary_sentences : [],
  };
}

export function hydrateJobAvailability(sRes: SetupStatusResponse): JobAvailabilityDraft {
  const ja = sRes.job_availability || {};
  return {
    exclude_sunday: Boolean(ja.exclude_sunday ?? false),
    part_time_only: Boolean(ja.part_time_only ?? true),
    max_weekly_hours: Number(ja.max_weekly_hours ?? 24),
    exclude_long_weekday_shifts: Boolean(ja.exclude_long_weekday_shifts ?? false),
    allow_seasonal_full_time: Boolean(ja.allow_seasonal_full_time ?? true),
    slots: Array.isArray(ja.slots) ? ja.slots : [],
    flexible_with_timetable: Boolean(ja.flexible_with_timetable ?? false),
    availability_note: String(ja.availability_note || ""),
    extra_reject_keywords: Array.isArray(ja.extra_reject_keywords)
      ? ja.extra_reject_keywords
      : [],
  };
}

export const SETUP_TABS: { id: "profile" | "docs" | "search" | "sources"; label: string }[] = [
  { id: "profile", label: "Mon profil" },
  { id: "docs", label: "CV & Lettre" },
  { id: "search", label: "Ma recherche" },
  { id: "sources", label: "Sources & Radar" },
];

export interface SetupFormDraft {
  cand: CandidateFormDraft;
  ownedSkills: string[];
  facts: string[];
  preset: string;
  contracts: string[];
  minScore: number;
  dailyTarget: number;
  customExcludes: string[];
  zones: SetupStatusResponse["zones"];
  jobZones: SetupStatusResponse["job_zones"];
  jobRadiusKm: number;
  experiences: SetupStatusResponse["experiences"];
  projects: SetupStatusResponse["projects"];
  educations: ProfileEducation[];
  docPrefs: DocumentPrefsDraft;
  jobProfile: JobProfileDraft;
  jobAvail: JobAvailabilityDraft;
}

export const DEFAULT_SETUP_FORM_DRAFT: SetupFormDraft = {
  cand: EMPTY_CANDIDATE_DRAFT,
  ownedSkills: [],
  facts: [],
  preset: "it_infra_cyber",
  contracts: ["stage", "alternance"],
  minScore: 55,
  dailyTarget: 5,
  customExcludes: [],
  zones: [],
  jobZones: [],
  jobRadiusKm: 15,
  experiences: [],
  projects: [],
  educations: [],
  docPrefs: DEFAULT_DOC_PREFS,
  jobProfile: DEFAULT_JOB_PROFILE,
  jobAvail: DEFAULT_JOB_AVAILABILITY,
};

export function hydrateSetupFormDraft(sRes: SetupStatusResponse): SetupFormDraft {
  return {
    cand: hydrateCandidateDraft(sRes),
    ownedSkills: sRes.owned_skills || [],
    facts: sRes.facts || [],
    preset: sRes.preset,
    contracts: sRes.contracts,
    minScore: sRes.min_score,
    dailyTarget: sRes.daily_target,
    customExcludes: sRes.custom_exclude_keywords || [],
    zones: sRes.zones,
    jobZones: sRes.job_zones || [],
    jobRadiusKm: Number(sRes.job_radius_km || 15),
    experiences: sRes.experiences || [],
    projects: sRes.projects || [],
    educations: sRes.educations || [],
    docPrefs: hydrateDocumentPrefs(sRes),
    jobProfile: hydrateJobProfile(sRes),
    jobAvail: hydrateJobAvailability(sRes),
  };
}

export function buildSetupUpdatePayload(parts: SetupFormDraft, safeDailyMax: number): Record<string, unknown> {
  return {
    preset: parts.preset,
    contracts: parts.contracts,
    zones: parts.zones,
    job_zones: parts.jobZones,
    job_radius_km: parts.jobRadiusKm,
    candidate: buildCandidatePatch(parts.cand),
    skills: { owned: parts.ownedSkills },
    facts: parts.facts.map((f) => f.trim()).filter(Boolean),
    experiences: parts.experiences,
    projects: parts.projects,
    educations: parts.educations.filter((e) => e.degree.trim() || e.school.trim()),
    document_prefs: parts.docPrefs,
    job_profile: {
      ...parts.jobProfile,
      summary_sentences: parts.jobProfile.summary_sentences.map((s) => s.trim()).filter(Boolean),
    },
    preferences: {
      min_score: parts.minScore,
      daily_target: parts.dailyTarget,
      daily_max: safeDailyMax,
      custom_exclude_keywords: parts.customExcludes,
    },
    job_availability: parts.jobAvail,
  };
}
