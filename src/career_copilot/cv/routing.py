"""3-mode CV routing (`stage_alt` / `job_it` / `job_non_it`), target titles, and validated overrides."""

from __future__ import annotations

import re
from typing import Any

from career_copilot.cv.sections import offer_owned_keywords
from career_copilot.cv.tracks import fold_text, is_job_offer, keyword_present, offer_blob

_HF_NOISE_RE = re.compile(
    r"\s*(?:\(\s*[hf]\s*/\s*[hf]\s*\)|\b[hf]\s*/\s*[hf]\b)",
    re.IGNORECASE,
)

_JOB_IT_TOKENS: tuple[str, ...] = (
    "informatique",
    "support it",
    "support technique",
    "helpdesk",
    "technicien it",
    "mediatheque numerique",
    "numerique",
    "sysadmin",
    "systemes",
    "reseau",
    "linux",
    "developpeur",
    "devops",
)

_TERRAIN_TOKENS: tuple[str, ...] = (
    "accueil",
    "commerce",
    "vente",
    "caisse",
    "client",
    "logistique",
    "rayon",
    "magasin",
    "service",
    "animation",
    "restauration",
    "tuteur",
    "assistance",
    "job",
    "temps partiel",
)


def resolve_cv_mode(offer: Any, cfg: Any) -> str:
    """Classify the offer+candidate pair into `stage_alt`, `job_it`, or `job_non_it`."""
    if not is_job_offer(offer, cfg):
        return "stage_alt"
    blob = offer_blob(offer)
    title_blob = fold_text(str(getattr(offer, "title", "") or ""))
    it_hits = sum(1 for tok in _JOB_IT_TOKENS if keyword_present(blob, tok))
    owned_hits = len(offer_owned_keywords(offer, cfg))
    if it_hits >= 2 or owned_hits >= 2 or ("support" in title_blob and owned_hits >= 1):
        return "job_it"
    return "job_non_it"


def clean_offer_target_title(raw_title: str, *, max_len: int = 64) -> str:
    """Clean job/internship offer titles by removing H/F boilerplate cleanly."""
    text = _HF_NOISE_RE.sub("", str(raw_title or "")).strip(" -–—·,")
    text = re.sub(r"\s{2,}", " ", text)
    if len(text) > max_len:
        text = text[:max_len].rsplit(" ", 1)[0].rstrip(" -–—,")
    return text


def job_terrain_score(exp: dict[str, Any]) -> int:
    """Score an experience entry for non-IT student job transferability (accueil/commerce/terrain)."""
    blob = fold_text(
        " ".join(
            [
                str(exp.get("role") or ""),
                str(exp.get("company") or ""),
                " ".join(str(t) for t in (exp.get("tags") or ())),
                " ".join(str(b) for b in (exp.get("bullets") or ())),
            ]
        )
    )
    return sum(2 for tok in _TERRAIN_TOKENS if keyword_present(blob, tok))


def _parse_index(entry: Any, upper_bound: int) -> int | None:
    if not isinstance(entry, dict):
        return None
    try:
        idx = int(entry.get("index", -1))
    except (TypeError, ValueError):
        return None
    return idx if 0 <= idx < upper_bound else None


def _apply_exp_rewrites(experiences: list[dict[str, Any]], raw_rewrites: Any) -> None:
    if not isinstance(raw_rewrites, list):
        return
    for item in raw_rewrites:
        idx = _parse_index(item, len(experiences))
        if idx is None:
            continue
        bullets = [str(b).strip() for b in (item.get("bullets") or []) if str(b).strip()]
        if bullets:
            experiences[idx]["bullets"] = bullets[:4]


def _apply_proj_rewrites(projects: list[dict[str, Any]], raw_rewrites: Any) -> None:
    if not isinstance(raw_rewrites, list):
        return
    for item in raw_rewrites:
        idx = _parse_index(item, len(projects))
        if idx is None:
            continue
        summary = str(item.get("summary") or "").strip()
        if summary:
            projects[idx]["bullets"] = [summary]


def apply_cv_overrides(payload: dict[str, Any], cv_overrides: dict[str, Any] | None) -> None:
    """Merge validated offer-tailored text overrides into a Typst CV payload without touching PII/dates."""
    if not isinstance(cv_overrides, dict) or not cv_overrides:
        return
    cv_title = str(cv_overrides.get("cv_title") or "").strip()
    if cv_title and isinstance(payload.get("header_meta"), dict):
        header_meta = payload["header_meta"]
        avail_val = str(header_meta.get("avail_value") or "").strip()
        header_meta["clean_target_role"] = cv_title
        header_meta["target_title"] = f"{cv_title} · {avail_val}" if avail_val else cv_title

    cv_summary = str(cv_overrides.get("cv_summary") or "").strip()
    if cv_summary and isinstance(payload.get("profile"), dict):
        payload["profile"]["summary"] = cv_summary

    if isinstance(payload.get("experiences"), list):
        _apply_exp_rewrites(payload["experiences"], cv_overrides.get("experience_rewrites"))
    if isinstance(payload.get("projects"), list):
        _apply_proj_rewrites(payload["projects"], cv_overrides.get("project_rewrites"))


__all__ = [
    "apply_cv_overrides",
    "clean_offer_target_title",
    "job_terrain_score",
    "resolve_cv_mode",
]
