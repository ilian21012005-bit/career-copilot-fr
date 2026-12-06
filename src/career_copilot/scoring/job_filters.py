"""Deterministic student-job and contract filtering rules (zero bot/ coupling)."""

from __future__ import annotations

import os
import re
from typing import Any

from career_copilot.geo.distance import haversine_km
from career_copilot.profile import CandidateProfileConfig, get_profile
from career_copilot.scoring.job_constants import (
    BASE_EXCLUSIONS,
    CHILDCARE_TUTORING_MARKERS,
    FULL_TIME,
    HEALTHCARE_SOCIAL_MARKERS,
    HOLIDAY_SEASONAL_SIGNALS,
    JOB_MUST,
    JOB_REJECT,
    OPERATIONAL_FOCUS_MARKERS,
    PART_TIME_LABELS,
    PART_TIME_SIGNALS,
    PURE_DEVELOPMENT_TITLES,
    SCHEDULE_HINT_SIGNALS,
    SENIOR_MARKERS,
    STUDENT_JOB_TITLE_MARKERS,
)
from career_copilot.scoring.text import fold

__all__ = [
    "BASE_EXCLUSIONS",
    "FULL_TIME",
    "HOLIDAY_SEASONAL_SIGNALS",
    "JOB_MUST",
    "JOB_REJECT",
    "OPERATIONAL_FOCUS_MARKERS",
    "PART_TIME_LABELS",
    "PART_TIME_SIGNALS",
    "PURE_DEVELOPMENT_TITLES",
    "SCHEDULE_HINT_SIGNALS",
    "SENIOR_MARKERS",
    "STUDENT_JOB_TITLE_MARKERS",
    "excluded",
    "has_bounded_token",
    "has_mandatory_sunday",
    "incompatible_job_contract",
    "job_candidate_ok",
    "keep_offer_target",
    "matches_job_reject",
    "matches_job_title",
    "missing_required_cert",
    "strip_daily_hour_ranges",
    "too_senior",
    "within_radius",
]


def _env_flag(name: str, default: str) -> bool:
    return os.getenv(name, default).strip().lower() not in {"0", "false", "no", "non"}


def has_bounded_token(folded_s: str, token: str) -> bool:
    return bool(re.search(r"(?<![a-z0-9])" + re.escape(token) + r"(?![a-z0-9])", folded_s))


def strip_daily_hour_ranges(folded_s: str) -> str:
    return re.sub(
        r"(?<![a-z0-9])(?:[01]?\d|2[0-4])\s*h(?:\d{2})?\s*(?:-|–|/|a|au|jusqu'a)\s*"
        r"(?:[01]?\d|2[0-4])\s*h(?:\d{2})?(?!\s*(?:/\s*(?:sem|hebdo)|par\s+semaine))(?![a-z0-9])",
        " ",
        folded_s,
    )


def _active_job_categories(cfg: CandidateProfileConfig | None) -> set[str]:
    avail = (cfg.job_availability if cfg is not None else None) or {}
    return {str(c).strip().lower() for c in (avail.get("job_categories") or ()) if str(c).strip()}


def excluded(text: str, cfg: CandidateProfileConfig | None = None) -> bool:
    profile = cfg if cfg is not None else get_profile()
    folded = fold(text)
    cats = _active_job_categories(profile)
    base = () if "childcare_tutoring" in cats else BASE_EXCLUSIONS
    exclusions = (*base, *profile.custom_exclude_keywords)
    return any(fold(item) in folded for item in exclusions if item)


def too_senior(text: str, cfg: CandidateProfileConfig | None = None) -> bool:
    profile = cfg if cfg is not None else get_profile()
    folded = fold(text)
    level_raw = fold(str((profile.candidate or {}).get("level") or ""))
    is_bac4_plus = any(
        tok in level_raw
        for tok in (
            "bac+5",
            "bac +5",
            "bac+4",
            "bac +4",
            "master",
            "m1",
            "m2",
            "ingenieur",
            "pfe",
            "doctorat",
            "niveau 7",
        )
    )
    if is_bac4_plus:
        senior_only = (
            "senior",
            "lead ",
            "directeur",
            "chef de service",
            "5 ans d'experience",
            "10 ans d'experience",
            "doctorat",
            "phd",
        )
        return any(w in folded for w in senior_only)
    return any(fold(word) in folded for word in SENIOR_MARKERS)


_HEALTHCARE_REJECT_OVERRIDES: frozenset[str] = frozenset(
    {
        "aide-soignant",
        "aide soignant",
        "infirmier",
        "infirmiere",
        "auxiliaire de puericulture",
        "hopital",
        "hopitaux",
        "centre hospitalier",
        "assistance publique",
        "chu",
        "ehpad",
        "ime",
        "centre maternel",
        "clinique",
        "pharmacie",
        "auxiliaire de vie",
        "aide a domicile",
    }
)


def matches_job_reject(folded_title: str, *, job_categories: set[str] | None = None) -> bool:
    cats = job_categories or set()
    skip_words = _HEALTHCARE_REJECT_OVERRIDES if "healthcare_social" in cats else frozenset()
    for word in JOB_REJECT:
        folded_word = fold(word)
        if folded_word in skip_words:
            continue
        if len(folded_word) <= 5 and " " not in folded_word:
            if has_bounded_token(folded_title, folded_word):
                return True
        elif folded_word in folded_title:
            return True
    return False


def matches_job_title(title: str, *, job_categories: set[str] | None = None) -> bool:
    """Return True when `title` matches targeted student-job roles without stage/alternance."""
    folded_title = fold(title)
    if not folded_title:
        return False
    if any(
        has_bounded_token(folded_title, tok)
        for tok in ("stage", "stagiaire", "intern", "internship")
    ):
        return False
    if "alternan" in folded_title or "apprent" in folded_title:
        return False
    cats = job_categories or set()
    extra_must: list[str] = []
    if "childcare_tutoring" in cats:
        extra_must.extend(CHILDCARE_TUTORING_MARKERS)
    if "healthcare_social" in cats:
        extra_must.extend(HEALTHCARE_SOCIAL_MARKERS)
    for word in (*JOB_MUST, *extra_must):
        folded_word = fold(word)
        if folded_word == "hote":
            if re.search(r"(?<![a-z0-9])hotes?(?:se)?(?![a-z0-9])", folded_title):
                return True
            continue
        if len(folded_word) <= 6 and " " not in folded_word:
            if has_bounded_token(folded_title, folded_word):
                return True
            continue
        if folded_word in folded_title:
            return True
    return any(has_bounded_token(folded_title, sig) for sig in STUDENT_JOB_TITLE_MARKERS)


def has_mandatory_sunday(folded_title: str, folded_text: str) -> bool:
    """Detect explicit Sunday work requirements while ignoring negations."""
    combined = f"{folded_title} {folded_text}".strip()
    cleaned = re.sub(
        r"\b(?:pas\s+(?:de\s+|le\s+)?|sauf\s+(?:le\s+)?|hors\s+|sans\s+|jamais\s+(?:le\s+)?|"
        r"ferme\s+(?:le\s+)?|repos\s+(?:le\s+)?|non\s+travaille\s+(?:le\s+)?)dimanches?\b",
        " ",
        combined,
    )
    if re.search(r"\bdimanches?\b", cleaned):
        return True
    return bool(re.search(r"\b7\s*j\s*/\s*7\b|\b7\s*jours\s*sur\s*7\b", cleaned))


def missing_required_cert(folded_text: str) -> bool:
    if "sans caces" not in folded_text and "caces non requis" not in folded_text:
        for marker in (
            "caces 3",
            "caces 1 3",
            "caces 1, 3",
            "caces 1/3",
            "caces r489",
            "caces r389",
        ):
            if marker in folded_text:
                return True
    return any(
        marker in folded_text
        for marker in (
            "cap cuisine",
            "bep cuisine",
            "cap boulanger",
            "cap patissier",
            "diplome d'opticien",
            "diplome opticien",
            "bts opticien",
            "opticien lunetier",
            "diplome d'etat",
            "cap petite enfance",
            "bp preparateur en pharmacie",
            "cap coiffure",
            "cap esthetique",
        )
    )


def _has_long_weekday_shift(folded_title: str, folded_text: str) -> bool:
    combined = f"{folded_title} {folded_text}".strip()
    if re.search(r"\b(?:du\s+)?lundi\s+(?:au|a|-)\s+(?:vendredi|jeudi)\b", combined):
        return True
    for match in re.finditer(
        r"(?<![a-z0-9])(\d{1,2})\s*h(?:\s*(\d{2}))?\s*(?:-|–|a|au|jusqu'a)\s*"
        r"(\d{1,2})\s*h(?:\s*(\d{2}))?(?![a-z0-9])",
        combined,
    ):
        start_h, start_m = int(match.group(1)), int(match.group(2) or 0)
        end_h, end_m = int(match.group(3)), int(match.group(4) or 0)
        if (
            5 <= start_h <= 12
            and end_h <= 19
            and (end_h * 60 + end_m) - (start_h * 60 + start_m) >= 360
        ):
            return True
    return False


def _weekly_hours_matches(sanitized_text: str) -> list[int]:
    return [
        int(match.group(1))
        for match in re.finditer(
            r"(?<![0-9:])\b([1-3]?\d|4[0-8])\s*h(?!\s*[-–/]\s*\d)"
            r"(?:\s*/?\s*(?:semaine|sem|hebdo)|(?=\s|$|,|\.))(?![0-9])",
            sanitized_text,
        )
    ]


def incompatible_job_contract(
    target: dict[str, Any],
    folded_title: str,
    folded_text: str,
    *,
    avail: dict[str, Any] | None = None,
) -> bool:
    avail_cfg = avail if avail is not None else (get_profile().job_availability or {})
    allow_full_time = _env_flag("JOB_ALLOW_FULL_TIME", "0") or not avail_cfg.get(
        "part_time_only", True
    )
    allow_seasonal = bool(
        avail_cfg.get("allow_seasonal_full_time", _env_flag("JOB_ALLOW_SEASONAL_FULL_TIME", "1"))
    )
    exclude_long_weekday = bool(avail_cfg.get("exclude_long_weekday_shifts", False))
    weekday_part_time = _env_flag("JOB_WEEKDAY_PART_TIME", "1")
    max_weekly_hours = int(avail_cfg.get("max_weekly_hours") or 24)

    contract = fold(str(target.get("contract_type") or ""))
    sanitized_title = strip_daily_hour_ranges(folded_title)
    sanitized_text = strip_daily_hour_ranges(folded_text)
    haystacks = (sanitized_title, sanitized_text, contract)
    has_part_time = any(
        has_bounded_token(hay, tok) for tok in PART_TIME_LABELS for hay in haystacks
    ) or any(
        6 <= hrs <= max_weekly_hours for hay in haystacks for hrs in _weekly_hours_matches(hay)
    )
    has_holiday_seasonal = any(
        has_bounded_token(hay, sig)
        for sig in HOLIDAY_SEASONAL_SIGNALS
        for hay in (folded_title, folded_text, contract)
    )
    has_student_marker = any(
        has_bounded_token(folded_text, tok) for tok in ("etudiant", "etudiante")
    )
    explicit_full_title = any(has_bounded_token(folded_title, fold(w)) for w in FULL_TIME) or (
        contract in {fold(w) for w in ("full_time", "full-time", "temps plein", "temps complet")}
    )
    explicit_full_text = (
        (not has_part_time) and any(has_bounded_token(folded_text, fold(w)) for w in FULL_TIME)
    ) or any(hrs > max_weekly_hours for hrs in _weekly_hours_matches(sanitized_text))
    is_full_time_hours = explicit_full_title or explicit_full_text

    is_permanent = (
        contract in {"permanent", "cdi"}
        or has_bounded_token(folded_title, "cdi")
        or (has_bounded_token(folded_text, "cdi") and not has_part_time)
    )
    if is_permanent:
        return is_full_time_hours or not has_part_time
    if (
        not allow_full_time
        and (exclude_long_weekday or not weekday_part_time)
        and not has_part_time
        and not (allow_seasonal and has_holiday_seasonal)
        and (exclude_long_weekday or not has_student_marker)
        and _has_long_weekday_shift(folded_title, folded_text)
    ):
        return True
    if not is_full_time_hours or allow_full_time:
        return False
    return not (allow_seasonal and has_holiday_seasonal)


def job_candidate_ok(
    title: str,
    body: str = "",
    contract_type: str = "",
    *,
    cfg: CandidateProfileConfig | None = None,
) -> bool:
    """Deterministic pre-geocoding filter for student jobs."""
    profile_cfg = cfg if cfg is not None else get_profile()
    avail = profile_cfg.job_availability or {}
    folded_title = fold(title)
    folded_text = fold(f"{title} {body}".strip())
    cats = _active_job_categories(profile_cfg)
    if excluded(f"{title} {body}", profile_cfg) or too_senior(title, profile_cfg):
        return False
    if matches_job_reject(folded_title, job_categories=cats):
        return False
    extra_reject = avail.get("extra_reject_keywords") or ()
    if any(fold(str(kw)) in folded_text for kw in extra_reject if kw):
        return False
    if missing_required_cert(folded_text):
        return False
    if avail.get("exclude_sunday") and has_mandatory_sunday(folded_title, folded_text):
        return False
    target = {"title": title, "text": body, "contract_type": contract_type}
    if incompatible_job_contract(target, folded_title, folded_text, avail=avail):
        return False
    return matches_job_title(title, job_categories=cats)


def within_radius(target: dict[str, Any], max_km: float, campaign: str = "stage") -> bool:
    lat = target.get("latitude") if target.get("latitude") is not None else target.get("lat")
    lon = target.get("longitude") if target.get("longitude") is not None else target.get("lon")
    origin_lat = target.get("origin_lat")
    origin_lon = target.get("origin_lon")
    if lat is None or lon is None or origin_lat is None or origin_lon is None:
        return False
    origin_km = target.get("origin_km")
    effective_km = min(float(max_km), float(origin_km)) if origin_km is not None else float(max_km)
    return (
        haversine_km(float(origin_lat), float(origin_lon), float(lat), float(lon)) <= effective_km
    )


def keep_offer_target(
    target: dict[str, Any],
    campaign: str,
    *,
    cfg: CandidateProfileConfig | None = None,
) -> bool:
    """Check whether a raw discovery target passes campaign, geo, and profile filters."""
    if campaign not in ("job", "stage", "alternance"):
        return False
    profile = cfg if cfg is not None else get_profile()
    text = str(target.get("text") or "")
    title_raw = str(target.get("title") or text)
    title = fold(title_raw)
    source = str(target.get("source") or "").strip().lower()
    zones = profile.effective_job_zones if campaign == "job" else profile.zones
    default_km = float(profile.job_radius_km) if campaign == "job" else 30.0
    limit = max((float(z.get("km", default_km)) for z in zones), default=default_km)
    if excluded(f"{title_raw} {text}", profile) or not within_radius(
        target, limit, campaign=campaign
    ):
        return False
    is_alt = bool(target.get("alternance")) or any(
        m
        in f"{fold(str(target.get('contract') or ''))} {fold(str(target.get('contract_type') or ''))} {title}"
        for m in ("alternan", "apprent", "professionnalisation", "contrat pro")
    )
    if campaign == "job":
        return (
            False
            if is_alt
            else job_candidate_ok(
                title_raw, text, str(target.get("contract_type") or ""), cfg=profile
            )
        )
    if campaign == "stage" and is_alt and not profile.accepts_alternance:
        return False
    if campaign == "stage" and source != "labonneboite":
        has_stage = "stage" in title or any(
            has_bounded_token(title, tok) for tok in ("stagiaire", "intern", "internship")
        )
        if not has_stage and not (profile.accepts_alternance and is_alt):
            return False
    if campaign == "alternance" and source not in ("lba", "labonneboite") and not is_alt:
        return False
    if (
        not profile.allow_pure_software_dev
        and any(fold(m) in title for m in PURE_DEVELOPMENT_TITLES)
        and not any(fold(m) in title for m in OPERATIONAL_FOCUS_MARKERS)
    ):
        return False
    if too_senior(text, profile):
        return False
    must_words = tuple(dict.fromkeys((*profile.preset.stage_must, *profile.custom_stage_titles)))
    combined = fold(f"{title_raw} {text}".strip())
    return any(has_bounded_token(combined, fold(w)) for w in must_words if w)
