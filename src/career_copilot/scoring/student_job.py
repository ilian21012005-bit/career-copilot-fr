"""Student job scoring rules (distance radius, contract signals, operational skills)."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from career_copilot.geo.distance import locate_coordinates
from career_copilot.profile import CandidateProfileConfig, get_profile
from career_copilot.scoring.job_filters import (
    HOLIDAY_SEASONAL_SIGNALS,
    PART_TIME_LABELS,
    SCHEDULE_HINT_SIGNALS,
    excluded,
    has_bounded_token,
    has_mandatory_sunday,
    incompatible_job_contract,
    matches_job_reject,
    matches_job_title,
    missing_required_cert,
    strip_daily_hour_ranges,
    too_senior,
    weekly_hours_matches,
)
from career_copilot.scoring.job_hours import NEGATED_PART_TIME_RE, NEGATED_SCHEDULE_DAY_RE
from career_copilot.scoring.legal_checks import statutory_offer_notes
from career_copilot.scoring.models import MAX_POINTS, Score
from career_copilot.scoring.text import fold

JOB_SKILL_GROUPS: tuple[tuple[tuple[str, ...], str, int], ...] = (
    (
        ("caisse", "encaissement", "monnaie", "hote de caisse"),
        "Tenue de caisse & encaissement",
        8,
    ),
    (
        ("rayon", "mise en rayon", "inventaire", "stock", "marchandise"),
        "Mise en rayon & inventaires",
        8,
    ),
    (("client", "accueil", "vente", "conseil", "sav"), "Accueil client & SAV", 8),
    (
        (
            "commande",
            "colis",
            "tri",
            "manutention",
            "preparation",
            "logistique",
            "entrepot",
        ),
        "Rigueur opérationnelle & cadence",
        8,
    ),
    (
        ("noel", "saisonnier", "fetes", "weekend", "week-end", "renfort", "etudiant"),
        "Disponibilité week-end / temps partiel / vacances",
        6,
    ),
    (
        ("dossier", "controle", "saisie", "administratif", "verification"),
        "Contrôle de dossiers & suivi administratif",
        6,
    ),
    (
        (
            "soutien scolaire",
            "aide aux devoirs",
            "cours particuliers",
            "garde d enfant",
            "babysitting",
            "baby-sitting",
            "periscolaire",
            "animateur",
            "animatrice",
            "bafa",
            "tutorat",
        ),
        "Soutien scolaire, garde d'enfants & animation",
        8,
    ),
    (
        (
            "ash",
            "agent de service hospitalier",
            "ehpad",
            "hopital",
            "clinique",
            "brancardier",
            "aide-soignant",
            "aide soignant",
            "auxiliaire de vie",
            "pharmacie",
            "officine",
        ),
        "Santé, médico-social & accueil officine",
        8,
    ),
)


def evaluate_student_job_location(
    offer: Any,
    *,
    cfg: CandidateProfileConfig | None = None,
) -> tuple[int, str, bool, str, str, float | None]:
    """Compute student-job proximity against active student-job zones."""
    profile = cfg if cfg is not None else get_profile()
    lat, lon = getattr(offer, "latitude", None), getattr(offer, "longitude", None)
    active_job_zones = profile.effective_job_zones
    has_explicit_job_zones = bool(profile.job_zones)
    where = getattr(offer, "location", None) or getattr(offer, "city", "") or "n/c"
    if lat is None or lon is None or not active_job_zones:
        return 0, f"localisation à vérifier ({where})", False, "unknown", "", None

    loc = locate_coordinates(
        float(lat),
        float(lon),
        active_job_zones,
        default_radius_km=float(profile.job_radius_km),
        use_zone_radii=has_explicit_job_zones,
    )
    dist = float(loc["distance_km"])
    zone_name = str(loc["zone"])
    matched_zone = next((z for z in active_job_zones if str(z.get("name")) == zone_name), {})
    zone_radius = (
        float(matched_zone.get("km") or profile.job_radius_km)
        if has_explicit_job_zones
        else float(profile.job_radius_km)
    )
    if loc["status"] == "in_zone":
        place_points, rejected_place, loc_status = 15, False, "in_zone"
        place_reason = (
            f"dans le rayon job étudiant ({dist} km <= {zone_radius:.0f} km de {zone_name})"
        )
    else:
        place_points, rejected_place, loc_status = 0, True, "out_zone"
        place_reason = (
            f"hors périmètre job étudiant ({dist} km > {zone_radius:.0f} km de {zone_name})"
        )
    offer.zone = zone_name
    offer.distance_km = dist
    offer.location_status = loc_status
    return place_points, place_reason, rejected_place, loc_status, zone_name, dist


def evaluate_student_job_contract(
    offer: Any,
    full_text: str,
    folded_title: str,
    folded_text: str,
    folded_contract: str,
    *,
    cfg: CandidateProfileConfig | None = None,
) -> tuple[int, str, bool]:
    """Validate student-job contract, availability, and title compatibility."""
    profile = cfg if cfg is not None else get_profile()
    if not profile.accepts_job:
        return 0, "job étudiant écarté (contrat job non sélectionné dans le profil)", True
    avail = profile.job_availability or {}
    target_dict = {
        "title": offer.title,
        "text": full_text,
        "contract_type": offer.contract,
        "source": getattr(offer, "apply_mode", "") or "manual",
    }
    if any(
        w in f"{folded_contract} {folded_title}"
        for w in ("alternance", "apprentissage", "contrat pro", "professionnalisation")
    ):
        return 0, "alternance / apprentissage incompatible", True
    if any(has_bounded_token(folded_title, w) for w in ("stage", "stagiaire")):
        return 0, "stage incompatible avec la filière job étudiant", True
    cats = {str(c).strip().lower() for c in (avail.get("job_categories") or ()) if str(c).strip()}
    if (
        excluded(full_text, profile)
        or too_senior(full_text, profile)
        or matches_job_reject(folded_title, job_categories=cats)
    ):
        return 0, "poste écarté des critères job étudiant", True
    extra_reject = avail.get("extra_reject_keywords") or ()
    if any(fold(str(kw)) in folded_text for kw in extra_reject if kw):
        return 0, "mot-clé exclu dans les préférences job étudiant", True
    if missing_required_cert(folded_text):
        return 0, "certification / diplôme métier manquant (CACES/CAP)", True
    if avail.get("exclude_sunday") and has_mandatory_sunday(folded_title, folded_text):
        return 0, "travail le dimanche requis (exclu par les disponibilités)", True
    if incompatible_job_contract(target_dict, folded_title, folded_text, avail=avail):
        return 0, "contrat ou horaires incompatibles avec les disponibilités", True
    if not matches_job_title(offer.title, job_categories=cats):
        return 0, "intitulé hors job étudiant ciblé", True
    max_weekly_hours = float(avail.get("max_weekly_hours") or 24)
    sanitized_text = strip_daily_hour_ranges(
        f"{folded_title} {folded_text} {folded_contract}".strip()
    )
    clean_part_time_text = NEGATED_PART_TIME_RE.sub(" ", sanitized_text)
    clean_schedule_text = NEGATED_SCHEDULE_DAY_RE.sub(" ", sanitized_text)
    has_compatible_hours = any(
        6.0 <= hrs <= max_weekly_hours for hrs in weekly_hours_matches(clean_part_time_text)
    )
    has_part_time_label = any(
        has_bounded_token(clean_part_time_text, sig) for sig in PART_TIME_LABELS
    )
    has_schedule_or_seasonal = any(
        has_bounded_token(clean_schedule_text, sig)
        for sig in (*SCHEDULE_HINT_SIGNALS, *HOLIDAY_SEASONAL_SIGNALS, "etudiant", "etudiante")
    )
    if has_compatible_hours or has_part_time_label or has_schedule_or_seasonal:
        return 25, "contrat job étudiant / saisonnier / temps partiel compatible", False
    return 15, "job éligible (horaires temps partiel / étudiant à confirmer)", False


def evaluate_student_job(
    offer: Any,
    *,
    freshness_fn: Callable[[Any], tuple[int, str]],
    cfg: CandidateProfileConfig | None = None,
) -> Score:
    """Evaluate a student job offer within active geographic radii."""
    profile = cfg if cfg is not None else get_profile()
    missions_part = str(offer.missions or "").strip()
    desc_part = str(offer.description or "").strip()
    if missions_part and desc_part and desc_part not in missions_part:
        missions_text = f"{missions_part} {desc_part}"
    else:
        missions_text = missions_part or desc_part
    full_text = " ".join(
        part for part in (offer.title, missions_text, offer.profile, offer.benefits) if part
    )
    folded_title = fold(offer.title)
    folded_text = fold(full_text)
    folded_contract = fold(offer.contract)

    (
        place_points,
        place_reason,
        rejected_place,
        loc_status,
        zone_name,
        dist,
    ) = evaluate_student_job_location(offer, cfg=profile)
    contract_points, contract_reason, rejected_contract = evaluate_student_job_contract(
        offer, full_text, folded_title, folded_text, folded_contract, cfg=profile
    )

    matched: list[str] = []
    skill_weight = 16 if not rejected_contract else 0
    for markers, label, weight in JOB_SKILL_GROUPS:
        if any(
            has_bounded_token(folded_text, m) if len(m) <= 4 else (m in folded_text)
            for m in markers
        ):
            skill_weight += weight
            if label not in matched:
                matched.append(label)
    skill_points = min(MAX_POINTS["compétences"], skill_weight)
    level_points = MAX_POINTS["niveau"]
    fresh_points, fresh_reason = freshness_fn(offer)

    parts = {
        "contrat": contract_points,
        "lieu": place_points,
        "compétences": skill_points,
        "niveau": level_points,
        "fraîcheur": fresh_points,
    }
    total = max(0, min(100, sum(parts.values())))
    if contract_points < 25 and not rejected_contract:
        total = min(total, 74)
    if loc_status == "unknown":
        total = min(total, 79)
    reasons = [item for item in (contract_reason, place_reason, fresh_reason) if item]
    reasons.extend(statutory_offer_notes(offer, campaign="job"))
    rejected = rejected_contract or rejected_place
    reject_reason = (
        contract_reason if rejected_contract else (place_reason if rejected_place else "")
    )
    if rejected:
        total = min(total, 20)

    return Score(
        value=total,
        parts=parts,
        reasons=reasons,
        gaps=[],
        matched=matched[:6],
        rejected=rejected,
        reject_reason=reject_reason,
        zone=zone_name,
        distance_km=dist,
        location_status=loc_status,
        min_score=profile.min_score,
    )
