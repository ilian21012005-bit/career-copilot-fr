"""Canonical contract/campaign track classification shared across scoring, store, API, letters, and CV vault."""

from __future__ import annotations

import re
from typing import Literal

from career_copilot.scoring.text import fold

TrackName = Literal["alternance", "stage", "job"]

ALTERNANCE_TOKENS: tuple[str, ...] = (
    "alternance",
    "alternant",
    "apprentissage",
    "apprenti",
    "professionnalisation",
    "contrat pro",
)

_NON_ALTERNANCE_LEARNING_RE = re.compile(
    r"\b(?:"
    r"apprentissage\s+(?:automatique|profond|machine|statistique|supervise|non\s+supervise|par\s+renforcement|continu|rapide|autonome)|"
    r"(?:courbe|capacite|rapidite|vitesse|envie|desir|periode|phase|processus|outil|plateforme|parcours)\s+d['’ ]?apprentissage"
    r")\b"
)
_NEGATED_TRACK_RE = re.compile(
    r"\b(?:"
    r"(?:stages?|alternances?|apprentissages?)\s+(?:non\s+acceptee?s?|interdits?|exclus?|refusee?s?)|"
    r"(?:pas\s+de|sans|hors)\s+(?:stages?|alternances?|apprentissages?)"
    r")\b"
)
_ALTERNANCE_TOKEN_RE = re.compile(
    r"\b(?:alternance|alternante?s?|apprentissage|apprentie?s?|professionnalisation|contrat\s+pro(?:fessionnalisation)?)\b"
)
_STAGE_TOKEN_RE = re.compile(r"\b(?:stages?|stagiaires?|interns?|internships?)\b")
_JOB_CONTRACT_WORDS: tuple[str, ...] = (
    "job_etudiant",
    "job etudiant",
    "student_job",
    "student job",
    "cdd",
    "cdi",
    "interim",
    "temps partiel",
    "temps_partiel",
    "saisonnier",
)


def is_alternance_text(text: str) -> bool:
    """Return True when `text` denotes an apprenticeship/alternance contract (excluding ML/idioms)."""
    folded = fold(text)
    if not folded:
        return False
    cleaned = _NEGATED_TRACK_RE.sub(" ", _NON_ALTERNANCE_LEARNING_RE.sub(" ", folded))
    return bool(_ALTERNANCE_TOKEN_RE.search(cleaned))


def is_stage_text(text: str) -> bool:
    """Return True when `text` contains a word-bounded internship marker (`stage`/`stagiaire`/`intern`)."""
    folded = fold(text)
    if not folded:
        return False
    cleaned = _NEGATED_TRACK_RE.sub(" ", folded)
    return bool(_STAGE_TOKEN_RE.search(cleaned))


def is_explicit_job_contract(contract: str, *, apply_mode: str = "") -> bool:
    """Return True when `contract` or `apply_mode` explicitly identifies a student job."""
    contract_f = fold(contract).strip()
    mode_f = fold(apply_mode).strip()
    if mode_f.endswith("_job"):
        return True
    if contract_f in {"job", "job_etudiant", "job etudiant", "student_job", "student job"}:
        return True
    return "job" in contract_f


def classify_offer_track(contract: str, title: str) -> tuple[bool, bool]:
    """Return `(is_stage, is_alternance)` consistently for API summaries and filters."""
    blob = f"{contract} {title}"
    if is_alternance_text(blob):
        return False, True
    if is_explicit_job_contract(contract):
        return False, False
    return is_stage_text(blob), False


def resolve_offer_track(contract: str, title: str) -> TrackName:
    """Return canonical track (`alternance`, `stage`, or `job`) aligned with `classify_offer_track`."""
    is_stage, is_alt = classify_offer_track(contract, title)
    if is_alt:
        return "alternance"
    if is_stage:
        return "stage"
    return "job"


def has_job_contract_keyword(contract: str) -> bool:
    """Return True when `contract` mentions a non-internship employment contract (CDI/CDD/temps partiel)."""
    contract_f = fold(contract).strip()
    if not contract_f:
        return False
    return any(tok in contract_f for tok in _JOB_CONTRACT_WORDS)


__all__ = [
    "ALTERNANCE_TOKENS",
    "TrackName",
    "classify_offer_track",
    "has_job_contract_keyword",
    "is_alternance_text",
    "is_explicit_job_contract",
    "is_stage_text",
    "resolve_offer_track",
]
