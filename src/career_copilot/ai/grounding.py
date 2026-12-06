"""Deterministic quality & anti-hallucination guardrails for AI-generated cover letters."""

from __future__ import annotations

import re
from typing import Any

from career_copilot.ai.pseudonymize import find_leftover_placeholders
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


def detect_ai_cliches(text: str) -> tuple[str, ...]:
    """Return banned French AI clichés spotted in generated text."""
    low = _norm_audit_text(text)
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


def audit_letter_quality(
    letter_text: str,
    *,
    is_job: bool = False,
    cfg: Any | None = None,
    cv_text: str = "",
) -> list[str]:
    """Audit a cover letter for AI clichés, repetition, leftover placeholders, and unowned skills."""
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
    if re.search(r"disponible\s+temps\b|\)\)|(?<!\.)\.{2}(?!\.)", raw):
        warnings.append("Anomalie de mise en forme ou de grammaire détectée.")
    if re.search(r"(?:\(\s*[hf]\s*/\s*[hf]\s*\)|\b[hf]\s*/\s*[hf]\b)", raw, re.IGNORECASE):
        warnings.append("Mention « H/F » copiée de l'annonce à retirer de la lettre.")
    if re.search(
        r"(?m)^[ \t]*(?:#{1,6}\s+|[-*_]{3,}\s*$|[^\n/\\]{1,120}\.pdf\s*$|\+\s*\d+\s*$)", raw
    ):
        warnings.append("Mise en forme Markdown ou citation résiduelle détectée dans la lettre.")
    if find_leftover_placeholders(raw):
        warnings.append("Balise non résolue détectée dans la lettre.")
    if cfg is not None or cv_text:
        unowned = find_unowned_skills(raw, cfg=cfg, cv_text=cv_text)
        if unowned:
            warnings.append(f"Compétence(s) absente(s) du profil à vérifier : {', '.join(unowned)}")
    max_words = 200 if is_job else 330
    if len(words) < 65:
        warnings.append("Lettre trop courte (< 65 mots).")
    elif len(words) > max_words:
        warnings.append(f"Lettre un peu longue ({len(words)} mots, cible <= {max_words}).")
    return warnings


__all__ = [
    "BANNED_AI_CLICHES_FR",
    "audit_letter_quality",
    "detect_ai_cliches",
    "find_unowned_skills",
]
