"""Duration, education level, and off-target mission rules for offer scoring."""

from __future__ import annotations

import re
from typing import Any

from career_copilot.profile import (
    DEFAULT_WEEKS,
    CandidateProfileConfig,
    get_profile,
)
from career_copilot.profile.presets_access import get_presets_module
from career_copilot.scoring.job_filters import OPERATIONAL_FOCUS_MARKERS
from career_copilot.scoring.models import (
    BAC3_ACCEPTED,
    DEVELOPMENT_ROLE_MARKERS,
    RESEARCH_FOCUS_MARKERS,
    offer_blob,
)
from career_copilot.scoring.text import fold, has

_FRENCH_NUMBER_WORDS: dict[str, int] = {
    "deux": 2,
    "trois": 3,
    "quatre": 4,
    "cinq": 5,
    "six": 6,
    "sept": 7,
    "huit": 8,
    "neuf": 9,
    "dix": 10,
    "onze": 11,
    "douze": 12,
}


_NON_DURATION_CONTEXT_RE = re.compile(
    r"\b(?:il y a|creee?s?|fondee?s?|depuis|experience|essai|preavis|anciennete|age|naissance)"
    r"(?:\s*(?:de|d['’]?|:|souhaitee?|requise?|minimum|min\.?))*\s*$"
)
_NON_DURATION_AFTER_RE = re.compile(
    r"^\s*(?:d['’]?\s*experience|d['’]?\s*anciennete|d['’]?\s*essai|de\s+preavis|minimum\s+d['’]?\s*experience)"
)


def _valid_duration_match(folded: str, match: re.Match[str]) -> bool:
    before = folded[max(0, match.start() - 32) : match.start()]
    after = folded[match.end() : match.end() + 36]
    return not (_NON_DURATION_CONTEXT_RE.search(before) or _NON_DURATION_AFTER_RE.search(after))


def parse_duration_weeks(text: str) -> tuple[int | None, str]:
    """Extract announced internship length in weeks when the offer is explicit."""
    folded = fold(text)
    for m in re.finditer(
        r"\b(?:de\s+)?(\d{1,2})\s*(?:a|à|-|–|to)\s*(\d{1,2})\s*(semaines?|mois|weeks?|months?)\b",
        folded,
    ):
        if not _valid_duration_match(folded, m):
            continue
        lo, hi = sorted((int(m.group(1)), int(m.group(2))))
        if lo == 0:
            continue
        unit = m.group(3)
        mul = 1 if unit.startswith(("semaine", "week")) else 4
        return lo * mul, f"{lo} à {hi} {unit}"

    for m in re.finditer(
        r"\b(?:duree\s*(?:du stage\s*)?(?::|de|d\'?|est)?\s*)?"
        r"(\d{1,2})\s*(semaines?|mois|weeks?|months?)\b",
        folded,
    ):
        if not _valid_duration_match(folded, m):
            continue
        n = int(m.group(1))
        if n == 0:
            continue
        unit = m.group(2)
        weeks = n if unit.startswith(("semaine", "week")) else n * 4
        return weeks, f"{n} {unit}"

    for m in re.finditer(
        r"\b(?:ces|de|d'|du|pendant|sur|duree(?:\s+du\s+stage)?(?:\s*(?::|de))?\s*)?"
        r"(deux|trois|quatre|cinq|six|sept|huit|neuf|dix|onze|douze)\s+mois\b",
        folded,
    ):
        if not _valid_duration_match(folded, m):
            continue
        return _FRENCH_NUMBER_WORDS[m.group(1)] * 4, f"{m.group(1)} mois"
    return None, ""


def parse_duration_range(text: str) -> tuple[int | None, int | None, str]:
    """Return `(min_weeks, max_weeks, label)` when a duration range is present."""
    folded = fold(text)
    for m in re.finditer(
        r"\b(?:de\s+)?(\d{1,2})\s*(?:a|à|-|–|to)\s*(\d{1,2})\s*(semaines?|mois|weeks?|months?)\b",
        folded,
    ):
        if not _valid_duration_match(folded, m):
            continue
        lo, hi = sorted((int(m.group(1)), int(m.group(2))))
        if lo == 0:
            continue
        unit = m.group(3)
        mul = 1 if unit.startswith(("semaine", "week")) else 4
        return lo * mul, hi * mul, f"{lo} à {hi} {unit}"
    weeks, label = parse_duration_weeks(text)
    return weeks, weeks, label


def _cand_date_str(value: Any) -> str:
    if not value:
        return ""
    return value.isoformat() if hasattr(value, "isoformat") else str(value)


def duration_verdict(
    offer: Any,
    *,
    cfg: CandidateProfileConfig | None = None,
) -> tuple[bool, str, list[str]]:
    """Hard-check duration against the candidate internship convention."""
    profile = cfg if cfg is not None else get_profile()
    cand_dict = profile.candidate or {}
    lo, hi, label = parse_duration_range(str(offer.title or ""))
    if lo is None:
        blob = f"{offer.description} {offer.missions} {offer.profile} {offer.benefits}"
        lo, hi, label = parse_duration_range(blob)
    start_str = _cand_date_str(cand_dict.get("start"))
    end_str = _cand_date_str(cand_dict.get("end"))
    cand_weeks = int(cand_dict.get("weeks") or DEFAULT_WEEKS)
    period = f"{start_str} au {end_str}" if (start_str and end_str) else ""
    avail_detail = f"{period}, {cand_weeks} semaines" if period else f"{cand_weeks} semaines"
    notes: list[str] = []
    if lo is None:
        notes.append(
            f"durée et dates du stage à vérifier avec le recruteur (disponibilité : {avail_detail})"
        )
        return False, "", notes
    notes.append(f"durée annoncée dans l’offre : {label} (~{lo}–{hi} sem.)")
    if lo > cand_weeks + 2:
        reason = (
            f"durée incompatible : l’offre annonce {label} (min ~{lo} sem.) "
            f"alors que la convention est de {avail_detail}"
        )
        notes.append(reason)
        return True, reason, notes
    if hi is not None and hi > cand_weeks + 2:
        notes.append(
            f"durée haute de la fourchette (~{hi} sem.) au-delà de la convention — "
            f"négocier {cand_weeks} semaines par écrit avant d’accepter"
        )
    if lo < cand_weeks - 4:
        notes.append(
            f"durée plus courte que la convention ({label}) — à confirmer avec l'établissement"
        )
    else:
        notes.append(f"plancher de durée compatible avec la convention ({cand_weeks} semaines)")
    return False, "", notes


def stage_schedule_notes(offer: Any, *, cfg: CandidateProfileConfig | None = None) -> list[str]:
    _, _, notes = duration_verdict(offer, cfg=cfg)
    return notes


BUT_DEGREE_RE = re.compile(
    r"(?<!dans le )(?<!le )(?<!pour )(?<!sans )(?<!quel )\b(?:"
    r"b\.?u\.?t\.?\s*(?:[123](?:e|ere|eme)?\b|iut\b|informatique\b|cyber(?:securite)?\b|"
    r"r\s*&\s*t\b|reseaux?\b|geii\b|gmp\b|gea\b|mmi\b|qlio\b|gim\b|stid\b|"
    r"sciences?\s+des\s+donnees\b|genie\b|gestion\b|chimie\b|mesures\s+physiques\b|"
    r"/\s*(?:licence|bachelor|dut|bts)\b|ou\s+(?:licence|bachelor|bac\s*\+\s*3)\b)"
    r"|(?:niveau|formation|cursus|diplome(?:\s+de)?|profil)(?:\s*[:\-–]\s*|\s+)b\.?u\.?t\.?\b"
    r"|(?:etudiant(?:e)?\s+en|titulaire\s+d['’]un|[123](?:e|ere|eme)?\s+annee\s+de|"
    r"licence\s*/|bac\s*\+\s*3\s*/|dut\s*/|bts\s*/)\s+b\.?u\.?t\.?\b)"
)


def candidate_level_rank(cfg: CandidateProfileConfig | None = None) -> int:
    """Return estimated study level rank (1..5, default 3 = Bac+3)."""
    profile = cfg if cfg is not None else get_profile()
    raw = fold(str((profile.candidate or {}).get("level") or ""))
    if not raw:
        return 3
    level_tiers = (
        (
            5,
            (
                "bac+5",
                "bac +5",
                "bac + 5",
                "master 2",
                "master2",
                "m2",
                "ingenieur",
                "pfe",
                "doctorat",
                "phd",
                "niveau 7",
            ),
        ),
        (4, ("bac+4", "bac +4", "master 1", "master1", "m1", "master")),
        (
            3,
            (
                "bac+3",
                "bac +3",
                "but 3",
                "but3",
                "licence 3",
                "licence",
                "bachelor",
                "l3",
                "ifsi",
                "diplome d'etat",
                "diplome d etat",
                "niveau 6",
            ),
        ),
        (
            2,
            (
                "bac+2",
                "bac +2",
                "bts",
                "dut",
                "but 2",
                "but2",
                "l2",
                "deug",
                "cpge",
                "prepa",
                "niveau 5",
            ),
        ),
        (
            1,
            (
                "bac+1",
                "bac +1",
                "but 1",
                "but1",
                "l1",
                "licence 1",
                "pass",
                "las",
                "cap",
                "bep",
                "bac pro",
                "terminale",
                "bac",
            ),
        ),
    )
    for rank, tokens in level_tiers:
        if any(tok in raw for tok in tokens):
            return rank
    if raw == "but" or bool(BUT_DEGREE_RE.search(raw)):
        return 3
    return 3


def accepts_bac3(blob: str) -> bool:
    return (
        any(marker in blob for marker in BAC3_ACCEPTED)
        or bool(BUT_DEGREE_RE.search(blob))
        or bool(
            re.search(
                r"\blicence\b(?!\s+(?:de\s+|d['’])?(?:logiciel|logicielle|windows|office|microsoft|conducteur|conduire))"
                r"|\bbachelor\b|\bbac\s*\+\s*2\b|\bbac\s*\+\s*3\b",
                blob,
            )
        )
    )


def exclusive_bac5_inge(blob: str, *, cfg: CandidateProfileConfig | None = None) -> bool:
    """Detect Bac+5 / engineering-school exclusive postings when candidate is <= Bac+3."""
    if candidate_level_rank(cfg) >= 4 or accepts_bac3(blob):
        return False
    bac5 = any(x in blob for x in ("bac+5", "bac +5", "bac+4/5", "master 2", "master2", "bac + 5"))
    inge = any(
        x in blob
        for x in (
            "ecole d'ingenieur",
            "ecole d ingenieurs",
            "derniere annee d'ecole",
            "ingenieur bac+5",
            "stage de fin d'etudes",
            "stage de fin d etudes",
            "pfe ",
            "projet de fin d'etudes",
        )
    )
    title_inge = "ingenieur" in fold(blob[:220]) or "ingénieur" in blob[:220]
    return bac5 and (inge or title_inge)


def off_target_hard(
    blob: str,
    title: str,
    focus: str = "",
    *,
    cfg: CandidateProfileConfig | None = None,
) -> str:
    """Reject clearly off-target postings based on the active career preset."""
    presets_mod = get_presets_module()
    profile = cfg if cfg is not None else get_profile()
    preset = profile.preset
    title_f = fold(title)
    focus_f = fold(focus) if focus else title_f

    for marker in preset.off_target_hard:
        m_f = fold(marker)
        if not m_f:
            continue
        if m_f in RESEARCH_FOCUS_MARKERS:
            if has(title_f, m_f) or has(focus_f, m_f):
                return f"hors cible ({preset.id}) : {marker}"
        elif has(title_f, m_f):
            return f"hors cible ({preset.id}) : {marker}"

    for custom in profile.custom_exclude_keywords:
        c_f = fold(custom)
        if c_f and has(title_f, c_f):
            return f"mot-clé exclu par le profil : {custom}"

    if not profile.allow_pure_software_dev:
        ops_markers = (
            OPERATIONAL_FOCUS_MARKERS
            if preset.id == presets_mod.DEFAULT_PRESET_ID
            else tuple(fold(k) for k in preset.operational_keep)
        )
        if any(marker in title_f for marker in DEVELOPMENT_ROLE_MARKERS) and not any(
            marker in focus_f for marker in ops_markers
        ):
            return "développement logiciel pur, hors périmètre demandé"

    if (
        preset.id == presets_mod.DEFAULT_PRESET_ID
        and has(title_f, "soc")
        and "fpga" in title_f
        and "cyber" not in title_f
    ):
        return "hors cible : SoC/FPGA (pas un SOC cybersécurité)"
    return ""


def deep_fit_flags(offer: Any, *, cfg: CandidateProfileConfig | None = None) -> list[str]:
    """Collect vigilance signals (education level, pre-hire CDI, soft off-target markers)."""
    presets_mod = get_presets_module()
    profile = cfg if cfg is not None else get_profile()
    preset = profile.preset
    blob = offer_blob(offer)
    flags: list[str] = []
    if any(
        has(blob, marker)
        for marker in ("poursuite en cdi", "deboucher sur un cdi", "embauche en cdi")
    ):
        flags.append("annonce orientée poursuite CDI (pré-embauche)")
    cand_rank = candidate_level_rank(profile)
    if cand_rank <= 3 and (
        "derniere annee d'ecole d'ingenieur" in blob
        or "derniere annee d ecole d ingenieurs" in blob
    ):
        flags.append("profil ciblé : dernière année d’école d’ingénieur")
    if (
        cand_rank <= 3
        and has(blob, "ecole d'ingenieur")
        and not accepts_bac3(blob)
        and "universite" not in blob
        and "universitaire" not in blob
    ):
        flags.append("école d’ingénieur exigée sans ouverture Bac+3/BUT explicite")
    if exclusive_bac5_inge(blob, cfg=profile):
        flags.append("Bac+5 / fin d'études ingénieur sans ouverture Bac+3 (pénalité forte)")
    for marker in preset.off_target_soft:
        if has(blob, marker):
            flags.append(f"orientation éloignée du preset ({preset.id}) : {marker}")
            break
    if preset.id == presets_mod.DEFAULT_PRESET_ID:
        grc_hits = sum(
            1
            for k in ("ebios", "iso 27001", "iso27001", "nis2", "dora", "ai act", "rssi")
            if k in blob
        )
        soc_hits = sum(
            1 for k in ("soc", "siem", "edr", "soar", "analyste", "blue team") if has(blob, k)
        )
        if grc_hits >= 3 and soc_hits <= 1:
            flags.append("mission GRC/conseil (référentiels) plus que SOC opérationnel")
    return flags


def mission_reject(
    offer: Any,
    *,
    cfg: CandidateProfileConfig | None = None,
) -> tuple[bool, str]:
    """Reject offers clearly outside the active preset scope."""
    profile = cfg if cfg is not None else get_profile()
    preset = profile.preset
    blob = offer_blob(offer)
    focus = " ".join(x for x in (offer.title, offer.missions) if x)
    hard = off_target_hard(blob, offer.title, focus, cfg=profile)
    if hard:
        return True, hard
    if exclusive_bac5_inge(blob, cfg=profile) and not any(
        has(blob, k) for k in preset.operational_keep
    ):
        return (
            True,
            "Bac+5 / école d'ingénieur exclusif sans mission opérationnelle ciblée",
        )
    return False, ""
