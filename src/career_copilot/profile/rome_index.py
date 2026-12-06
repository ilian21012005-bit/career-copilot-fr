"""Offline France Travail ROME 4.0 job-title autocomplete and ROME code resolver.

Dataset: France Travail — Répertoire Opérationnel des Métiers et des Emplois (ROME 4.0),
published under Licence Ouverte 2.0 (Etalab / fr-lo). Used strictly for job-title
autocomplete and ROME code resolution (LBA / La Bonne Boîte) — never injected as
generic skills into offer scoring weights.
"""

from __future__ import annotations

import gzip
import json
import re
from collections.abc import Iterable
from functools import lru_cache
from pathlib import Path
from typing import Any

from career_copilot.scoring.text import fold

_DATA_PATH = Path(__file__).resolve().parent / "presets_data" / "rome4_index.json.gz"
_ROME_CODE_RE = re.compile(r"^[A-N]\d{4}$")
_TOKEN_RE = re.compile(r"[a-z0-9]+")
_PAREN_SUFFIX_RE = re.compile(r"\s*\([^)]{1,24}\)\s*$")
_STOPWORDS: frozenset[str] = frozenset(
    {
        "de",
        "du",
        "des",
        "la",
        "le",
        "les",
        "en",
        "et",
        "au",
        "aux",
        "d",
        "l",
        "a",
        "sur",
        "pour",
        "avec",
        "dans",
        "par",
    }
)


def simplify_rome_title(raw_label: str) -> str:
    """Convert dual-gender ROME labels (e.g. 'Assistant / Assistante juridique') into a clean title."""
    text = re.sub(r"\s+", " ", str(raw_label or "")).strip()
    if not text:
        return ""
    text = _PAREN_SUFFIX_RE.sub("", text).strip()
    if " / " not in text:
        return text
    left, right = (part.strip() for part in text.split(" / ", 1))
    if not left:
        return right
    if not right:
        return left
    left_words = left.split()
    right_words = right.split()
    # Pattern 1: "Assistant / Assistante juridique" -> "Assistant juridique"
    if len(left_words) == 1 and len(right_words) >= 2:
        l_fold = fold(left_words[0])
        r_fold = fold(right_words[0])
        if l_fold[:3] and l_fold[:3] == r_fold[:3]:
            return f"{left_words[0]} {' '.join(right_words[1:])}".strip()
    # Pattern 2: "Chef de projet / Cheffe de projet digital" or "Avocat collaborateur / Avocate collaboratrice"
    if len(left_words) >= 2 and len(right_words) >= len(left_words):
        l0 = fold(left_words[0])
        r0 = fold(right_words[0])
        if l0[:3] and l0[:3] == r0[:3]:
            tail = right_words[len(left_words) :]
            return f"{left} {' '.join(tail)}".strip() if tail else left
    return left


def _content_tokens(text: str) -> tuple[str, ...]:
    return tuple(
        tok for tok in _TOKEN_RE.findall(fold(text)) if len(tok) >= 2 and tok not in _STOPWORDS
    )


@lru_cache(maxsize=1)
def _load_rome_index() -> tuple[dict[str, str], tuple[dict[str, Any], ...]]:
    if not _DATA_PATH.is_file():
        return {}, ()
    with gzip.open(_DATA_PATH, "rb") as fh:
        payload = json.loads(fh.read().decode("utf-8"))
    domains = {str(k): str(v) for k, v in (payload.get("domains") or {}).items()}
    indexed: list[dict[str, Any]] = []
    for entry in payload.get("entries") or ():
        code = str(entry.get("c") or "").strip().upper()
        label = str(entry.get("l") or "").strip()
        domain_key = str(entry.get("d") or "").strip().upper()
        if not _ROME_CODE_RE.fullmatch(code) or not label:
            continue
        apps = [str(a).strip() for a in (entry.get("a") or ()) if str(a).strip()]
        variants = [(label, True), *((a, False) for a in apps)]
        indexed_variants = [
            (
                raw_v,
                simplify_rome_title(raw_v),
                fold(simplify_rome_title(raw_v)),
                fold(raw_v),
                is_primary,
            )
            for raw_v, is_primary in variants
        ]
        indexed.append(
            {
                "code": code,
                "label": label,
                "domain": domains.get(domain_key, domain_key),
                "variants": indexed_variants,
            }
        )
    return domains, tuple(indexed)


def _score_variant(
    q_fold: str,
    q_tokens: tuple[str, ...],
    v_simple_fold: str,
    v_raw_fold: str,
    *,
    is_primary: bool,
) -> float:
    if v_simple_fold == q_fold or v_raw_fold == q_fold:
        return 1.0 if is_primary else 0.96
    if v_simple_fold.startswith(q_fold) or v_raw_fold.startswith(q_fold):
        return 0.9 if is_primary else 0.86
    if q_fold in v_simple_fold or q_fold in v_raw_fold:
        length_bonus = max(0.0, 0.08 - abs(len(v_simple_fold) - len(q_fold)) * 0.002)
        return (0.78 if is_primary else 0.74) + length_bonus
    if not q_tokens or not any(tok in v_raw_fold for tok in q_tokens):
        return 0.0
    v_tokens = set(_TOKEN_RE.findall(v_raw_fold))
    hits = sum(1 for tok in q_tokens if any(vt.startswith(tok) for vt in v_tokens))
    if hits == 0:
        return 0.0
    coverage = hits / len(q_tokens)
    if len(q_tokens) >= 2 and coverage < 0.65:
        return 0.0
    return round(
        (0.55 if is_primary else 0.50) * coverage + (0.15 if hits == len(q_tokens) else 0.0), 3
    )


def search_rome_offline(query: str, *, limit: int = 8) -> list[dict[str, Any]]:
    """Search official ROME 4.0 job titles and codes locally with sub-10ms latency."""
    raw_q = str(query or "").strip()
    if len(raw_q) < 2:
        return []
    cap = max(1, min(int(limit), 20))
    _, entries = _load_rome_index()
    q_upper = raw_q.upper()
    q_fold = fold(raw_q)
    q_tokens = _content_tokens(raw_q)
    is_code_prefix = bool(re.fullmatch(r"[A-N]\d{0,4}", q_upper))

    scored: list[tuple[float, str, dict[str, Any]]] = []
    for entry in entries:
        code = entry["code"]
        if is_code_prefix and code.startswith(q_upper):
            title = simplify_rome_title(entry["label"])
            score = 1.0 if code == q_upper else 0.92
            scored.append(
                (
                    score,
                    code,
                    {
                        "code_rome": code,
                        "label": entry["label"],
                        "title": title,
                        "domain": entry["domain"],
                        "score": round(score, 3),
                    },
                )
            )
            continue

        best_score = 0.0
        best_raw = entry["label"]
        best_simple = simplify_rome_title(entry["label"])
        for raw_v, simple_v, simple_f, raw_f, is_primary in entry["variants"]:
            sc = _score_variant(q_fold, q_tokens, simple_f, raw_f, is_primary=is_primary)
            if sc > best_score:
                best_score = sc
                best_raw = raw_v
                best_simple = simple_v
        if best_score >= 0.45:
            scored.append(
                (
                    best_score,
                    best_simple,
                    {
                        "code_rome": code,
                        "label": best_raw,
                        "title": best_simple,
                        "domain": entry["domain"],
                        "score": round(min(1.0, best_score), 3),
                    },
                )
            )

    scored.sort(key=lambda item: (-item[0], len(item[1]), item[2]["code_rome"]))
    return [item[2] for item in scored[:cap]]


def infer_rome_codes_from_titles(
    titles: Iterable[str],
    *,
    limit: int = 8,
    min_score: float = 0.62,
) -> list[str]:
    """Resolve official ROME 4.0 codes from user-configured free-text target titles."""
    codes: list[str] = []
    cap = max(1, min(int(limit), 15))
    for raw_title in titles:
        clean = str(raw_title or "").strip()
        if len(clean) < 2:
            continue
        for hit in search_rome_offline(clean, limit=3):
            if float(hit.get("score") or 0.0) < min_score:
                continue
            code = str(hit.get("code_rome") or "").strip().upper()
            if _ROME_CODE_RE.fullmatch(code) and code not in codes:
                codes.append(code)
                if len(codes) >= cap:
                    return codes
    return codes
