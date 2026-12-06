"""Specificity-aware deterministic skill matching for offer scoring."""

from __future__ import annotations

from career_copilot.profile import CandidateProfileConfig, get_profile
from career_copilot.scoring.models import MAX_POINTS
from career_copilot.scoring.text import fold, has

_CUSTOM_OWNED_SKILL_WEIGHT = 6
_CUSTOM_TITLE_MATCH_WEIGHT = 12
_OWNED_SKILL_MULTIPLIER = 1.15
_GAP_SKILL_MULTIPLIER = 0.55

# Generic/transverse words that must NOT inflate scores or unlock scope when unowned
TRANSVERSE_SKILLS: frozenset[str] = frozenset(
    {
        "anglais",
        "communication",
        "gestion de projet",
        "validation",
        "recrutement",
        "reporting",
        "rigueur",
        "ponctualite",
        "travail en equipe",
        "excel",
        "powerpoint",
    }
)


def _collect_extra_matches(
    text: str,
    candidates: tuple[str, ...],
    *,
    preset_folded: set[str],
    seen: set[str],
    weight: float,
    matched: list[str],
    matched_weights: dict[str, float],
) -> tuple[float, int]:
    added_weight = 0.0
    added_hits = 0
    for term in candidates:
        term_f = fold(term)
        if not term_f or term_f in preset_folded or term_f in seen:
            continue
        seen.add(term_f)
        if has(text, term):
            matched.append(term)
            contrib = weight * _OWNED_SKILL_MULTIPLIER
            matched_weights[term] = contrib
            added_weight += contrib
            added_hits += 1
    return added_weight, added_hits


def score_skills(
    text: str,
    *,
    cfg: CandidateProfileConfig | None = None,
) -> tuple[int, list[str], list[str], str]:
    """Score skill overlap while preventing unowned generic boilerplate from inflating scores."""
    profile = cfg if cfg is not None else get_profile()
    owned = {fold(item) for item in profile.owned_skills if str(item or "").strip()}
    preset_folded = {fold(skill) for skill in profile.skills_weights}
    matched: list[str] = []
    matched_weights: dict[str, float] = {}
    effective_weight = 0.0
    owned_hits = 0

    for skill, points in profile.skills_weights.items():
        if not has(text, skill):
            continue
        sk_f = fold(skill)
        is_owned = sk_f in owned
        if owned and not is_owned and sk_f in TRANSVERSE_SKILLS:
            continue
        matched.append(skill)
        mult = (_OWNED_SKILL_MULTIPLIER if is_owned else _GAP_SKILL_MULTIPLIER) if owned else 1.0
        if owned and is_owned:
            owned_hits += 1
        contrib = float(points) * mult
        matched_weights[skill] = contrib
        effective_weight += contrib

    seen_extra: set[str] = set()
    w1, h1 = _collect_extra_matches(
        text,
        tuple(sorted(profile.owned_skills)),
        preset_folded=preset_folded,
        seen=seen_extra,
        weight=float(_CUSTOM_OWNED_SKILL_WEIGHT),
        matched=matched,
        matched_weights=matched_weights,
    )
    effective_weight += w1
    owned_hits += h1

    if profile.preset_id == "general_custom":
        w2, h2 = _collect_extra_matches(
            text,
            tuple(profile.custom_stage_titles),
            preset_folded=preset_folded,
            seen=seen_extra,
            weight=float(_CUSTOM_TITLE_MATCH_WEIGHT),
            matched=matched,
            matched_weights=matched_weights,
        )
        effective_weight += w2
        owned_hits += h2

    matched.sort(key=lambda skill: -matched_weights.get(skill, 0.0))
    if effective_weight <= 0.0:
        return 0, [], [], "aucune compétence du profil reconnue dans l'annonce"
    denom = 40.0
    if profile.preset_id == "general_custom" and not profile.skills_weights:
        declared = max(1, len(owned) + len(profile.custom_stage_titles))
        denom = min(40.0, max(16.0, declared * 8.0))
    points = min(
        MAX_POINTS["compétences"], round(MAX_POINTS["compétences"] * effective_weight / denom)
    )
    custom_titles_f = {fold(t) for t in profile.custom_stage_titles if str(t or "").strip()}
    gaps = [
        skill
        for skill in matched
        if fold(skill) not in owned and fold(skill) not in custom_titles_f
    ]
    if owned and owned_hits == 0:
        reason = (
            "compétences du domaine détectées, mais aucune compétence de votre profil retrouvée"
        )
    elif owned or custom_titles_f:
        reason = f"{owned_hits}/{len(matched)} compétence(s) de votre profil retrouvée(s)"
    else:
        reason = f"{len(matched)} compétence(s) du profil retrouvée(s)"
    return points, matched, gaps, reason
