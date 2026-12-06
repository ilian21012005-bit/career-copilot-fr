export interface JobAvailabilityDraft {
  exclude_sunday: boolean;
  part_time_only: boolean;
  max_weekly_hours: number;
  exclude_long_weekday_shifts: boolean;
  allow_seasonal_full_time: boolean;
  slots: string[];
  flexible_with_timetable: boolean;
  availability_note: string;
  extra_reject_keywords: string[];
  job_categories: string[];
}

export const QUICK_AVAILABILITY_SLOTS: { id: string; label: string }[] = [
  { id: "samedi", label: "Samedi" },
  { id: "dimanche", label: "Dimanche" },
  { id: "soirs_semaine", label: "Soirs en semaine" },
  { id: "vacances_scolaires", label: "Vacances scolaires" },
  { id: "temps_plein_dispo", label: "Temps plein possible" },
];

export const WEEKDAY_SLOTS: { day: string; am: string; pm: string }[] = [
  { day: "Lun", am: "lundi_matin", pm: "lundi_aprem" },
  { day: "Mar", am: "mardi_matin", pm: "mardi_aprem" },
  { day: "Mer", am: "mercredi_matin", pm: "mercredi_aprem" },
  { day: "Jeu", am: "jeudi_matin", pm: "jeudi_aprem" },
  { day: "Ven", am: "vendredi_matin", pm: "vendredi_aprem" },
];

export interface AvailabilityPresetSpec {
  id: string;
  label: string;
  patch: Partial<JobAvailabilityDraft>;
}

export const AVAILABILITY_PRESETS: AvailabilityPresetSpec[] = [
  {
    id: "weekends",
    label: "Week-ends",
    patch: {
      slots: ["samedi", "dimanche"],
      max_weekly_hours: 16,
      exclude_sunday: false,
      part_time_only: true,
    },
  },
  {
    id: "soirs_we",
    label: "Soirs + Week-end",
    patch: {
      slots: ["samedi", "dimanche", "soirs_semaine", "vacances_scolaires"],
      max_weekly_hours: 20,
      exclude_sunday: false,
      part_time_only: true,
    },
  },
  {
    id: "hors_dim",
    label: "Hors dimanche",
    patch: {
      slots: ["samedi", "soirs_semaine", "vacances_scolaires"],
      max_weekly_hours: 20,
      exclude_sunday: true,
      part_time_only: true,
    },
  },
  {
    id: "full_time",
    label: "Temps plein / Vacances",
    patch: {
      slots: [
        "lundi_matin",
        "lundi_aprem",
        "mardi_matin",
        "mardi_aprem",
        "mercredi_matin",
        "mercredi_aprem",
        "jeudi_matin",
        "jeudi_aprem",
        "vendredi_matin",
        "vendredi_aprem",
        "temps_plein_dispo",
      ],
      max_weekly_hours: 35,
      part_time_only: false,
      exclude_sunday: false,
    },
  },
];

const WEEKDAY_PAIRS: [string, string, string][] = [
  ["lundi", "lundi_matin", "lundi_aprem"],
  ["mardi", "mardi_matin", "mardi_aprem"],
  ["mercredi", "mercredi_matin", "mercredi_aprem"],
  ["jeudi", "jeudi_matin", "jeudi_aprem"],
  ["vendredi", "vendredi_matin", "vendredi_aprem"],
];

function joinFrLower(items: string[]): string {
  if (items.length === 0) return "";
  if (items.length === 1) return items[0];
  return `${items.slice(0, -1).join(", ")} et ${items[items.length - 1]}`;
}

function formatDayList(indices: number[], names: string[]): string {
  if (indices.length >= 3 && indices[indices.length - 1] - indices[0] === indices.length - 1) {
    return `du ${names[0]} au ${names[names.length - 1]}`;
  }
  return joinFrLower(names);
}

function compressSlotsFr(slots: string[], compactCv: boolean): { text: string; hasFullTime: boolean } {
  const selected = new Set(slots);
  let hasSat = selected.has("samedi");
  let hasSun = selected.has("dimanche");
  let hasEvenings = selected.has("soirs_semaine");
  let hasHolidays = selected.has("vacances_scolaires");
  const hasFullTime = selected.has("temps_plein_dispo");

  const fullIdx: number[] = [];
  const fullDays: string[] = [];
  const mornings: string[] = [];
  const afternoons: string[] = [];
  WEEKDAY_PAIRS.forEach(([day, am, pm], idx) => {
    const hasAm = selected.has(am);
    const hasPm = selected.has(pm);
    if (hasAm && hasPm) {
      fullIdx.push(idx);
      fullDays.push(day);
    } else if (hasAm) {
      mornings.push(day);
    } else if (hasPm) {
      afternoons.push(day);
    }
  });

  const segments: string[] = [];
  if (fullDays.length === 5) {
    if (hasSat && hasSun) {
      let suffix = "";
      if (hasEvenings && hasHolidays) {
        suffix = compactCv ? " (soirs & vacances inclus)" : " (soirs et vacances scolaires inclus)";
      } else if (hasEvenings) {
        suffix = " (soirs inclus)";
      } else if (hasHolidays) {
        suffix = " et vacances scolaires";
      }
      segments.push(`7j/7${suffix}`);
      hasSat = false;
      hasSun = false;
      hasEvenings = false;
      hasHolidays = false;
    } else if (hasSat) {
      segments.push("du lundi au samedi");
      hasSat = false;
    } else {
      segments.push(compactCv ? "en semaine (lun–ven)" : "du lundi au vendredi");
    }
  } else {
    if (fullDays.length > 0) segments.push(formatDayList(fullIdx, fullDays));
    if (mornings.length === 5) segments.push("matins en semaine");
    else if (mornings.length > 0) segments.push(`${joinFrLower(mornings)} matin`);
    if (afternoons.length === 5) segments.push("après-midi en semaine");
    else if (afternoons.length > 0) segments.push(`${joinFrLower(afternoons)} après-midi`);
  }

  if (hasSat && hasSun) {
    const hasContext = segments.length > 0 || hasEvenings || hasHolidays;
    segments.push(hasContext ? "week-ends" : "samedi et dimanche");
  } else if (hasSat) {
    segments.push("samedi");
  } else if (hasSun) {
    segments.push("dimanche");
  }
  if (hasEvenings) segments.push("soirs en semaine");
  if (hasHolidays) segments.push("vacances scolaires");

  return { text: joinFrLower(segments), hasFullTime };
}

export function previewJobAvailability(avail: JobAvailabilityDraft): {
  cv: string;
  letter: string;
} {
  const note = avail.availability_note.trim().replace(/\.$/, "");
  const hours = avail.max_weekly_hours || 24;
  const hasGranular =
    avail.slots.length > 0 || avail.flexible_with_timetable || Boolean(note) || !avail.part_time_only;

  if (!hasGranular) {
    return {
      cv: avail.exclude_sunday
        ? `Temps partiel ~${hours} h/sem. (hors dimanche) et vacances scolaires`
        : `Temps partiel ~${hours} h/sem. (soirs, week-ends) et vacances scolaires`,
      letter: avail.exclude_sunday
        ? "Je suis disponible à temps partiel du lundi au samedi (hors dimanche) ainsi que pendant les vacances scolaires."
        : "Je suis disponible à temps partiel (week-ends et soirs) ainsi que pendant les vacances scolaires.",
    };
  }

  const cvComp = compressSlotsFr(avail.slots, true);
  const lmComp = compressSlotsFr(avail.slots, false);
  const fullTimeOnly =
    (cvComp.hasFullTime && !cvComp.text) || (!avail.part_time_only && hours >= 35 && !cvComp.text);

  const cvParts: string[] = fullTimeOnly
    ? [hours ? `Temps plein (${hours} h/sem.)` : "Temps plein disponible"]
    : [`~${hours} h/sem.`];
  if (!fullTimeOnly) {
    if (cvComp.text) cvParts.push(cvComp.text[0].toUpperCase() + cvComp.text.slice(1));
    if (cvComp.hasFullTime) cvParts.push("temps plein possible");
  }
  if (avail.flexible_with_timetable) cvParts.push("selon emploi du temps");
  if (note) cvParts.push(note);

  let letter = "";
  if (fullTimeOnly) {
    letter = hours
      ? `Je suis disponible à temps plein (${hours} h par semaine)`
      : "Je suis disponible à temps plein";
  } else if (lmComp.text.startsWith("7j/7")) {
    letter = `Je suis disponible ${lmComp.text}`;
    if (hours) letter += `, pour environ ${hours} h par semaine`;
    if (lmComp.hasFullTime) letter += " (temps plein envisageable)";
  } else if (hours && lmComp.text) {
    const ft = lmComp.hasFullTime ? ", temps plein envisageable" : "";
    letter = `Je suis disponible environ ${hours} h par semaine (${lmComp.text}${ft})`;
  } else if (lmComp.text) {
    const ft = lmComp.hasFullTime ? " (temps plein envisageable)" : "";
    letter = `Je suis disponible ${lmComp.text}${ft}`;
  } else {
    letter = `Je suis disponible environ ${hours} h par semaine`;
  }
  if (avail.flexible_with_timetable) letter += ", modulable en fonction de mon emploi du temps";
  letter += ".";
  if (note) letter += ` ${note[0].toUpperCase() + note.slice(1)}.`;
  return { cv: cvParts.join(" · "), letter };
}
