"""Local PII pseudonymization & rehydration barrier before external LLM calls."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

_LEFTOVER_RE = re.compile(
    r"\[(?:CANDIDAT|OFFRE|ECOLE|ÉCOLE|ENT|ENTREPRISE|VILLE|NOM|PRENOM|PRÉNOM|VOTRE|TEL|TÉL|EMAIL|LIEN|"
    r"ADRESSE|CP|DATE|DUREE|DURÉE|CRENEAU|CRÉNEAU|DISPONIBILIT|HEURES?|TODO|"
    r"[ÀA]\s*(?:compl[ée]ter|pr[ée]ciser))[^\]]{0,32}\]",
    re.IGNORECASE,
)
_GENERIC_EMAIL_RE = re.compile(r"\b[a-z0-9._%+-]+@[a-z0-9.-]+\.[a-z]{2,}\b", re.IGNORECASE)
_GENERIC_FR_PHONE_RE = re.compile(
    r"(?<!\d)(?:(?:\+33|0033)[\s.-]?(?:\(0\)[\s.-]?)?|0)[1-9](?:[\s.-]?\d{2}){4}(?!\d)"
)
_GENERIC_PROFILE_URL_RE = re.compile(
    r"(?:https?://)?(?:www\.)?(?:linkedin\.com|github\.com|gitlab\.com)/[^\s)>\]\"']+",
    re.IGNORECASE,
)
_GENERIC_FR_POSTAL_RE = re.compile(r"\b\d{5}\b")
_STREET_HINT_RE = re.compile(
    r"(?:\d|\b(?:rue|avenue|boulevard|place|impasse|all[ée]e|chemin|route|cours|quai|square|bd|av)\b)",
    re.IGNORECASE,
)


def _looks_like_street_address(raw_addr: Any) -> bool:
    clean = str(raw_addr or "").strip()
    if len(clean) < 5:
        return False
    return bool(_STREET_HINT_RE.search(clean) or len(clean.split()) >= 3)


def _is_alpha_token(val: str) -> bool:
    return bool(re.fullmatch(r"[A-Za-zÀ-ÖØ-öø-ÿ'’\-\s]{2,18}", val))


@dataclass(frozen=True)
class PseudonymMap:
    """Reversible token mapping separating candidate identity from AI prompts."""

    token_to_real: dict[str, str] = field(default_factory=dict)
    masked_labels: tuple[str, ...] = ()


def _register(
    pairs: list[tuple[str, str]],
    seen_values: set[str],
    masked_labels: list[str],
    token: str,
    raw_value: Any,
    label: str,
) -> None:
    clean = str(raw_value or "").strip()
    if not clean or len(clean) < 2:
        return
    low = clean.lower()
    if low in seen_values:
        return
    seen_values.add(low)
    pairs.append((token, clean))
    if label not in masked_labels:
        masked_labels.append(label)


def _phone_variants(raw_phone: str) -> list[str]:
    digits = re.sub(r"\D", "", raw_phone)
    if digits.startswith("33") and len(digits) == 11:
        digits = "0" + digits[2:]
    out = [raw_phone.strip()]
    if len(digits) == 10 and digits.startswith("0"):
        pairs = [digits[i : i + 2] for i in range(0, 10, 2)]
        out.extend([" ".join(pairs), ".".join(pairs), "-".join(pairs), digits])
        out.append("+33 " + " ".join([digits[1], *pairs[1:]]))
    return [v for v in dict.fromkeys(out) if v]


def build_pseudonym_map(cfg: Any) -> PseudonymMap:
    """Build reversible placeholders for candidate identity, links, locations, schools, and employers."""
    cand = dict(getattr(cfg, "candidate", None) or {})
    pairs: list[tuple[str, str]] = []
    seen: set[str] = set()
    labels: list[str] = []

    _register(pairs, seen, labels, "[CANDIDAT_EMAIL]", cand.get("email"), "email")

    raw_phone = str(cand.get("phone") or "").strip()
    for p_idx, variant in enumerate(_phone_variants(raw_phone), start=1):
        tok = "[CANDIDAT_TEL]" if p_idx == 1 else f"[CANDIDAT_TEL_V{p_idx}]"
        _register(pairs, seen, labels, tok, variant, "téléphone")

    name = str(cand.get("name") or "").strip()
    _register(pairs, seen, labels, "[CANDIDAT_NOM]", name, "nom")
    for idx, part in enumerate(re.split(r"[\s\-]+", name), start=1):
        if len(part) >= 3:
            _register(pairs, seen, labels, f"[CANDIDAT_NOM_{idx}]", part, "nom")

    for url_idx, key in enumerate(("linkedin_url", "github_url", "portfolio_url"), start=1):
        raw_url = str(cand.get(key) or "").strip()
        if raw_url:
            _register(pairs, seen, labels, f"[CANDIDAT_LIEN_{url_idx}]", raw_url, "liens")
            no_scheme = re.sub(r"^https?://", "", raw_url, flags=re.IGNORECASE).rstrip("/")
            _register(
                pairs,
                seen,
                labels,
                f"[CANDIDAT_LIEN_COURT_{url_idx}]",
                no_scheme,
                "liens",
            )

    raw_address = str(cand.get("address") or "").strip()
    if len(raw_address) >= 4:
        _register(pairs, seen, labels, "[CANDIDAT_ADRESSE]", raw_address, "adresse")
    _register(pairs, seen, labels, "[CANDIDAT_CP]", cand.get("postal_code"), "code postal")
    _register(pairs, seen, labels, "[ECOLE_1]", cand.get("school"), "établissement")

    for exp_idx, exp in enumerate(getattr(cfg, "experiences", ()) or (), start=1):
        if not isinstance(exp, dict):
            continue
        _register(pairs, seen, labels, f"[ENT_{exp_idx}]", exp.get("company"), "entreprises")

    for proj_idx, proj in enumerate(getattr(cfg, "projects", ()) or (), start=1):
        if not isinstance(proj, dict):
            continue
        _register(pairs, seen, labels, f"[PROJET_LIEN_{proj_idx}]", proj.get("url"), "liens")

    for edu_idx, edu in enumerate(getattr(cfg, "educations", ()) or (), start=2):
        if not isinstance(edu, dict):
            continue
        _register(pairs, seen, labels, f"[ECOLE_{edu_idx}]", edu.get("school"), "établissement")

    primary_tokens = {tok: val for tok, val in pairs if not tok.startswith("[CANDIDAT_TEL_V")}
    return PseudonymMap(
        token_to_real={**primary_tokens, **{tok: val for tok, val in pairs}},
        masked_labels=tuple(labels),
    )


_ALPHA_CHAR = r"A-Za-zÀ-ÖØ-öø-ÿ"
_ALNUM_CHAR = r"A-Za-z0-9À-ÖØ-öø-ÿ"


def _literal_pattern(real_val: str) -> str:
    escaped = re.escape(real_val)
    if _is_alpha_token(real_val):
        return rf"(?<![{_ALPHA_CHAR}]){escaped}(?![{_ALPHA_CHAR}])"
    left = rf"(?<![{_ALNUM_CHAR}])" if real_val[0].isalnum() else ""
    right = rf"(?![{_ALNUM_CHAR}])" if real_val[-1].isalnum() else ""
    return f"{left}{escaped}{right}"


def _is_contact_marker(marker: str) -> bool:
    return (
        marker == "[CANDIDAT_EMAIL]"
        or marker.startswith("[CANDIDAT_TEL")
        or marker.startswith("[CANDIDAT_LIEN")
        or marker.startswith("[PROJET_LIEN")
    )


def pseudonymize_text(text: str, pmap: PseudonymMap, *, is_external_offer: bool = False) -> str:
    """Single-pass PII pseudonymization avoiding placeholder re-scanning and boundary bleed."""
    out = str(text or "")
    if not out:
        return out
    prefix = "OFFRE" if is_external_offer else "CANDIDAT"
    ordered = sorted(
        ((tok, val) for tok, val in pmap.token_to_real.items() if len(val) >= 3),
        key=lambda kv: len(kv[1]),
        reverse=True,
    )
    branches: list[tuple[str, str]] = []
    # Tier 1: exact candidate contact/URL literals (longest-first)
    for marker, real_val in ordered:
        if not _is_contact_marker(marker):
            continue
        canonical = "[CANDIDAT_TEL]" if marker.startswith("[CANDIDAT_TEL_V") else marker
        branches.append((_literal_pattern(real_val), canonical))
    # Tier 2: generic emails, profile URLs, and French phone numbers
    branches.extend(
        [
            (_GENERIC_EMAIL_RE.pattern, f"[{prefix}_EMAIL]"),
            (_GENERIC_PROFILE_URL_RE.pattern, f"[{prefix}_LIEN]"),
            (_GENERIC_FR_PHONE_RE.pattern, f"[{prefix}_TEL]"),
        ]
    )
    # Tier 3: remaining candidate literals (map [CANDIDAT_CP] -> [OFFRE_CP] on external offers)
    for marker, real_val in ordered:
        if _is_contact_marker(marker):
            continue
        target = "[OFFRE_CP]" if (is_external_offer and marker == "[CANDIDAT_CP]") else marker
        branches.append((_literal_pattern(real_val), target))
    # Tier 4: generic French 5-digit postal codes
    branches.append((_GENERIC_FR_POSTAL_RE.pattern, f"[{prefix}_CP]"))

    combined = re.compile(
        "|".join(f"(?P<b{idx}>{pat})" for idx, (pat, _) in enumerate(branches)),
        re.IGNORECASE,
    )
    repl_by_group = {f"b{idx}": rep for idx, (_, rep) in enumerate(branches)}
    return combined.sub(lambda m: repl_by_group[m.lastgroup or "b0"], out)


def rehydrate_text(text: str, pmap: PseudonymMap) -> str:
    """Restore reversible placeholders back into original local strings in a single pass."""
    out = str(text or "")
    if not out or not pmap.token_to_real:
        return out
    mapping = {
        tok.lower(): val
        for tok, val in pmap.token_to_real.items()
        if not tok.startswith("[CANDIDAT_TEL_V")
    }
    if not mapping:
        return out
    pattern = re.compile(
        "|".join(re.escape(tok) for tok in sorted(mapping, key=len, reverse=True)),
        re.IGNORECASE,
    )
    return pattern.sub(lambda m: mapping[m.group(0).lower()], out)


def find_leftover_placeholders(text: str) -> tuple[str, ...]:
    """Return any unresolved placeholder tokens remaining in text after rehydration."""
    found = _LEFTOVER_RE.findall(str(text or ""))
    seen: list[str] = []
    for tok in found:
        if tok not in seen:
            seen.append(tok)
    return tuple(seen)


__all__ = [
    "PseudonymMap",
    "build_pseudonym_map",
    "find_leftover_placeholders",
    "pseudonymize_text",
    "rehydrate_text",
]
