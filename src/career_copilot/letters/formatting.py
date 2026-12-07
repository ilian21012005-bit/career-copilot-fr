"""Candidate identity header, French dateline, subject, and availability formatting."""

from __future__ import annotations

import os
import re
from datetime import date
from typing import Any

from career_copilot.letters.text_utils import fold, is_alternance_text, is_stage
from career_copilot.profile import CandidateProfileConfig
from career_copilot.profile.availability import format_job_availability_letter

MONTHS: tuple[str, ...] = (
    "janvier",
    "février",
    "mars",
    "avril",
    "mai",
    "juin",
    "juillet",
    "août",
    "septembre",
    "octobre",
    "novembre",
    "décembre",
)


def candidate_name(
    cfg: CandidateProfileConfig,
    *,
    name_override: str = "",
    sender_name: str = "",
) -> str:
    """Resolve candidate display name (`override` > `candidate.name` > `SENDER_NAME` > fallback)."""
    if name_override:
        return name_override
    name = str(cfg.candidate.get("name") or "").strip()
    if name:
        return name
    env_sender = os.getenv("SENDER_NAME", "").strip()
    if env_sender:
        return env_sender
    sender = str(sender_name or "").strip()
    if sender and sender.lower() != "candidat":
        return sender
    return "Le candidat"


def header_line(
    cfg: CandidateProfileConfig,
    *,
    name_override: str = "",
    sender_name: str = "",
) -> str:
    """Build dynamic contact header line from the active candidate profile."""
    cand = cfg.candidate
    parts = [
        str(val).strip()
        for val in (
            cand.get("name") or (name_override if name_override else ""),
            cand.get("home"),
            cand.get("phone"),
            cand.get("email"),
        )
        if val and str(val).strip()
    ]
    return (
        " | ".join(parts)
        if parts
        else candidate_name(cfg, name_override=name_override, sender_name=sender_name)
    )


def dating_city(cfg: CandidateProfileConfig) -> str:
    """Extract clean city name for letter dateline (`candidate.home` or `zones[0].name`)."""
    raw_home = str(cfg.candidate.get("home") or "").split("(")[0].split(",")[0].strip()
    if raw_home:
        return raw_home
    if cfg.configured and cfg.zones:
        zone_city = str(cfg.zones[0].get("name") or "").split("(")[0].split(",")[0].strip()
        if zone_city:
            return zone_city
    return ""


def dateline(cfg: CandidateProfileConfig, *, today: date | None = None) -> str:
    """Format French letter dateline (« Lyon, le ... » or fallback « Fait le ... »)."""
    day_ref = today or date.today()
    date_label = f"{day_ref.day} {MONTHS[day_ref.month - 1]} {day_ref.year}"
    city = dating_city(cfg)
    return f"{city}, le {date_label}" if city else f"Fait le {date_label}"


def format_date_fr(raw_date: Any) -> str:
    """Format an ISO date string or `datetime.date` in French (e.g. « 1er mars 2027 »)."""
    parsed: date | None = None
    if isinstance(raw_date, date):
        parsed = raw_date
    elif isinstance(raw_date, str) and raw_date.strip():
        try:
            parsed = date.fromisoformat(raw_date.strip()[:10])
        except ValueError:
            return ""
    if parsed is None:
        return ""
    day_txt = "1er" if parsed.day == 1 else str(parsed.day)
    return f"{day_txt} {MONTHS[parsed.month - 1]} {parsed.year}"


def campaign_of_target(target: dict[str, Any], title: str) -> str:
    """Resolve target campaign (`alternance`, `stage`, or `job`)."""
    explicit = fold(str(target.get("campaign") or "")).strip()
    if explicit == "alternance":
        return "alternance"
    if explicit == "job":
        return "job"
    contract_blob = " ".join(
        str(target.get(key) or "") for key in ("type", "contract", "contract_type")
    )
    if is_alternance_text(f"{contract_blob} {title}"):
        return "alternance"
    if explicit == "stage" or is_stage(target, title):
        return "stage"
    return "job"


_SUBJECT_PREFIX_RE = re.compile(
    r"^(?:stage|alternance|apprentissage|job\s+[ée]tudiant|emploi\s+[ée]tudiant)"
    r"(?:\s*[-–—:]\s*|\s+(?!(?:de|d['’]|du|des|en|sur|au|aux)\b))",
    re.IGNORECASE,
)
_HF_STRIP_RE = re.compile(
    r"\s*(?:[\(\[]\s*(?:(?:[hfm]\s*/\s*[hfm](?:\s*/\s*(?:x|nb))?)|all\s+genders?)\s*[\)\]]|"
    r"\b[hfm]\s*/\s*[hfm](?:\s*/\s*(?:x|nb))?\b)",
    re.IGNORECASE,
)
_INJECTED_HEADER_RE = re.compile(r"\b(?:bcc|cc|to|from|subject)\s*:.*$", re.IGNORECASE)
_INLINE_EMAIL_RE = re.compile(r"[a-z0-9._%+-]+@[a-z0-9.-]+\.[a-z]{2,}", re.IGNORECASE)
_CTRL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]+")


def _sanitize_subject_segment(raw: str) -> str:
    text = _CTRL_CHARS_RE.sub("", str(raw or ""))
    first_line = next((ln.strip() for ln in re.split(r"[\r\n]+", text) if ln.strip()), "")
    first_line = _INJECTED_HEADER_RE.sub("", first_line)
    first_line = _INLINE_EMAIL_RE.sub("", first_line)
    return re.sub(r"\s+", " ", first_line).strip(" -–—·")


def _clean_subject_title(short: str) -> str:
    base = _sanitize_subject_segment(short)
    no_hf = _HF_STRIP_RE.sub("", base).strip(" -–—·")
    cleaned = _SUBJECT_PREFIX_RE.sub("", no_hf).strip(" -–—·")
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" -–—·")
    return cleaned or no_hf or "Poste"


def subject_for(campaign: str, short: str, company: str) -> str:
    """Build contract-specific application subject line without redundant prefixes."""
    clean_short = _clean_subject_title(short)
    clean_company = _sanitize_subject_segment(_HF_STRIP_RE.sub("", str(company or "")))
    suffix = f" – {clean_company}" if clean_company else ""
    if campaign == "alternance":
        return f"Candidature en alternance – {clean_short}{suffix}"
    if campaign == "stage":
        return f"Candidature au stage – {clean_short}{suffix}"
    return f"Candidature – {clean_short}{suffix}"


def is_candidate_bac3_or_less(cfg: CandidateProfileConfig) -> bool:
    level_folded = fold(str(cfg.candidate.get("level") or ""))
    return not any(
        tok in level_folded
        for tok in ("bac+5", "bac +5", "bac+4", "bac +4", "master", "m1", "m2", "ingenieur")
    )


def safe_preset_label(cfg: CandidateProfileConfig) -> str:
    """Return a letter-safe domain label without leaking UI placeholder text."""
    if cfg.preset_id in {"general_custom", "student_job_only"}:
        track = str((cfg.candidate or {}).get("track") or "").strip()
        if track:
            return track
        custom = [str(t).strip() for t in (cfg.custom_stage_titles or ()) if str(t).strip()]
        if custom:
            return custom[0]
        return ""
    return str(cfg.preset.label or "").strip()


def education_intro(cfg: CandidateProfileConfig) -> str:
    cand = cfg.candidate
    level = str(cand.get("level") or "").strip()
    track = str(cand.get("track") or safe_preset_label(cfg) or "").strip()
    school = str(cand.get("school") or "").strip()
    if level and track and fold(track).startswith(fold(level)):
        edu = track
    elif level and track:
        edu = f"{level} ({track})"
    else:
        edu = level or track or "formation supérieure"
    if school:
        return f"Actuellement en {edu} à {school}"
    return f"Actuellement en {edu}"


_GENDER_FORMS: dict[str, dict[str, str]] = {
    "masculin": {
        "etudiant": "Étudiant",
        "rigoureux": "Rigoureux",
        "serieux": "Sérieux",
        "ponctuel": "ponctuel",
        "organise": "organisé",
        "habitue": "habitué",
        "base": "Basé",
        "heureux": "heureux",
        "ravi": "ravi",
        "pret": "prêt",
        "familier": "familier",
    },
    "feminin": {
        "etudiant": "Étudiante",
        "rigoureux": "Rigoureuse",
        "serieux": "Sérieuse",
        "ponctuel": "ponctuelle",
        "organise": "organisée",
        "habitue": "habituée",
        "base": "Basée",
        "heureux": "heureuse",
        "ravi": "ravie",
        "pret": "prête",
        "familier": "familière",
    },
    "neutre": {
        "etudiant": "Étudiant·e",
        "rigoureux": "Rigoureux·se",
        "serieux": "Sérieux·se",
        "ponctuel": "ponctuel·le",
        "organise": "organisé·e",
        "habitue": "habitué·e",
        "base": "Installé·e",
        "heureux": "ravi·e",
        "ravi": "ravi·e",
        "pret": "prêt·e",
        "familier": "à l’aise",
    },
}


def gender_forms(cfg: CandidateProfileConfig) -> dict[str, str]:
    """Return French agreement forms (`masculin` default, `feminin`, or `neutre`)."""
    raw = str((cfg.candidate or {}).get("grammatical_gender") or "").strip().lower()
    return _GENDER_FORMS.get(raw, _GENDER_FORMS["masculin"])


def letter_salutation_and_signoff(cfg: CandidateProfileConfig) -> tuple[str, str]:
    """Return `(salutation, signoff)` matched to `document_prefs.letter_tone`."""
    tone = (
        str((getattr(cfg, "document_prefs", None) or {}).get("letter_tone") or "formel")
        .strip()
        .lower()
    )
    if tone == "dynamique":
        return (
            "Bonjour,",
            "Au plaisir d’échanger prochainement avec vous. Bien cordialement,",
        )
    if tone == "direct":
        return (
            "Bonjour,",
            "Je reste à votre disposition pour un premier échange. Bien cordialement,",
        )
    return (
        "Madame, Monsieur,",
        "Je vous prie d’agréer, Madame, Monsieur, mes salutations distinguées.",
    )


def _dedup_mobility_cities(city: str, mobility: str) -> str:
    """Remove ``city`` from ``mobility`` list so closing never says 'Basé à X, mobile sur X, Y'."""
    city_f = fold(city)
    parts = [p.strip() for p in re.split(r"[,·;]", mobility) if p.strip()]
    others = [p for p in parts if fold(p) != city_f]
    return ", ".join(others)


def mobility_closing(cfg: CandidateProfileConfig) -> str:
    gf = gender_forms(cfg)
    city = dating_city(cfg)
    mobility = str(cfg.candidate.get("mobility") or "").strip()
    if not mobility and cfg.configured and cfg.zones:
        mobility = ", ".join(
            str(zone.get("name") or "").strip()
            for zone in cfg.zones
            if str(zone.get("name") or "").strip()
        )
    other_mob = _dedup_mobility_cities(city, mobility) if city and mobility else mobility
    if city and other_mob:
        base = f"{gf['base']} à {city} et également mobile sur {other_mob}, je suis disponible sur toute la période prévue."
    elif city:
        base = f"{gf['base']} à {city}, je suis disponible sur toute la période prévue."
    elif mobility:
        base = f"Mobile sur {mobility}, je suis disponible sur toute la période prévue."
    else:
        base = "Je suis disponible sur toute la période prévue."

    doc_prefs = getattr(cfg, "document_prefs", None) or {}
    license_txt = str(cfg.candidate.get("driving_license") or "").strip()
    if license_txt and license_txt.lower() not in base.lower():
        base += (
            f" ({license_txt})." if base.endswith(".") is False else f" Titulaire du {license_txt}."
        )
    closing_note = str(doc_prefs.get("letter_closing_note") or "").strip()
    extra = f" {closing_note}" if closing_note else ""
    return f"{base}{extra} Je serais {gf['heureux']} d’en parler avec vous lors d’un entretien."


def job_availability_text(cfg: CandidateProfileConfig) -> str:
    return format_job_availability_letter(cfg)


def _normalize_dispo_sentence(raw_sentence: str) -> str:
    clean = str(raw_sentence or "").strip()
    prefix_match = re.match(r"^Je suis disponible\s*:\s*(.+)$", clean, flags=re.IGNORECASE)
    if not prefix_match:
        return clean
    tail = prefix_match.group(1).strip()
    if not tail:
        return "Je suis disponible selon vos besoins."
    low = tail.lower()
    if low.startswith(("temps partiel", "temps plein")):
        return f"Je suis disponible à {tail[0].lower()}{tail[1:]}"
    return f"Je suis disponible {tail[0].lower()}{tail[1:]}"


def job_availability_paragraph(cfg: CandidateProfileConfig) -> str:
    gf = gender_forms(cfg)
    raw_sentence = format_job_availability_letter(cfg)
    sentence = _normalize_dispo_sentence(raw_sentence)
    doc_prefs = getattr(cfg, "document_prefs", None) or {}
    tone = str(doc_prefs.get("letter_tone") or "formel").strip().lower()
    closing_note = str(doc_prefs.get("letter_closing_note") or "").strip().rstrip(".")
    license_txt = str(cfg.candidate.get("driving_license") or "").strip()
    extras: list[str] = []
    if license_txt:
        extras.append(f"Mobilité facilitée ({license_txt}).")
    if closing_note:
        extras.append(f"{closing_note[0].upper() + closing_note[1:]}.")
    tail = (
        f"Disponible rapidement, je suis {gf['ravi']} d’en échanger avec vous."
        if tone in {"dynamique", "direct"}
        else "Je peux commencer rapidement et reste disponible pour un entretien."
    )
    return " ".join([sentence, *extras, tail])
