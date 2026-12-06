"""Universal student-job availability & mobility formatters shared across CV, letters, and UI."""

from __future__ import annotations

from typing import Any

VALID_JOB_CATEGORIES: tuple[str, ...] = (
    "retail",
    "hospitality",
    "logistics",
    "events",
    "childcare_tutoring",
    "healthcare_social",
)

VALID_AVAILABILITY_SLOTS: tuple[str, ...] = (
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
    "samedi",
    "dimanche",
    "soirs_semaine",
    "vacances_scolaires",
    "temps_plein_dispo",
)

AVAILABILITY_SLOT_LABELS: dict[str, str] = {
    "lundi_matin": "lundi matin",
    "lundi_aprem": "lundi après-midi",
    "mardi_matin": "mardi matin",
    "mardi_aprem": "mardi après-midi",
    "mercredi_matin": "mercredi matin",
    "mercredi_aprem": "mercredi après-midi",
    "jeudi_matin": "jeudi matin",
    "jeudi_aprem": "jeudi après-midi",
    "vendredi_matin": "vendredi matin",
    "vendredi_aprem": "vendredi après-midi",
    "samedi": "samedi",
    "dimanche": "dimanche",
    "soirs_semaine": "soirs en semaine",
    "vacances_scolaires": "vacances scolaires",
    "temps_plein_dispo": "temps plein possible",
}

_WEEKDAY_PAIRS: tuple[tuple[str, str, str], ...] = (
    ("lundi", "lundi_matin", "lundi_aprem"),
    ("mardi", "mardi_matin", "mardi_aprem"),
    ("mercredi", "mercredi_matin", "mercredi_aprem"),
    ("jeudi", "jeudi_matin", "jeudi_aprem"),
    ("vendredi", "vendredi_matin", "vendredi_aprem"),
)
_SLOT_ORDER: dict[str, int] = {slot: idx for idx, slot in enumerate(VALID_AVAILABILITY_SLOTS)}


def _join_fr_lower(items: list[str]) -> str:
    if not items:
        return ""
    if len(items) == 1:
        return items[0]
    return f"{', '.join(items[:-1])} et {items[-1]}"


def ordered_slot_labels(slots: list[str] | tuple[str, ...]) -> list[str]:
    """Return human-readable French slot labels in canonical weekday/weekend order."""
    unique = [str(s).strip() for s in slots if str(s).strip() in AVAILABILITY_SLOT_LABELS]
    ordered = sorted(dict.fromkeys(unique), key=lambda s: _SLOT_ORDER.get(s, 99))
    return [AVAILABILITY_SLOT_LABELS[s] for s in ordered]


def _format_day_list(day_indices: list[int], day_names: list[str]) -> str:
    if len(day_indices) >= 3 and (day_indices[-1] - day_indices[0] == len(day_indices) - 1):
        return f"du {day_names[0]} au {day_names[-1]}"
    return _join_fr_lower(day_names)


def _split_weekday_buckets(
    selected: set[str],
) -> tuple[list[int], list[str], list[str], list[str]]:
    full_indices: list[int] = []
    full_days: list[str] = []
    mornings: list[str] = []
    afternoons: list[str] = []
    for idx, (day, am, pm) in enumerate(_WEEKDAY_PAIRS):
        has_am = am in selected
        has_pm = pm in selected
        if has_am and has_pm:
            full_indices.append(idx)
            full_days.append(day)
        elif has_am:
            mornings.append(day)
        elif has_pm:
            afternoons.append(day)
    return full_indices, full_days, mornings, afternoons


def _seven_day_suffix(*, has_evenings: bool, has_holidays: bool, compact_cv: bool) -> str:
    if has_evenings and has_holidays:
        return (
            " (soirs & vacances inclus)" if compact_cv else " (soirs et vacances scolaires inclus)"
        )
    if has_evenings:
        return " (soirs inclus)"
    if has_holidays:
        return " et vacances scolaires"
    return ""


def _partial_week_segments(
    full_indices: list[int],
    full_days: list[str],
    mornings: list[str],
    afternoons: list[str],
) -> list[str]:
    segments: list[str] = []
    if full_days:
        segments.append(_format_day_list(full_indices, full_days))
    if len(mornings) == 5:
        segments.append("matins en semaine")
    elif mornings:
        segments.append(f"{_join_fr_lower(mornings)} matin")
    if len(afternoons) == 5:
        segments.append("après-midi en semaine")
    elif afternoons:
        segments.append(f"{_join_fr_lower(afternoons)} après-midi")
    return segments


def compress_slots_fr(
    slots: list[str] | tuple[str, ...],
    *,
    compact_cv: bool = False,
) -> tuple[str, bool]:
    """Compress granular availability slots into concise natural French.

    Returns ``(compressed_slot_text, has_full_time)``.
    """
    selected = {str(s).strip() for s in slots if str(s).strip() in AVAILABILITY_SLOT_LABELS}
    has_sat = "samedi" in selected
    has_sun = "dimanche" in selected
    has_evenings = "soirs_semaine" in selected
    has_holidays = "vacances_scolaires" in selected
    has_full_time = "temps_plein_dispo" in selected

    full_indices, full_days, mornings, afternoons = _split_weekday_buckets(selected)
    segments: list[str] = []
    if len(full_days) == 5:
        if has_sat and has_sun:
            suffix = _seven_day_suffix(
                has_evenings=has_evenings,
                has_holidays=has_holidays,
                compact_cv=compact_cv,
            )
            segments.append(f"7j/7{suffix}")
            has_sat = has_sun = has_evenings = has_holidays = False
        elif has_sat:
            segments.append("du lundi au samedi")
            has_sat = False
        else:
            segments.append("en semaine (lun–ven)" if compact_cv else "du lundi au vendredi")
    else:
        segments = _partial_week_segments(full_indices, full_days, mornings, afternoons)

    if has_sat and has_sun:
        segments.append(
            "week-ends" if (segments or has_evenings or has_holidays) else "samedi et dimanche"
        )
    elif has_sat:
        segments.append("samedi")
    elif has_sun:
        segments.append("dimanche")

    if has_evenings:
        segments.append("soirs en semaine")
    if has_holidays:
        segments.append("vacances scolaires")

    return _join_fr_lower(segments), has_full_time


def _job_availability_dict(cfg: Any) -> dict[str, Any]:
    raw = getattr(cfg, "job_availability", None)
    return dict(raw) if isinstance(raw, dict) else {}


def _explicit_job_form_dispo(cfg: Any) -> str:
    jfa = getattr(cfg, "job_form_answers", None) or {}
    for key in ("disponibilité", "Disponibilité", "disponibilite", "Disponibilite"):
        val = str(jfa.get(key) or "").strip()
        if val:
            return val
    return ""


def has_granular_availability(avail: dict[str, Any]) -> bool:
    """Return True when explicit slots, flexibility, custom note, or full-time toggle are set."""
    return bool(
        avail.get("slots")
        or avail.get("flexible_with_timetable")
        or str(avail.get("availability_note") or "").strip()
        or not bool(avail.get("part_time_only", True))
    )


def format_job_availability_cv(cfg: Any) -> str:
    """Format concise, ATS-friendly student-job availability for 1-page CVs."""
    avail = _job_availability_dict(cfg)
    if has_granular_availability(avail):
        hours = int(avail.get("max_weekly_hours") or 24)
        slot_text, has_full_time = compress_slots_fr(avail.get("slots") or (), compact_cv=True)
        part_time_only = bool(avail.get("part_time_only", True))
        note = str(avail.get("availability_note") or "").strip()
        flex = bool(avail.get("flexible_with_timetable"))

        if (has_full_time and not slot_text) or (
            not part_time_only and hours >= 35 and not slot_text
        ):
            parts = [f"Temps plein ({hours} h/sem.)" if hours else "Temps plein disponible"]
        else:
            parts = [f"~{hours} h/sem."] if hours > 0 else []
            if slot_text:
                parts.append(slot_text[0].upper() + slot_text[1:])
            if has_full_time:
                parts.append("temps plein possible")

        if flex:
            parts.append("selon emploi du temps")
        if note:
            parts.append(note)
        return " · ".join(p for p in parts if p)

    explicit = _explicit_job_form_dispo(cfg)
    if explicit:
        return explicit

    hours = int(avail.get("max_weekly_hours") or 24)
    if avail.get("exclude_sunday"):
        return f"Temps partiel ~{hours} h/sem. (hors dimanche) et vacances scolaires"
    return f"Temps partiel ~{hours} h/sem. (soirs, week-ends) et vacances scolaires"


def _format_granular_letter(avail: dict[str, Any]) -> str:
    hours = int(avail.get("max_weekly_hours") or 24)
    slot_text, has_full_time = compress_slots_fr(avail.get("slots") or (), compact_cv=False)
    part_time_only = bool(avail.get("part_time_only", True))
    flex = bool(avail.get("flexible_with_timetable"))
    note = str(avail.get("availability_note") or "").strip().rstrip(".")

    full_time_only = (has_full_time and not slot_text) or (
        not part_time_only and hours >= 35 and not slot_text
    )
    if full_time_only:
        sentence = (
            f"Je suis disponible à temps plein ({hours} h par semaine)"
            if hours
            else "Je suis disponible à temps plein"
        )
    elif slot_text.startswith("7j/7"):
        hours_part = f", pour environ {hours} h par semaine" if hours else ""
        ft_part = " (temps plein envisageable)" if has_full_time else ""
        sentence = f"Je suis disponible {slot_text}{hours_part}{ft_part}"
    elif hours and slot_text:
        ft_part = ", temps plein envisageable" if has_full_time else ""
        sentence = f"Je suis disponible environ {hours} h par semaine ({slot_text}{ft_part})"
    elif slot_text:
        ft_part = " (temps plein envisageable)" if has_full_time else ""
        sentence = f"Je suis disponible {slot_text}{ft_part}"
    else:
        sentence = (
            f"Je suis disponible environ {hours} h par semaine"
            if hours
            else "Je suis disponible à temps partiel"
        )

    if flex:
        sentence += ", modulable en fonction de mon emploi du temps"
    sentence += "."
    if note:
        sentence += f" {note[0].upper() + note[1:]}."
    return sentence


def format_job_availability_letter(cfg: Any) -> str:
    """Format a natural, non-repetitive French availability sentence for motivation letters."""
    avail = _job_availability_dict(cfg)
    if has_granular_availability(avail):
        return _format_granular_letter(avail)

    explicit = _explicit_job_form_dispo(cfg)
    if explicit:
        clean = explicit.rstrip(".")
        low = clean.lower()
        if low.startswith("je "):
            return f"{clean[0].upper() + clean[1:]}."
        if low.startswith("disponible"):
            return f"Je suis {clean[0].lower() + clean[1:]}."
        if low.startswith(("à ", "a ", "dès ", "des ")):
            return f"Je suis disponible {clean}."
        return f"Je suis disponible : {clean}."

    if avail.get("exclude_sunday"):
        return (
            "Je suis disponible à temps partiel du lundi au samedi (hors dimanche) "
            "ainsi que pendant les vacances scolaires."
        )
    return (
        "Je suis disponible à temps partiel (week-ends et soirs) ainsi que pendant "
        "les vacances scolaires."
    )


def format_mobility_with_license(cfg: Any, *, base_mobility: str) -> str:
    """Append `candidate.driving_license` cleanly to geographic mobility without duplication."""
    license_txt = str((getattr(cfg, "candidate", None) or {}).get("driving_license") or "").strip()
    base = str(base_mobility or "").strip()
    if not license_txt:
        return base
    if not base:
        return license_txt
    if license_txt.lower() in base.lower():
        return base
    return f"{base} · {license_txt}"


def default_job_availability(default_hours: int = 24) -> dict[str, Any]:
    """Return default student-job availability constraints."""
    return {
        "exclude_sunday": False,
        "part_time_only": True,
        "allow_seasonal_full_time": True,
        "max_weekly_hours": default_hours,
        "exclude_long_weekday_shifts": False,
        "extra_reject_keywords": [],
        "job_categories": [],
        "slots": [],
        "flexible_with_timetable": False,
        "availability_note": "",
    }


def default_document_prefs() -> dict[str, Any]:
    """Return default CV & cover letter generation preferences."""
    return {
        "cv_template": "classique_fr",
        "cv_headline": "",
        "cv_qualities": [],
        "cv_show_keywords": True,
        "cv_show_qualities": True,
        "letter_tone": "formel",
        "letter_start_mode": "dates",
        "letter_closing_note": "",
    }


__all__ = [
    "AVAILABILITY_SLOT_LABELS",
    "VALID_AVAILABILITY_SLOTS",
    "VALID_JOB_CATEGORIES",
    "compress_slots_fr",
    "default_document_prefs",
    "default_job_availability",
    "format_job_availability_cv",
    "format_job_availability_letter",
    "format_mobility_with_license",
    "has_granular_availability",
    "ordered_slot_labels",
]
