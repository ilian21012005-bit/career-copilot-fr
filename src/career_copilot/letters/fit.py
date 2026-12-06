"""Deterministic A-F offer fit scoring and fact-grounded profile paragraphs."""

from __future__ import annotations

import re

from career_copilot.letters.formatting import is_candidate_bac3_or_less
from career_copilot.letters.text_utils import (
    FACT_STOPWORDS,
    fold,
    french,
    has_word,
    is_alternance_text,
    join_fr,
    pretty_skill,
)
from career_copilot.profile import CandidateProfileConfig


def skill_owned(kw_folded: str, owned_folded: set[str]) -> bool:
    if not owned_folded:
        return True
    if kw_folded in owned_folded:
        return True
    return any(len(sk) >= 3 and (kw_folded in sk or sk in kw_folded) for sk in owned_folded)


def compute_fit_gaps(folded_offer: str, cfg: CandidateProfileConfig, campaign: str) -> list[str]:
    gaps: list[str] = []
    cand_level = str(cfg.candidate.get("level") or "Bac+3").strip()
    if is_candidate_bac3_or_less(cfg):
        if "bac+5" in folded_offer or "bac +5" in folded_offer:
            gaps.append(f"Niveau Bac+5 demandé (profil {cand_level})")
        if "master" in folded_offer:
            gaps.append(f"Niveau Master demandé (profil {cand_level})")
    if (
        "alternance" in folded_offer
        and campaign != "alternance"
        and "alternance" not in cfg.contracts
    ):
        weeks = cfg.candidate.get("weeks") or 16
        gaps.append(f"Offre formulée en alternance (cible stage {weeks} sem.)")
    if any(
        marker in folded_offer
        for marker in (
            "5 ans d'experience",
            "5 ans d’experience",
            "3 ans d'experience",
            "3 ans d’experience",
        )
    ):
        gaps.append("Expérience senior demandée")
    return gaps


def compute_offer_fit(
    cfg: CandidateProfileConfig,
    title: str,
    source_text: str,
    *,
    stage: bool = True,
    campaign: str | None = None,
) -> dict[str, object]:
    """Deterministic A-F profile/offer fit grid (zero invented skills)."""
    resolved = campaign or (
        "job" if not stage else ("alternance" if is_alternance_text(title) else "stage")
    )
    if resolved == "job" or not stage:
        jp = cfg.job_profile or {}
        ctx = str(jp.get("retail_context") or "en commerce et relation client").strip()
        tasks = [str(t) for t in (jp.get("confirmed_tasks") or [])[:2] if str(t).strip()]
        detail = f" ({', '.join(tasks)})" if tasks else ""
        return {
            "grade": "B",
            "score": 70,
            "matched": [f"Relation client & polyvalence {ctx}{detail}".strip()],
            "gaps": [],
        }

    folded = fold(f"{title}\n{source_text}")
    owned_folded = {fold(skill) for skill in cfg.owned_skills}
    matched: list[str] = []
    matched_count = 0
    for _group_key, keywords, group_label in cfg.preset.fit_groups:
        folded_kws = tuple(fold(kw) for kw in keywords)
        if any(kw in folded for kw in folded_kws) and any(
            skill_owned(kw, owned_folded) for kw in folded_kws
        ):
            matched_count += 1
            if group_label not in matched:
                matched.append(group_label)

    if not matched and owned_folded:
        direct = sorted(
            (skill for skill in cfg.owned_skills if has_word(folded, skill)),
            key=lambda s: (-cfg.skills_weights.get(s, 1), s),
        )
        if direct:
            matched_count = min(3, len(direct))
            matched.append(f"Compétences : {', '.join(direct[:4])}")

    gaps = compute_fit_gaps(folded, cfg, resolved)
    ratio = 55 if matched_count == 0 else min(95, 50 + matched_count * 12)
    score = max(15, ratio - 18 * len(gaps))
    grade = (
        "A"
        if score >= 82
        else "B"
        if score >= 68
        else "C"
        if score >= 52
        else "D"
        if score >= 36
        else "F"
    )
    return {"grade": grade, "score": score, "matched": matched[:5], "gaps": gaps[:4]}


def relevance_score(blob: str, folded_offer: str, offer_tokens: set[str]) -> int:
    folded_blob = fold(blob)
    words = {
        word for word in re.findall(r"[a-z0-9+#.-]{3,}", folded_blob) if word not in FACT_STOPWORDS
    }
    score = sum(2 for word in words if word in offer_tokens)
    score += sum(1 for word in words if len(word) >= 4 and word in folded_offer)
    return score


def _clause_lower(text: str) -> str:
    clean = str(text or "").strip().rstrip(".")
    if not clean:
        return ""
    first_tok = clean.split()[0]
    if len(first_tok) >= 2 and first_tok.isupper():
        return clean
    return clean[0].lower() + clean[1:]


def _strip_parens(text: str) -> str:
    cleaned = re.sub(r"\s*\([^)]*\)", "", str(text or "")).strip()
    return cleaned or str(text or "").strip()


def _extract_item_themes(
    cfg: CandidateProfileConfig,
    tags: list[str] | tuple[str, ...],
    text_blob: str,
    folded_offer: str,
    *,
    limit: int = 4,
) -> list[str]:
    folded_blob = fold(text_blob)
    candidates: list[tuple[int, str]] = []
    for sk in cfg.owned_skills:
        if has_word(folded_blob, sk):
            in_offer = 1 if has_word(folded_offer, sk) else 0
            candidates.append(
                (in_offer * 10 + int(cfg.skills_weights.get(sk, 1)), pretty_skill(sk))
            )
    for raw_tag in tags or ():
        pretty = pretty_skill(str(raw_tag or ""))
        if pretty:
            in_offer = 1 if has_word(folded_offer, pretty) else 0
            candidates.append((in_offer * 10 + 1, pretty))
    candidates.sort(key=lambda item: (-item[0], item[1]))
    themes: list[str] = []
    seen: set[str] = set()
    for _score, label in candidates:
        key = fold(label)
        if key and key not in seen:
            seen.add(key)
            themes.append(label)
        if len(themes) >= limit:
            break
    return themes


def render_experiences_and_projects(
    cfg: CandidateProfileConfig,
    folded_offer: str,
    offer_tokens: set[str],
) -> list[str]:
    parts: list[str] = []
    ranked_exps = sorted(
        enumerate(cfg.experiences),
        key=lambda item: (
            -relevance_score(
                " ".join(
                    [
                        str(item[1].get("role") or ""),
                        str(item[1].get("company") or ""),
                        " ".join(item[1].get("tags") or ()),
                        " ".join(item[1].get("bullets") or ()),
                    ]
                ),
                folded_offer,
                offer_tokens,
            ),
            item[0],
        ),
    )
    if ranked_exps:
        _idx, exp = ranked_exps[0]
        role = _strip_parens(str(exp.get("role") or ""))
        comp = _strip_parens(str(exp.get("company") or ""))
        exp_blob = " ".join(
            [str(exp.get("role") or ""), *(str(b) for b in (exp.get("bullets") or ()))]
        )
        themes = _extract_item_themes(cfg, exp.get("tags") or (), exp_blob, folded_offer)
        where = (
            f"Mon expérience de {role} chez {comp}"
            if role and comp
            else f"Mon expérience ({role or comp})"
            if (role or comp)
            else "Une précédente expérience"
        )
        if themes:
            parts.append(f"{where} m’a permis d’intervenir concrètement sur {join_fr(themes)}.")
        else:
            parts.append(
                f"{where} m’a apporté une première pratique concrète en environnement professionnel."
            )

    ranked_projs = sorted(
        enumerate(cfg.projects),
        key=lambda item: (
            -relevance_score(
                " ".join(
                    [
                        str(item[1].get("name") or ""),
                        str(item[1].get("summary") or ""),
                        " ".join(item[1].get("tags") or ()),
                    ]
                ),
                folded_offer,
                offer_tokens,
            ),
            item[0],
        ),
    )
    if ranked_projs:
        _idx, proj = ranked_projs[0]
        name = _strip_parens(str(proj.get("name") or ""))
        proj_blob = f"{proj.get('name') or ''} {proj.get('summary') or ''}"
        themes = _extract_item_themes(cfg, proj.get("tags") or (), proj_blob, folded_offer)
        if name and themes:
            parts.append(
                f"J’ai également réalisé le projet « {name} » autour de {join_fr(themes)}."
            )
        elif name:
            parts.append(f"J’ai également mené le projet « {name} ».")
    return parts


def select_relevant_facts(
    facts: tuple[str, ...],
    folded_offer: str,
    offer_tokens: set[str],
    limit: int = 3,
) -> list[str]:
    ranked = sorted(
        enumerate(facts),
        key=lambda item: (-relevance_score(item[1], folded_offer, offer_tokens), item[0]),
    )
    selected: list[str] = []
    for _idx, raw_fact in ranked[:limit]:
        cleaned = french(str(raw_fact).strip())
        if not cleaned:
            continue
        if not cleaned.endswith((".", "!", "?")):
            cleaned += "."
        selected.append(cleaned[0].upper() + cleaned[1:])
    return selected


def stage_profile(cfg: CandidateProfileConfig, source: str) -> str:
    folded = fold(source)
    offer_tokens = {
        word for word in re.findall(r"[a-z0-9+#.-]{3,}", folded) if word not in FACT_STOPWORDS
    }
    parts: list[str] = []

    if cfg.experiences or cfg.projects:
        parts.extend(render_experiences_and_projects(cfg, folded, offer_tokens))
    elif cfg.facts:
        parts.extend(select_relevant_facts(cfg.facts, folded, offer_tokens, limit=3))
    else:
        from career_copilot.letters.formatting import safe_preset_label

        domain_label = safe_preset_label(cfg)
        formation_prefix = (
            f"Ma formation orientée {domain_label}" if domain_label else "Ma formation"
        )
        common_skills = sorted(
            (skill for skill in cfg.owned_skills if has_word(folded, skill)),
            key=lambda s: (-cfg.skills_weights.get(s, 1), s),
        )
        if common_skills:
            parts.append(
                f"{formation_prefix} m’a permis de pratiquer "
                f"{join_fr(common_skills[:5])}, compétences que je souhaite mobiliser concrètement au sein de votre équipe."
            )
        else:
            core_owned = [skill for skill in cfg.preset.core_skills if skill in cfg.owned_skills][
                :4
            ]
            skills_hint = f" ({join_fr(core_owned)})" if core_owned else ""
            parts.append(
                f"{formation_prefix} m’apporte des bases solides{skills_hint} "
                "que je souhaite mettre en pratique avec rigueur au sein de votre équipe."
            )

    if is_candidate_bac3_or_less(cfg) and any(
        word in folded
        for word in (
            "bac +5",
            "bac+5",
            "bac+4/5",
            "master",
            "ecole d'ingenieur",
            "ecole d ingenieur",
        )
    ):
        cand_level = str(cfg.candidate.get("level") or "Bac+3").strip()
        parts.append(
            f"Je candidate depuis un cursus {cand_level} (et non un Bac+5), en toute transparence "
            "sur mon niveau actuel et avec l’envie de monter rapidement en compétence."
        )
    if "habilitation" in folded or "secret de la defense" in folded:
        parts.append(
            "Si une habilitation est nécessaire pour ce poste, je suivrai la procédure prévue."
        )
    return " ".join(parts)
