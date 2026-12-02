"""Pure-Python ATS PDF readability, structure, and single-page verification using ``pypdf``."""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pypdf import PdfReader
from pypdf.errors import PyPdfError

from career_copilot.cv.tracks import fold_text, keyword_present

_CONTACT_RE = re.compile(r"(@|(?:\+?33|0)[1-9](?:[\s.\-]?\d{2}){4}|linkedin\.com|github\.com)")
_CANONICAL_SECTIONS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("profil", ("profil", "objectif")),
    ("experiences", ("experiences", "realisations")),
    ("projets", ("projets",)),
    ("competences", ("competences",)),
    ("formation", ("formation",)),
)


@dataclass(frozen=True)
class AtsCheckResult:
    """Structured ATS verification report for a generated CV PDF."""

    ok: bool
    pages: int
    char_count: int
    name_found: bool
    matched_keywords: tuple[str, ...]
    warnings: tuple[str, ...]
    ats_score: int = 100
    has_contact: bool = True
    sections_found: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        """Serialize the ATS check report into JSON-friendly primitives."""
        return {
            "ok": self.ok,
            "pages": self.pages,
            "char_count": self.char_count,
            "name_found": self.name_found,
            "matched_keywords": list(self.matched_keywords),
            "warnings": list(self.warnings),
            "ats_score": self.ats_score,
            "has_contact": self.has_contact,
            "sections_found": list(self.sections_found),
        }


def count_pdf_pages(pdf_path: Path) -> int:
    """Return page count using ``pypdf.PdfReader``, or ``0`` if unreadable."""
    try:
        reader = PdfReader(str(pdf_path))
        return len(reader.pages)
    except (OSError, ValueError, PyPdfError):
        return 0


def extract_pdf_text(pdf_path: Path) -> str:
    """Extract selectable UTF-8 text across all pages of ``pdf_path``."""
    try:
        reader = PdfReader(str(pdf_path))
        chunks = [page.extract_text() or "" for page in reader.pages]
    except (OSError, ValueError, PyPdfError):
        return ""
    return "\n".join(chunks).strip()


def verify_ats_pdf(
    pdf_path: Path,
    *,
    expected_name: str = "",
    expected_keywords: Sequence[str] = (),
    require_single_page: bool = True,
) -> AtsCheckResult:
    """Verify page count, selectable text density, sections, contact, and keyword coverage."""
    pages = count_pdf_pages(pdf_path)
    text = extract_pdf_text(pdf_path)
    char_count = len(text)
    folded = fold_text(text)

    clean_name = str(expected_name or "").strip()
    if clean_name:
        folded_name = fold_text(clean_name)
        tokens = [tok for tok in folded_name.split() if len(tok) >= 2]
        name_found = folded_name in folded or (
            bool(tokens) and all(tok in folded for tok in tokens)
        )
    else:
        name_found = True

    has_contact = bool(_CONTACT_RE.search(folded))
    has_bad_glyphs = "\ufffd" in text or "\x00" in text
    sections_found = tuple(
        key for key, needles in _CANONICAL_SECTIONS if any(needle in folded for needle in needles)
    )

    matched: list[str] = []
    seen_kw: set[str] = set()
    for kw in expected_keywords:
        clean_kw = str(kw or "").strip()
        low = fold_text(clean_kw)
        if not low or low in seen_kw:
            continue
        seen_kw.add(low)
        if keyword_present(folded, low):
            matched.append(clean_kw)

    warnings: list[str] = []
    score = 100
    page_ok = pages == 1 if require_single_page else pages >= 1
    if not page_ok:
        expected_label = "1 page" if require_single_page else "au moins 1 page"
        warnings.append(f"Pagination hors cible ({pages} page(s), attendu : {expected_label}).")
        score -= 40
    if char_count < 120:
        warnings.append("Texte extractible insuffisant pour un parsing ATS fiable (< 120 car.).")
        score -= 35
    elif char_count < 220:
        warnings.append("Densité de texte faible pour le parsing ATS (< 220 car.).")
        score -= 10
    if clean_name and not name_found:
        warnings.append("Nom du candidat non retrouvé dans le texte extrait du PDF.")
        score -= 25
    if has_bad_glyphs:
        warnings.append("Caractères corrompus détectés dans le texte PDF.")
        score -= 20
    if not has_contact:
        warnings.append("Coordonnées de contact non détectées (email, téléphone ou lien).")
        score -= 10
    if len(sections_found) < 3:
        warnings.append(
            "Moins de 3 sections canoniques ATS reconnues (Profil, Compétences, Formation...)."
        )
        score -= 10

    ok = page_ok and char_count >= 120 and (not clean_name or name_found) and not has_bad_glyphs
    return AtsCheckResult(
        ok=ok,
        pages=pages,
        char_count=char_count,
        name_found=name_found,
        matched_keywords=tuple(matched),
        warnings=tuple(warnings),
        ats_score=max(0, score),
        has_contact=has_contact,
        sections_found=sections_found,
    )


__all__ = ["AtsCheckResult", "count_pdf_pages", "extract_pdf_text", "verify_ats_pdf"]
