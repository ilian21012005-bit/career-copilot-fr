"""Skills & education builders for ATS 1-page CV payloads (no duplication, zero IT bleed)."""

from __future__ import annotations

import html
import re
from typing import Any

from career_copilot.cv.sections import filter_skill_block_items, pretty_skill
from career_copilot.cv.tracks import fold_text


def _strip_markup(text: object) -> str:
    raw = html.unescape(str(text or ""))
    clean = re.sub(r"<[^>]+>", " ", raw)
    return re.sub(r"\s+", " ", clean).strip()


def _cap_first(text: str) -> str:
    clean = str(text or "").strip()
    return (clean[0].upper() + clean[1:]) if clean else ""


def _format_skill_item(raw: str) -> str:
    clean = str(raw or "").strip()
    if not clean:
        return ""
    if len(clean) <= 24 and not any(ch in clean for ch in ("(", ")")):
        return pretty_skill(clean)
    return _cap_first(clean)


def _dedup_items(items: list[str], seen_display: set[str]) -> list[str]:
    out: list[str] = []
    for raw in items:
        formatted = _format_skill_item(raw)
        key = fold_text(formatted)
        if formatted and key and key not in seen_display:
            seen_display.add(key)
            out.append(formatted)
    return out


_SOFT_EXCLUDE_FOLDED = frozenset(
    {"rigueur", "ponctualite", "travail en equipe", "autonomie", "adaptabilite"}
)
_LANG_EXCLUDE_FOLDED = frozenset({"anglais", "francais", "français"})
_OFFICE_TRANSFERABLE_FOLDED = frozenset(
    {"bureautique", "pack office", "excel", "word", "libreoffice"}
)
_SKILL_SYNONYM_GROUPS: tuple[frozenset[str], ...] = (
    frozenset({"devops", "devsecops"}),
    frozenset({"cyber", "cybersecurite"}),
    frozenset({"reseau", "reseaux"}),
    frozenset({"systeme", "systemes", "administration systeme", "sysadmin"}),
)


def _skill_already_covered(raw_skill: str, covered_tokens: set[str], rendered_blob: str) -> bool:
    sk = fold_text(raw_skill)
    if not sk:
        return True
    if sk in covered_tokens:
        return True
    if re.search(rf"(?<![a-z0-9]){re.escape(sk)}(?![a-z0-9])", rendered_blob):
        return True
    for group in _SKILL_SYNONYM_GROUPS:
        if sk in group and any(
            alt in covered_tokens
            or re.search(rf"(?<![a-z0-9]){re.escape(alt)}(?![a-z0-9])", rendered_blob)
            for alt in group
        ):
            return True
    return False


def _extract_lang_row(cfg: Any, title_clean: str, body_clean: str) -> dict[str, Any]:
    custom_lang = str(
        cfg.candidate.get("languages")
        or cfg.form_answers.get("Langues")
        or cfg.form_answers.get("langues")
        or ""
    ).strip()
    lang_text = custom_lang or body_clean
    items = [tok.strip() for tok in re.split(r"[·,;]", lang_text) if tok.strip()]
    return {"category": title_clean, "items": items or [lang_text]}


def _build_qualities_row(cfg: Any, preset_soft_items: list[str]) -> dict[str, Any] | None:
    doc_prefs = getattr(cfg, "document_prefs", None) or {}
    if not doc_prefs.get("cv_show_qualities", True):
        return None
    custom_qualities = [
        str(q).strip() for q in (doc_prefs.get("cv_qualities") or ()) if str(q).strip()
    ]
    default_qualities = preset_soft_items or [
        "Autonomie",
        "Rigueur",
        "Documentation claire",
        "Travail en équipe",
        "Adaptabilité",
    ]
    qual_items = [_cap_first(q) for q in (custom_qualities or default_qualities) if q.strip()]
    seen_q: set[str] = set()
    unique_q: list[str] = []
    for q in qual_items:
        kf = fold_text(q)
        if kf and kf not in seen_q:
            seen_q.add(kf)
            unique_q.append(q)
    return {"category": "Qualités", "items": unique_q} if unique_q else None


def _build_job_non_it_skills(
    cfg: Any,
    preset: Any,
    *,
    lang_row: dict[str, Any] | None,
    qualities_row: dict[str, Any] | None,
) -> list[dict[str, Any]]:
    """Build grounded terrain/transferable skill rows for non-IT student jobs without IT bleed."""
    seen_display: set[str] = set()
    rows: list[dict[str, Any]] = []

    job_profile = getattr(cfg, "job_profile", None) or {}
    confirmed = [
        str(t).strip() for t in (job_profile.get("confirmed_tasks") or ()) if str(t).strip()
    ]
    if confirmed:
        terrain_items = _dedup_items(confirmed, seen_display)
        if terrain_items:
            rows.append({"category": "Compétences terrain", "items": terrain_items})

    allowed_non_it = set(_OFFICE_TRANSFERABLE_FOLDED)
    if getattr(preset, "id", "") == "student_job_only":
        for raw_kw in (*preset.skills_weights.keys(), *preset.default_owned):
            fk = fold_text(raw_kw)
            if fk and fk not in _SOFT_EXCLUDE_FOLDED and fk not in _LANG_EXCLUDE_FOLDED:
                allowed_non_it.add(fk)

    transferable = [
        s
        for s in cfg.owned_skills
        if fold_text(s) in allowed_non_it and fold_text(s) not in seen_display
    ]
    if transferable:
        op_items = _dedup_items(transferable, seen_display)
        if op_items:
            rows.append({"category": "Compétences opérationnelles", "items": op_items})

    if not rows:
        transversal = [
            "Accueil et communication claire",
            "Organisation et respect des consignes",
            "Polyvalence et travail en équipe",
            "Aisance outils numériques et bureautiques"
            if cfg.owned_skills
            else "Gestion du temps et ponctualité",
        ]
        rows.append({"category": "Compétences transversales", "items": transversal})

    if lang_row is not None:
        rows.append(lang_row)
    if qualities_row is not None:
        rows.append(qualities_row)
    return rows


def build_skills_rows(
    cfg: Any,
    preset: Any,
    tr: Any,
    *,
    density: str,
    cv_mode: str,
) -> list[dict[str, Any]]:
    """Build deduplicated, well-cased skill rows isolated cleanly by CV track mode."""
    blocks = preset.default_skill_blocks
    order = [k for k in tr.skill_order if k in blocks] or list(blocks.keys())
    owned_folded = {fold_text(s) for s in cfg.owned_skills if str(s).strip()}
    known_folded = {
        fold_text(s)
        for s in (*preset.skills_weights.keys(), *preset.default_owned, *cfg.owned_skills)
        if fold_text(s)
    }
    covered_owned: set[str] = set()
    seen_display: set[str] = set()
    rows: list[dict[str, Any]] = []
    lang_row: dict[str, Any] | None = None
    preset_soft_items: list[str] = []

    for key in order:
        raw_title, raw_body = blocks[key]
        title_clean = _strip_markup(raw_title)
        body_clean = _strip_markup(raw_body)
        if key == "lang":
            lang_row = _extract_lang_row(cfg, title_clean, body_clean)
            continue
        if key == "soft":
            preset_soft_items.extend(tok.strip() for tok in body_clean.split("·") if tok.strip())
            continue
        if cv_mode == "job_non_it":
            continue
        if not owned_folded:
            items = _dedup_items([tok.strip() for tok in body_clean.split("·")], seen_display)
            if items:
                rows.append({"category": title_clean, "items": items})
            continue
        kept = filter_skill_block_items(body_clean, owned_folded, known_folded, covered_owned)
        deduped = _dedup_items(kept, seen_display)
        if deduped:
            rows.append({"category": title_clean, "items": deduped})

    qualities_row = _build_qualities_row(cfg, preset_soft_items)
    if cv_mode == "job_non_it":
        return _build_job_non_it_skills(cfg, preset, lang_row=lang_row, qualities_row=qualities_row)

    rendered_tokens = set(covered_owned) | set(seen_display)
    for row in rows:
        rendered_tokens.add(fold_text(row.get("category") or ""))
        for item in row.get("items") or ():
            rendered_tokens.add(fold_text(item))
    rendered_blob = fold_text(
        " ".join(f"{row.get('category', '')} {' '.join(row.get('items') or ())}" for row in rows)
    )
    extra_owned = [
        s
        for s in sorted(cfg.owned_skills, key=lambda sk: (-cfg.skills_weights.get(sk, 1), sk))
        if fold_text(s) not in _LANG_EXCLUDE_FOLDED
        and not _skill_already_covered(s, rendered_tokens, rendered_blob)
    ]
    if extra_owned:
        extra_fmt = _dedup_items([pretty_skill(s) for s in extra_owned[:6]], seen_display)
        if extra_fmt:
            rows.append({"category": "Compétences complémentaires", "items": extra_fmt})

    if lang_row is not None:
        rows.append(lang_row)
    if qualities_row is not None:
        rows.append(qualities_row)
    return rows


def build_education_rows(cfg: Any, *, cv_mode: str) -> list[dict[str, str]]:
    """Build concise candidate education entries matched to track mode."""
    extra_edus = getattr(cfg, "educations", ()) or ()
    if extra_edus:
        parsed = [
            {
                "degree": str(e.get("degree") or "").strip(),
                "school": str(e.get("school") or "").strip(),
                "period": str(e.get("period") or "").strip(),
                "details": "" if cv_mode == "job_non_it" else str(e.get("details") or "").strip(),
            }
            for e in extra_edus
            if isinstance(e, dict) and (e.get("degree") or e.get("school"))
        ]
        if parsed:
            return parsed[:3] if cv_mode == "job_non_it" else parsed
    cand = cfg.candidate
    level = str(cand.get("level") or "").strip()
    cand_track = str(cand.get("track") or "").strip()
    school = str(cand.get("school") or "").strip()
    degree = (
        level
        if (cv_mode == "job_non_it" and level)
        else (" — ".join(p for p in (level, cand_track) if p) or cfg.preset.label)
    )
    period = str(cand.get("period") or "").strip()
    return [
        {
            "degree": degree,
            "school": school or cfg.preset.label,
            "period": period,
            "details": "",
        }
    ]


__all__ = ["build_education_rows", "build_skills_rows"]
