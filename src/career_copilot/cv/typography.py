"""French orthotypography normalization helpers applied cleanly before Typst compilation."""

from __future__ import annotations

import re
from typing import Any

_NBSP = "\u00a0"
_NNBSP = "\u202f"

_PROTECTED_SPAN_RE = re.compile(
    r"(?:https?://\S+|mailto:\S+|\b\d+(?:[.,:]\d+)+\b)",
    re.IGNORECASE,
)
_SEMI_HIGH_PUNCT_RE = re.compile(r"[ \t\u00a0]*([;!?»])")
_OPEN_GUILLEMET_RE = re.compile(r"«[ \t\u00a0]*")
_COLON_RE = re.compile(r"[ \t\u00a0\u202f]*:(?!\S)")
_COLON_MIDWORD_RE = re.compile(r"([A-Za-zÀ-ÖØ-öø-ÿ\)])[ \t\u00a0\u202f]*:[ \t\u00a0]+")

_SKIP_KEYS = frozenset(
    {
        "url",
        "url_label",
        "short_label",
        "email",
        "id",
        "template",
        "density",
        "track_key",
        "cv_mode",
        "dateline",
    }
)


def _format_segment(seg: str) -> str:
    out = _SEMI_HIGH_PUNCT_RE.sub(rf"{_NNBSP}\1", seg)
    out = _OPEN_GUILLEMET_RE.sub(f"«{_NNBSP}", out)
    out = _COLON_MIDWORD_RE.sub(rf"\1{_NBSP}: ", out)
    out = _COLON_RE.sub(f"{_NBSP}:", out)
    return out


def normalize_fr_typography(text: str) -> str:
    """Normalize French non-breaking spaces before punctuation without altering URLs or times."""
    raw = str(text or "")
    if not raw or not any(ch in raw for ch in (";", "!", "?", ":", "«", "»")):
        return raw
    parts: list[str] = []
    pos = 0
    for match in _PROTECTED_SPAN_RE.finditer(raw):
        if match.start() > pos:
            parts.append(_format_segment(raw[pos : match.start()]))
        parts.append(match.group(0))
        pos = match.end()
    if pos < len(raw):
        parts.append(_format_segment(raw[pos:]))
    return "".join(parts)


def normalize_payload_typography(obj: Any, *, key: str = "") -> Any:
    """Recursively apply French orthotypography to Typst payloads while skipping URLs/IDs."""
    if key in _SKIP_KEYS:
        return obj
    if isinstance(obj, str):
        return normalize_fr_typography(obj)
    if isinstance(obj, list):
        return [normalize_payload_typography(item, key=key) for item in obj]
    if isinstance(obj, dict):
        return {k: normalize_payload_typography(v, key=str(k)) for k, v in obj.items()}
    return obj


__all__ = ["normalize_fr_typography", "normalize_payload_typography"]
