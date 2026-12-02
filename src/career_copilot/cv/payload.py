"""Structured JSON payload builder for Typst CV & letter compilation."""

from __future__ import annotations

import html
import re
from datetime import date
from typing import Any

from career_copilot.cv.routing import (
    apply_cv_overrides,
    clean_offer_target_title,
    job_terrain_score,
    resolve_cv_mode,
)
from career_copilot.cv.sections import (
    format_project_tags,
    offer_owned_keywords,
    parse_date_safe,
    resolve_mobility,
    short_url,
    tag_relevance,
)
from career_copilot.cv.skills_builder import build_education_rows, build_skills_rows
from career_copilot.cv.styles import GUARDRAIL_FACT_PREFIXES, MONTHS_SHORT_FR
from career_copilot.cv.tracks import (
    fold_text,
    is_alternance_offer,
    keyword_present,
    offer_blob,
    score_tracks_for_preset,
)
from career_copilot.profile.availability import (
    format_job_availability_cv,
    format_mobility_with_license,
)

_HTML_TAG_RE = re.compile(r"<[^>]+>")


def _strip_markup(text: object) -> str:
    raw = html.unescape(str(text or ""))
    clean = _HTML_TAG_RE.sub(" ", raw)
    return re.sub(r"\s+", " ", clean).strip()


def _candidate_initials(name: str) -> str:
    parts = [tok for tok in re.split(r"[\s\-]+", str(name or "").strip()) if tok]
    if len(parts) >= 2:
        first = next((ch for ch in parts[0] if ch.isalnum()), "")
        last = next((ch for ch in parts[-1] if ch.isalnum()), "")
        if first and last:
            return f"{first}{last}".upper()
    letters = [ch for ch in str(name or "") if ch.isalnum()]
    return "".join(letters[:2]).upper() if letters else "CV"


def _compact_url_label(label: str, *, max_len: int = 38) -> str:
    clean = str(label or "").strip()
    if len(clean) <= max_len:
        return clean
    if "/" in clean:
        head, tail = clean.rsplit("/", 1)
        if len(head) + 1 < max_len - 6:
            return clean
        if len(tail) > max_len - 12:
            prefix = clean.split("/", 1)[0]
            return f"{prefix}/…/{tail[: max(8, max_len - len(prefix) - 4)]}"
    return clean[: max_len - 1].rstrip("-/") + "…"


def _build_candidate_block(cfg: Any, *, cv_mode: str = "stage_alt") -> dict[str, Any]:
    cand = cfg.candidate
    name = str(cand.get("name") or "Candidat").strip()
    level = str(cand.get("level") or "").strip()
    cand_track = str(cand.get("track") or "").strip()
    school = str(cand.get("school") or "").strip()
    first_sub = (
        f"{level} · {school}"
        if cv_mode == "job_non_it" and level and school
        else " — ".join(p for p in (level, cand_track) if p)
    )
    subtitle_lines = (
        [first_sub]
        if (cv_mode == "job_non_it" and first_sub)
        else [p for p in (first_sub, school) if p]
    )

    contacts: list[dict[str, str]] = []
    home_val = str(cand.get("home") or "").strip()
    license_val = str(cand.get("driving_license") or "").strip()
    loc_parts = [p for p in (home_val, license_val) if p]
    if loc_parts:
        loc_text = (
            home_val
            if (home_val and license_val and license_val.lower() in home_val.lower())
            else " · ".join(loc_parts)
        )
        contacts.append({"label": loc_text, "short_label": loc_text, "url": ""})
    phone_val = str(cand.get("phone") or "").strip()
    if phone_val:
        contacts.append({"label": phone_val, "short_label": phone_val, "url": ""})
    email = str(cand.get("email") or "").strip()
    if email:
        contacts.append({"label": email, "short_label": email, "url": f"mailto:{email}"})
    allowed_url_keys = (
        ("linkedin_url",)
        if cv_mode == "job_non_it"
        else ("linkedin_url", "github_url", "portfolio_url")
    )
    for key in allowed_url_keys:
        raw_url = str(cand.get(key) or "").strip()
        if raw_url:
            low = raw_url.lower()
            safe_url = raw_url if low.startswith(("https://", "http://")) else ""
            lbl = short_url(raw_url)
            contacts.append(
                {
                    "label": lbl,
                    "short_label": _compact_url_label(lbl),
                    "url": safe_url,
                }
            )
    return {
        "name": name,
        "initials": _candidate_initials(name),
        "subtitle_lines": subtitle_lines,
        "contacts": contacts,
    }


def _target_headline(
    offer: Any,
    tr: Any,
    *,
    title: str,
    avail: str,
    is_job: bool,
    cv_mode: str,
) -> str:
    clean_offer = clean_offer_target_title(str(getattr(offer, "title", "") or ""))
    track_label = _strip_markup(getattr(tr, "label", "") or title)
    chosen = clean_offer or track_label
    if cv_mode == "job_non_it" or is_job:
        return f"{chosen} — {avail}" if avail else chosen
    if title.lower() in chosen.lower():
        return f"{chosen} · {avail}" if avail else chosen
    return f"{chosen} — {title} · {avail}" if avail else f"{chosen} — {title}"


def _build_availability_block(
    offer: Any,
    cfg: Any,
    tr: Any,
    *,
    is_job: bool,
    is_alt: bool,
    cv_mode: str,
    default_start_date: date,
    default_end_date: date,
    default_weeks: int,
) -> dict[str, Any]:
    doc_prefs = getattr(cfg, "document_prefs", None) or {}
    start_mode = str(doc_prefs.get("letter_start_mode") or "dates")
    if is_job:
        title = "Disponibilité"
        avail = format_job_availability_cv(cfg)
    elif is_alt:
        title = "Alternance"
        start = parse_date_safe(cfg.candidate.get("start"), default_start_date)
        base_alt = str(
            cfg.form_answers.get("Disponibilité")
            or (
                "Immédiate"
                if start_mode == "immediate"
                else f"Dès {MONTHS_SHORT_FR[start.month - 1]} {start.year}"
            )
        ).strip()
        rhythm = str(cfg.candidate.get("alternance_rhythm") or "").strip()
        avail = (
            f"{base_alt} · {rhythm}"
            if rhythm and rhythm.lower() not in base_alt.lower()
            else base_alt
        )
    else:
        title = "Stage"
        weeks = int(cfg.candidate.get("weeks") or default_weeks)
        if start_mode == "immediate":
            avail = f"Immédiate ({weeks} sem.)" if weeks else "Immédiate"
        else:
            start = parse_date_safe(cfg.candidate.get("start"), default_start_date)
            end = parse_date_safe(cfg.candidate.get("end"), default_end_date)
            start_s = f"{start.day} {MONTHS_SHORT_FR[start.month - 1]}" + (
                f" {start.year}" if start.year != end.year else ""
            )
            end_s = f"{end.day} {MONTHS_SHORT_FR[end.month - 1]} {end.year}"
            avail = f"{start_s} – {end_s} ({weeks} sem.)"

    items = [
        {"label": title, "value": avail},
        {"label": "Cible", "value": _strip_markup(tr.targets)},
    ]
    company = str(getattr(offer, "company", "") or "").strip()
    offer_title = str(getattr(offer, "title", "") or title).strip()
    if company:
        items.append({"label": "Offre", "value": f"{offer_title[:58]} — {company[:30]}"})
    mob = format_mobility_with_license(cfg, base_mobility=resolve_mobility(cfg, is_job=is_job))
    items.append({"label": "Mobilité", "value": mob})
    clean_role = clean_offer_target_title(str(getattr(offer, "title", "") or "")) or _strip_markup(
        getattr(tr, "label", "") or title
    )
    return {
        "title": title,
        "items": items,
        "target_title": _target_headline(
            offer, tr, title=title, avail=avail, is_job=is_job, cv_mode=cv_mode
        ),
        "clean_target_role": clean_role,
        "avail_value": avail,
        "mobility_value": mob,
    }


def _build_experiences(
    cfg: Any,
    track_key: str,
    blob: str,
    *,
    density: str,
    cv_mode: str,
) -> list[dict[str, Any]]:
    ordered = sorted(
        cfg.experiences,
        key=lambda exp: (
            -(job_terrain_score(exp) if cv_mode == "job_non_it" else 0),
            -tag_relevance(exp.get("tags", ()), track_key, blob),
        ),
    )
    max_items = 3 if cv_mode == "job_non_it" else (3 if density == "tight" else 4)
    max_bullets = 2 if density == "tight" else (3 if cv_mode == "job_non_it" else 4)
    out: list[dict[str, Any]] = []
    for exp in ordered[:max_items]:
        company = str(exp.get("company") or "").strip()
        location = str(exp.get("location") or "").strip()
        period = str(exp.get("dates") or "").strip()
        role = str(exp.get("role") or "").strip()
        if not any((company, location, role)):
            continue
        bullets = [str(b).strip() for b in (exp.get("bullets") or ()) if str(b).strip()][
            :max_bullets
        ]
        out.append(
            {
                "role": role,
                "company": company,
                "location": location,
                "period": period,
                "bullets": bullets,
            }
        )
    return out


def _build_projects(
    cfg: Any,
    track_key: str,
    blob: str,
    *,
    density: str,
    cv_mode: str,
) -> list[dict[str, Any]]:
    if cv_mode == "job_non_it":
        return []
    ordered = sorted(
        cfg.projects,
        key=lambda proj: -tag_relevance(proj.get("tags", ()), track_key, blob),
    )
    limit = 3 if density == "tight" else 5
    out: list[dict[str, Any]] = []
    for proj in ordered[:limit]:
        name = str(proj.get("name") or "").strip()
        summary = str(proj.get("summary") or "").strip()
        url = str(proj.get("url") or "").strip()
        stack = format_project_tags(proj.get("tags") or ())
        if not name and not summary:
            continue
        low = url.lower()
        safe_url = url if low.startswith(("https://", "http://")) else ""
        out.append(
            {
                "name": name or "Projet",
                "period": "",
                "stack": stack,
                "url": safe_url,
                "url_label": short_url(url) if url else "",
                "bullets": [summary] if summary else [],
            }
        )
    return out


def _build_facts(cfg: Any, tr: Any, blob: str, *, is_job: bool, density: str) -> list[str]:
    if cfg.facts:
        cleaned = [str(f).strip() for f in cfg.facts if str(f).strip()]
        positive = [f for f in cleaned if not fold_text(f).startswith(GUARDRAIL_FACT_PREFIXES)]
        pool = positive or cleaned
        limit = 4 if density == "tight" else 7
        if len(pool) > limit:
            scored = []
            for idx, line in enumerate(pool):
                lf = fold_text(line)
                pts = (2 if idx < 2 else 0) + sum(
                    2 for kw in tr.keywords if keyword_present(lf, kw)
                )
                pts += sum(
                    1 for word in lf.split() if len(word) >= 4 and keyword_present(blob, word)
                )
                scored.append((pts, idx))
            chosen = {idx for _, idx in sorted(scored, key=lambda x: (-x[0], x[1]))[:limit]}
            pool = [line for idx, line in enumerate(pool) if idx in chosen]
        return pool
    if is_job and cfg.job_profile.get("summary_sentences"):
        return [
            str(s).strip() for s in cfg.job_profile.get("summary_sentences", ()) if str(s).strip()
        ]
    return []


def _build_job_non_it_facts(cfg: Any) -> list[str]:
    return [
        _strip_markup(s)
        for s in (cfg.job_profile.get("summary_sentences") or ())
        if _strip_markup(s)
    ]


def build_cv_payload(
    offer: Any,
    cfg: Any,
    get_preset_fn: Any,
    default_start_date: date,
    default_end_date: date,
    default_weeks: int,
    *,
    track: str | None = None,
    compact: bool = False,
    density: str = "standard",
    cv_overrides: dict[str, Any] | None = None,
) -> tuple[dict[str, Any], str]:
    """Build a JSON-serializable Typst ``sys.inputs`` payload and return ``(payload, track_key)``."""
    resolved_density = "tight" if (compact and density == "standard") else density
    if resolved_density not in {"expanded", "standard", "tight"}:
        resolved_density = "standard"

    cv_mode = resolve_cv_mode(offer, cfg)
    is_job = cv_mode != "stage_alt"
    is_alt = not is_job and is_alternance_offer(offer, cfg)
    effective_preset = (
        get_preset_fn("student_job_only")
        if is_job and track is None and cfg.preset_id != "student_job_only"
        else cfg.preset
    )
    fallback_key = score_tracks_for_preset(offer, effective_preset)
    track_key = track if (track and track in effective_preset.cv_tracks) else fallback_key
    tr = effective_preset.cv_tracks[track_key]
    blob = offer_blob(offer)

    cand_name = str(cfg.candidate.get("name") or "Candidat").strip()
    company = str(getattr(offer, "company", "") or "").strip()
    title_meta = f"CV — {cand_name}" + (f" — {company}" if company else "")
    desc_meta = f"CV {tr.label}" + (
        f" — {getattr(offer, 'title', '')} — {company}" if company else ""
    )

    avail_block = _build_availability_block(
        offer,
        cfg,
        tr,
        is_job=is_job,
        is_alt=is_alt,
        cv_mode=cv_mode,
        default_start_date=default_start_date,
        default_end_date=default_end_date,
        default_weeks=default_weeks,
    )
    experiences = _build_experiences(
        cfg, track_key, blob, density=resolved_density, cv_mode=cv_mode
    )
    projects = _build_projects(cfg, track_key, blob, density=resolved_density, cv_mode=cv_mode)
    if cv_mode == "job_non_it":
        facts = _build_job_non_it_facts(cfg)
    else:
        facts = (
            []
            if (experiences or projects)
            else _build_facts(cfg, tr, blob, is_job=is_job, density=resolved_density)
        )

    doc_prefs = getattr(cfg, "document_prefs", None) or {}
    summary = str(doc_prefs.get("cv_headline") or "").strip() or _strip_markup(tr.profile)
    owned_kws = (
        []
        if cv_mode == "job_non_it"
        else (offer_owned_keywords(offer, cfg) if doc_prefs.get("cv_show_keywords", True) else [])
    )
    payload: dict[str, Any] = {
        "density": resolved_density,
        "compact": resolved_density == "tight",
        "cv_mode": cv_mode,
        "track_key": track_key,
        "track_label": tr.label,
        "meta": {"title": title_meta, "description": desc_meta},
        "candidate": _build_candidate_block(cfg, cv_mode=cv_mode),
        "header_meta": {
            "target_title": avail_block["target_title"],
            "clean_target_role": avail_block["clean_target_role"],
            "avail_label": avail_block["title"],
            "avail_value": avail_block["avail_value"],
            "mobility_value": avail_block["mobility_value"],
        },
        "profile": {
            "summary": summary,
            "owned_keywords": owned_kws,
        },
        "availability": {"title": avail_block["title"], "items": avail_block["items"]},
        "experiences": experiences,
        "projects": projects,
        "facts": facts,
        "skills": build_skills_rows(
            cfg, effective_preset, tr, density=resolved_density, cv_mode=cv_mode
        ),
        "education": build_education_rows(cfg, cv_mode=cv_mode),
    }
    apply_cv_overrides(payload, cv_overrides)
    return payload, track_key


__all__ = ["build_cv_payload"]
