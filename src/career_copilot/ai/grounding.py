"""Deterministic grounding & anti-hallucination guardrails for AI-generated CV & letter outputs."""

from __future__ import annotations

import re
from typing import Any

from career_copilot.ai.pseudonymize import PseudonymMap, find_leftover_placeholders, rehydrate_text
from career_copilot.ai.skill_guard import find_unowned_skills

BANNED_AI_CLICHES_FR: tuple[str, ...] = (
    "c'est avec un vif intérêt",
    "vivement intéressé",
    "votre offre a retenu toute mon attention",
    "fort d'une solide",
    "forte d'une solide",
    "force de proposition",
    "relever un défi stimulant",
    "exposer de vive voix mes motivations",
    "en constante évolution",
    "leader dans son domaine",
    "par ailleurs, force est de constater",
    "de plus, il est important de noter",
    "fort de mon expérience",
    "dynamique, proactif",
    "passionné par",
    "véritable tremplin",
    "mettre à profit mes compétences",
    "je me permets de vous soumettre",
    "au sein de votre prestigieuse",
    "dynamique et motivé",
)

_NUMBER_RE = re.compile(r"\b\d+(?:[.,]\d+)?\b")
_RAW_URL_RE = re.compile(r"https?://\S+", re.IGNORECASE)


def detect_ai_cliches(text: str) -> tuple[str, ...]:
    """Return banned French AI clichés spotted in generated text."""
    low = str(text or "").lower()
    return tuple(c for c in BANNED_AI_CLICHES_FR if c in low)


def _norm_audit_text(text: str) -> str:
    return re.sub(r"\s+", " ", str(text or "").replace("’", "'")).strip().lower()


def _has_repeated_ngram(words: list[str], n: int = 5) -> bool:
    if len(words) < n * 2:
        return False
    seen: set[tuple[str, ...]] = set()
    for idx in range(len(words) - n + 1):
        gram = tuple(words[idx : idx + n])
        if gram in seen:
            return True
        seen.add(gram)
    return False


def _cv_bullet_copied(norm_letter: str, cv_payload: dict[str, Any] | None) -> bool:
    if not isinstance(cv_payload, dict):
        return False
    candidates: list[str] = []
    for exp in cv_payload.get("experiences") or ():
        if isinstance(exp, dict):
            candidates.extend(str(b or "") for b in (exp.get("bullets") or ()))
    for proj in cv_payload.get("projects") or ():
        if isinstance(proj, dict):
            candidates.extend(str(b or "") for b in (proj.get("bullets") or ()))
    for raw_b in candidates:
        nb = _norm_audit_text(raw_b).rstrip(".")
        if len(nb) >= 35 and nb in norm_letter:
            return True
    return False


def audit_letter_quality(
    letter_text: str,
    *,
    cv_payload: dict[str, Any] | None = None,
    cv_mode: str = "stage_alt",
    cfg: Any | None = None,
) -> list[str]:
    """Audit a cover letter for AI clichés, repetition, CV verbatim copy, and grammar slips."""
    raw = str(letter_text or "").strip()
    if not raw:
        return ["Lettre vide."]
    norm = _norm_audit_text(raw)
    warnings: list[str] = []
    cliches = detect_ai_cliches(raw)
    if cliches:
        warnings.append(f"Formule(s) générique(s) détectée(s) : {', '.join(cliches)}")
    if len(re.findall(r"\bnotamment\b", norm)) >= 2:
        warnings.append("Connecteur « notamment » répété dans la lettre.")
    words = re.findall(r"[a-zà-öø-ÿ0-9']+", norm)
    if _has_repeated_ngram(words, n=5):
        warnings.append("Formule répétée plusieurs fois dans la lettre.")
    if _cv_bullet_copied(norm, cv_payload):
        warnings.append("La lettre recopie mot pour mot une puce du CV.")
    if re.search(r"disponible\s+temps\b|\)\)|\.{2}(?!\.)", raw):
        warnings.append("Anomalie de mise en forme ou de grammaire détectée.")
    if find_leftover_placeholders(raw):
        warnings.append("Balise non résolue détectée dans la lettre.")
    if cfg is not None or cv_payload is not None:
        unowned = find_unowned_skills(raw, cfg=cfg, source_payload=cv_payload)
        if unowned:
            warnings.append(f"Compétence(s) absente(s) du profil à vérifier : {', '.join(unowned)}")
    max_words = 200 if cv_mode == "job_non_it" else 330
    if len(words) < 65:
        warnings.append("Lettre trop courte (< 65 mots).")
    elif len(words) > max_words:
        warnings.append(f"Lettre un peu longue ({len(words)} mots, cible <= {max_words}).")
    return warnings


def _extract_numbers(text: str) -> set[str]:
    return set(_NUMBER_RE.findall(str(text or "")))


def _known_urls(cfg: Any) -> set[str]:
    cand = getattr(cfg, "candidate", None) or {}
    return {
        str(cand.get(k) or "").strip().lower()
        for k in ("linkedin_url", "github_url", "portfolio_url")
        if str(cand.get(k) or "").strip()
    }


def _has_unknown_url(text: str, allowed_urls: set[str]) -> bool:
    for url in _RAW_URL_RE.findall(str(text or "")):
        if url.lower().rstrip(".,;)") not in allowed_urls:
            return True
    return False


def _validate_text_field(
    raw_val: Any,
    pmap: PseudonymMap,
    *,
    allowed_numbers: set[str],
    allowed_urls: set[str],
    min_len: int,
    max_len: int,
    cfg: Any | None = None,
    source_payload: dict[str, Any] | None = None,
    check_skills: bool = False,
) -> tuple[str, str | None]:
    raw_str = str(raw_val or "").strip()
    if not raw_str:
        return "", None
    restored = rehydrate_text(raw_str, pmap).strip()
    restored = re.sub(r"\s{2,}", " ", restored)
    if len(restored) < min_len or len(restored) > max_len:
        return "", "longueur hors budget"
    if find_leftover_placeholders(restored):
        return "", "balise non résolue"
    if _has_unknown_url(restored, allowed_urls):
        return "", "lien non vérifié"
    invented_nums = _extract_numbers(restored) - allowed_numbers
    if invented_nums:
        return "", f"chiffre non sourcé ({', '.join(sorted(invented_nums)[:3])})"
    if check_skills:
        missing_skills = find_unowned_skills(restored, cfg=cfg, source_payload=source_payload)
        if missing_skills:
            return "", f"compétence non vérifiée ({', '.join(missing_skills[:3])})"
    return restored, None


def _parse_entry_index(entry: Any, count: int) -> int | None:
    if not isinstance(entry, dict):
        return None
    try:
        idx = int(entry.get("index", -1))
    except (TypeError, ValueError):
        return None
    return idx if 0 <= idx < count else None


def _validate_exp_rewrites(
    raw_rewrites: Any,
    src_exps: list[dict[str, Any]],
    pmap: PseudonymMap,
    *,
    base_numbers: set[str],
    allowed_urls: set[str],
    warnings: list[str],
    cfg: Any | None = None,
    source_payload: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    if not isinstance(raw_rewrites, list):
        return []
    valid_exps: list[dict[str, Any]] = []
    for entry in raw_rewrites:
        idx = _parse_entry_index(entry, len(src_exps))
        if idx is None:
            continue
        src_bullets = src_exps[idx].get("bullets") or []
        exp_nums = base_numbers | _extract_numbers(" ".join(str(b) for b in src_bullets))
        kept_bullets: list[str] = []
        for raw_b in (entry.get("bullets") or [])[:4]:
            clean_b, b_err = _validate_text_field(
                raw_b,
                pmap,
                allowed_numbers=exp_nums,
                allowed_urls=allowed_urls,
                min_len=12,
                max_len=165,
                cfg=cfg,
                source_payload=source_payload,
                check_skills=True,
            )
            if clean_b:
                kept_bullets.append(clean_b)
            elif b_err:
                warnings.append(f"Puce expérience {idx + 1} conservée telle quelle ({b_err}).")
        if kept_bullets:
            merged = (
                kept_bullets
                if len(kept_bullets) >= len(src_bullets)
                else kept_bullets + [str(b) for b in src_bullets[len(kept_bullets) :]]
            )
            valid_exps.append({"index": idx, "bullets": merged[:4]})
    return valid_exps


def _validate_proj_rewrites(
    raw_rewrites: Any,
    src_projs: list[dict[str, Any]],
    pmap: PseudonymMap,
    *,
    base_numbers: set[str],
    allowed_urls: set[str],
    warnings: list[str],
    cfg: Any | None = None,
    source_payload: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    if not isinstance(raw_rewrites, list):
        return []
    valid_projs: list[dict[str, Any]] = []
    for entry in raw_rewrites:
        idx = _parse_entry_index(entry, len(src_projs))
        if idx is None:
            continue
        src_bullets = src_projs[idx].get("bullets") or []
        proj_nums = base_numbers | _extract_numbers(" ".join(str(b) for b in src_bullets))
        clean_s, s_err = _validate_text_field(
            entry.get("summary"),
            pmap,
            allowed_numbers=proj_nums,
            allowed_urls=allowed_urls,
            min_len=12,
            max_len=150,
            cfg=cfg,
            source_payload=source_payload,
            check_skills=True,
        )
        if clean_s:
            valid_projs.append({"index": idx, "summary": clean_s})
        elif s_err:
            warnings.append(f"Résumé projet {idx + 1} conservé ({s_err}).")
    return valid_projs


def validate_cv_overrides(
    raw_obj: dict[str, Any],
    source_payload: dict[str, Any],
    pmap: PseudonymMap,
    offer: Any,
    cfg: Any,
) -> tuple[dict[str, Any], list[str]]:
    """Validate & rehydrate AI CV field overrides against source facts (zero metric/tool fabrication)."""
    warnings: list[str] = []
    overrides: dict[str, Any] = {}
    allowed_urls = _known_urls(cfg)
    offer_text = " ".join(
        str(getattr(offer, k, "") or "") for k in ("title", "company", "description", "missions")
    )
    cand = getattr(cfg, "candidate", None) or {}
    base_numbers = _extract_numbers(
        " ".join(
            [
                offer_text,
                str(cand.get("level") or ""),
                str(cand.get("weeks") or ""),
                str(cand.get("start") or ""),
                str(cand.get("end") or ""),
                str(source_payload.get("header_meta", {}).get("avail_value") or ""),
                str(source_payload.get("profile", {}).get("summary") or ""),
            ]
        )
    )

    cv_title, title_err = _validate_text_field(
        raw_obj.get("cv_title"),
        pmap,
        allowed_numbers=base_numbers,
        allowed_urls=allowed_urls,
        min_len=6,
        max_len=95,
    )
    if cv_title:
        overrides["cv_title"] = cv_title
    elif title_err:
        warnings.append(f"Titre CV ignoré ({title_err}).")

    cv_summary, sum_err = _validate_text_field(
        raw_obj.get("cv_summary") or raw_obj.get("cv_headline"),
        pmap,
        allowed_numbers=base_numbers,
        allowed_urls=allowed_urls,
        min_len=20,
        max_len=220,
        cfg=cfg,
        source_payload=source_payload,
        check_skills=True,
    )
    if cv_summary:
        overrides["cv_summary"] = cv_summary
    elif sum_err:
        warnings.append(f"Accroche CV ignorée ({sum_err}) ; accroche profil conservée.")

    valid_exps = _validate_exp_rewrites(
        raw_obj.get("experience_rewrites"),
        source_payload.get("experiences") or [],
        pmap,
        base_numbers=base_numbers,
        allowed_urls=allowed_urls,
        warnings=warnings,
        cfg=cfg,
        source_payload=source_payload,
    )
    if valid_exps:
        overrides["experience_rewrites"] = valid_exps

    if source_payload.get("cv_mode") != "job_non_it":
        valid_projs = _validate_proj_rewrites(
            raw_obj.get("project_rewrites"),
            source_payload.get("projects") or [],
            pmap,
            base_numbers=base_numbers,
            allowed_urls=allowed_urls,
            warnings=warnings,
            cfg=cfg,
            source_payload=source_payload,
        )
        if valid_projs:
            overrides["project_rewrites"] = valid_projs

    return overrides, warnings


__all__ = [
    "BANNED_AI_CLICHES_FR",
    "audit_letter_quality",
    "detect_ai_cliches",
    "find_unowned_skills",
    "validate_cv_overrides",
]
