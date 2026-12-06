"""Accent-folding and bounded keyword matching utilities for scoring and filtering."""

from __future__ import annotations

import re
import unicodedata


def fold(text: str) -> str:
    """Lowercase, normalize apostrophes, and strip accents for matching."""
    lowered = (text or "").lower().replace("’", "'")
    normalized = unicodedata.normalize("NFD", lowered)
    stripped = "".join(char for char in normalized if unicodedata.category(char) != "Mn")
    return re.sub(r"\s+", " ", stripped).strip()


_C_FALSE_BEFORE_RE = re.compile(
    r"(?:^|[^a-z0-9])(?:permis|type|classe|niveau|groupe|annexe|option|categorie|"
    r"vitamine|usb|port|cable|prise|batiment|hall|zone|section|ligne|serie|plan)\s*$"
)
_C_TOKEN_RE = re.compile(r"(?<![a-z0-9'’°\-])c(?![a-z0-9'’+#\-.])")


def _contains_token(folded: str, needle: str) -> bool:
    if not needle:
        return False
    if needle == "c":
        for match in _C_TOKEN_RE.finditer(folded):
            before = folded[max(0, match.start() - 24) : match.start()]
            if _C_FALSE_BEFORE_RE.search(before):
                continue
            return True
        return False
    if len(needle) == 1:
        return re.search(rf"(?<![a-z0-9'’]){re.escape(needle)}(?![a-z0-9'’])", folded) is not None
    return re.search(rf"(^|[^a-z0-9]){re.escape(needle)}([^a-z0-9]|$)", folded) is not None


def has(text: str, word: str) -> bool:
    """Return True when `word` appears as a whole token (case/accent-insensitive)."""
    needle = fold(word)
    if not needle:
        return False
    return _contains_token(fold(text), needle)


def has_any(text: str, words: tuple[str, ...] | list[str]) -> bool:
    """Return True when any word in `words` appears as a whole token in `text`."""
    folded = fold(text)
    return any(_contains_token(folded, fold(word)) for word in words if word)


def shorten(text: str, limit: int = 300) -> str:
    """Collapse whitespace and truncate gracefully on word boundaries."""
    cleaned = re.sub(r"\s+", " ", text or "").strip()
    if len(cleaned) <= limit:
        return cleaned
    return cleaned[: limit - 1].rsplit(" ", 1)[0] + "…"
