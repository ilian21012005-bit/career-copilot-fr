"""Weekly hours, shift, and Sunday schedule parsers for student-job filtering."""

from __future__ import annotations

import re

from career_copilot.scoring.text import fold

_SATURDAY_ONLY_RE = re.compile(r"\b(?:samedi\s+uniquement|uniquement\s+(?:le\s+)?samedi)\b")
_WEEKEND_ONLY_RE = re.compile(
    r"\b(?:samedi\s+uniquement|uniquement\s+(?:le\s+)?samedi|"
    r"week-?end\s+uniquement|uniquement\s+(?:le\s+)?week-?end|"
    r"samedi\s+et\s+dimanche\s+uniquement)\b"
)

_WEEKLY_HOURS_TOKEN_RE = re.compile(
    r"(?<![0-9:,./])\b([1-3]?\d|4[0-8])(?:[.,](\d{1,2}))?\s*"
    r"(?:h(?:(00|30)(?![0-9]))?|heures?)(?![a-z0-9])"
)
_WEEKLY_SUFFIX_RE = re.compile(
    r"^\s*(?:/\s*(?:sem(?:aine)?|hebdo|s\b)|par\s+semaine|hebdo(?:madaire)?s?)"
)
_NON_WEEKLY_SUFFIX_RE = re.compile(
    r"^\s*(?:/\s*24\b|sur\s+24\b|/\s*mois\b|par\s+mois\b|mensuel(?:le)?s?\b|"
    r"de\s+formation\b|d[' ]attente\b|ouvrees?\b)"
)
_SLA_OR_CLOCK_PREFIX_RE = re.compile(
    r"\b(?:sous|dans\s+les?|delai(?:\s+de)?|preavis(?:\s+de)?|"
    r"reponse(?:\s+garantie)?(?:\s+(?:en|sous))?|retour(?:\s+(?:en|sous))?|"
    r"entretien(?:\s+(?:en|sous))?|des|a\s+partir\s+de|jusqu'a|avant|apres|vers|entre|"
    r"(?:ouverture|fermeture|debut|fin|commence|termine|finit|prise\s+de\s+poste)\s+a)\s+$"
)
_CONTRACT_BEFORE_A_RE = re.compile(
    r"\b(?:contrat|cdi|cdd|temps\s+partiel|temps\s+plein|poste|base|volume|hebdo)\s+a\s+$"
)
NEGATED_PART_TIME_RE = re.compile(
    r"\b(?:pas\s+de|sans|hors|non)\s+(?:temps\s+partiel|mi[- ]temps)\b"
)
CHOICE_PART_OR_FULL_RE = re.compile(
    r"\b(?:temps\s+plein|temps\s+complet|full[- ]time)\s+ou\s+(?:temps\s+)?partiel\b|"
    r"\btemps\s+partiel\s+ou\s+(?:temps\s+)?(?:plein|complet)\b"
)
NEGATED_SCHEDULE_DAY_RE = re.compile(
    r"\b(?:repos(?:\s+hebdomadaire)?(?:\s*[:,-]\s*|\s+(?:le|les)\s+)?|"
    r"fermes?\s+(?:le|les)\s+|hors\s+(?:le|les\s+)?|sans\s+(?:le|les\s+)?|"
    r"pas\s+(?:de\s+(?:travail\s+(?:le|les)\s+)?|(?:le|les)\s+)?)"
    r"(?:week-?ends?|samedis?(?:\s+et\s+(?:le\s+)?dimanches?)?|dimanches?|soirs?|soirees?)\b"
)
LONG_WEEKDAY_SPAN_RE = re.compile(r"\b(?:du\s+)?lundi\s+(?:au|a|-|–|—)\s+(?:vendredi|jeudi)\b")


def strip_daily_hour_ranges(folded_s: str) -> str:
    """Remove daily shift ranges (`8h-17h`, `entre 8h et 19h`) while keeping weekly ranges."""
    return re.sub(
        r"(?<![a-z0-9])(?:[01]?\d|2[0-4])\s*h(?:\d{2})?\s*(?:-|–|—|/|a|au|jusqu'a|et)\s*"
        r"(?:[01]?\d|2[0-4])\s*h(?:\d{2})?"
        r"(?!\s*(?:/?\s*(?:sem(?:aine)?|hebdo)|par\s+semaine))(?![a-z0-9])",
        " ",
        folded_s,
    )


def has_mandatory_sunday(folded_title: str, folded_text: str) -> bool:
    """Detect explicit Sunday work requirements while ignoring French negations."""
    combined = fold(f"{folded_title} {folded_text}".strip())
    cleaned = re.sub(
        r"\b(?:pas\s+(?:de\s+(?:travail\s+(?:le|les)\s+)?|(?:le|les)\s+)?|"
        r"aucuns?\s+|sauf\s+(?:le|les)\s+|hors\s+(?:le|les\s+)?|sans\s+(?:le|les\s+)?|"
        r"jamais\s+(?:le|les)\s+|fermes?\s+(?:le|les)\s+|"
        r"repos(?:\s+hebdomadaire)?(?:\s*[:,-]\s*|\s+(?:le|les)\s+)?(?:\s*samedi\s+et\s+(?:le\s+)?)?|"
        r"non\s+travailles?\s+(?:le|les)\s+)dimanches?\b",
        " ",
        combined,
    )
    cleaned = re.sub(
        r"\bdimanches?\s+(?:non\s+travailles?|fermes?|de\s+repos|off|chomes?)\b",
        " ",
        cleaned,
    )
    sunday_negated = cleaned != combined
    if re.search(r"\bdimanches?\b", cleaned):
        return True
    if sunday_negated or _SATURDAY_ONLY_RE.search(combined):
        return False
    return bool(re.search(r"\b7\s*j\s*/\s*7\b|\b7\s*jours\s*sur\s*7\b", cleaned))


def has_long_weekday_shift(folded_title: str, folded_text: str) -> bool:
    """Return True when the posting implies full weekday daytime shifts (`>= 6h` or Mon–Fri)."""
    combined = f"{folded_title} {folded_text}".strip()
    if LONG_WEEKDAY_SPAN_RE.search(combined):
        return True
    if _WEEKEND_ONLY_RE.search(combined):
        return False
    for match in re.finditer(
        r"(?<![a-z0-9])(\d{1,2})\s*h(?:\s*(\d{2}))?\s*(?:-|–|—|a|au|jusqu'a)\s*"
        r"(\d{1,2})\s*h(?:\s*(\d{2}))?(?![a-z0-9])",
        combined,
    ):
        start_h, start_m = int(match.group(1)), int(match.group(2) or 0)
        end_h, end_m = int(match.group(3)), int(match.group(4) or 0)
        if (
            5 <= start_h <= 12
            and start_m < 60
            and end_h <= 21
            and end_m < 60
            and (end_h * 60 + end_m) - (start_h * 60 + start_m) >= 360
        ):
            return True
    return False


def weekly_hours_matches(sanitized_text: str) -> list[float]:
    """Extract plausible weekly contract hours (`30 heures`, `35h00`, `36,8h`, `(20h)`), ignoring clocks/SLAs."""
    out: list[float] = []
    for match in _WEEKLY_HOURS_TOKEN_RE.finditer(sanitized_text):
        raw_int, dec_part, min_part = match.group(1), match.group(2), match.group(3)
        if len(raw_int) == 2 and raw_int.startswith("0"):
            continue
        hrs = float(raw_int)
        if dec_part is not None:
            hrs += float(f"0.{dec_part}")
        elif min_part == "30":
            hrs += 0.5
        if hrs <= 0.0:
            continue
        suffix = sanitized_text[match.end() : match.end() + 24]
        if _NON_WEEKLY_SUFFIX_RE.match(suffix):
            continue
        if _WEEKLY_SUFFIX_RE.match(suffix):
            out.append(hrs)
            continue
        if hrs > 42.0:
            continue
        prefix = sanitized_text[max(0, match.start() - 36) : match.start()]
        if _SLA_OR_CLOCK_PREFIX_RE.search(prefix):
            continue
        if (
            re.search(r"\ba\s+$", prefix)
            and hrs < 24.0
            and not _CONTRACT_BEFORE_A_RE.search(prefix)
        ):
            continue
        out.append(hrs)
    return out


__all__ = [
    "CHOICE_PART_OR_FULL_RE",
    "LONG_WEEKDAY_SPAN_RE",
    "NEGATED_PART_TIME_RE",
    "NEGATED_SCHEDULE_DAY_RE",
    "has_long_weekday_shift",
    "has_mandatory_sunday",
    "strip_daily_hour_ranges",
    "weekly_hours_matches",
]
