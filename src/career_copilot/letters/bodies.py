"""Letter body generators and explicit typed render context."""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from career_copilot.cv.routing import job_terrain_score
from career_copilot.letters.extraction import (
    job_tasks,
    mission_sentence,
    missions,
    objective,
    usable_goal,
)
from career_copilot.letters.fit import stage_profile
from career_copilot.letters.formatting import (
    _clean_subject_title,
    education_intro,
    format_date_fr,
    gender_forms,
    job_availability_paragraph,
    letter_salutation_and_signoff,
    mobility_closing,
)
from career_copilot.letters.text_utils import fold, join_fr
from career_copilot.profile import CandidateProfileConfig


@dataclass(frozen=True)
class LetterRenderContext:
    """Explicit typed callbacks passed to AI letter composers."""

    _candidate_name: Callable[[CandidateProfileConfig | None], str]
    _dateline: Callable[[CandidateProfileConfig | None], str]
    _header_line: Callable[[CandidateProfileConfig | None], str]
    _subject_for: Callable[[str, str, str], str]
    _format_date_fr: Callable[[Any], str]
    _job_availability_text: Callable[[CandidateProfileConfig], str]


def stage_body(
    cfg: CandidateProfileConfig,
    cand_name: str,
    company: str,
    place: str,
    short: str,
    lines_list: list[str],
    source: str,
    mission_items: list[str] | None = None,
    *,
    campaign: str = "stage",
) -> str:
    cand = cfg.candidate
    edu_intro = education_intro(cfg)
    start_fr = format_date_fr(cand.get("start"))
    end_fr = format_date_fr(cand.get("end"))
    weeks = cand.get("weeks")
    doc_prefs = getattr(cfg, "document_prefs", None) or {}
    start_mode = str(doc_prefs.get("letter_start_mode") or "dates")
    salutation, signoff = letter_salutation_and_signoff(cfg)

    clean_short = _clean_subject_title(short)
    if campaign == "alternance":
        rhythm = str(cand.get("alternance_rhythm") or "").strip()
        rhythm_part = f" ({rhythm})" if rhythm else ""
        if start_mode == "immediate":
            when_part = " dès maintenant"
        elif start_mode == "flexible":
            when_part = " selon votre calendrier"
        else:
            when_part = f" à compter du {start_fr}" if start_fr else ""
        opening = (
            f"{edu_intro}, je vous propose ma candidature en alternance{when_part}{rhythm_part} "
            f"pour le poste « {clean_short} » chez {company}{place}."
        )
    else:
        period_bits: list[str] = []
        if start_mode == "immediate":
            period_bits.append("disponible dès maintenant")
        elif start_mode == "flexible":
            period_bits.append("selon votre calendrier")
        elif start_fr and end_fr:
            period_bits.append(f"du {start_fr} au {end_fr}")
        if weeks:
            period_bits.append(f"({weeks} semaines)")
        period_txt = (" " + " ".join(period_bits)) if period_bits else ""
        opening = (
            f"{edu_intro}, je souhaite rejoindre {company}{place} dans le cadre d’un stage{period_txt} "
            f"sur le poste « {clean_short} »."
        )

    goal = usable_goal(objective(lines_list))
    resolved_missions = mission_items or missions(lines_list)
    profile_para = stage_profile(cfg, source)
    if goal and profile_para:
        middle = f"{goal}\n\n{profile_para} {mission_sentence(resolved_missions)}"
    else:
        middle = "\n\n".join(
            part for part in (profile_para, mission_sentence(resolved_missions)) if part
        )
    closing = mobility_closing(cfg)
    return f"{salutation}\n\n{opening}\n\n{middle}\n\n{closing}\n\n{signoff}\n\n{cand_name}"


def _task_confirmed(task_label: str, confirmed_folded: set[str]) -> bool:
    tf = fold(task_label)
    if tf in confirmed_folded:
        return True
    core = tf
    for prefix in ("la ", "le ", "les ", "l'", "l’"):
        if core.startswith(prefix):
            core = core.removeprefix(prefix).strip()
            break
    return bool(len(core) >= 4 and any(core in ct for ct in confirmed_folded))


def job_body(
    cfg: CandidateProfileConfig,
    cand_name: str,
    company: str,
    place: str,
    short: str,
    source: str,
) -> str:
    cand = cfg.candidate
    gf = gender_forms(cfg)
    salutation, signoff = letter_salutation_and_signoff(cfg)
    jp = cfg.job_profile or {}
    confirmed_folded = {fold(t) for t in (jp.get("confirmed_tasks") or []) if str(t).strip()}
    if not confirmed_folded:
        evidence_blob = " ".join(
            [
                *cfg.facts,
                *(
                    f"{exp.get('role', '')} {exp.get('company', '')} {' '.join(exp.get('bullets') or ())}"
                    for exp in cfg.experiences
                ),
            ]
        )
        for task in job_tasks(evidence_blob):
            confirmed_folded.add(fold(task))
    retail_ctx = str(jp.get("retail_context") or "en commerce et relation client").strip()
    tasks = job_tasks(source)
    task_sentence = ""
    if tasks:
        known = [task for task in tasks if _task_confirmed(task, confirmed_folded)]
        to_learn = [task for task in tasks if not _task_confirmed(task, confirmed_folded)]
        parts: list[str] = []
        if known:
            ctx_suffix = f" {retail_ctx}" if retail_ctx else ""
            if to_learn:
                parts.append(
                    f"Déjà familier avec {join_fr(known)}{ctx_suffix}, je suis également "
                    f"{gf['pret']} à prendre en main {join_fr(to_learn)} dans le respect de vos consignes."
                )
            else:
                parts.append(f"J’ai déjà pratiqué {join_fr(known)}{ctx_suffix}.")
        elif to_learn:
            parts.append(
                f"{gf['rigoureux']} et adaptable, je suis {gf['pret']} à assurer "
                f"{join_fr(to_learn)} dans le respect de vos procédures."
            )
        task_sentence = " " + " ".join(parts)

    level = str(cand.get("level") or "").strip()
    school = str(cand.get("school") or "").strip()
    if level and school:
        student_intro = f"{gf['etudiant']} en {level} à {school}"
    elif level:
        student_intro = f"{gf['etudiant']} en {level}"
    else:
        student_intro = f"{gf['etudiant']} dans l’enseignement supérieur"

    summary_lines = [
        str(sentence).strip()
        for sentence in (jp.get("summary_sentences") or [])
        if str(sentence).strip()
    ]
    if not summary_lines:
        exp_pool = [
            exp
            for exp in (cfg.experiences or ())
            if isinstance(exp, dict) and job_terrain_score(exp) > 0
        ]
        if not exp_pool and getattr(cfg, "preset_id", "") == "student_job_only":
            exp_pool = [exp for exp in (cfg.experiences or ()) if isinstance(exp, dict)]
        exp_snippets: list[str] = []
        for exp in exp_pool[:2]:
            if exp.get("role") or exp.get("company"):
                raw_role = str(exp.get("role") or "").strip()
                raw_comp = str(exp.get("company") or "").strip()
                role = re.sub(r"\s*\([^)]*\)", "", raw_role).strip() or raw_role
                clean_comp = re.sub(r"\s*\([^)]*\)", "", raw_comp).strip() or raw_comp
                if role and clean_comp:
                    exp_snippets.append(f"{role} ({clean_comp})")
                else:
                    exp_snippets.append(role or clean_comp)
        if exp_snippets:
            summary_lines.append(
                f"Mes expériences précédentes — {join_fr(exp_snippets)} — m’ont {gf['habitue']} "
                "au travail en équipe, au sens du service et à la ponctualité."
            )
    experience_para = " ".join(summary_lines) or (
        f"{gf['serieux']}, {gf['ponctuel']} et {gf['organise']}, je souhaite m’investir pleinement dans les missions "
        "confiées au sein de votre équipe."
    )
    dispo_para = job_availability_paragraph(cfg)
    clean_short = _clean_subject_title(short)

    return (
        f"{salutation}\n\n"
        f"{student_intro}, je vous propose ma candidature pour le poste « {clean_short} » "
        f"chez {company}{place}.{task_sentence}\n\n"
        f"{experience_para}\n\n"
        f"{dispo_para}\n\n"
        f"{signoff}\n\n"
        f"{cand_name}"
    )
