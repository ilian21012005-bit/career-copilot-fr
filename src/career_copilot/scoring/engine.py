"""Core deterministic 5-block scoring engine for stage, alternance, and student jobs."""

from __future__ import annotations

from typing import Any

from career_copilot.geo.distance import locate_coordinates
from career_copilot.profile import DEFAULT_WEEKS, CandidateProfileConfig, get_profile
from career_copilot.profile.presets_access import get_presets_module
from career_copilot.scoring.legal_checks import statutory_offer_notes
from career_copilot.scoring.models import (
    IT_SOFT_KEEP_MARKERS,
    LEVEL_MARKERS,
    LEVEL_PENALTIES,
    MAX_POINTS,
    Score,
    campaign_of,
    has_alternance_marker,
    offer_blob,
)
from career_copilot.scoring.rules import (
    accepts_bac3,
    candidate_level_rank,
    deep_fit_flags,
    duration_verdict,
    exclusive_bac5_inge,
    mission_reject,
    parse_duration_range,
)
from career_copilot.scoring.skills_matcher import score_skills as score_skills
from career_copilot.scoring.student_job import evaluate_student_job
from career_copilot.scoring.text import fold, has


def score_freshness(offer: Any) -> tuple[int, str]:
    days = getattr(offer, "posted_days", None)
    if days is None:
        return 5, ""
    if days <= 3:
        return 10, "annonce très récente"
    if days <= 7:
        return 9, "annonce de la semaine"
    if days <= 14:
        return 7, ""
    if days <= 30:
        return 4, "annonce de plus de deux semaines"
    return 1, "annonce ancienne"


def score_contract(
    offer: Any,
    *,
    cfg: CandidateProfileConfig | None = None,
) -> tuple[int, str, bool]:
    profile = cfg if cfg is not None else get_profile()
    folded = fold(f"{offer.contract} {offer.title}")
    accepts_alt = "alternance" in profile.contracts
    accepts_stage = "stage" in profile.contracts
    is_alt = has_alternance_marker(folded)
    is_stage = (
        "stage" in folded
        or has(folded, "stagiaire")
        or has(folded, "intern")
        or has(folded, "internship")
    )

    if is_alt:
        if accepts_alt:
            return 25, "contrat d'alternance / apprentissage ciblé", False
        msg = (
            "ce n'est pas un stage (alternance ou apprentissage)"
            if accepts_stage
            else "alternance écartée (contrat alternance non sélectionné dans le profil)"
        )
        return 0, msg, True

    if any(has(folded, word) for word in ("cdi", "cdd", "interim", "freelance", "independant")):
        msg = "ce n'est pas un stage ni une alternance" if accepts_alt else "ce n'est pas un stage"
        return 0, msg, True

    if is_stage:
        if not accepts_stage:
            return 0, "stage écarté (contrat stage non sélectionné dans le profil)", True
        return 25, "stage confirmé", False

    if any(fold(word) in folded for word in profile.exclude_contracts):
        return 0, "type de contrat exclu par le profil", True

    return 10, "type de contrat imprécis dans l'annonce", False


def score_location(
    offer: Any,
    *,
    cfg: CandidateProfileConfig | None = None,
) -> tuple[int, str, bool, dict[str, Any]]:
    """Return `(points, reason, rejected, location_dict)`."""
    profile = cfg if cfg is not None else get_profile()
    location = locate_coordinates(
        getattr(offer, "latitude", None),
        getattr(offer, "longitude", None),
        profile.zones,
        default_radius_km=30.0,
        use_zone_radii=True,
    )
    where = getattr(offer, "location", None) or getattr(offer, "city", "") or "n/c"
    if location["status"] == "unknown":
        return 0, f"localisation à vérifier ({where})", False, location
    if location["status"] == "in_zone":
        return (
            15,
            f"dans la zone {location['zone']} ({location['distance_km']} km à vol d'oiseau)",
            False,
            location,
        )
    zone_count = len(profile.zones)
    out_prefix = (
        "hors des trois zones" if zone_count == 3 else f"hors des {zone_count} zones configurées"
    )
    return (
        0,
        f"{out_prefix} : {where}, le plus proche est {location['zone']} à {location['distance_km']} km",
        True,
        location,
    )


_IT_PRESET_IDS: frozenset[str] = frozenset({"it_infra_cyber", "software_data"})


def _effective_target_keywords(
    profile: CandidateProfileConfig,
    preset: Any,
) -> tuple[str, ...]:
    if preset.id == "general_custom":
        return tuple(
            dict.fromkeys(
                kw
                for kw in (
                    *profile.custom_stage_titles,
                    *profile.custom_stage_queries,
                    *sorted(profile.owned_skills),
                )
                if str(kw or "").strip()
            )
        )
    return tuple(dict.fromkeys((*preset.target_keywords, *profile.custom_stage_titles)))


def score_level(
    text: str,
    *,
    cfg: CandidateProfileConfig | None = None,
) -> tuple[int, int, list[str]]:
    profile = cfg if cfg is not None else get_profile()
    folded = fold(text)
    cand_rank = candidate_level_rank(profile)
    bac3_ok = accepts_bac3(folded)
    penalty = 0
    reasons: list[str] = []
    applied_labels: set[str] = set()
    for marker, cost, label in LEVEL_PENALTIES:
        m_fold = fold(marker)
        if m_fold not in folded or label in applied_labels:
            continue
        is_edu_level = any(word in label.lower() for word in LEVEL_MARKERS)
        if is_edu_level:
            if "doctorat" in m_fold and cand_rank >= 5:
                pass
            elif (
                cand_rank >= 5
                and "doctorat" not in m_fold
                or cand_rank == 4
                and m_fold in ("master", "ecole d'ingenieur", "école d'ingénieur")
                or bac3_ok
                and cand_rank >= 3
            ):
                continue
        penalty += cost
        applied_labels.add(label)
        reasons.append(label)
    if bac3_ok and cand_rank <= 3:
        reasons.append("Bac+3 accepté par l'annonce")
    elif cand_rank >= 4 and not penalty:
        reasons.append("Niveau Master / Bac+5 compatible")
    return max(0, MAX_POINTS["niveau"] - penalty // 4), penalty, reasons


def apply_fit_caps(
    total: int,
    *,
    offer: Any,
    missions_text: str,
    level_penalty: int,
    contract_points: int,
    rejected_contract: bool,
    duration_rejected: bool,
    location: dict[str, Any],
    preset: Any,
    reasons: list[str],
    skill_points: int = 0,
    has_owned_skill_match: bool = True,
    cfg: CandidateProfileConfig | None = None,
) -> int:
    """Apply level, duration, location, contract, and preset scope score caps."""
    profile = cfg if cfg is not None else get_profile()
    presets_mod = get_presets_module()
    blob_all = offer_blob(offer)
    cand_rank = candidate_level_rank(profile)
    soft_bac5 = cand_rank <= 3 and any(
        x in blob_all for x in ("bac+5", "bac +5", "bac+4/5", "master 2")
    )
    bac3_ok = accepts_bac3(blob_all) or cand_rank >= 4
    if exclusive_bac5_inge(blob_all, cfg=profile):
        ops = any(has(blob_all, k) for k in preset.operational_keep)
        if ops:
            total = min(total, 68)
            reasons.append(
                "Bac+5/ingé sans Bac+3 explicite mais mission opérationnelle ciblée : soft keep"
            )
        else:
            total = min(total, 45)
            reasons.append("Bac+5/ingé exclusif (score plafonné bas — candidature improbable)")
    elif (level_penalty >= 30 or soft_bac5) and not bac3_ok:
        total = min(total, 60)
        reasons.append("niveau Bac+5/Master possible : gardé en soft, score plafonné")
    elif level_penalty >= 15 and not bac3_ok:
        total = min(total, 79)
        reasons.append("niveau demandé au-dessus du Bac+3 (score plafonné)")

    if duration_rejected:
        total = min(total, 25)
        weeks = int((profile.candidate or {}).get("weeks") or DEFAULT_WEEKS)
        reasons.append(f"ÉCART NET — ne pas candidater sans accord écrit sur {weeks} semaines")

    if location["status"] == "unknown":
        total = min(total, 79)

    if contract_points < 25 and not rejected_contract:
        total = min(total, 79)
        reasons.append("contrat ciblé non confirmé : vérification nécessaire")

    focus_text = " ".join(part for part in (offer.title, missions_text) if part)
    effective_targets = _effective_target_keywords(profile, preset)
    if effective_targets and not any(has(focus_text, keyword) for keyword in effective_targets):
        cap = 35 if skill_points < 10 else 55
        total = min(total, cap)
        reasons.append(f"poste hors périmètre reconnu ({preset.label})")
    elif effective_targets:
        title_str = str(offer.title or "")
        it_generics = (
            ("informatique", "systeme d'information", "systemes d'information")
            if preset.id in _IT_PRESET_IDS
            else ()
        )
        title_in_scope = (
            any(has(title_str, kw) for kw in effective_targets)
            or any(has(title_str, kw) for kw in preset.stage_must)
            or any(has(title_str, sk) for sk in profile.skills_weights)
            or any(has(title_str, generic) for generic in it_generics)
        )
        if not title_in_scope:
            if not has_owned_skill_match:
                total = min(total, 40)
                reasons.append(
                    "intitulé éloigné du domaine visé et aucune compétence de votre profil retrouvée (plafond bas)"
                )
            else:
                total = min(total, 62)
                reasons.append("intitulé éloigné du domaine visé (vérification recommandée)")

    keep_markers = (
        IT_SOFT_KEEP_MARKERS
        if preset.id == presets_mod.DEFAULT_PRESET_ID
        else preset.operational_keep
    )
    if any(has(blob_all, m) for m in preset.off_target_soft) and not any(
        has(blob_all, k) for k in keep_markers
    ):
        total = min(total, 58)
        reasons.append("mission éloignée du cœur métier visé (plafond soft)")
    return total


def evaluate(offer: Any, *, cfg: CandidateProfileConfig | None = None) -> Score:
    """Compute a transparent 0-100 Score with reasons, gaps, and rejection flags."""
    profile = cfg if cfg is not None else get_profile()
    preset = profile.preset
    campaign = campaign_of(offer, cfg=profile)
    if campaign == "job":
        return evaluate_student_job(offer, freshness_fn=score_freshness, cfg=profile)

    missions_part = str(offer.missions or "").strip()
    desc_part = str(offer.description or "").strip()
    if missions_part and desc_part and desc_part not in missions_part:
        missions_text = f"{missions_part} {desc_part}"
    else:
        missions_text = missions_part or desc_part
    text = " ".join(
        part for part in (offer.title, missions_text, offer.profile, offer.benefits) if part
    )
    contract_points, contract_reason, rejected_contract = score_contract(offer, cfg=profile)
    place_points, place_reason, rejected_place, location = score_location(offer, cfg=profile)
    skill_points, matched, gaps, skill_reason = score_skills(text, cfg=profile)
    level_text = " ".join(
        part for part in (offer.title, offer.profile, missions_text, offer.description) if part
    )
    level_points, level_penalty, level_reasons = score_level(level_text, cfg=profile)
    fresh_points, fresh_reason = score_freshness(offer)

    parts = {
        "contrat": contract_points,
        "lieu": place_points,
        "compétences": skill_points,
        "niveau": level_points,
        "fraîcheur": fresh_points,
    }
    total = max(0, min(100, sum(parts.values())))
    reasons = [item for item in (contract_reason, place_reason, skill_reason, fresh_reason) if item]
    reasons.extend(level_reasons)

    dur_lo: int | None = None
    dur_hi: int | None = None
    if campaign == "stage":
        duration_rejected, duration_reason, duration_notes = duration_verdict(offer, cfg=profile)
        reasons.extend(duration_notes)
        dur_lo, dur_hi, _ = parse_duration_range(str(offer.title or ""))
        if dur_lo is None:
            dur_lo, dur_hi, _ = parse_duration_range(
                f"{offer.description} {offer.missions} {offer.profile} {offer.benefits}"
            )
    else:
        duration_rejected, duration_reason = False, ""

    reasons.extend(
        statutory_offer_notes(
            offer,
            campaign=campaign,
            duration_lo_weeks=dur_lo,
            duration_hi_weeks=dur_hi,
        )
    )
    reasons.extend(deep_fit_flags(offer, cfg=profile))
    mission_rejected, mission_reason = mission_reject(offer, cfg=profile)
    if mission_reason:
        reasons.append(mission_reason)

    total = apply_fit_caps(
        total,
        offer=offer,
        missions_text=missions_text,
        level_penalty=level_penalty,
        contract_points=contract_points,
        rejected_contract=rejected_contract,
        duration_rejected=duration_rejected,
        location=location,
        preset=preset,
        reasons=reasons,
        skill_points=skill_points,
        has_owned_skill_match=(not profile.owned_skills) or (len(matched) > len(gaps)),
        cfg=profile,
    )

    blob_all = offer_blob(offer)
    effective_targets = _effective_target_keywords(profile, preset)
    out_of_scope_rejected = (
        skill_points == 0
        and bool(effective_targets or preset.stage_must or preset.operational_keep)
        and not any(
            has(blob_all, kw)
            for kw in (*effective_targets, *preset.stage_must, *preset.operational_keep)
        )
        and not any(has(blob_all, sk) for sk in profile.owned_skills)
    )
    out_of_scope_reason = (
        f"poste hors périmètre reconnu ({preset.label})" if out_of_scope_rejected else ""
    )
    if out_of_scope_rejected and out_of_scope_reason not in reasons:
        reasons.append(out_of_scope_reason)

    rejected = (
        rejected_contract
        or rejected_place
        or duration_rejected
        or mission_rejected
        or out_of_scope_rejected
    )
    reject_reason = (
        contract_reason
        if rejected_contract
        else place_reason
        if rejected_place
        else duration_reason
        if duration_rejected
        else mission_reason
        if mission_rejected
        else out_of_scope_reason
        if out_of_scope_rejected
        else ""
    )
    if rejected:
        total = min(total, 20)

    return Score(
        value=total,
        parts=parts,
        reasons=reasons,
        gaps=gaps,
        matched=matched,
        rejected=rejected,
        reject_reason=reject_reason,
        zone=location["zone"],
        distance_km=location["distance_km"],
        location_status=location["status"],
        min_score=profile.min_score,
    )
